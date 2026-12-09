-- Add an external object-storage provider without changing tenant ownership.
-- Supabase continues to own auth, metadata, assignments, sessions and RLS.

begin;

alter table public.training_media_assets
  add column if not exists storage_provider text not null default 'supabase';

alter table public.training_media_assets
  drop constraint if exists training_media_assets_storage_provider_check;
alter table public.training_media_assets
  add constraint training_media_assets_storage_provider_check
  check (storage_provider in ('supabase', 'r2'));

alter table public.training_media_assets
  drop constraint if exists training_media_assets_storage_bucket_storage_path_key;

create unique index if not exists training_media_assets_provider_object_uidx
  on public.training_media_assets(storage_provider, storage_bucket, storage_path);

create or replace function public.sync_training_state_media_url()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
declare
  asset_row public.training_media_assets%rowtype;
begin
  if new.media_asset_id is null then
    return new;
  end if;

  select * into asset_row
  from public.training_media_assets
  where id = new.media_asset_id;

  if asset_row.id is null then
    raise exception 'training media asset not found' using errcode = 'P0002';
  end if;

  new.media_url := case
    when asset_row.storage_provider = 'supabase'
      then 'storage://' || asset_row.storage_bucket || '/' || asset_row.storage_path
    else asset_row.storage_provider || '://' || asset_row.storage_bucket || '/' || asset_row.storage_path
  end;
  return new;
end;
$$;

drop trigger if exists sync_training_state_media_url on public.training_states;
create trigger sync_training_state_media_url
before insert or update of media_asset_id on public.training_states
for each row execute function public.sync_training_state_media_url();

update public.training_states state
set media_url = case
  when asset.storage_provider = 'supabase'
    then 'storage://' || asset.storage_bucket || '/' || asset.storage_path
  else asset.storage_provider || '://' || asset.storage_bucket || '/' || asset.storage_path
end
from public.training_media_assets asset
where state.media_asset_id = asset.id;

commit;
