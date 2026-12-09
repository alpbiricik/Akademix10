-- Later AI states may use the learner's name as a transition, without restarting the training.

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
  to_jsonb(replace(
    coalesce(state.conversation_config ->> 'conversationInstructions', ''),
    'Eğitim devam ediyor. Selamlama, hoş geldin veya yeniden tanışma ifadesi kullanmadan mevcut konuya doğal bir geçiş yap.',
    'Eğitim devam ediyor. Katılımcının profil adını doğal bir geçişte en fazla bir kez kullan; selamlama, hoş geldin veya yeniden tanışma ifadesi kullanmadan mevcut konuya geç.'
  )),
  true
)
from ranked_conversation_states ranked
where state.id = ranked.id
  and ranked.conversation_rank > 1;

commit;
