import re
import threading
import unicodedata
from functools import wraps

from app.core.config import CONVERSATION_CONTEXT_TTL_SECONDS, CONVERSATION_LANGUAGE, CONVERSATION_PROVIDER, GEMINI_API_KEY, GEMINI_CONVERSATION_MODEL, GEMINI_CONVERSATION_THINKING_LEVEL
from app.schemas.dtos import (
    ConversationConfigDTO,
    ConversationRequestDTO,
    ConversationResultDTO,
    ConversationTurnDTO,
    TrainingSessionDTO,
    TrainingStateDTO,
)
from app.services.conversation_cache import InMemoryConversationCache, conversation_cache
from app.services.conversation_errors import ConversationProviderConfigurationError, ConversationProviderError, ConversationStateError
from app.services.conversation_guardrails import evaluate_input_guardrail, fallback_result, validate_output_guardrail
from app.services.conversation_provider import ConversationProvider, MAX_CONVERSATION_PROVIDER_RETRIES, MAX_CONVERSATION_TURNS
from app.services.gemini_conversation_provider import GeminiConversationProvider


_turn_locks = tuple(threading.RLock() for _ in range(64))

_CLOSING_TRANSITION = "Şimdi eğitimimize devam edelim."
_SAFE_CLOSING = f"Yanıtını aldım. {_CLOSING_TRANSITION}"
_FEEDBACK_PURPOSE = "Paylaştığın bilgi için teşekkür ederim. Yanıtın, eğitim sonunda hazırlayacağımız kişisel geri bildirimi şekillendirmemize yardımcı olacak."
_CLARIFICATION_REASONS = {"needs_detail", "missing_examples"}
_MAX_PROVIDER_CLOSING_CHARS = 300
_MAX_NORMALIZED_CLOSING_CHARS = 380
_CLOSING_VARIANT_PATTERN = re.compile(
    r"(?:\bbu\s+)?ad[ıiuü]m\s+tamamland[ıi]"
    r"\s*(?:[;,:.-]\s*)?(?:(?:bir\s+)?sonraki\s+ad[ıiuü]ma\s+ge[cç]iyoruz)?[.!]?"
    r"|\b(?:bir\s+)?sonraki\s+ad[ıiuü]ma\s+ge[cç]iyoruz[.!]?",
    flags=re.IGNORECASE,
)
_CONTINUATION_INSTRUCTION = (
    "Eğitim devam ediyor. Katılımcının profil adını doğal bir geçişte en fazla bir kez kullan; "
    "selamlama, hoş geldin veya yeniden tanışma ifadesi kullanmadan mevcut konuya geç."
)
_LEGACY_GREETING_INSTRUCTIONS = (
    "Katılımcıyı profilindeki adıyla doğal biçimde karşıla; adını tekrar sorma.",
    "Bu eğitimin ilk AI etkileşimidir. Katılımcıyı profilindeki adıyla doğal biçimde karşıla; adını tekrar sorma.",
    "Eğitim devam ediyor. Selamlama, hoş geldin veya yeniden tanışma ifadesi kullanmadan mevcut konuya doğal bir geçiş yap.",
)


def _serialized_turn(function):
    @wraps(function)
    def guarded(session, state, *args, **kwargs):
        with _turn_locks[hash((session.id, state.id)) % len(_turn_locks)]:
            return function(session, state, *args, **kwargs)
    return guarded


def get_conversation_provider() -> ConversationProvider:
    if CONVERSATION_PROVIDER and CONVERSATION_PROVIDER != "gemini":
        raise ConversationProviderConfigurationError("CONVERSATION_PROVIDER must be gemini.")
    return GeminiConversationProvider(api_key=GEMINI_API_KEY, model=GEMINI_CONVERSATION_MODEL, thinking_level=GEMINI_CONVERSATION_THINKING_LEVEL)


def default_conversation_config(state: TrainingStateDTO) -> ConversationConfigDTO:
    allowed = state.skillTags or ["communication"]
    return ConversationConfigDTO(
        minTurns=1,
        maxTurns=3,
        language=CONVERSATION_LANGUAGE,
        persona="Training scenario counterpart",
        scenario=state.prompt,
        objective=f"Learner practices: {', '.join(allowed)}",
        conversationInstructions="Stay in role. React naturally and ask at most one concise follow-up.",
        allowedTopics=allowed,
        completionGuidance="Complete once the learner has made a relevant response and the turn budget is reached.",
        greetLearner=False,
    )


def get_state_conversation_config(state: TrainingStateDTO) -> ConversationConfigDTO:
    config = state.conversationConfig or default_conversation_config(state)
    max_turns = max(1, min(config.maxTurns, MAX_CONVERSATION_TURNS))
    min_turns = max(1, min(config.minTurns, max_turns))
    language = (config.language or CONVERSATION_LANGUAGE).strip().lower() or CONVERSATION_LANGUAGE
    instructions = config.conversationInstructions
    if not config.greetLearner:
        for legacy_instruction in _LEGACY_GREETING_INSTRUCTIONS:
            instructions = instructions.replace(legacy_instruction, "")
        instructions = instructions.strip()
        if not instructions.casefold().startswith(_CONTINUATION_INSTRUCTION.casefold()):
            instructions = f"{_CONTINUATION_INSTRUCTION} {instructions}".strip()
    return config.model_copy(update={
        "minTurns": min_turns,
        "maxTurns": max_turns,
        "language": language,
        "conversationInstructions": instructions,
    })


def _safe_opening_fallback(config: ConversationConfigDTO, learner_name: str | None = None) -> ConversationResultDTO:
    if config.greetLearner:
        return fallback_result(provider="guardrail", model="safe-opening-fallback")
    scenario = " ".join(config.scenario.split()).strip(" .?!")
    topic = scenario if scenario else "bu konu"
    first_name = _safe_first_name(learner_name)
    transition = f"{first_name}, şimdi {topic}" if first_name else topic
    return ConversationResultDTO(
        assistantText=f"{transition} konusuna geçelim. Bu durumdaki yaklaşımını kısaca paylaşır mısın?",
        action="continue",
        reasonCode="safe_fallback",
        providerMetadata=fallback_result(provider="guardrail", model="safe-opening-fallback").providerMetadata,
    )


def _cache_key(session_id: str, state_id: str) -> str:
    return f"conversation:{session_id}:{state_id}"


def _load_context(cache: InMemoryConversationCache, session_id: str, state_id: str) -> dict:
    return cache.get(_cache_key(session_id, state_id)) or {"turns": [], "complete": False}


def _save_context(cache: InMemoryConversationCache, session_id: str, state_id: str, payload: dict) -> None:
    cache.put(_cache_key(session_id, state_id), payload, ttl_seconds=CONVERSATION_CONTEXT_TTL_SECONDS)
    # Retain earlier states while this training is active, without sending them
    # to the conversation model or storing transcripts permanently.
    cache.touch_prefix(f"conversation:{session_id}:", CONVERSATION_CONTEXT_TTL_SECONDS)


def reset_conversation_context(session_id: str, state_id: str, cache: InMemoryConversationCache = conversation_cache) -> None:
    cache.delete(_cache_key(session_id, state_id))


def _assistant_expects_learner_reply(text: str) -> bool:
    normalized = text.strip().lower()
    if "?" in normalized:
        return True
    followup_markers = (
        "how would you",
        "what would you",
        "can you",
        "could you",
        "nasil",
        "ne dersin",
        "yanitlar misin",
        "anlatir misin",
        "cevabin",
        "cevap ver",
        " mısın",
        " misin",
        " musun",
        " müsün",
        "please share",
        "please tell",
        "please describe",
    )
    imperative_endings = (
        " paylaş.",
        " paylas.",
        " açıkla.",
        " acikla.",
        " anlat.",
        " cevapla.",
        " yanıtla.",
        " yanitla.",
        " cevap ver.",
        " yanıt ver.",
        " yanit ver.",
        " örnek ver.",
        " ornek ver.",
    )
    return any(marker in normalized for marker in followup_markers) or normalized.endswith(imperative_endings)


def _normalize_completion_text(text: str) -> str:
    normalized = " ".join(text.split())
    comment = " ".join(_CLOSING_VARIANT_PATTERN.sub(" ", normalized.replace(_CLOSING_TRANSITION, " ")).split()).strip(" ,;:-")
    if len(comment) > _MAX_PROVIDER_CLOSING_CHARS or _assistant_expects_learner_reply(comment):
        return _SAFE_CLOSING
    normalized = f"{comment or 'Yanıtını aldım.'} {_CLOSING_TRANSITION}"
    if len(normalized) > _MAX_NORMALIZED_CLOSING_CHARS:
        return _SAFE_CLOSING
    return normalized


def _safe_first_name(full_name: str | None) -> str | None:
    if not full_name:
        return None
    candidate = " ".join(full_name.split()).split(" ", 1)[0].strip()
    if not 1 <= len(candidate) <= 40:
        return None
    if not all(character.isalpha() or character in {"-", "'", "’"} for character in candidate):
        return None
    if any(
        character.isalpha() and not unicodedata.name(character, "").startswith("LATIN")
        for character in candidate
    ):
        return None
    return candidate


def _personalize_opening(text: str, learner_name: str | None, language: str) -> str:
    first_name = _safe_first_name(learner_name)
    normalized = " ".join(text.split())
    if not first_name or first_name.casefold() in normalized.casefold():
        return normalized
    if language.casefold().startswith("tr"):
        remainder = re.sub(r"^merhaba[\s,!.:;-]*", "", normalized, flags=re.IGNORECASE)
        return f"Merhaba {first_name}. {remainder or normalized}"
    return f"Hello {first_name}. {normalized}"


@_serialized_turn
def start_training_conversation(
    session: TrainingSessionDTO,
    state: TrainingStateDTO,
    provider: ConversationProvider | None = None,
    cache: InMemoryConversationCache = conversation_cache,
    learner_name: str | None = None,
) -> ConversationResultDTO:
    # Idempotent opening: return cached result before checking guards
    # so duplicate calls from React rerenders/StrictMode never get 409
    context = _load_context(cache, session.id, state.id)
    if context.get("opening"):
        return ConversationResultDTO.model_validate(context["opening"])

    if state.id in session.completedStateIds:
        raise ConversationStateError("Conversation is already complete for this state.")
    if state.id != session.currentStateId:
        raise ConversationStateError("Conversation state must be the current training state.")
    if not (state.avatarEnabled or state.type in {"avatar", "live_avatar", "roleplay"}):
        raise ConversationStateError("State is not configured for live conversation.")

    config = get_state_conversation_config(state)
    if context.get("complete"):
        raise ConversationStateError("Conversation is already complete for this state.")

    active_provider = provider or get_conversation_provider()
    request = ConversationRequestDTO(
        sessionId=session.id,
        stateId=state.id,
        turnNumber=0,
        language=config.language,
        persona=config.persona,
        scenario=config.scenario,
        objective=config.objective,
        conversationInstructions=config.conversationInstructions,
        allowedTopics=config.allowedTopics,
        completionGuidance=config.completionGuidance,
        sanitizedLearnerTurn="AI_OPENING_TURN: Start this bounded roleplay. Ask the learner one concise opening question in persona.",
        temporaryContext=[],
        minTurns=config.minTurns,
        maxTurns=config.maxTurns,
        learnerName=_safe_first_name(learner_name),
        isTrainingOpening=config.greetLearner,
    )

    last_error: Exception | None = None
    for attempt in range(1, MAX_CONVERSATION_PROVIDER_RETRIES + 2):
        try:
            result = active_provider.continue_conversation(request)
            result.providerMetadata.attemptCount = attempt
            result = validate_output_guardrail(result, config)
            break
        except Exception as error:
            last_error = error
            from app.services.voice_poc_metrics import voice_poc_metrics
            voice_poc_metrics.record(session.id, state.id, "error")
            if not getattr(error, "retryable", True):
                result = _safe_opening_fallback(config, learner_name)
                voice_poc_metrics.record(session.id, state.id, "fallback")
                break
            if attempt <= MAX_CONVERSATION_PROVIDER_RETRIES:
                voice_poc_metrics.record(session.id, state.id, "retry")
    else:
        result = _safe_opening_fallback(config, learner_name)

    if config.greetLearner:
        result = result.model_copy(
            update={"assistantText": _personalize_opening(result.assistantText, learner_name, config.language)}
        )
    result.action = "continue"
    _save_context(
        cache,
        session.id,
        state.id,
        {**context, "turns": context.get("turns", []), "complete": False, "opening": result.model_dump()},
    )
    return result


@_serialized_turn
def claim_silence_prompt(
    session: TrainingSessionDTO,
    state: TrainingStateDTO,
    cache: InMemoryConversationCache = conversation_cache,
) -> bool:
    context = _load_context(cache, session.id, state.id)
    if context.get("silencePrompted") or context.get("complete") or session.currentStateId != state.id:
        return False
    _save_context(cache, session.id, state.id, {**context, "silencePrompted": True})
    return True


@_serialized_turn
def continue_training_conversation(
    session: TrainingSessionDTO,
    state: TrainingStateDTO,
    learner_text: str,
    provider: ConversationProvider | None = None,
    cache: InMemoryConversationCache = conversation_cache,
) -> tuple[ConversationResultDTO, int, bool, object]:
    if state.id in session.completedStateIds:
        raise ConversationStateError("Conversation is already complete for this state.")
    if state.id != session.currentStateId:
        raise ConversationStateError("Conversation state must be the current training state.")
    if not (state.avatarEnabled or state.type in {"avatar", "live_avatar", "roleplay"}):
        raise ConversationStateError("State is not configured for live conversation.")

    config = get_state_conversation_config(state)
    context = _load_context(cache, session.id, state.id)
    if context.get("complete"):
        raise ConversationStateError("Conversation is already complete for this state.")

    previous_turns = [ConversationTurnDTO.model_validate(turn) for turn in context.get("turns", [])]
    opening = ConversationResultDTO.model_validate(context["opening"]) if context.get("opening") else None
    turn_number = len(previous_turns) + 1
    clarification_used = bool(context.get("clarificationUsed"))
    turn_limit = config.maxTurns + int(clarification_used)
    if turn_number > turn_limit:
        result = fallback_result()
        _save_context(cache, session.id, state.id, {"turns": [turn.model_dump() for turn in previous_turns], "complete": True})
        return result, turn_number, True, evaluate_input_guardrail(learner_text, config)

    input_guardrail = evaluate_input_guardrail(learner_text, config)
    if input_guardrail.decision == "block":
        result = fallback_result()
        return result, turn_number, False, input_guardrail
    if input_guardrail.decision == "redirect":
        result = ConversationResultDTO(
            assistantText=input_guardrail.message or fallback_result().assistantText,
            action="continue",
            reasonCode=input_guardrail.reasonCode,
            providerMetadata=fallback_result(provider="guardrail", model="input-redirect").providerMetadata,
        )
        return result, turn_number, False, input_guardrail

    active_provider = provider or get_conversation_provider()
    request = ConversationRequestDTO(
        sessionId=session.id,
        stateId=state.id,
        turnNumber=turn_number,
        language=config.language,
        persona=config.persona,
        scenario=config.scenario,
        objective=config.objective,
        conversationInstructions=config.conversationInstructions,
        allowedTopics=config.allowedTopics,
        completionGuidance=config.completionGuidance,
        sanitizedLearnerTurn=input_guardrail.safeText,
        temporaryContext=([ConversationTurnDTO(turnNumber=0, learnerText="", assistantText=opening.assistantText)] if opening else []) + previous_turns,
        minTurns=config.minTurns,
        maxTurns=turn_limit,
        allowClarification=not clarification_used,
        isTrainingOpening=False,
    )

    last_error: Exception | None = None
    for attempt in range(1, MAX_CONVERSATION_PROVIDER_RETRIES + 2):
        try:
            result = active_provider.continue_conversation(request)
            result.providerMetadata.attemptCount = attempt
            result = validate_output_guardrail(result, config)
            break
        except Exception as error:
            last_error = error
            from app.services.voice_poc_metrics import voice_poc_metrics
            voice_poc_metrics.record(session.id, state.id, "error")
            if not getattr(error, "retryable", True):
                result = fallback_result(provider="fallback", model="provider-unavailable")
                voice_poc_metrics.record(session.id, state.id, "fallback")
                break
            if attempt <= MAX_CONVERSATION_PROVIDER_RETRIES:
                voice_poc_metrics.record(session.id, state.id, "retry")
    else:
        if not isinstance(last_error, ConversationProviderError):
            raise ConversationProviderError("Conversation response could not be generated.")
        result = fallback_result(provider="fallback", model="provider-unavailable")
        result.assistantText = "Yanıtını aldım. Konuşma servisine şu an ulaşılamıyor; bu adımı tamamlayıp devam edebilirsin. Değerlendirme eğitim sonunda yapılacak."

    wants_clarification = result.reasonCode in _CLARIFICATION_REASONS
    if wants_clarification and not clarification_used and not result.providerMetadata.fallbackUsed:
        clarification_used = True
        result.action = "continue"
    elif wants_clarification or result.providerMetadata.fallbackUsed:
        result.action = "complete"
    elif turn_number >= turn_limit:
        result.action = "complete"
    if not wants_clarification and not result.providerMetadata.fallbackUsed and turn_number < config.minTurns and result.action == "complete":
        result.action = "continue"

    if result.action == "complete":
        result.assistantText = _normalize_completion_text(result.assistantText)
        if config.greetLearner:
            comment = result.assistantText.removesuffix(_CLOSING_TRANSITION).strip()
            result.assistantText = f"{comment} {_FEEDBACK_PURPOSE} {_CLOSING_TRANSITION}"

    new_turn = ConversationTurnDTO(turnNumber=turn_number, learnerText=input_guardrail.safeText, assistantText=result.assistantText)
    complete = result.action == "complete"
    payload = {
        **context,
        "turns": [turn.model_dump() for turn in previous_turns + [new_turn]],
        "complete": complete,
        "clarificationUsed": clarification_used,
    }
    if opening:
        payload["opening"] = opening.model_dump()
    _save_context(cache, session.id, state.id, payload)
    return result, turn_number, complete, input_guardrail
