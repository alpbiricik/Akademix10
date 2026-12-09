-- Optional media source for video states. Existing states remain valid placeholders.

begin;

alter table public.training_states
add column if not exists media_url text;

commit;
