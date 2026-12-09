-- Choice answers are evaluated from an authored answer key instead of an LLM guess.
-- This retrofits the existing Güven Oluşturan Liderlik training; newly imported
-- archives include the same metadata in their generated draft.

begin;

update public.training_states as state
set interaction_config = jsonb_set(
  state.interaction_config,
  '{options}',
  (
    select jsonb_agg(
      option_item || jsonb_build_object(
        'evaluation',
        case option_item->>'value'
          when 'A' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 15, 'accountability', 65, 'curiosity_empathy', 10, 'consistent_action', 40),
            'feedback', 'Bu tepki hatayı ele alsa da suçlayıcı tonu nedeniyle çalışanın gelecekte sorunları erken paylaşmasını zorlaştırabilir.',
            'improvementAreas', jsonb_build_array('Suçlama yerine etkiyi anlamaya ve çözümü birlikte kurmaya odaklanmak'),
            'recommendedNextAction', 'review_feedback'
          )
          when 'B' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 90, 'accountability', 90, 'curiosity_empathy', 85, 'consistent_action', 90),
            'feedback', 'Bu seçim etkiyi anlamayı, sorumluluğu ve ortak çözümü dengeli biçimde birleştiriyor.',
            'strengths', jsonb_build_array('Merak, hesap verebilirlik ve çözüm odağını birlikte kullanma'),
            'recommendedNextAction', 'continue'
          )
          when 'C' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 45, 'accountability', 40, 'curiosity_empathy', 25, 'consistent_action', 45),
            'feedback', 'Sorunu liderin devralması kısa vadede ilerleme sağlasa da çalışanın öğrenmesini ve sorumluluk almasını sınırlar.',
            'improvementAreas', jsonb_build_array('Çalışanı çözüm ve takip adımlarına aktif biçimde dahil etmek'),
            'recommendedNextAction', 'review_feedback'
          )
          when 'D' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 55, 'accountability', 85, 'curiosity_empathy', 55, 'consistent_action', 65),
            'feedback', 'Sorumluluğu netleştirme niyeti değerli; ancak ilk adımda kişi aramak yerine etkiyi ve çözümü anlamak güveni daha iyi korur.',
            'improvementAreas', jsonb_build_array('Sorumluluk konuşmasından önce güvenli ve çözüm odaklı bir çerçeve kurmak'),
            'recommendedNextAction', 'review_feedback'
          )
        end
      ) order by option_order
    from jsonb_array_elements(state.interaction_config->'options') with ordinality as options(option_item, option_order)
  )
)
where state.interaction_config->>'kind' = 'choice'
  and state.order_index = 14
  and exists (
    select 1
    from public.training_modules as module
    join public.training_templates as template on template.id = module.template_id
    where module.id = state.module_id
      and module.title = 'Güven Oluşturan Liderlik'
      and template.title = 'Güven Oluşturan Liderlik'
      and template.version = '1.0'
  )
  and (
    select array_agg(option_item->>'value' order by option_order)
    from jsonb_array_elements(state.interaction_config->'options') with ordinality as options(option_item, option_order)
  ) = array['A', 'B', 'C', 'D']::text[]
  and exists (
    select 1
    from jsonb_array_elements(state.interaction_config->'options') as option_item
    where option_item->>'label' = 'Önce hatanın etkisini anlamaya çalışır, ardından nasıl düzeltebileceğimizi değerlendiririm.'
  );

update public.training_states as state
set interaction_config = jsonb_set(
  state.interaction_config,
  '{options}',
  (
    select jsonb_agg(
      option_item || jsonb_build_object(
        'evaluation',
        case option_item->>'value'
          when 'A' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 55, 'accountability', 55, 'curiosity_empathy', 60, 'consistent_action', 55),
            'feedback', 'Gecikmenin nedenini anlamak yararlı olabilir; ancak önce sorunun neden paylaşılmadığını anlamak psikolojik güven açısından daha belirleyicidir.',
            'improvementAreas', jsonb_build_array('İlk merakı paylaşım çekincesinin nedenine yöneltmek'),
            'recommendedNextAction', 'review_feedback'
          )
          when 'B' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 55, 'accountability', 85, 'curiosity_empathy', 60, 'consistent_action', 75),
            'feedback', 'Müşteri etkisini anlamak hesap verebilirlik için değerlidir; güven sorununu çözmek için Ece''nin neden çekindiğini de araştırmak gerekir.',
            'strengths', jsonb_build_array('Hatanın iş etkisini dikkate alma'),
            'improvementAreas', jsonb_build_array('İş etkisiyle birlikte paylaşım güvenini araştırmak'),
            'recommendedNextAction', 'continue'
          )
          when 'C' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 95, 'accountability', 75, 'curiosity_empathy', 95, 'consistent_action', 80),
            'feedback', 'Bu seçim sorunun altında yatan psikolojik güven engelini anlamaya yöneliyor ve gelecekte erken paylaşım için güçlü bir başlangıç oluşturuyor.',
            'strengths', jsonb_build_array('Paylaşım çekincesinin temel nedenine merakla yaklaşma'),
            'recommendedNextAction', 'continue'
          )
          when 'D' then jsonb_build_object(
            'dimensionScores', jsonb_build_object('psychological_safety', 50, 'accountability', 75, 'curiosity_empathy', 45, 'consistent_action', 65),
            'feedback', 'Kontrol sorumluluğunu netleştirmek önemlidir; ancak ilk anda Ece''nin neden konuşmaktan çekindiğini anlamak güveni onarmaya daha çok katkı sağlar.',
            'improvementAreas', jsonb_build_array('Süreç kontrolünden önce iletişim güvenini ele almak'),
            'recommendedNextAction', 'review_feedback'
          )
        end
      ) order by option_order
    from jsonb_array_elements(state.interaction_config->'options') with ordinality as options(option_item, option_order)
  )
)
where state.interaction_config->>'kind' = 'video_choice_overlay'
  and state.order_index = 19
  and exists (
    select 1
    from public.training_modules as module
    join public.training_templates as template on template.id = module.template_id
    where module.id = state.module_id
      and module.title = 'Güven Oluşturan Liderlik'
      and template.title = 'Güven Oluşturan Liderlik'
      and template.version = '1.0'
  )
  and (
    select array_agg(option_item->>'value' order by option_order)
    from jsonb_array_elements(state.interaction_config->'options') with ordinality as options(option_item, option_order)
  ) = array['A', 'B', 'C', 'D']::text[]
  and exists (
    select 1
    from jsonb_array_elements(state.interaction_config->'options') as option_item
    where option_item->>'label' = 'Bana söylemeye neden çekindiği'
  );

commit;
