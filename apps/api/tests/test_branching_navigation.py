import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app.routers import learner
from app.services import session_engine


def state(state_id, order, *, module_id="module-1", navigation=None):
    return SimpleNamespace(
        id=state_id,
        order=order,
        moduleId=module_id,
        navigationConfig=navigation,
    )


class BranchingNavigationEngineTests(unittest.TestCase):
    def setUp(self):
        self.session = SimpleNamespace(currentStateId="choice", moduleId="module-1", completedStateIds=[])
        self.states = [
            state("choice", 1, navigation={"optionNextStateIds": {"A": "feedback-a", "B": "feedback-b"}}),
            state("feedback-a", 2, navigation={"defaultNextStateId": "common"}),
            state("feedback-b", 3, navigation={"defaultNextStateId": "common"}),
            state("common", 4),
        ]

    def test_choice_resolves_only_the_authored_option_target(self):
        target = session_engine.resolve_next_state(self.session, self.states, selected_option="B")
        self.assertEqual(target.id, "feedback-b")
        with self.assertRaises(ValueError):
            session_engine.resolve_next_state(
                self.session,
                self.states,
                selected_option="B",
                requested_state_id="feedback-a",
            )

    def test_choice_requires_a_known_option(self):
        with self.assertRaises(ValueError):
            session_engine.resolve_next_state(self.session, self.states)
        with self.assertRaises(ValueError):
            session_engine.resolve_next_state(self.session, self.states, selected_option="unknown")

    def test_feedback_branch_rejoins_the_configured_common_state(self):
        self.session.currentStateId = "feedback-a"
        target = session_engine.resolve_next_state(self.session, self.states)
        self.assertEqual(target.id, "common")
        self.assertEqual(session_engine.get_previous_state(self.session, self.states).id, "choice")

    def test_merged_branch_returns_to_the_completed_branch(self):
        self.session.currentStateId = "common"
        self.session.completedStateIds = ["choice", "feedback-b"]
        self.assertEqual(session_engine.get_previous_state(self.session, self.states).id, "feedback-b")

    def test_target_must_exist_in_the_same_module(self):
        self.states[0].navigationConfig = {"defaultNextStateId": "foreign"}
        self.states.append(state("foreign", 5, module_id="module-2"))
        with self.assertRaises(ValueError):
            session_engine.resolve_next_state(self.session, self.states)

    def test_unconfigured_states_keep_linear_navigation(self):
        self.session.currentStateId = "common"
        self.states.append(state("final", 5))
        self.assertEqual(session_engine.resolve_next_state(self.session, self.states).id, "final")


class BranchingNavigationRouteTests(unittest.TestCase):
    def test_route_rejects_an_unconfigured_target_without_patching_session(self):
        client = MagicMock()
        session = SimpleNamespace(
            id="session-1",
            moduleId="module-1",
            currentStateId="choice",
            completedStateIds=[],
        )
        states = [
            state("choice", 1, navigation={"optionNextStateIds": {"A": "feedback-a"}}),
            state("feedback-a", 2),
            state("forbidden", 3),
        ]
        client.select.return_value = [{}, {}, {}]
        with patch.object(learner, "_client", return_value=client), \
             patch.object(learner, "_load_session", return_value=session), \
             patch.object(learner, "state_from_row", side_effect=states):
            with self.assertRaises(HTTPException) as caught:
                learner.patch_session_state(
                    session.id,
                    learner.StatePatchRequest(action="next", selectedOption="A", nextStateId="forbidden"),
                    MagicMock(),
                )
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(caught.exception.detail["code"], "invalid_state_transition")
        client.patch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
