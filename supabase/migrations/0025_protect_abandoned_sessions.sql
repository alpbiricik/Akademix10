-- Prevent learner JWTs from reactivating or mutating superseded attempts via PostgREST.

begin;

drop policy if exists learner_update_own_session_progress on public.training_sessions;

create policy learner_update_own_session_progress on public.training_sessions
  for update
  using (
    public.is_learner_user_for(learner_id)
    and status <> 'abandoned'
  )
  with check (
    public.is_learner_user_for(learner_id)
    and status <> 'abandoned'
  );

commit;
