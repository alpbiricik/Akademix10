-- Only the first conversational state in a module may greet the learner.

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
  '{greetLearner}',
  to_jsonb(ranked.conversation_rank = 1),
  true
)
from ranked_conversation_states ranked
where state.id = ranked.id;

commit;
