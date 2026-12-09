import json
import unittest
from copy import deepcopy

from app.schemas.dtos import ConversationResultDTO, ProviderMetadataDTO
from app.services import conversation_service, scoring_repository
from app.services.conversation_cache import InMemoryConversationCache
from app.services.gemini_conversation_provider import GeminiConversationProvider
from tests.fakes import mock_store


TRANSITION = "Şimdi eğitimimize devam edelim."
SAFE_CLOSING = f"Yanıtını aldım. {TRANSITION}"


class StaticConversationProvider:
    provider_name = "static"

    def __init__(self, text: str, action: str, reason: str | None = None) -> None:
        self.text = text
        self.action = action
        self.reason = reason
        self.calls = 0

    def continue_conversation(self, request):
        self.calls += 1
        return ConversationResultDTO(
            assistantText=self.text,
            action=self.action,
            reasonCode=self.reason,
            providerMetadata=ProviderMetadataDTO(provider=self.provider_name, model="closing-test"),
        )


class ConversationClosingTests(unittest.TestCase):
    def setUp(self):
        scoring_repository.reset_scoring_store()
        self.cache = InMemoryConversationCache()
        self.session = deepcopy(mock_store.demo_session)
        self.state = deepcopy(next(state for state in mock_store.training_states if state.type == "roleplay"))
        self.session.currentStateId = self.state.id

    def _set_turn_limits(self, minimum: int, maximum: int) -> None:
        self.state.conversationConfig = self.state.conversationConfig.model_copy(
            update={"minTurns": minimum, "maxTurns": maximum}
        )

    def _continue(self, provider: StaticConversationProvider):
        return conversation_service.continue_training_conversation(
            self.session,
            self.state,
            "Müşterinin ihtiyacını dinler ve net bir takip planı sunarım.",
            provider=provider,
            cache=self.cache,
        )

    def test_question_on_max_turn_is_replaced_with_safe_closing(self):
        self._set_turn_limits(1, 1)
        provider = StaticConversationProvider("Bunu nasıl uygulayacağını anlatır mısın?", "continue")

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertEqual(result.action, "complete")
        self.assertEqual(result.assistantText, SAFE_CLOSING)

    def test_request_without_question_mark_on_max_turn_is_replaced(self):
        self._set_turn_limits(1, 1)
        provider = StaticConversationProvider("Şimdi başka bir örnek paylaşır mısın.", "complete")

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertEqual(result.assistantText, SAFE_CLOSING)

    def test_clean_completion_comment_is_preserved_and_transition_is_appended(self):
        self._set_turn_limits(1, 1)
        comment = "Somut ve uygulanabilir bir takip adımı belirledin."
        provider = StaticConversationProvider(comment, "complete")

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertEqual(result.assistantText, f"{comment} {TRANSITION}")
        self.assertLessEqual(len(result.assistantText), 380)

    def test_repeated_closing_and_adum_typo_are_replaced_by_one_canonical_transition(self):
        self._set_turn_limits(1, 1)
        provider = StaticConversationProvider(
            "Somut bir yaklaşım belirledin. Bu adüm tamamlandı; sonraki adıma geçiyoruz. "
            "Bu adım tamamlandı; sonraki adıma geçiyoruz.",
            "complete",
        )

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertEqual(result.assistantText, f"Somut bir yaklaşım belirledin. {TRANSITION}")
        self.assertEqual(result.assistantText.count(TRANSITION), 1)
        self.assertNotIn("adüm", result.assistantText.lower())

    def test_closing_only_variant_becomes_safe_canonical_closing(self):
        self._set_turn_limits(1, 1)
        provider = StaticConversationProvider("Bu adüm tamamlandı, bir sonraki adüma geçiyoruz.", "complete")

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertEqual(result.assistantText, SAFE_CLOSING)

    def test_ascii_closing_variant_is_fully_removed(self):
        self._set_turn_limits(1, 1)
        provider = StaticConversationProvider(
            "Kısa yorum. Bu adim tamamlandi; sonraki adima geciyoruz.",
            "complete",
        )

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertEqual(result.assistantText, f"Kısa yorum. {TRANSITION}")
        self.assertNotIn("geciyoruz", result.assistantText)

    def test_repeated_closings_do_not_discard_a_short_comment(self):
        self._set_turn_limits(1, 1)
        repeated = " ".join(["Bu adım tamamlandı; sonraki adıma geçiyoruz."] * 8)
        provider = StaticConversationProvider(f"Kısa ve yararlı yorum. {repeated}", "complete")

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertEqual(result.assistantText, f"Kısa ve yararlı yorum. {TRANSITION}")

    def test_nonfinal_followup_question_is_unchanged(self):
        self._set_turn_limits(2, 3)
        question = "Müşteriye hangi somut takip adımını önerirsin?"
        provider = StaticConversationProvider(question, "continue")

        result, _, complete, _ = self._continue(provider)

        self.assertFalse(complete)
        self.assertEqual(result.action, "continue")
        self.assertEqual(result.assistantText, question)

    def test_early_clean_completion_gets_transition_without_extra_calls_or_scoring(self):
        self._set_turn_limits(1, 3)
        provider = StaticConversationProvider("Net ve davranış odaklı bir yanıt verdin.", "complete")

        result, _, complete, _ = self._continue(provider)

        self.assertTrue(complete)
        self.assertTrue(result.assistantText.endswith(TRANSITION))
        self.assertEqual(provider.calls, 1)
        self.assertEqual(scoring_repository.get_query_count(self.session.id, self.state.id), 0)
        self.assertIsNone(scoring_repository.get_scoring_result(self.session.id, self.state.id))

    def test_early_completion_question_after_minimum_turns_becomes_safe_closing(self):
        self._set_turn_limits(1, 3)
        provider = StaticConversationProvider("Bir sonraki görüşmede bunu nasıl uygularsın?", "complete")

        result, turn_number, complete, _ = self._continue(provider)

        self.assertEqual(turn_number, 1)
        self.assertTrue(complete)
        self.assertEqual(result.action, "complete")
        self.assertEqual(result.assistantText, SAFE_CLOSING)
        self.assertEqual(provider.calls, 1)

    def test_missing_examples_can_extend_the_last_turn_only_once(self):
        self._set_turn_limits(1, 1)
        provider = StaticConversationProvider("Bir örnek paylaştın. İki örnek daha paylaşabilir misin?", "continue", "missing_examples")

        first, _, complete, _ = self._continue(provider)
        self.assertFalse(complete)
        self.assertIn("İki örnek", first.assistantText)

        second, _, complete, _ = self._continue(provider)
        self.assertTrue(complete)
        self.assertNotIn("?", second.assistantText)

    def test_gemini_final_turn_prompt_forbids_questions_and_requires_transition(self):
        self._set_turn_limits(1, 1)
        request = conversation_service.ConversationRequestDTO(
            sessionId=self.session.id,
            stateId=self.state.id,
            turnNumber=1,
            language="tr",
            persona=self.state.conversationConfig.persona,
            scenario=self.state.conversationConfig.scenario,
            objective=self.state.conversationConfig.objective,
            sanitizedLearnerTurn="Net bir takip planı sunarım.",
            allowedTopics=self.state.conversationConfig.allowedTopics,
            minTurns=1,
            maxTurns=1,
        )

        prompt = json.loads(GeminiConversationProvider("test-key")._prompt(request))

        self.assertIn("at most two short declarative sentences", prompt["requiredBehavior"])
        self.assertIn("do not ask a question", prompt["requiredBehavior"])
        self.assertIn(TRANSITION, prompt["requiredBehavior"])


if __name__ == "__main__":
    unittest.main()
