"""ORM model: what visitors say about a place, one row per POI."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime
from app.models.geo_catalog_entities import JSON_DOC


class PlaceInsight(Base):
    __tablename__ = "place_insights"

    poi_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(128), unique=True)
    area: Mapped[str] = mapped_column(String(120))
    roles: Mapped[list[str]] = mapped_column(JSON_DOC, default=list)
    labels: Mapped[dict[str, str]] = mapped_column(JSON_DOC, default=dict)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    tips: Mapped[list[str]] = mapped_column(JSON_DOC, default=list)
    cautions: Mapped[list[str]] = mapped_column(JSON_DOC, default=list)
    people_count: Mapped[int] = mapped_column(Integer)
    latest_month: Mapped[str | None] = mapped_column(String(7), nullable=True)
    keywords: Mapped[list[str]] = mapped_column(JSON_DOC, default=list)  # dishes and things to do, for matching a named wish
    outdoor: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    photos: Mapped[list[dict]] = mapped_column(JSON_DOC, default=list, server_default="[]")  # scripts/import_place_photos.py; best one first
    reference: Mapped[dict] = mapped_column(JSON_DOC, default=dict, server_default="{}")  # scripts/import_place_references.py; {about, links}
    position: Mapped[dict] = mapped_column(JSON_DOC, default=dict)
    diet_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # POI columns as last written by the import; one that is absent or differs now belongs to an admin and is left alone.
    poi_values: Mapped[dict] = mapped_column(JSON_DOC, default=dict)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime())
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # True while the import owns the POI it created: it may update, archive and reopen it.
    created_poi: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )


class CuratedItinerary(Base):
    """A day somebody wrote by hand. `data` names its places by the key of their insight."""

    __tablename__ = "curated_itineraries"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON_DOC)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime())
    active: Mapped[bool] = mapped_column(Boolean, default=True)
