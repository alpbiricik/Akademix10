-- The publish RPC is security invoker: table grants and RLS must both allow it.
-- Existing platform-only policies remain the authorization boundary.

begin;

grant insert on public.training_templates, public.training_modules, public.training_states
  to authenticated;

commit;
