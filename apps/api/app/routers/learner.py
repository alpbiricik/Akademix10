import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from app.core.auth import Principal, require_role
from app.core.auth import get_current_principal
from app.core.config import (
    ELEVENLABS_API_KEY,
    ELEVENLABS_STT_COMMIT_STRATEGY,
    ELEVENLABS_STT_LANGUAGE,
    ELEVENLABS_STT_MODEL,
    ELEVENLABS_STT_VAD_SILENCE_THRESHOLD_SECS,
    ELEVENLABS_TTS_LANGUAGE,
    ELEVENLABS_TTS_MODEL,
    ELEVENLABS_TTS_VOICE_ID,
    STT_PROVIDER,
    TTS_LANGUAGE,
    TTS_PROVIDER,
    VOICE_ENABLED,
    LIVE_AVATAR_ENABLED,
)
from app.db.supabase_mappers import enrollment_from_row, module_from_row, session_from_row, state_from_row, template_from_row, usage_from_row
from app.db.supabase_rest import SupabaseRequestError, SupabaseUserClient
from app.schemas.dtos import (
    ConversationTurnRequestDTO,
    ConversationTurnResponseDTO,
    DimensionScoreDTO,
    EnrollmentDTO,
    GuardrailFlagDTO,
    LearnerSessionDataDTO,
    LearnerSessionReportDTO,
    ProviderMetadataDTO,
    ReportDTO,
    SkillImpactDTO,
    StructuredScoringResultDTO,
    TextToSpeechResultDTO,
    TokenCostMetadataDTO,
    AvatarPolicyDTO,
    LiveAvatarSessionActionRequestDTO,
    LiveAvatarSessionActionResponseDTO,
    LiveAvatarSessionTokenRequestDTO,
    LiveAvatarSessionTokenResponseDTO,
    TrainingModuleDTO,
    TrainingSessionDTO,
    TrainingStateDTO,
    TrainingTemplateDTO,
    VoiceOpeningResultDTO,
    VoiceTurnResultDTO,
)
from app.services import conversation_service
from app.services import live_avatar_service
from app.services.conversation_errors import ConversationError, ConversationProviderConfigurationError, ConversationStateError
from app.services.live_avatar_provider import LiveAvatarConfigurationError, LiveAvatarProviderError

from app.services.finalization_service import (
    FinalizationConflictError,
    FinalizationError,
    FinalizationValidationError,
    FinalizeRequestDTO,
    FinalizeResponseDTO,
    finalize_session,
)
from app.services import rubric_repository
from app.services import report_generation_service
from app.services import scoring_service
from app.services import session_engine
from app.services.elevenlabs_stt_provider import ElevenLabsSTTConfigurationError, ElevenLabsSpeechToTextProvider
from app.services.elevenlabs_tts_provider import ElevenLabsTextToSpeechProvider
from app.services.text_to_speech_provider import TextToSpeechError
from app.services.training_media_storage import TrainingMediaStorage, TrainingMediaStorageError, training_media_signed_url_ttl, training_media_storage

from app.services.scoring_errors import AnswerGuardrailError, InvalidProviderOutputError, InvalidRubricError, MaxQueriesPerStateError, ProviderRetryExhaustedError
from app.services.voice_turn_service import EmptyTranscriptError, VoiceTurnOrchestrator

router = APIRouter(prefix="/api/learner", tags=["learner"])


@router.get("/sessions/{session_id}/voice/delivery/{delivery_id}")
def get_voice_delivery(session_id: str, delivery_id: str, principal: Principal = Depends(require_role("learner"))) -> dict:
    from app.services.avatar_delivery import delivery_status
    session = _load_session(_client(principal), session_id, principal)
    return delivery_status(session.id, delivery_id)


@router.get("/sessions/{session_id}/voice/metrics")
def get_voice_metrics(session_id: str, principal: Principal = Depends(require_role("learner"))) -> dict:
    from app.services.voice_poc_metrics import voice_poc_metrics
    session = _load_session(_client(principal), session_id, principal)
    return voice_poc_metrics.snapshot(session.id)


class StatePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["complete", "next", "previous"] = "complete"
    selectedOption: str | None = Field(default=None, min_length=1, max_length=512)
    nextStateId: str | None = Field(default=None, min_length=1, max_length=128)


class VoiceStateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    stateId: str = Field(min_length=1, max_length=128)


class BrowserMetricRequest(VoiceStateRequest):
    event: Literal["browser_first_frame", "browser_playback", "browser_end_to_end", "cancel"]
    metrics: dict[str, float] = Field(default_factory=dict, max_length=1)


def _session_state(client, session, state_id):
    states = client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")
    state = next((state_from_row(row) for row in states if row["id"] == state_id), None)
    if state is None:
        raise HTTPException(status_code=404, detail="State not found.")
    return state


@router.post("/sessions/{session_id}/voice/metrics")
def record_browser_metric(session_id: str, body: BrowserMetricRequest, principal: Principal = Depends(require_role("learner"))) -> dict:
    from app.services.voice_poc_metrics import voice_poc_metrics
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    _session_state(client, session, body.stateId)
    if body.event != "cancel" and set(body.metrics) != {"latency_ms"}:
        raise HTTPException(status_code=422, detail="Invalid metric fields.")
    try:
        voice_poc_metrics.record(session.id, body.stateId, body.event, **body.metrics)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid metric values.") from None
    return {"status": "accepted"}


@router.post("/sessions/{session_id}/voice/cancel")
def cancel_voice(session_id: str, body: VoiceStateRequest, principal: Principal = Depends(require_role("learner"))) -> dict:
    from app.services.avatar_delivery import cancel_deliveries
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    _session_state(client, session, body.stateId)
    cancel_deliveries(session.id, body.stateId)
    from app.services.prepared_opening import cancel_prepared_openings
    cancel_prepared_openings(session.id, body.stateId)
    from app.services.voice_usage_service import schedule_voice_usage
    schedule_voice_usage(client, session.id)
    return {"status": "cancelled"}


@router.post("/sessions/{session_id}/conversation/recover", response_model=TrainingSessionDTO)
def recover_conversation(session_id: str, body: VoiceStateRequest, principal: Principal = Depends(require_role("learner"))) -> TrainingSessionDTO:
    from app.services.conversation_cache import conversation_cache
    from app.services.finalization_cache import finalization_cache
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    state = _session_state(client, session, body.stateId)
    if session.completedAt or finalization_cache.get(f"finalization:{session.id}"):
        raise HTTPException(status_code=409, detail={"code": "evaluation_processing", "message": "Evaluated or pending sessions cannot be changed."})
    context = conversation_cache.get(f"conversation:{session.id}:{state.id}") or {}
    if any(turn.get("learnerText", "").strip() for turn in context.get("turns", [])):
        raise HTTPException(status_code=409, detail={"code": "answers_available", "message": "Existing answers are still available."})
    client.patch("training_sessions", f"id=eq.{session.id}", {
        "current_state_id": state.id,
        "completed_state_ids": [item for item in session.completedStateIds if item != state.id],
    })
    return _load_session(client, session.id, principal)


class AnswerRequest(BaseModel):
    stateId: str
    answerText: str


class CreateSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enrollmentId: str = Field(min_length=1, max_length=128)


def _client(principal: Principal) -> SupabaseUserClient:
    if not principal.access_token:
        raise HTTPException(status_code=401, detail="Missing user access token.")
    return SupabaseUserClient(principal.access_token)


def _load_session(
    client: SupabaseUserClient,
    session_id: str,
    principal: Principal | None = None,
    *,
    allow_abandoned: bool = False,
) -> TrainingSessionDTO:
    user_id = principal.user_id if principal else None
    rows = []
    if session_id == "latest-report" and user_id:
        report_rows = client.select(
            "reports",
            f"select=session_id&learner_id=eq.{user_id}&order=generated_at.desc&limit=1",
        )
        if report_rows:
            rows = client.select(
                "training_sessions",
                f"select=*&id=eq.{report_rows[0]['session_id']}&limit=1",
            )
    elif session_id in ("active", "current", "default") and user_id:
        rows = client.select("training_sessions", f"select=*&learner_id=eq.{user_id}&status=in.(in_progress,not_started)&order=started_at.desc&limit=1")
        if not rows:
            rows = client.select("training_sessions", f"select=*&learner_id=eq.{user_id}&order=started_at.desc&limit=1")
        if not rows:
            enrollments = client.select("learner_enrollments", f"select=*,company_training_assignments(template_id)&learner_id=eq.{user_id}&limit=1")
            if enrollments:
                enrollment = enrollments[0]
                assignment_info = enrollment.get("company_training_assignments") or {}
                template_id = assignment_info.get("template_id") or "00000000-0000-0000-0000-000000000404"
                states = client.select("training_states", f"select=id&module_id=eq.{enrollment['module_id']}&order=order_index.asc&limit=1")
                if states:
                    created = client.insert(
                        "training_sessions",
                        {
                            "enrollment_id": enrollment["id"],
                            "module_id": enrollment["module_id"],
                            "template_id": template_id,
                            "learner_id": user_id,
                            "company_id": enrollment["company_id"],
                            "current_state_id": states[0]["id"],
                            "status": "in_progress",
                        },
                    )
                    if created:
                        rows = created
    else:
        rows = client.select("training_sessions", f"select=*&id=eq.{session_id}&limit=1")

    if not rows:
        raise HTTPException(status_code=404, detail="Session not found.")
    if principal and (rows[0].get("learner_id") != principal.user_id or rows[0].get("company_id") != principal.company_id):
        raise HTTPException(status_code=404, detail="Session not found.")
    real_session_id = rows[0]["id"]
    usage_rows = client.select("session_usage", f"select=*&session_id=eq.{real_session_id}&limit=1")
    session = session_from_row(rows[0], usage_from_row(usage_rows[0] if usage_rows else None))
    if session.status == "abandoned" and not allow_abandoned:
        raise HTTPException(
            status_code=409,
            detail={"code": "session_superseded", "message": "This training attempt was replaced by a newer attempt."},
        )
    return session


def _load_session_data(client: SupabaseUserClient, session_id: str, principal: Principal | None = None) -> LearnerSessionDataDTO:
    session = _load_session(client, session_id, principal, allow_abandoned=True)
    state_rows = client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")
    states = [state_from_row(row) for row in state_rows]
    media_storages: dict[tuple[str, str], TrainingMediaStorage] = {}
    for state in states:
        if not state.mediaUrl or "://" not in state.mediaUrl:
            continue
        scheme, _, location = state.mediaUrl.partition("://")
        if scheme not in {"storage", "supabase", "r2"}:
            continue
        bucket, separator, object_path = location.partition("/")
        if not separator or not bucket or not object_path:
            raise HTTPException(status_code=502, detail={"code": "invalid_training_media", "message": "Training media location is invalid."})
        try:
            # _load_session has already enforced learner and tenant ownership.
            # Supabase keeps using the learner JWT and RLS. R2 stays private;
            # the backend issues a short-lived URL only after that authorization.
            provider = "supabase" if scheme in {"storage", "supabase"} else "r2"
            storage_key = (provider, bucket)
            storage = media_storages.get(storage_key)
            if storage is None:
                storage = training_media_storage(provider=provider, supabase_client=client, bucket=bucket)
                media_storages[storage_key] = storage
            state.mediaUrl = storage.create_signed_url(object_path, expires_in=training_media_signed_url_ttl())
        except (SupabaseRequestError, TrainingMediaStorageError) as error:
            raise HTTPException(status_code=502, detail={"code": "training_media_unavailable", "message": "Training media could not be opened."}) from error
    module_rows = client.select("training_modules", f"select=*&id=eq.{session.moduleId}&limit=1")
    if not module_rows:
        raise HTTPException(status_code=404, detail="Training context not found.")
    module = module_from_row(module_rows[0], [state.id for state in states])
    template_rows = client.select("training_templates", f"select=*&id=eq.{session.templateId}&limit=1")
    template = template_from_row(template_rows[0]) if template_rows else _template_summary_from_module(session.templateId, module, states)
    return LearnerSessionDataDTO(
        session=session,
        states=states,
        module=module,
        template=template,
    )


def _template_summary_from_module(template_id: str, module, states) -> TrainingTemplateDTO:
    skill_tags = sorted({tag for state in states for tag in state.skillTags})
    avatar_budget_sec = sum(state.avatarBudgetSec for state in states if state.avatarEnabled)
    avatar_target_min = round(avatar_budget_sec / 60, 2) if avatar_budget_sec else 0
    return TrainingTemplateDTO(
        id=template_id,
        title=module.title,
        description=module.description,
        category="Atanan egitim",
        estimatedDurationMin=module.durationMin,
        defaultStateCount=len(states),
        skillTags=skill_tags,
        status=module.status,
        createdBy="",
        version="1.0",
        avatarPolicy=AvatarPolicyDTO(
            activeTargetMin=avatar_target_min,
            openCloseTarget=0,
            bufferedBillableMin=avatar_target_min,
            safeBudgetUsd=0,
        ),
    )


def _stt_provider():
    if STT_PROVIDER and STT_PROVIDER != "elevenlabs":
        raise ElevenLabsSTTConfigurationError("STT_PROVIDER must be elevenlabs.")
    return ElevenLabsSpeechToTextProvider(
        api_key=ELEVENLABS_API_KEY,
        model=ELEVENLABS_STT_MODEL,
        language=ELEVENLABS_STT_LANGUAGE,
        commit_strategy=ELEVENLABS_STT_COMMIT_STRATEGY,
        vad_silence_threshold_secs=ELEVENLABS_STT_VAD_SILENCE_THRESHOLD_SECS,
    )


def _tts_provider():
    if TTS_PROVIDER and TTS_PROVIDER != "elevenlabs":
        raise TextToSpeechError("TTS_PROVIDER must be elevenlabs.")
    return ElevenLabsTextToSpeechProvider(
        api_key=ELEVENLABS_API_KEY,
        voice_id=ELEVENLABS_TTS_VOICE_ID,
        model=ELEVENLABS_TTS_MODEL,
        language=ELEVENLABS_TTS_LANGUAGE,
    )


def _synthesize_turn_tts(session: TrainingSessionDTO, state: TrainingStateDTO, text: str) -> tuple[TextToSpeechResultDTO, bool]:
    provider = _tts_provider()
    from app.services.live_avatar_service import avatar_session_store
    entry = avatar_session_store.get(session.id, state.id)
    avatar_active = bool(entry and "tokenResponse" in entry)
    output_format = "pcm_24000" if avatar_active else "mp3_22050_32"

    try:
        from app.schemas.dtos import TextToSpeechRequestDTO
        tts = provider.synthesize(TextToSpeechRequestDTO(text=text, language=TTS_LANGUAGE, outputFormat=output_format))
        if avatar_active and getattr(tts, "pcmAudioBytes", None):
            from app.services.live_avatar_service import send_avatar_audio
            success = send_avatar_audio(session, state, tts.pcmAudioBytes)
            if not success:
                avatar_active = False
        return tts, avatar_active
    except Exception:
        raise



from app.services.scoring_result_reader import read_scoring_results as _scoring_results_from_supabase


def _enrich_scoring_results(
    results: list[StructuredScoringResultDTO],
    states: list[TrainingStateDTO],
) -> list[StructuredScoringResultDTO]:
    by_id = {state.id: state for state in states}
    enriched = []
    for result in results:
        state = by_id.get(result.stateId)
        dimensions = result.dimensionScores
        if state and state.rubric:
            try:
                authored_dimensions = json.loads(state.rubric).get("dimensions") or []
                authored_by_id = {
                    str(authored.get("id")): authored
                    for authored in authored_dimensions
                    if isinstance(authored, dict) and authored.get("id")
                }
                dimensions = [
                    dimension.model_copy(update={
                        "name": str(authored_by_id[dimension.dimensionId].get("name") or dimension.name),
                    }) if dimension.dimensionId in authored_by_id else dimension
                    for dimension in dimensions
                ]
            except (AttributeError, TypeError, ValueError, json.JSONDecodeError):
                pass
        enriched.append(result.model_copy(update={
            "stateTitle": state.title if state else None,
            "stateOrder": state.order if state else None,
            "dimensionScores": dimensions,
        }))
    return sorted(enriched, key=lambda item: (item.stateOrder if item.stateOrder is not None else 10_000, item.stateId))


@router.get("/trainings", response_model=list[EnrollmentDTO])
def get_learner_trainings(principal: Principal = Depends(require_role("learner"))) -> list[EnrollmentDTO]:
    client = _client(principal)
    rows = client.select("learner_enrollments", f"select=*,company_training_assignments(template_id)&learner_id=eq.{principal.user_id}&order=assigned_at.desc")
    enrollments: list[EnrollmentDTO] = []
    for row in rows:
        template_id = (row.get("company_training_assignments") or {}).get("template_id")
        modules = client.select("training_modules", f"select=title&id=eq.{row['module_id']}&limit=1")
        templates = client.select("training_templates", f"select=title&id=eq.{template_id}&limit=1") if template_id else []
        enrollments.append(enrollment_from_row({
            **row,
            "template_id": template_id,
            "template_title": templates[0].get("title") if templates else "",
            "module_title": modules[0].get("title") if modules else "",
        }))
    return enrollments


@router.post("/sessions", response_model=TrainingSessionDTO)
def create_session(body: CreateSessionRequest | None = None, principal: Principal = Depends(require_role("learner"))) -> TrainingSessionDTO:
    client = _client(principal)
    enrollment_filter = f"&id=eq.{body.enrollmentId}" if body else ""
    enrollments = client.select(
        "learner_enrollments",
        f"select=id,status&learner_id=eq.{principal.user_id}{enrollment_filter}&status=in.(not_started,in_progress,completed)&order=assigned_at.desc&limit=1",
    )
    if not enrollments:
        raise HTTPException(status_code=404, detail="Enrollment not found.")
    try:
        result = client.rpc("start_my_training_session", {"target_enrollment_id": enrollments[0]["id"]})
    except SupabaseRequestError as error:
        raise HTTPException(status_code=409, detail={"code": "session_start_failed", "message": str(error)}) from error
    session_id = result[0] if isinstance(result, list) and result else result
    if not isinstance(session_id, str):
        raise HTTPException(status_code=502, detail={"code": "session_start_failed", "message": "Session start did not return a session id."})
    return _load_session(client, session_id, principal)


@router.post("/sessions/restart", response_model=TrainingSessionDTO)
def restart_session(principal: Principal = Depends(require_role("learner"))) -> TrainingSessionDTO:
    client = _client(principal)
    latest = client.select("training_sessions", f"select=*&learner_id=eq.{principal.user_id}&order=started_at.desc&limit=1")
    if not latest:
        raise HTTPException(status_code=404, detail="Session not found.")
    session = _load_session(client, latest[0]["id"], principal)
    return _restart_session(client, session, principal)


@router.post("/sessions/{session_id}/restart", response_model=TrainingSessionDTO)
def restart_specific_session(session_id: str, principal: Principal = Depends(require_role("learner"))) -> TrainingSessionDTO:
    client = _client(principal)
    session = _load_session(client, session_id, principal, allow_abandoned=True)
    return _restart_session(client, session, principal)


def _restart_session(client: SupabaseUserClient, session: TrainingSessionDTO, principal: Principal) -> TrainingSessionDTO:
    from app.services.conversation_cache import conversation_cache
    from app.services.finalization_cache import finalization_cache
    from app.services.avatar_delivery import deliveries
    if finalization_cache.get(f"finalization:{session.id}"):
        raise HTTPException(status_code=409, detail={"code": "evaluation_processing", "message": "Finish or retry the pending evaluation before restarting."})
    try:
        result = client.rpc("restart_my_training_session", {"target_session_id": session.id})
    except SupabaseRequestError as error:
        raise HTTPException(status_code=502, detail={"code": "session_restart_failed", "message": str(error)}) from error
    session_id = result[0] if isinstance(result, list) and result else result
    if not isinstance(session_id, str):
        raise HTTPException(status_code=502, detail={"code": "session_restart_failed", "message": "Restart did not return a session id."})
    restarted = _load_session(client, session_id, principal)
    from app.services.avatar_delivery import cancel_deliveries
    from app.services.prepared_opening import cancel_prepared_openings
    from app.services.voice_poc_metrics import voice_poc_metrics
    from app.services.scoring_repository import reset_session_scoring_store
    for scoped_session_id in {session.id, restarted.id}:
        conversation_cache.delete_prefix(f"conversation:{scoped_session_id}:")
        cancel_deliveries(scoped_session_id)
        cancel_prepared_openings(scoped_session_id)
        deliveries.delete_prefix(f"delivery:{scoped_session_id}:")
        voice_poc_metrics.reset_session(scoped_session_id)
        reset_session_scoring_store(scoped_session_id)
    return restarted


@router.get("/sessions/{session_id}", response_model=LearnerSessionDataDTO)
def get_session(session_id: str, principal: Principal = Depends(require_role("learner"))) -> LearnerSessionDataDTO:
    return _load_session_data(_client(principal), session_id, principal)


@router.patch("/sessions/{session_id}/state", response_model=TrainingSessionDTO)
def patch_session_state(session_id: str, body: StatePatchRequest, principal: Principal = Depends(require_role("learner"))) -> TrainingSessionDTO:
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    states = [state_from_row(row) for row in client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")]
    if body.action == "next":
        try:
            state = session_engine.resolve_next_state(
                session,
                states,
                selected_option=body.selectedOption,
                requested_state_id=body.nextStateId,
            )
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_state_transition", "message": str(error)},
            ) from error
        payload = {"current_state_id": state.id} if state else {}
    elif body.action == "previous":
        state = session_engine.get_previous_state(session, states)
        payload = {"current_state_id": state.id} if state else {}
    else:
        completed = set(session.completedStateIds)
        completed.add(session.currentStateId)
        # Only finalize marks the session evaluated; progress alone isn't a report.
        payload = {"completed_state_ids": list(completed)}
    if payload:
        client.patch("training_sessions", f"id=eq.{session.id}", payload)
    return _load_session(client, session.id, principal)


@router.post("/sessions/{session_id}/conversation-turn", response_model=ConversationTurnResponseDTO)
def post_conversation_turn(session_id: str, body: ConversationTurnRequestDTO, principal: Principal = Depends(require_role("learner"))) -> ConversationTurnResponseDTO:
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    rows = client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")
    states = [state_from_row(row) for row in rows]
    state = next((item for item in states if item.id == body.stateId), None)
    if not state:
        raise HTTPException(status_code=404, detail="State not found.")
    try:
        result, turn_number, complete, guardrail = conversation_service.continue_training_conversation(session, state, body.learnerText)
    except ConversationProviderConfigurationError as error:
        raise HTTPException(status_code=503, detail={"code": error.code, "message": "Conversation provider is not configured."}) from error
    except ConversationStateError as error:
        raise HTTPException(status_code=409, detail={"code": error.code, "message": str(error)}) from error
    except ConversationError as error:
        raise HTTPException(status_code=502, detail={"code": error.code, "message": str(error)}) from error
    if complete:
        completed = set(session.completedStateIds)
        completed.add(state.id)
        client.patch("training_sessions", f"id=eq.{session.id}", {"completed_state_ids": list(completed)})
        session = _load_session(client, session.id, principal)
    tts, avatar_active = None, False
    if not body.textOnly:
        try:
            tts, avatar_active = _synthesize_turn_tts(session, state, result.assistantText)
        except TextToSpeechError:
            # The accepted turn remains usable even if speech synthesis fails.
            pass
    return ConversationTurnResponseDTO(
        session=session,
        stateId=state.id,
        turnNumber=turn_number,
        assistantText=result.assistantText,
        action=result.action,
        conversationComplete=complete,
        guardrail=guardrail,
        providerMetadata=result.providerMetadata,
        tts=tts,
        avatarSessionActive=avatar_active,
    )



@router.post("/sessions/{session_id}/voice/opening/prepare")
def prepare_voice_opening(session_id: str, body: VoiceStateRequest, principal: Principal = Depends(require_role("learner"))) -> dict:
    if not VOICE_ENABLED or not LIVE_AVATAR_ENABLED:
        raise HTTPException(status_code=503, detail={"code": "voice_disabled", "message": "Continue with text."})
    from app.services.prepared_opening import prepare_opening
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    state = _session_state(client, session, body.stateId)
    try:
        if principal.full_name:
            return prepare_opening(session, state, learner_name=principal.full_name)
        return prepare_opening(session, state)
    except ConversationStateError as error:
        raise HTTPException(status_code=409, detail={"code": error.code, "message": str(error)}) from None
    except (ConversationError, TextToSpeechError) as error:
        raise HTTPException(status_code=502, detail={"code": error.code, "message": "Opening could not be prepared. Continue with text or retry."}) from None


@router.post("/sessions/{session_id}/voice/opening", response_model=VoiceOpeningResultDTO)
def start_voice_opening(session_id: str, body: ConversationTurnRequestDTO, principal: Principal = Depends(require_role("learner"))) -> VoiceOpeningResultDTO:
    if not VOICE_ENABLED and not body.textOnly:
        raise HTTPException(status_code=503, detail={"code": "voice_disabled", "message": "Continue with text."})
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    states = [state_from_row(row) for row in client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")]
    state = next((item for item in states if item.id == body.stateId), None)
    if not state:
        raise HTTPException(status_code=404, detail="State not found.")
    try:
        if body.textOnly:
            from app.schemas.dtos import TextToSpeechMetadataDTO, VoiceTurnMetricsDTO
            result = conversation_service.start_training_conversation(session, state, learner_name=principal.full_name)
            return VoiceOpeningResultDTO(
                stateId=state.id, assistantText=result.assistantText,
                conversationProviderMetadata=result.providerMetadata,
                tts=TextToSpeechResultDTO(textFallback=result.assistantText,
                    metadata=TextToSpeechMetadataDTO(provider="none", model="", voice="", language="tr")),
                metrics=VoiceTurnMetricsDTO(), avatarSessionActive=False,
            )
        if body.preparedOpeningId:
            from app.services.prepared_opening import consume_prepared_opening
            return consume_prepared_opening(session, state, body.preparedOpeningId)
        return VoiceTurnOrchestrator(session, state, learner_name=principal.full_name).start_opening()
    except ConversationStateError as error:
        raise HTTPException(status_code=409, detail={"code": error.code, "message": str(error)}) from error
    except ConversationProviderConfigurationError as error:
        raise HTTPException(status_code=503, detail={"code": error.code, "message": "Conversation provider is not configured."}) from error
    except ConversationError as error:
        raise HTTPException(status_code=502, detail={"code": error.code, "message": str(error)}) from error


@router.post("/sessions/{session_id}/avatar/token", response_model=LiveAvatarSessionTokenResponseDTO)
def create_avatar_session_token(
    session_id: str,
    body: LiveAvatarSessionTokenRequestDTO,
    principal: Principal = Depends(require_role("learner")),
) -> LiveAvatarSessionTokenResponseDTO:
    if not LIVE_AVATAR_ENABLED:
        raise HTTPException(status_code=503, detail={"code": "avatar_disabled", "message": "Continue with voice or text."})
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    states = [state_from_row(row) for row in client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")]
    state = next((item for item in states if item.id == body.stateId), None)
    if not state:
        raise HTTPException(status_code=404, detail="State not found.")
    try:
        return live_avatar_service.create_avatar_token(session, state)
    except ConversationStateError as error:
        raise HTTPException(status_code=409, detail={"code": error.code, "message": str(error)}) from error
    except LiveAvatarConfigurationError as error:
        raise HTTPException(status_code=503, detail={"code": error.code, "message": str(error)}) from error
    except LiveAvatarProviderError as error:
        raise HTTPException(status_code=502, detail={"code": error.code, "message": str(error)}) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail={"code": "avatar_token_error", "message": str(error)}) from error


@router.post("/sessions/{session_id}/avatar/session", response_model=LiveAvatarSessionActionResponseDTO)
def handle_avatar_session_action(
    session_id: str,
    body: LiveAvatarSessionActionRequestDTO,
    principal: Principal = Depends(require_role("learner")),
) -> LiveAvatarSessionActionResponseDTO:
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    states = [state_from_row(row) for row in client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")]
    state = next((item for item in states if item.id == body.stateId), None)


    if not state:
        raise HTTPException(status_code=404, detail="State not found.")
    try:
        if body.action == "start":
            return live_avatar_service.start_avatar_session(session, state, body.avatarSessionId)
        elif body.action == "stop":
            from app.services.avatar_delivery import cancel_deliveries
            cancel_deliveries(session.id, state.id)
            response = live_avatar_service.stop_avatar_session(session, state, body.avatarSessionId)
            from app.services.voice_usage_service import schedule_voice_usage
            schedule_voice_usage(client, session.id)
            return response
        elif body.action == "speak":
            return live_avatar_service.speak_avatar(session, state, body.text or "", body.avatarSessionId)
        raise HTTPException(status_code=422, detail={"code": "invalid_action", "message": f"Unsupported avatar action '{body.action}'."})
    except ConversationStateError as error:
        raise HTTPException(status_code=409, detail={"code": error.code, "message": str(error)}) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail={"code": "avatar_session_error", "message": str(error)}) from error



@router.websocket("/sessions/{session_id}/voice/stt")
async def stream_voice_turn(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()
    if not VOICE_ENABLED:
        await websocket.send_json({"type": "error", "code": "voice_disabled"})
        await websocket.close(code=1008)
        return
    audio_bytes = 0
    metric_scope = None
    try:
        start = await asyncio.wait_for(websocket.receive_json(), timeout=15)
        state_id = start.get("stateId")
        access_token = start.get("accessToken")
        if not isinstance(state_id, str):
            await websocket.send_json({"type": "error", "code": "missing_state_id"})
            await websocket.close(code=1008)
            return
        principal = get_current_principal(
            authorization=f"Bearer {access_token}" if isinstance(access_token, str) and access_token else None,
        )
        if principal.role != "learner":
            await websocket.send_json({"type": "error", "code": "role_not_allowed"})
            await websocket.close(code=1008)
            return

        client = _client(principal)
        session = _load_session(client, session_id, principal)
        states = [state_from_row(row) for row in client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")]
        state = next((item for item in states if item.id == state_id), None)
        if not state:
            await websocket.send_json({"type": "error", "code": "state_not_found"})
            await websocket.close(code=1008)
            return

        orchestrator = VoiceTurnOrchestrator(session, state)
        orchestrator.ensure_accepting_turn()
        provider = _stt_provider()
        metric_scope = (session.id, state.id)
        turn_cancelled = False

        async def audio_chunks():
            nonlocal audio_bytes, turn_cancelled
            while True:
                message = await websocket.receive()
                if message.get("type") == "websocket.disconnect":
                    turn_cancelled = True
                    from app.services.avatar_delivery import cancel_deliveries
                    cancel_deliveries(session.id, state.id)
                    break
                if "bytes" in message and message["bytes"]:
                    audio_bytes += len(message["bytes"])
                    # PCM16 mono 16kHz; bound one mic turn to two minutes.
                    if audio_bytes > 32000 * 120:
                        break
                    yield message["bytes"]
                elif "text" in message and message["text"]:
                    if message["text"] in {"stop", "cancel"}:
                        if message["text"] == "cancel":
                            turn_cancelled = True
                            from app.services.avatar_delivery import cancel_deliveries
                            cancel_deliveries(session.id, state.id)
                        break

        async for event in provider.stream(audio_chunks()):
            if turn_cancelled:
                break
            if event.type == "partial_transcript":
                orchestrator.handle_partial(event)
                await websocket.send_json({"type": event.type, "transcript": event.transcript, "metadata": event.metadata.model_dump()})
            elif event.type in {"final_transcript", "committed_transcript"}:
                from app.services.voice_poc_metrics import voice_poc_metrics
                if event.metadata.finalTranscriptMs is not None:
                    voice_poc_metrics.record(session.id, state.id, "stt", latency_ms=event.metadata.finalTranscriptMs)
                await websocket.send_json({"type": event.type, "transcript": event.transcript, "metadata": event.metadata.model_dump()})
                try:
                    result = await asyncio.to_thread(orchestrator.handle_final, event)
                except EmptyTranscriptError:
                    await websocket.send_json({"type": "error", "code": "empty_transcript"})
                    continue
                if result:
                    if result.conversationComplete:
                        completed = set(session.completedStateIds)
                        completed.add(state.id)
                        client.patch("training_sessions", f"id=eq.{session.id}", {"completed_state_ids": list(completed)})
                    await websocket.send_json({"type": "voice_turn_result", "result": result.model_dump()})
            elif event.type == "error":
                if event.metadata.errorCode == "no_speech":
                    prompt = await asyncio.to_thread(orchestrator.prompt_after_silence)
                    await websocket.send_json({
                        "type": "voice_no_speech",
                        "result": prompt.model_dump() if prompt else None,
                    })
                    break
                await websocket.send_json({"type": "error", "code": event.metadata.errorCode or "voice_stream_error"})
            else:
                await websocket.send_json({"type": event.type, "metadata": event.metadata.model_dump()})
        await websocket.close()
    except ElevenLabsSTTConfigurationError:
        await websocket.send_json({"type": "error", "code": "stt_provider_not_configured"})
        await websocket.close(code=1011)
    except WebSocketDisconnect:
        return
    except Exception:
        try:
            await websocket.send_json({"type": "error", "code": "voice_stream_error"})
            await websocket.close(code=1011)
        except (RuntimeError, WebSocketDisconnect):
            pass
    finally:
        if metric_scope:
            from app.services.voice_poc_metrics import voice_poc_metrics
            voice_poc_metrics.record(*metric_scope, "stt", audio_seconds=audio_bytes / 32000)


@router.post("/sessions/{session_id}/answers")
def post_answer(session_id: str, body: AnswerRequest, principal: Principal = Depends(require_role("learner"))) -> dict[str, object]:
    client = _client(principal)
    session = _load_session(client, session_id, principal)
    raise HTTPException(
        status_code=409,
        detail={"code": "final_evaluation_required", "message": "Answers are evaluated together at session finalize."},
    )


@router.post("/sessions/{session_id}/finalize", response_model=FinalizeResponseDTO)
def finalize_learner_session(session_id: str, body: FinalizeRequestDTO, principal: Principal = Depends(require_role("learner"))) -> FinalizeResponseDTO:
    try:
        return finalize_session(session_id, body, principal)
    except FinalizationConflictError as error:
        raise HTTPException(status_code=409, detail={"code": error.code, "message": str(error)}) from error
    except FinalizationValidationError as error:
        detail = {"code": error.code, "message": str(error)}
        if hasattr(error, "missing_state_ids"):
            detail["missingStateIds"] = error.missing_state_ids
        raise HTTPException(status_code=422, detail=detail) from error
    except FinalizationError as error:
        raise HTTPException(status_code=502, detail={"code": error.code, "message": str(error)}) from error


@router.get("/sessions/{session_id}/scoring-results", response_model=list[StructuredScoringResultDTO])
def get_session_scoring_results(session_id: str, principal: Principal = Depends(require_role("learner"))) -> list[StructuredScoringResultDTO]:
    client = _client(principal)
    session = _load_session(client, session_id, principal, allow_abandoned=True)
    states = [state_from_row(row) for row in client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")]
    return _enrich_scoring_results(_scoring_results_from_supabase(client, session.id), states)


@router.get("/sessions/{session_id}/report", response_model=LearnerSessionReportDTO)
def get_session_structured_report(session_id: str, principal: Principal = Depends(require_role("learner"))) -> LearnerSessionReportDTO:
    client = _client(principal)
    session = _load_session(client, session_id, principal, allow_abandoned=True)
    reports = client.select("reports", f"select=*&session_id=eq.{session.id}&limit=1")
    if not reports:
        raise HTTPException(status_code=404, detail="Report not found.")
    persisted_report = reports[0]
    state_rows = client.select("training_states", f"select=*&module_id=eq.{session.moduleId}&order=order_index.asc")
    states = [state_from_row(row) for row in state_rows]
    module_rows = client.select("training_modules", f"select=*&id=eq.{session.moduleId}&limit=1")
    template_rows = client.select("training_templates", f"select=*&id=eq.{session.templateId}&limit=1")
    if not module_rows:
        raise HTTPException(status_code=404, detail="Training definition not found.")
    module = module_from_row(module_rows[0], [state.id for state in states])
    template = template_from_row(template_rows[0]) if template_rows else TrainingTemplateDTO(
        id=session.templateId,
        title=module.title,
        description=module.description,
        category="",
        estimatedDurationMin=module.durationMin,
        defaultStateCount=len(states),
        skillTags=module.skillTags,
        status="active",
        createdBy="",
        version="1.0",
        avatarPolicy=AvatarPolicyDTO(activeTargetMin=0, openCloseTarget=0, bufferedBillableMin=0, safeBudgetUsd=0),
    )
    scoring_results = _enrich_scoring_results(_scoring_results_from_supabase(client, session.id), states)
    generated = report_generation_service.generate_learner_session_report(session, states, scoring_results, template, module)
    action_plan = [
        item
        for item in persisted_report.get("action_plan") or []
        if item in {"continue", "retry_state", "review_feedback", "complete_state"}
    ]
    usage_rows = client.select(
        "session_usage",
        f"select=input_tokens,output_tokens,estimated_llm_cost_usd&session_id=eq.{session.id}&limit=1",
    )
    usage = usage_rows[0] if usage_rows else {}
    provider_cost = generated.providerCostSummary.model_copy(update={
        "inputTokens": int(usage.get("input_tokens") or generated.providerCostSummary.inputTokens),
        "outputTokens": int(usage.get("output_tokens") or generated.providerCostSummary.outputTokens),
        "estimatedCostUsd": float(usage.get("estimated_llm_cost_usd") or generated.providerCostSummary.estimatedCostUsd),
    })
    return generated.model_copy(update={
        "id": persisted_report["id"],
        "generatedAt": persisted_report.get("generated_at") or generated.generatedAt,
        "overallScore": persisted_report.get("overall_score", generated.overallScore),
        "strengths": persisted_report.get("strengths") or generated.strengths,
        "improvementAreas": persisted_report.get("improvement_areas") or generated.improvementAreas,
        "recommendedNextActions": action_plan or generated.recommendedNextActions,
        "providerCostSummary": provider_cost,
    })


@router.get("/sessions/{session_id}/scoring/{state_id}", response_model=StructuredScoringResultDTO)
def get_scoring_result(session_id: str, state_id: str, principal: Principal = Depends(require_role("learner"))) -> StructuredScoringResultDTO:
    client = _client(principal)
    session = _load_session(client, session_id, principal, allow_abandoned=True)
    result = next((item for item in _scoring_results_from_supabase(client, session.id) if item.stateId == state_id), None)
    if not result:
        raise HTTPException(status_code=404, detail="Scoring result not found.")
    return result


@router.get("/reports/{session_id}", response_model=ReportDTO)
def get_report(session_id: str, principal: Principal = Depends(require_role("learner"))) -> ReportDTO:
    client = _client(principal)
    from app.db.supabase_mappers import report_from_row
    session = _load_session(client, session_id, principal, allow_abandoned=True)
    rows = client.select("reports", f"select=*&session_id=eq.{session.id}&limit=1")
    if not rows:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report_from_row(rows[0])
