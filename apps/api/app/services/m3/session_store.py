"""M3-06 & M3-16: Stateful conversation context with revision/TTL/authz and opt-in user preferences."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import User
from app.models.m3_entities import ChatConversation, ChatUserPreference
from app.schemas.m3_chat import ExtractedSlots, M3ConversationStateResponse, M3UserPreferences
from app.services.m3.intents import fold_vn

CONVERSATION_TTL_HOURS = 24

_SENSITIVE_TERMS = (
    "religion", "ton giao", "politics", "chinh tri", "health", "benh tat",
    "income", "thu nhap", "ethnicity", "dan toc", "sexual", "tinh duc",
    "medical", "y te", "salary", "luong",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def purge_expired_conversations(db: Session, *, now: datetime | None = None) -> int:
    check_now = now or _now()
    result = db.execute(delete(ChatConversation).where(ChatConversation.expires_at <= check_now))
    return int(result.rowcount or 0)


def get_or_create_conversation(
    db: Session,
    *,
    conversation_id: str | None,
    user: User | None,
    now: datetime | None = None,
) -> ChatConversation:
    """Load an active conversation enforcing strict owner authorization and TTL isolation."""
    check_now = now or _now()
    if conversation_id:
        row = db.get(ChatConversation, conversation_id)
        if row is not None:
            # Strict cross-user isolation + prevent session fixation across anonymous/signed-in boundary!
            if row.user_id is not None and (user is None or user.id != row.user_id):
                raise HTTPException(
                    status_code=403,
                    detail={"code": "CONVERSATION_FORBIDDEN", "message": "Conversation belongs to another user."},
                )
            if row.user_id is None and user is not None:
                raise HTTPException(
                    status_code=403,
                    detail={"code": "CONVERSATION_FORBIDDEN", "message": "Anonymous conversation cannot be claimed by a signed-in account."},
                )
            if _aware(row.expires_at) <= check_now:
                db.delete(row)
            else:
                return row

    # Always mint an unguessable server-generated ID (never accept attacker-chosen session IDs!)
    # The ID is generated here. Keep a new conversation transient while the
    # LLM, route and POI tools run so SQLite remains writable for auth requests.
    return ChatConversation(
        id=f"conv-{secrets.token_urlsafe(18)}",
        user_id=user.id if user else None,
        request_revision=1,
        extracted_slots={},
        structured_request=None,
        completed_stop_ids=[],
        active_previews=[],
        pending_edit=None,
        turns=[],
        expires_at=check_now + timedelta(hours=CONVERSATION_TTL_HOURS),
        created_at=check_now,
        updated_at=check_now,
    )


def get_owned_conversation(
    db: Session,
    conversation_id: str,
    user: User | None,
    *,
    now: datetime | None = None,
) -> ChatConversation:
    check_now = now or _now()
    row = db.get(ChatConversation, conversation_id)
    if row is None or _aware(row.expires_at) <= check_now:
        raise HTTPException(status_code=404, detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found or expired."})
    if row.user_id is not None and (user is None or user.id != row.user_id):
        raise HTTPException(status_code=403, detail={"code": "CONVERSATION_FORBIDDEN", "message": "Conversation belongs to another user."})
    if row.user_id is None and user is not None:
        raise HTTPException(status_code=403, detail={"code": "CONVERSATION_FORBIDDEN", "message": "Anonymous conversation cannot be accessed by a signed-in account."})
    return row


def update_conversation_state(
    db: Session,
    conv: ChatConversation,
    *,
    slots: ExtractedSlots,
    structured_request_dict: dict | None,
    user_message: str,
    assistant_reply: str,
    selected_poi_id: str | None = None,
    selected_entrance_id: str | None = None,
    selected_plan_id: str | None = None,
    selected_plan_version: int | None = None,
    completed_stop_ids: list[str] | None = None,
    active_previews: list[dict] | None = None,
    pending_edit: dict | None = None,
    clear_pending_edit: bool = False,
    asks: str | None = None,
    turned_down: list[str] | None = None,
) -> int:
    """Persist updated slots/selection and increment `request_revision` when constraints change or a waiting edit goes. `asks` is what the reply asks for,
    `turned_down` the places the visitor does not want, for a trip that has no request yet."""
    new_slots_dict = slots.model_dump(mode="json")
    old_slots_dict = conv.extracted_slots or {}
    constraints_changed = (
        old_slots_dict != new_slots_dict
        or (structured_request_dict is not None and structured_request_dict != conv.structured_request)
    )
    # A card that waited for a yes is dropped or replaced here, and its number must confirm nothing later.
    card_gone = bool(conv.pending_edit) and (clear_pending_edit or pending_edit is not None)
    if (constraints_changed and conv.turns) or card_gone:
        conv.request_revision = int(conv.request_revision or 1) + 1

    conv.extracted_slots = new_slots_dict
    if structured_request_dict is not None:
        conv.structured_request = structured_request_dict
    if selected_poi_id is not None:
        conv.selected_poi_id = selected_poi_id
    if selected_entrance_id is not None:
        conv.selected_entrance_id = selected_entrance_id
    if selected_plan_id is not None:
        conv.selected_plan_id = selected_plan_id
    if selected_plan_version is not None:
        conv.selected_plan_version = selected_plan_version
    if completed_stop_ids is not None:
        conv.completed_stop_ids = list(dict.fromkeys(completed_stop_ids))
    if active_previews is not None:
        conv.active_previews = active_previews
    if clear_pending_edit:
        conv.pending_edit = None
    elif pending_edit is not None:
        conv.pending_edit = pending_edit

    now_iso = _now().isoformat()
    turns = list(conv.turns or [])
    turns.append({"role": "user", "text": user_message, "revision": conv.request_revision, "at": now_iso, "turned_down": turned_down or []})
    turns.append({"role": "assistant", "text": assistant_reply[:800], "revision": conv.request_revision, "at": now_iso, "asks": asks})
    conv.turns = turns[-40:]
    conv.updated_at = _now()
    conv.expires_at = conv.updated_at + timedelta(hours=CONVERSATION_TTL_HOURS)
    db.add(conv)
    db.commit()
    return conv.request_revision


def serialize_conversation(conv: ChatConversation) -> M3ConversationStateResponse:
    return M3ConversationStateResponse(
        conversation_id=conv.id,
        request_revision=int(conv.request_revision or 1),
        structured_request=conv.structured_request,
        extracted_slots=conv.extracted_slots or {},
        selected_poi_id=conv.selected_poi_id,
        selected_entrance_id=conv.selected_entrance_id,
        selected_plan_id=conv.selected_plan_id,
        selected_plan_version=conv.selected_plan_version,
        completed_stop_ids=list(conv.completed_stop_ids or []),
        turn_count=len(conv.turns or []),
        expires_at=_aware(conv.expires_at),
    )


def _reject_sensitive_tags(values: list[str]) -> None:
    for item in values:
        folded = fold_vn(item)
        if any(term in folded for term in _SENSITIVE_TERMS):
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "SENSITIVE_PREFERENCE_REJECTED",
                    "message": "Không lưu trữ hoặc suy diễn thuộc tính nhạy cảm cá nhân trong hồ sơ sở thích.",
                },
            )


def get_user_preferences(db: Session, user: User) -> M3UserPreferences:
    row = db.get(ChatUserPreference, user.id)
    if row is None:
        return M3UserPreferences()
    return M3UserPreferences(
        opt_out=bool(row.opt_out),
        preferred_intents=list(row.preferred_intents or []),
        must_tags=list(row.must_tags or []),
        prefer_tags=list(row.prefer_tags or []),
        dietary_tags=list(row.dietary_tags or []),
        require_wheelchair=bool(row.require_wheelchair),
        default_travel_mode=row.default_travel_mode,  # type: ignore[arg-type]
    )


def upsert_user_preferences(db: Session, user: User, payload: M3UserPreferences) -> M3UserPreferences:
    _reject_sensitive_tags(payload.preferred_intents + payload.must_tags + payload.prefer_tags + payload.dietary_tags)
    row = db.get(ChatUserPreference, user.id)
    if row is None:
        row = ChatUserPreference(user_id=user.id)
        db.add(row)
    row.opt_out = payload.opt_out
    row.preferred_intents = list(payload.preferred_intents)
    row.must_tags = list(payload.must_tags)
    row.prefer_tags = list(payload.prefer_tags)
    row.dietary_tags = list(payload.dietary_tags)
    row.require_wheelchair = payload.require_wheelchair
    row.default_travel_mode = payload.default_travel_mode
    row.updated_at = _now()
    db.commit()
    return get_user_preferences(db, user)


def delete_user_preferences(db: Session, user: User) -> None:
    row = db.get(ChatUserPreference, user.id)
    if row is not None:
        db.delete(row)
        db.commit()
