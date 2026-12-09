-- Draft-first archive authoring. Source documents and archive bytes are never
-- persisted; only the reviewed graph, hashes and private media objects remain.

begin;

alter table public.training_states drop constraint if exists training_states_type_check;
alter table public.training_states add constraint training_states_type_check
  check (type in ('intro','video','avatar','live_avatar','question','roleplay','reflection','feedback','final'));

alter table public.training_states add column if not exists authoring_key text;
alter table public.training_states add column if not exists navigation_config jsonb not null default '{}'::jsonb;
alter table public.training_states add column if not exists interaction_config jsonb not null default '{}'::jsonb;

create unique index if not exists training_states_module_authoring_key_uidx
  on public.training_states(module_id, authoring_key) where authoring_key is not null;

create table if not exists public.training_authoring_imports (
  id uuid primary key default gen_random_uuid(),
  created_by uuid not null references public.users(id) on delete restrict,
  package_name text not null,
  package_sha256 text not null,
  status text not null default 'processing' check (status in ('processing','draft','invalid','published','failed')),
  source_manifest jsonb not null default '{}'::jsonb,
  generated_draft jsonb not null default '{}'::jsonb,
  validation_issues jsonb not null default '[]'::jsonb,
  published_template_id uuid references public.training_templates(id) on delete set null,
  published_module_id uuid references public.training_modules(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  published_at timestamptz
);

create table if not exists public.training_media_assets (
  id uuid primary key default gen_random_uuid(),
  import_id uuid not null references public.training_authoring_imports(id) on delete cascade,
  template_id uuid references public.training_templates(id) on delete cascade,
  module_id uuid references public.training_modules(id) on delete cascade,
  asset_key text not null,
  original_file_name text not null,
  content_type text not null,
  byte_size bigint not null check (byte_size > 0),
  sha256 text not null,
  storage_bucket text not null default 'training-media',
  storage_path text not null,
  upload_status text not null default 'pending' check (upload_status in ('pending','uploaded','failed')),
  created_at timestamptz not null default now(),
  unique(import_id, asset_key),
  unique(storage_bucket, storage_path)
);

alter table public.training_states add column if not exists media_asset_id uuid references public.training_media_assets(id) on delete set null;

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('training-media', 'training-media', false, 2000000000, array['video/mp4','video/quicktime','video/webm','application/octet-stream'])
on conflict (id) do update set public = false;

alter table public.training_authoring_imports enable row level security;
alter table public.training_media_assets enable row level security;

grant select, insert, update, delete on public.training_authoring_imports to authenticated;
grant select, insert, update, delete on public.training_media_assets to authenticated;

create policy platform_manage_training_authoring_imports on public.training_authoring_imports
  for all using (public.is_platform_user()) with check (public.is_platform_user());

create policy platform_manage_training_media_assets on public.training_media_assets
  for all using (public.is_platform_user()) with check (public.is_platform_user());

create or replace function public.can_access_training_media(p_template_id uuid, p_module_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select public.is_platform_user()
    or (public.current_app_role() = 'company' and exists (
      select 1
      from public.company_training_assignments assignment
      join public.company_members membership on membership.company_id = assignment.company_id
      where assignment.template_id = p_template_id
        and assignment.module_id = p_module_id
        and assignment.status = 'active'
        and membership.user_id = auth.uid()
        and membership.status = 'active'
    ))
    or (public.current_app_role() = 'learner' and exists (
      select 1
      from public.training_sessions session_row
      join public.company_training_assignments assignment
        on assignment.company_id = session_row.company_id
       and assignment.template_id = session_row.template_id
       and assignment.module_id = session_row.module_id
      where session_row.learner_id = auth.uid()
        and session_row.template_id = p_template_id
        and session_row.module_id = p_module_id
        and assignment.status = 'active'
    ));
$$;

revoke all on function public.can_access_training_media(uuid, uuid) from public;
grant execute on function public.can_access_training_media(uuid, uuid) to authenticated;

create policy tenant_read_assigned_training_media_assets on public.training_media_assets
  for select using (
    public.can_access_training_media(training_media_assets.template_id, training_media_assets.module_id)
  );

create policy platform_insert_training_media_objects on storage.objects
  for insert to authenticated with check (bucket_id = 'training-media' and public.is_platform_user());
create policy platform_update_training_media_objects on storage.objects
  for update to authenticated using (bucket_id = 'training-media' and public.is_platform_user())
  with check (bucket_id = 'training-media' and public.is_platform_user());
create policy platform_delete_training_media_objects on storage.objects
  for delete to authenticated using (bucket_id = 'training-media' and public.is_platform_user());
create policy assigned_users_read_training_media_objects on storage.objects
  for select to authenticated using (
    bucket_id = 'training-media'
    and (
      public.is_platform_user()
      or exists (
        select 1
        from public.training_media_assets asset
        where asset.storage_bucket = storage.objects.bucket_id
          and asset.storage_path = storage.objects.name
          and asset.upload_status = 'uploaded'
          and public.can_access_training_media(asset.template_id, asset.module_id)
      )
    )
  );

create or replace function public.publish_training_authoring_import(target_import_id uuid)
returns jsonb
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
declare
  import_row public.training_authoring_imports%rowtype;
  draft jsonb;
  v_template_id uuid := gen_random_uuid();
  v_module_id uuid := gen_random_uuid();
  state_item jsonb;
  edge jsonb;
  state_ids jsonb := '{}'::jsonb;
  state_id uuid;
  media_id uuid;
  media_path text;
  navigation jsonb;
  default_target uuid;
  option_targets jsonb;
  v_state_count integer;
  v_final_key text;
begin
  if not public.is_platform_user() then
    raise exception 'platform role required' using errcode = '42501';
  end if;

  select * into import_row from public.training_authoring_imports
  where id = target_import_id for update;
  if not found then raise exception 'authoring import not found' using errcode = 'P0002'; end if;
  if import_row.status = 'published' then
    return jsonb_build_object('templateId', import_row.published_template_id, 'moduleId', import_row.published_module_id, 'alreadyPublished', true);
  end if;
  if import_row.status <> 'draft' then raise exception 'authoring import is not publishable'; end if;
  if exists (select 1 from public.training_media_assets where import_id = target_import_id and upload_status <> 'uploaded') then
    raise exception 'all media must be uploaded before publishing';
  end if;

  draft := import_row.generated_draft;
  v_state_count := jsonb_array_length(coalesce(draft->'states', '[]'::jsonb));
  if v_state_count = 0 then raise exception 'training has no states'; end if;
  if exists (
    select 1 from jsonb_array_elements(draft->'states') item
    group by item->>'draftKey' having count(*) > 1
  ) then raise exception 'training state keys must be unique'; end if;
  if (
    select count(distinct (item->>'order')::integer) = v_state_count
       and min((item->>'order')::integer) = 1
       and max((item->>'order')::integer) = v_state_count
    from jsonb_array_elements(draft->'states') item
  ) is not true then raise exception 'training state order is invalid'; end if;
  if (select count(*) from jsonb_array_elements(draft->'states') item where item->>'type' = 'final') <> 1 then
    raise exception 'training must contain exactly one final state';
  end if;
  select item->>'draftKey' into v_final_key
  from jsonb_array_elements(draft->'states') item where item->>'type' = 'final';

  for state_item in select value from jsonb_array_elements(draft->'states') loop
    if state_item->>'type' = 'final' and jsonb_array_length(coalesce(state_item->'transitions','[]'::jsonb)) <> 0 then
      raise exception 'final state cannot have transitions';
    end if;
    if state_item->>'type' <> 'final' and jsonb_array_length(coalesce(state_item->'transitions','[]'::jsonb)) = 0 then
      raise exception 'non-final state cannot be a dead end';
    end if;
    if (
      select count(*) from jsonb_array_elements(coalesce(state_item->'transitions','[]'::jsonb)) transition
      where coalesce(transition->'when','{}'::jsonb) = '{}'::jsonb
    ) > 1 then raise exception 'state has multiple default transitions'; end if;
    for edge in select value from jsonb_array_elements(coalesce(state_item->'transitions','[]'::jsonb)) loop
      if not exists (
        select 1 from jsonb_array_elements(draft->'states') target
        where target->>'draftKey' = edge->>'targetDraftKey'
      ) then raise exception 'state transition target is invalid'; end if;
      if coalesce(edge->'when','{}'::jsonb) <> '{}'::jsonb
         and not (
           (edge->'when') ? 'answerEquals'
           and (select count(*) from jsonb_object_keys(edge->'when')) = 1
         ) then
        raise exception 'state transition condition is invalid';
      end if;
    end loop;
  end loop;

  if exists (
    with recursive state_rows as (
      select item->>'draftKey' as state_key from jsonb_array_elements(draft->'states') item
    ), edges as (
      select item->>'draftKey' as source_key, edge->>'targetDraftKey' as target_key
      from jsonb_array_elements(draft->'states') item
      cross join lateral jsonb_array_elements(coalesce(item->'transitions','[]'::jsonb)) edge
    ), walk(start_key, node_key, path, cycle) as (
      select state_key, state_key, array[state_key], false from state_rows
      union all
      select walk.start_key, edges.target_key, walk.path || edges.target_key, edges.target_key = any(walk.path)
      from walk join edges on edges.source_key = walk.node_key
      where not walk.cycle
    )
    select 1 from walk where cycle
  ) then raise exception 'training graph cannot contain a cycle'; end if;

  if exists (
    with recursive state_rows as (
      select item->>'draftKey' as state_key from jsonb_array_elements(draft->'states') item
    ), edges as (
      select item->>'draftKey' as source_key, edge->>'targetDraftKey' as target_key
      from jsonb_array_elements(draft->'states') item
      cross join lateral jsonb_array_elements(coalesce(item->'transitions','[]'::jsonb)) edge
    ), walk(start_key, node_key) as (
      select state_key, state_key from state_rows
      union
      select walk.start_key, edges.target_key from walk join edges on edges.source_key = walk.node_key
    )
    select 1 from state_rows
    where not exists (
      select 1 from walk where walk.start_key = state_rows.state_key and walk.node_key = v_final_key
    )
  ) then raise exception 'every training state must reach the final state'; end if;

  insert into public.training_templates(id,title,description,category,estimated_duration_min,default_state_count,skill_tags,status,version,created_by,avatar_policy)
  values (v_template_id, draft->'template'->>'title', coalesce(draft->'template'->>'description',''), coalesce(draft->'template'->>'category','Leadership'),
          greatest(1,(draft->'template'->>'estimatedDurationMin')::integer), jsonb_array_length(draft->'states'),
          array(select jsonb_array_elements_text(coalesce(draft->'template'->'skillTags','[]'::jsonb))), 'active',
          coalesce(draft->'template'->>'version','1.0'), auth.uid(),
          jsonb_build_object('activeTargetMin',7,'openCloseTarget',10,'bufferedBillableMin',8.05,'safeBudgetUsd',1.25));
  insert into public.training_modules(id,template_id,title,description,duration_min,status)
  values (v_module_id,v_template_id,draft->'module'->>'title',coalesce(draft->'module'->>'description',''),greatest(1,(draft->'module'->>'durationMin')::integer),'active');

  for state_item in select value from jsonb_array_elements(draft->'states') loop
    state_ids := state_ids || jsonb_build_object(state_item->>'draftKey', gen_random_uuid());
  end loop;

  for state_item in select value from jsonb_array_elements(draft->'states') loop
    state_id := (state_ids->>(state_item->>'draftKey'))::uuid;
    media_id := null; media_path := null; default_target := null; option_targets := '{}'::jsonb;
    if nullif(state_item->>'mediaAssetKey','') is not null then
      select id, storage_path into media_id, media_path from public.training_media_assets
      where import_id = target_import_id and asset_key = state_item->>'mediaAssetKey' and upload_status = 'uploaded';
      if media_id is null then raise exception 'state media mapping is invalid'; end if;
    end if;
    for edge in select value from jsonb_array_elements(coalesce(state_item->'transitions','[]'::jsonb)) loop
      if not (state_ids ? (edge->>'targetDraftKey')) then raise exception 'state transition target is invalid'; end if;
      if coalesce(edge->'when','{}'::jsonb) = '{}'::jsonb then
        default_target := (state_ids->>(edge->>'targetDraftKey'))::uuid;
      elsif edge->'when' ? 'answerEquals' then
        option_targets := option_targets || jsonb_build_object(edge->'when'->>'answerEquals', state_ids->>(edge->>'targetDraftKey'));
      end if;
    end loop;
    navigation := jsonb_strip_nulls(jsonb_build_object('defaultNextStateId', default_target, 'optionNextStateIds', option_targets));
    insert into public.training_states(id,module_id,order_index,title,type,estimated_min,avatar_enabled,avatar_budget_sec,prompt,rubric,skill_tags,completion_rule,
      conversation_config,media_url,media_asset_id,authoring_key,navigation_config,interaction_config)
    values (state_id,v_module_id,(state_item->>'order')::integer,state_item->>'title',state_item->>'type',greatest(0,(state_item->>'estimatedMin')::integer),
      coalesce((state_item->>'avatarEnabled')::boolean,false),coalesce((state_item->>'avatarBudgetSec')::integer,0),coalesce(state_item->>'prompt',''),
      jsonb_build_object('text',coalesce(state_item->>'rubric','')),array(select jsonb_array_elements_text(coalesce(state_item->'skillTags','[]'::jsonb))),
      jsonb_build_object('type',coalesce(state_item->>'completionRule','viewed')),state_item->'conversationConfig',
      case when media_path is null then null else 'storage://training-media/' || media_path end, media_id,state_item->>'draftKey',navigation,
      coalesce(state_item->'interactionConfig','{}'::jsonb));
  end loop;

  update public.training_media_assets set template_id = v_template_id, module_id = v_module_id where import_id = target_import_id;
  update public.training_authoring_imports set status='published',published_template_id=v_template_id,published_module_id=v_module_id,published_at=now(),updated_at=now()
  where id=target_import_id;
  return jsonb_build_object('templateId',v_template_id,'moduleId',v_module_id,'alreadyPublished',false);
end
$$;

revoke all on function public.publish_training_authoring_import(uuid) from public;
grant execute on function public.publish_training_authoring_import(uuid) to authenticated;

commit;
