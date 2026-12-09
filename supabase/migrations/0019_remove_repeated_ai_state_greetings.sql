-- Remove the legacy first-state greeting instruction from later AI states.

begin;

with ranked_conversation_states as (
  select
    id,
    row_number() over (partition by module_id order by order_index, id) as conversation_rank
  from public.training_states
  where type in ('avatar', 'live_avatar', 'roleplay')
    and conversation_config is not null
)
update public.training_states state
set conversation_config = jsonb_set(
  state.conversation_config,
  '{conversationInstructions}',
  to_jsonb(
    'Eğitim devam ediyor. Selamlama, hoş geldin veya yeniden tanışma ifadesi kullanmadan mevcut konuya doğal bir geçiş yap. ' ||
    trim(replace(
      coalesce(state.conversation_config ->> 'conversationInstructions', ''),
      'Katılımcıyı profilindeki adıyla doğal biçimde karşıla; adını tekrar sorma.',
      ''
    ))
  ),
  true
)
from ranked_conversation_states ranked
where state.id = ranked.id
  and ranked.conversation_rank > 1;

commit;
