"""ORM models for 3D Digital Twin asset registry and immutable transform version history."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime

JSON_DOC = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LandmarkAsset(Base):
    """Canonical 3D GLB asset registry linked by explicit `poi_id` / `footprint_id` (never by fuzzy name)."""

    __tablename__ = "landmark_assets"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('approved', 'draft', 'missing', 'invalid', 'archived')",
            name="ck_landmark_assets_review_status",
        ),
        CheckConstraint("scale_m > 0 AND scale_m <= 2000", name="ck_landmark_assets_scale_bounds"),
        CheckConstraint("heading_deg >= 0 AND heading_deg < 360", name="ck_landmark_assets_heading_bounds"),
        Index("ix_landmark_assets_status_coords", "review_status", "anchor_lat", "anchor_lon"),
    )

    glb_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(180), nullable=False)
    poi_id: Mapped[str | None] = mapped_column(
        ForeignKey("pois.id", ondelete="SET NULL"), nullable=True, index=True
    )
    footprint_id: Mapped[str | None] = mapped_column(
        ForeignKey("poi_footprints.id", ondelete="SET NULL"), nullable=True, index=True
    )
    uri: Mapped[str] = mapped_column(String(500), nullable=False)
    anchor_lat: Mapped[float] = mapped_column(Float, nullable=False)
    anchor_lon: Mapped[float] = mapped_column(Float, nullable=False)
    altitude_m: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    heading_deg: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    pitch_deg: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    roll_deg: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0", nullable=False)
    scale_m: Mapped[float] = mapped_column(Float, default=25.0, server_default="25.0", nullable=False)
    lod_min_zoom: Mapped[float] = mapped_column(Float, default=14.8, server_default="14.8", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    glb_valid: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    validation_summary: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    license: Mapped[str] = mapped_column(String(120), default="CC-BY-4.0 / Project Asset", nullable=False)
    source_name: Mapped[str] = mapped_column(String(160), default="urbannexa_3d_studio", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(24), default="draft", server_default="draft", index=True, nullable=False
    )
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class LandmarkTransformVersion(Base):
    """Immutable transform calibration history allowing safe admin rollback without altering POI geometry."""

    __tablename__ = "landmark_transform_versions"
    __table_args__ = (
        UniqueConstraint("glb_id", "version_number", name="uq_landmark_transform_glb_ver"),
        Index("ix_landmark_transform_glb_created", "glb_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    glb_id: Mapped[str] = mapped_column(
        ForeignKey("landmark_assets.glb_id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    anchor_lat: Mapped[float] = mapped_column(Float, nullable=False)
    anchor_lon: Mapped[float] = mapped_column(Float, nullable=False)
    altitude_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    heading_deg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pitch_deg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    roll_deg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    scale_m: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
