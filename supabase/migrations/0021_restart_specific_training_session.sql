-- Reset one authenticated learner session without assuming a fixed training module.

begin;

create or replace function public.restart_my_training_session(target_session_id uuid)
returns uuid
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  target_session public.training_sessions%rowtype;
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

  select id
  into first_state_id
  from public.training_states
  where module_id = target_session.module_id
  order by order_index asc
  limit 1;

  if first_state_id is null then
    raise exception 'Training has no states.' using errcode = 'P0002';
  end if;

  delete from public.session_evaluations where session_id = target_session.id;
  delete from public.reports where session_id = target_session.id;
  delete from public.skill_scores where session_id = target_session.id;
  delete from public.session_feedback where session_id = target_session.id;
  delete from public.session_answers where session_id = target_session.id;
  delete from public.session_cost_logs where session_id = target_session.id;
  delete from public.session_event_logs where session_id = target_session.id;

  update public.training_sessions
  set
    current_state_id = first_state_id,
    completed_state_ids = '{}',
    status = 'in_progress',
    completed_at = null,
    started_at = now(),
    updated_at = now(),
    metadata = coalesce(metadata, '{}'::jsonb) || jsonb_build_object('source', 'learner_restart')
  where id = target_session.id;

  update public.session_usage
  set
    avatar_used_min = 0,
    avatar_open_count = 0,
    stt_minutes = 0,
    tts_characters = 0,
    input_tokens = 0,
    output_tokens = 0,
    estimated_avatar_cost_usd = 0,
    estimated_llm_cost_usd = 0,
    estimated_stt_cost_usd = 0,
    estimated_tts_cost_usd = 0,
    estimated_total_cost_usd = 0,
    updated_at = now()
  where session_id = target_session.id;

  update public.learner_enrollments
  set
    status = 'in_progress',
    started_at = now(),
    completed_at = null
  where id = target_session.enrollment_id
    and learner_id = auth.uid();

  return target_session.id;
end;
$$;

revoke all on function public.restart_my_training_session(uuid) from public, anon;
grant execute on function public.restart_my_training_session(uuid) to authenticated;

commit;
