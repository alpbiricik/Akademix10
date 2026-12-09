from datetime import datetime, timezone
from typing import Any

from app.schemas.dtos import FeedbackDimensionDTO, SessionAnswerDTO, SessionFeedbackDTO, SkillScoreDTO, StructuredScoringResultDTO, TrainingSessionDTO, TrainingStateDTO


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_current_state(session: TrainingSessionDTO, states: list[TrainingStateDTO]) -> TrainingStateDTO | None:
    return next((state for state in states if state.id == session.currentStateId), states[0] if states else None)


def get_next_state(session: TrainingSessionDTO, states: list[TrainingStateDTO]) -> TrainingStateDTO | None:
    current = get_current_state(session, states)
    if not current:
        return None
    index = states.index(current)
    return states[index + 1] if index + 1 < len(states) else None


def _config_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        dumped = value.model_dump(exclude_none=True)
        return dumped if isinstance(dumped, dict) else {}
    return {}


def resolve_next_state(
    session: TrainingSessionDTO,
    states: list[TrainingStateDTO],
    *,
    selected_option: str | None = None,
    requested_state_id: str | None = None,
) -> TrainingStateDTO | None:
    """Resolve an authored transition without allowing arbitrary state jumps.

    States without navigation configuration retain the existing linear behavior.
    An explicit target is accepted only when it is the configured default, an
    option target, or the ordinary next state for a legacy linear state.
    """
    current = get_current_state(session, states)
    if not current:
        return None

    config = _config_dict(getattr(current, "navigationConfig", None))
    raw_options = config.get("optionNextStateIds") or {}
    option_targets = {
        str(option): target
        for option, target in raw_options.items()
        if isinstance(target, str) and target
    } if isinstance(raw_options, dict) else {}
    default_target = config.get("defaultNextStateId")
    if not isinstance(default_target, str) or not default_target:
        default_target = None

    linear_next = get_next_state(session, states)
    target_id: str | None
    if option_targets:
        if not selected_option or selected_option not in option_targets:
            raise ValueError("A valid option is required for this transition.")
        target_id = option_targets[selected_option]
    else:
        target_id = default_target or (linear_next.id if linear_next else None)

    if requested_state_id:
        allowed_targets = set(option_targets.values())
        if default_target:
            allowed_targets.add(default_target)
        if not config and linear_next:
            allowed_targets.add(linear_next.id)
        if requested_state_id not in allowed_targets:
            raise ValueError("The requested state is not allowed by this transition.")
        if target_id and requested_state_id != target_id:
            raise ValueError("The requested state does not match the selected option.")
        target_id = requested_state_id

    if not target_id:
        return None
    target = next((state for state in states if state.id == target_id), None)
    if target is None or target.moduleId != current.moduleId:
        raise ValueError("The transition target is not part of this module.")
    return target


def get_previous_state(session: TrainingSessionDTO, states: list[TrainingStateDTO]) -> TrainingStateDTO | None:
    current = get_current_state(session, states)
    if not current:
        return None
    authored_predecessors = []
    for candidate in states:
        config = _config_dict(getattr(candidate, "navigationConfig", None))
        targets = {config.get("defaultNextStateId")}
        option_targets = config.get("optionNextStateIds") or {}
        if isinstance(option_targets, dict):
            targets.update(option_targets.values())
        if current.id in targets:
            authored_predecessors.append(candidate)
    if len(authored_predecessors) == 1:
        return authored_predecessors[0]
    if len(authored_predecessors) > 1:
        completed = set(getattr(session, "completedStateIds", []))
        visited = [state for state in authored_predecessors if state.id in completed]
        return max(visited, key=lambda state: state.order) if visited else None
    index = states.index(current)
    return states[index - 1] if index > 0 else None


def complete_current_state(session: TrainingSessionDTO, states: list[TrainingStateDTO]) -> TrainingSessionDTO:
    current = get_current_state(session, states)
    if not current:
        return session
    if current.id not in session.completedStateIds:
        session.completedStateIds.append(current.id)
    session.status = "completed" if len(session.completedStateIds) >= len(states) else "in_progress"
    session.completedAt = now_iso() if session.status == "completed" else session.completedAt
    session.updatedAt = now_iso()
    return session


def submit_answer(session: TrainingSessionDTO, state_id: str, answer_text: str) -> TrainingSessionDTO:
    session.answers = [answer for answer in session.answers if answer.stateId != state_id]
    session.answers.append(SessionAnswerDTO(stateId=state_id, answerText=answer_text, submittedAt=now_iso()))
    session.updatedAt = now_iso()
    return session


def feedback_from_scoring_result(result: StructuredScoringResultDTO) -> SessionFeedbackDTO:
    return SessionFeedbackDTO(
        id=f"feedback-{result.stateId}",
        stateId=result.stateId,
        overallScore=result.overallScore,
        dimensions=[FeedbackDimensionDTO(label=score.name, score=int(round(score.score))) for score in result.dimensionScores],
        feedbackText=result.conciseLearnerFeedback,
        improvementSuggestion=" ".join(result.improvementAreas[:2]) or "Continue practicing this behavior.",
        nextAction=result.recommendedNextAction,
        createdAt=result.generatedAt,
    )


def apply_scoring_result(session: TrainingSessionDTO, result: StructuredScoringResultDTO) -> TrainingSessionDTO:
    feedback = feedback_from_scoring_result(result)
    session.feedback = [item for item in session.feedback if item.stateId != feedback.stateId]
    session.feedback.append(feedback)
    impacts = {impact.skill: impact for impact in result.skillImpacts}
    existing = {score.skill: score for score in session.skillScores}
    skills = sorted(set(existing) | set(impacts))
    session.skillScores = [
        SkillScoreDTO(
            skill=skill,
            score=impacts[skill].score if skill in impacts and impacts[skill].score is not None else existing[skill].score,
            delta=(existing[skill].delta if skill in existing else 0) + (impacts[skill].delta if skill in impacts else 0),
        )
        for skill in skills
    ]
    session.updatedAt = result.generatedAt
    return session
