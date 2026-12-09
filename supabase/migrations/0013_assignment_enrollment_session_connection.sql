-- Connect published company assignments to learner enrollments and sessions.
-- Both entry points enforce the existing platform / learner authorization model.

begin;

create or replace function public.enroll_active_company_learners(target_assignment_id uuid)
returns integer
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  assignment_row public.company_training_assignments%rowtype;
  inserted_count integer := 0;
begin
  if not public.is_platform_user() then
    raise exception 'Only platform users may enroll a company.' using errcode = '42501';
  end if;

  select *
  into assignment_row
  from public.company_training_assignments
  where id = target_assignment_id
    and status = 'active';

  if assignment_row.id is null then
    raise exception 'Active assignment not found.' using errcode = 'P0002';
  end if;

  insert into public.learner_enrollments (
    assignment_id,
    company_id,
    learner_id,
    module_id,
    status
  )
  select
    assignment_row.id,
    assignment_row.company_id,
    member.user_id,
    assignment_row.module_id,
    'not_started'
  from public.company_members member
  join public.users learner on learner.id = member.user_id
  where member.company_id = assignment_row.company_id
    and member.status = 'active'
    and learner.role = 'learner'
    and learner.status = 'active'
  on conflict (assignment_id, learner_id) do nothing;

  get diagnostics inserted_count = row_count;
  return inserted_count;
end;
$$;

create or replace function public.start_my_training_session(target_enrollment_id uuid)
returns uuid
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  enrollment_row public.learner_enrollments%rowtype;
  assignment_row public.company_training_assignments%rowtype;
  session_row public.training_sessions%rowtype;
  first_state_id uuid;
begin
  if auth.uid() is null then
    raise exception 'Authentication required.' using errcode = '42501';
  end if;

  select *
  into enrollment_row
  from public.learner_enrollments
  where id = target_enrollment_id
  for update;

  if enrollment_row.id is null or enrollment_row.learner_id <> auth.uid() then
    raise exception 'Enrollment not found.' using errcode = 'P0002';
  end if;

  if enrollment_row.status = 'overdue' then
    raise exception 'Enrollment is overdue.' using errcode = 'P0001';
  end if;

  if not exists (
    select 1
    from public.users learner
    join public.company_members member on member.user_id = learner.id
    where learner.id = auth.uid()
      and learner.role = 'learner'
      and learner.status = 'active'
      and member.company_id = enrollment_row.company_id
      and member.status = 'active'
  ) then
    raise exception 'Active learner membership not found.' using errcode = '42501';
  end if;

  select *
  into assignment_row
  from public.company_training_assignments
  where id = enrollment_row.assignment_id
    and company_id = enrollment_row.company_id
    and module_id = enrollment_row.module_id
    and status = 'active';

  if assignment_row.id is null then
    raise exception 'Active training assignment not found.' using errcode = 'P0002';
  end if;

  if not exists (
    select 1
    from public.training_modules module
    join public.training_templates template on template.id = module.template_id
    where module.id = enrollment_row.module_id
      and module.template_id = assignment_row.template_id
      and module.status = 'active'
      and template.status = 'active'
  ) then
    raise exception 'Published training not found.' using errcode = 'P0002';
  end if;

  select *
  into session_row
  from public.training_sessions
  where enrollment_id = enrollment_row.id
    and learner_id = auth.uid()
  order by started_at desc
  limit 1;

  if session_row.id is not null then
    return session_row.id;
  end if;

  select id
  into first_state_id
  from public.training_states
  where module_id = enrollment_row.module_id
  order by order_index asc
  limit 1;

  if first_state_id is null then
    raise exception 'Training has no states.' using errcode = 'P0002';
  end if;

  insert into public.training_sessions (
    enrollment_id,
    module_id,
    template_id,
    learner_id,
    company_id,
    current_state_id,
    completed_state_ids,
    status,
    metadata
  ) values (
    enrollment_row.id,
    enrollment_row.module_id,
    assignment_row.template_id,
    auth.uid(),
    enrollment_row.company_id,
    first_state_id,
    '{}',
    'in_progress',
    jsonb_build_object('source', 'learner_training_selection')
  )
  returning * into session_row;

  insert into public.session_usage (session_id)
  values (session_row.id)
  on conflict (session_id) do nothing;

  update public.learner_enrollments
  set
    status = case when status = 'not_started' then 'in_progress' else status end,
    started_at = coalesce(started_at, now())
  where id = enrollment_row.id;

  return session_row.id;
end;
$$;

revoke all on function public.enroll_active_company_learners(uuid) from public, anon;
revoke all on function public.start_my_training_session(uuid) from public, anon;
grant execute on function public.enroll_active_company_learners(uuid) to authenticated;
grant execute on function public.start_my_training_session(uuid) to authenticated;

commit;
