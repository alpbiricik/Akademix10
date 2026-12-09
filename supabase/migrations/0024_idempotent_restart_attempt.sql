-- Make restart retries idempotent and close the superseded active attempt.

begin;

alter table public.training_sessions
  drop constraint if exists training_sessions_status_check;

alter table public.training_sessions
  add constraint training_sessions_status_check
  check (status in ('not_started', 'in_progress', 'completed', 'abandoned'));

create or replace function public.restart_my_training_session(target_session_id uuid)
returns uuid
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  target_session public.training_sessions%rowtype;
  restarted_session public.training_sessions%rowtype;
  first_state_id uuid;
begin
  if auth.uid() is null then
    raise exception 'Authentication required.' using errcode = '42501';
  end if;

  select *
  into target_session
  from public.training_sessions
  where id = target_session_id
    and learner_id = auth.uid()
  for update;

  if target_session.id is null then
    raise exception 'Session not found.' using errcode = 'P0002';
  end if;

  if not exists (
    select 1
    from public.users learner
    join public.company_members membership
      on membership.user_id = learner.id
     and membership.company_id = target_session.company_id
     and membership.status = 'active'
    join public.learner_enrollments enrollment
      on enrollment.id = target_session.enrollment_id
     and enrollment.learner_id = learner.id
     and enrollment.company_id = target_session.company_id
     and enrollment.module_id = target_session.module_id
     and enrollment.status in ('not_started', 'in_progress', 'completed')
    join public.company_training_assignments assignment
      on assignment.id = enrollment.assignment_id
     and assignment.company_id = target_session.company_id
     and assignment.module_id = target_session.module_id
     and assignment.status = 'active'
    where learner.id = auth.uid()
      and learner.role = 'learner'
      and learner.status = 'active'
  ) then
    raise exception 'Active learner access not found.' using errcode = '42501';
  end if;

  select *
  into restarted_session
  from public.training_sessions
  where learner_id = auth.uid()
    and company_id = target_session.company_id
    and metadata ->> 'restarted_from_session_id' = target_session.id::text
  order by started_at desc
  limit 1;

  if restarted_session.id is not null then
    return restarted_session.id;
  end if;

  select id
  into first_state_id
  from public.training_states
  where module_id = target_session.module_id
  order by order_index asc
  limit 1;

  if first_state_id is null then
    raise exception 'Training has no states.' using errcode = 'P0002';
  end if;

  insert into public.training_sessions (
    enrollment_id, module_id, template_id, learner_id, company_id,
    current_state_id, completed_state_ids, status, started_at, updated_at,
    completed_at, metadata
  ) values (
    target_session.enrollment_id, target_session.module_id, target_session.template_id,
    target_session.learner_id, target_session.company_id, first_state_id, '{}',
    'in_progress', now(), now(), null,
    jsonb_build_object('source', 'learner_restart', 'restarted_from_session_id', target_session.id)
  )
  returning * into restarted_session;

  insert into public.session_usage (
    session_id, total_duration_min, avatar_target_min, buffered_avatar_min, safe_budget_usd
  )
  select
    restarted_session.id, total_duration_min, avatar_target_min, buffered_avatar_min, safe_budget_usd
  from public.session_usage
  where session_id = target_session.id;

  if not found then
    insert into public.session_usage (session_id) values (restarted_session.id);
  end if;

  update public.training_sessions
  set
    status = case when status = 'completed' then 'completed' else 'abandoned' end,
    updated_at = now(),
    metadata = coalesce(metadata, '{}'::jsonb) || jsonb_build_object('restarted_by_session_id', restarted_session.id)
  where id = target_session.id;

  update public.learner_enrollments
  set status = 'in_progress', started_at = now(), completed_at = null
  where id = target_session.enrollment_id
    and learner_id = auth.uid();

  insert into public.session_event_logs (session_id, state_id, user_id, event_type, event_payload)
  values (
    restarted_session.id, first_state_id, auth.uid(), 'session_started',
    jsonb_build_object('source', 'learner_restart', 'restarted_from_session_id', target_session.id)
  );

  return restarted_session.id;
end;
$$;

revoke all on function public.restart_my_training_session(uuid) from public, anon;
grant execute on function public.restart_my_training_session(uuid) to authenticated;

commit;
