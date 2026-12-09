import unittest
import json
from copy import deepcopy
from unittest.mock import patch

from app.schemas.dtos import DimensionScoreDTO, ProviderMetadataDTO, ProviderRequestDTO, ProviderScoringResponseDTO
from app.services import rubric_repository, scoring_repository, scoring_service, session_engine
from app.services.ai_provider import MAX_QUERIES_PER_STATE
from app.services.scoring_errors import AnswerGuardrailError, InvalidRubricError, MaxQueriesPerStateError, ProviderRetryExhaustedError
from app.services.gemini_scoring_provider import GeminiScoringProvider
from tests.fakes import mock_store
from tests.fakes.providers import DeterministicScoringProvider as MockScoringProvider


class MalformedProvider:
    provider_name = "malformed"

    def score(self, request):
        return ProviderScoringResponseDTO(
            dimensionScores=[DimensionScoreDTO(dimensionId="wrong", name="Wrong", score=50, rationale="bad")],
            conciseLearnerFeedback="bad",
            strengths=[],
            improvementAreas=[],
            recommendedNextAction="retry_state",
            providerMetadata=ProviderMetadataDTO(provider="malformed", model="bad"),
        )


class FlakyProvider:
    provider_name = "flaky"

    def __init__(self):
        self.calls = 0

    def score(self, request):
        self.calls += 1
        if self.calls == 1:
            return {"dimensionScores": []}
        return MockScoringProvider().score(request)


class ScoringServiceTests(unittest.TestCase):
    def setUp(self):
        scoring_repository.reset_scoring_store()
        self.session = deepcopy(mock_store.demo_session)
        self.state = mock_store.training_states[3]
        self.rubric = rubric_repository.get_rubric_for_state(self.session.templateId, self.state.id)
        self.answer = "I understand the renewal concern. What outcome would make the platform feel worth the investment?"
        self.provider = MockScoringProvider()

    def test_valid_rubric_validation(self):
        scoring_service.validate_rubric(self.rubric)

    def test_gemini_payload_serializes_rubric_criteria(self):
        request = ProviderRequestDTO(
            sessionId=self.session.id,
            stateId=self.state.id,
            answerRef=f"{self.session.id}:{self.state.id}",
            answerText=self.answer,
            statePrompt=self.state.prompt,
            rubric=self.rubric,
            maxQueriesPerState=MAX_QUERIES_PER_STATE,
        )

        payload = GeminiScoringProvider(api_key="test-key")._payload(request)

        json.dumps(payload)
        criteria = payload["contents"][0]["parts"][0]["text"]
        self.assertIn('"criteria": [{', criteria)

    def test_authored_leadership_rubric_replaces_generic_sales_criteria(self):
        authored = json.dumps({
            "version": "2.0",
            "dimensions": [{
                "id": "psychological_safety",
                "name": "Psikolojik güven",
                "description": "Çalışanın konuşabildiği güvenli alan.",
                "weight": 1.0,
                "criteria": [{"id": "listen", "description": "Suçlamadan dinler."}],
                "skillTags": ["Psikolojik Güven"],
            }],
        })
        rubric = rubric_repository.get_rubric_for_state(
            "leadership-template",
            "leadership-state",
            ["Psikolojik Güven"],
            authored_rubric=authored,
        )
        self.assertEqual("2.0", rubric.version)
        self.assertEqual(["psychological_safety"], [item.id for item in rubric.dimensions])
        self.assertNotIn("customer", str(rubric.model_dump()).lower())

    def test_invalid_weights(self):
        rubric = deepcopy(self.rubric)
        rubric.dimensions[0].weight = 0.5
        with self.assertRaises(InvalidRubricError):
            scoring_service.validate_rubric(rubric)

    def test_score_range_validation(self):
        response = MockScoringProvider().score(scoring_service.ProviderRequestDTO(sessionId=self.session.id, stateId=self.state.id, answerRef="a", answerText=self.answer, statePrompt=self.state.prompt, rubric=self.rubric, maxQueriesPerState=3))
        response.dimensionScores[0].score = 101
        with self.assertRaises(Exception):
            scoring_service.validate_provider_output(self.rubric, response)

    def test_weighted_overall_score(self):
        scores = [
            DimensionScoreDTO(dimensionId="clarity", name="Clarity", score=80, rationale=""),
            DimensionScoreDTO(dimensionId="empathy", name="Empathy", score=60, rationale=""),
            DimensionScoreDTO(dimensionId="structure", name="Structure", score=100, rationale=""),
            DimensionScoreDTO(dimensionId="confidence", name="Confidence", score=70, rationale=""),
        ]
        self.assertEqual(scoring_service.calculate_overall_score(self.rubric, scores), 78)

    def test_deterministic_mock_provider(self):
        first = scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=self.provider)
        scoring_repository.reset_scoring_store()
        second = scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=self.provider)
        self.assertEqual(first.overallScore, second.overallScore)
        self.assertEqual(first.dimensionScores, second.dimensionScores)

    def test_authored_choice_uses_answer_key_without_provider_call(self):
        state = deepcopy(self.state)
        state.title = "Authored choice"
        state.interactionConfig = {
            "kind": "choice",
            "options": [{
                "value": "B",
                "label": "Listen first",
                "evaluation": {
                    "dimensionScores": {dimension.id: 80 for dimension in self.rubric.dimensions},
                    "feedback": "The authored choice balances the expected behaviors.",
                    "strengths": ["Uses the intended option"],
                    "recommendedNextAction": "continue",
                },
            }],
        }
        with patch.object(scoring_service, "score_answer") as provider_score:
            result = scoring_service.score_state_answer(self.session, state, "B: Listen first", self.rubric)
        provider_score.assert_not_called()
        self.assertEqual(80, result.overallScore)
        self.assertEqual("authored_choice", result.evaluationMethod)
        self.assertEqual("authored-choice-v1", result.providerMetadata.model)
        self.assertEqual(state.title, result.stateTitle)

    def test_legacy_choice_without_authored_evaluation_preserves_existing_scoring_path(self):
        state = deepcopy(self.state)
        state.interactionConfig = {
            "kind": "choice",
            "options": [{"value": "B", "label": "Listen first"}],
        }
        self.assertIsNone(scoring_service.score_authored_choice(self.session, state, "B: Listen first", self.rubric))

    def test_unknown_choice_never_falls_back_to_provider(self):
        state = deepcopy(self.state)
        state.interactionConfig = {
            "kind": "choice",
            "options": [{
                "value": "B",
                "label": "Listen first",
                "evaluation": {"dimensionScores": {dimension.id: 80 for dimension in self.rubric.dimensions}},
            }],
        }
        with patch.object(scoring_service, "score_answer") as provider_score:
            with self.assertRaises(AnswerGuardrailError):
                scoring_service.score_state_answer(self.session, state, "Z: Unknown", self.rubric)
        provider_score.assert_not_called()

    def test_malformed_provider_output_and_retry_limit(self):
        with self.assertRaises(ProviderRetryExhaustedError):
            scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=MalformedProvider())

    def test_retry_limit_allows_later_valid_output(self):
        result = scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=FlakyProvider())
        self.assertEqual(result.providerMetadata.attemptCount, 2)

    def test_max_queries_per_state(self):
        for _ in range(MAX_QUERIES_PER_STATE):
            scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=self.provider)
        with self.assertRaises(MaxQueriesPerStateError):
            scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=self.provider)

    def test_empty_and_oversized_answer_guardrails(self):
        with self.assertRaises(AnswerGuardrailError):
            scoring_service.score_answer(self.session, self.state, " ", self.rubric, provider=self.provider)
        with self.assertRaises(AnswerGuardrailError):
            scoring_service.score_answer(self.session, self.state, "x" * 5001, self.rubric, provider=self.provider)

    def test_skill_impact_calculation(self):
        result = scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=self.provider)
        skills = {impact.skill for impact in result.skillImpacts}
        self.assertIn("Communication", skills)
        self.assertTrue(all(impact.delta >= 1 for impact in result.skillImpacts))

    def test_existing_answer_session_flow_backward_compatibility(self):
        result = scoring_service.score_answer(self.session, self.state, self.answer, self.rubric, provider=self.provider)
        updated = session_engine.apply_scoring_result(self.session, result)
        self.assertEqual(updated.feedback[0].overallScore, result.overallScore)
        self.assertTrue(updated.skillScores)


if __name__ == "__main__":
    unittest.main()
