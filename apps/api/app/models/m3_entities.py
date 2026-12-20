"""M3-06 & M3-16: Stateful ChatConversation (with revision & TTL) and controlled ChatUserPreference tables."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime
from app.models.entities import JSON_DOCUMENT, utcnow


class ChatConversation(Base):
    __tablename__ = "chat_conversations"
    __table_args__ = (
        Index("ix_chat_conversations_user_expires", "user_id", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"conv-{uuid4().hex[:16]}")
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    request_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    extracted_slots: Mapped[dict] = mapped_column(JSON_DOCUMENT, default=dict)
    structured_request: Mapped[dict | None] = mapped_column(JSON_DOCUMENT, nullable=True)
    selected_poi_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    selected_entrance_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    selected_plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    selected_plan_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_stop_ids: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, default=list)
    active_previews: Mapped[list[dict]] = mapped_column(JSON_DOCUMENT, default=list)
    pending_edit: Mapped[dict | None] = mapped_column(JSON_DOCUMENT, nullable=True)
    turns: Mapped[list[dict]] = mapped_column(JSON_DOCUMENT, default=list)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ChatUserPreference(Base):
    __tablename__ = "chat_user_preferences"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    opt_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_intents: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, default=list)
    must_tags: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, default=list)
    prefer_tags: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, default=list)
    dietary_tags: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, default=list)
    require_wheelchair: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_travel_mode: Mapped[str | None] = mapped_column(String(24), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
