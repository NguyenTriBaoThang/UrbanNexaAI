from fastapi import APIRouter, Depends, HTTPException, Request

from app.adapters.llm.provider import LLMNotConfigured, LLMProviderError, StructuredOutputProvider
from app.api.dependencies import get_db, get_llm_provider
from app.core.client_ip import client_ip as request_client_ip
from app.core.config import settings
from app.prompts.registry import catalog
from app.schemas.ai import ChatMessage, ChatReply
from app.core.catalog_sync import get_catalog_sync_state
from app.schemas.m3_chat import (
    M3ConciergeRequest,
    M3ConciergeResponse,
    M3ConfirmBookingRequest,
    M3ConfirmEditRequest,
    M3ConversationStateResponse,
    M3RetrievalSearchRequest,
    M3RetrievalSearchResponse,
    M3UserPreferences,
)
from app.schemas.m5_planner import M5SelectHoldResponse
from app.services.chat_response_service import route_chat_message
from app.services.journey_service import landmark_context
from app.services.integration_config import IntegrationSecretConfigurationError, resolve_integration_value
from app.services.m3.orchestrator import (
    confirm_conversation_booking,
    confirm_conversation_edit,
    handle_concierge_turn,
)
from app.services.m3.retrieval import search_unified_pois
from app.services.m3.session_store import (
    delete_user_preferences,
    get_owned_conversation,
    get_user_preferences,
    serialize_conversation,
    upsert_user_preferences,
)
from app.services.m3.telemetry import m3_telemetry
from sqlalchemy.orm import Session
from app.models.entities import User
from app.api.guards import public, require_user
from app.api.permissions import P

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/message", response_model=ChatReply)
def chat_message(
    payload: ChatMessage,
    provider: StructuredOutputProvider = Depends(get_llm_provider),
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.CHAT_USE, optional=True)),
):
    if user is not None and user.role != "traveler":
        raise HTTPException(status_code=403, detail={"code": "ROLE_FORBIDDEN", "message": "AI chat is a traveler feature."})
    context = landmark_context(db, payload.model_id) if payload.model_id else None
    try:
        response = route_chat_message(payload, provider, db).model_dump()
    except LLMNotConfigured as error:
        raise HTTPException(status_code=503, detail={"code": "LLM_NOT_CONFIGURED", "message": "Configure an AI provider or enable LLM_FALLBACK_ENABLED."}) from error
    except LLMProviderError as error:
        raise HTTPException(status_code=502, detail={"code": "LLM_PROVIDER_ERROR", "message": "The external LLM is unavailable and the local fallback is disabled."}) from error
    return _with_context(response, context)


def _with_context(response: dict, context: dict | None) -> dict:
    if context:
        response["reply"] = "\n\n".join(filter(None, [context["description"], context["notice"], response["reply"]]))
        response["landmark_context"] = context
    return response


@router.get("/status", dependencies=[Depends(public('reports whether the concierge is LLM-backed or on the fallback'))])
def chat_status(provider: StructuredOutputProvider = Depends(get_llm_provider), db: Session = Depends(get_db)):
    configured = provider.model_name != "not-configured"
    try:
        selected = resolve_integration_value(db, "ai", "provider") or settings.llm_provider
    except IntegrationSecretConfigurationError:
        selected = settings.llm_provider
    sync_state = get_catalog_sync_state(db)
    return {
        "assistant_mode": f"{selected}_compatible" if configured else ("local_fallback" if settings.llm_fallback_enabled else "unavailable"),
        "llm_configured": configured,
        "fallback_available": settings.llm_fallback_enabled,
        "fallback_version": "1.0.0" if settings.llm_fallback_enabled else None,
        "catalog_version": sync_state["catalog_version"],
        "active_boundary_version": sync_state["active_boundary_version"],
    }


# ---------------------------------------------------------------------------
# M3 Context-Aware AI Concierge, Hybrid Retrieval & Personalization Endpoints
# ---------------------------------------------------------------------------

def _require_traveler_role(user: User | None) -> None:
    if user is not None and user.role != "traveler":
        raise HTTPException(status_code=403, detail={"code": "ROLE_FORBIDDEN", "message": "AI chat is a traveler feature."})


@router.post("/concierge", response_model=M3ConciergeResponse)
def m3_concierge_turn(
    payload: M3ConciergeRequest,
    request: Request,
    provider: StructuredOutputProvider = Depends(get_llm_provider),
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.CHAT_USE, optional=True)),
):
    """M3 stateful multi-intent concierge with M1/M2/M5 tool orchestration & offline parity."""
    _require_traveler_role(user)
    rl_key = user.id if user else f"ip:{request_client_ip(request)}"
    return handle_concierge_turn(db, payload, provider=provider, user=user, rate_limit_key=rl_key)


@router.get("/conversations/{conversation_id}", response_model=M3ConversationStateResponse)
def get_m3_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.CHAT_USE, optional=True)),
):
    _require_traveler_role(user)
    conv = get_owned_conversation(db, conversation_id, user)
    return serialize_conversation(conv)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_m3_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.CHAT_USE, optional=True)),
):
    _require_traveler_role(user)
    conv = get_owned_conversation(db, conversation_id, user)
    db.delete(conv)
    db.commit()


@router.post("/conversations/{conversation_id}/confirm-edit")
def confirm_m3_edit(
    conversation_id: str,
    payload: M3ConfirmEditRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.CHAT_USE, optional=True)),
):
    _require_traveler_role(user)
    return confirm_conversation_edit(db, conversation_id, payload, user)


@router.post("/conversations/{conversation_id}/confirm-booking", response_model=M5SelectHoldResponse, status_code=201)
def confirm_m3_booking(
    conversation_id: str,
    payload: M3ConfirmBookingRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.BOOKING_CREATE)),
):
    _require_traveler_role(user)
    return confirm_conversation_booking(db, conversation_id, payload, user)


@router.get("/preferences", response_model=M3UserPreferences)
def read_m3_preferences(
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.RECOMMENDATIONS_USE)),
):
    return get_user_preferences(db, user)


@router.put("/preferences", response_model=M3UserPreferences)
def update_m3_preferences(
    payload: M3UserPreferences,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.RECOMMENDATIONS_USE)),
):
    return upsert_user_preferences(db, user, payload)


@router.delete("/preferences", status_code=204)
def clear_m3_preferences(
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.RECOMMENDATIONS_USE)),
):
    delete_user_preferences(db, user)


@router.post("/retrieval/search", response_model=M3RetrievalSearchResponse)
def m3_retrieval_search(
    payload: M3RetrievalSearchRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.CHAT_USE, optional=True)),
):
    """M3-09..M3-15: Unified M1 catalog lexical / semantic / hybrid RRF retrieval with evidence cards."""
    _require_traveler_role(user)
    return search_unified_pois(db, payload)


@router.get("/telemetry")
def read_m3_telemetry(
    user: User = Depends(require_user(P.OPS_READ)),
):
    """M3-30: PII-safe latency, fallback rate, tool error rate, and token/cost telemetry."""
    return m3_telemetry.snapshot()
