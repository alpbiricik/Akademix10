-- Platform assignment routes are still restricted by platform_manage_assignments RLS.

begin;

grant insert on public.company_training_assignments to authenticated;
grant update(status, starts_at, due_at) on public.company_training_assignments to authenticated;

commit;
