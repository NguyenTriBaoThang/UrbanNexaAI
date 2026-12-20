"""Work Package M1 & M1-Supplement ORM models: GeoAI POI Catalog, H3 & Hybrid Administrative Boundaries."""

from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.spatial import MultiPolygonGeometry
from app.db.types import UTCDateTime

JSON_DOC = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AdministrativeUnit(Base):
    """M1-33: Hierarchical administrative units preserving leading-zero string codes."""

    __tablename__ = "administrative_units"
    __table_args__ = (
        UniqueConstraint("code", "valid_from", name="uq_admin_units_code_valid_from"),
        CheckConstraint("level IN ('province', 'district', 'ward')", name="ck_admin_units_level"),
        CheckConstraint("status IN ('active', 'historical', 'merged')", name="ck_admin_units_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    code: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(180), index=True, default="", nullable=False)
    level: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("administrative_units.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(24), default="active", server_default="active", nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_name: Mapped[str] = mapped_column(String(160), default="vn_admin_pilot", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class AdministrativeBoundary(Base):
    """M1-10 & M1-34: Versioned administrative polygons (SRID 4326) with geometry validation state."""

    __tablename__ = "administrative_boundaries"
    __table_args__ = (
        UniqueConstraint("admin_unit_id", "boundary_version", name="uq_admin_boundary_unit_version"),
        CheckConstraint(
            "validation_status IN ('valid', 'quarantined_invalid', 'overlap_warning')",
            name="ck_admin_boundaries_validation_status",
        ),
        Index("ix_admin_boundaries_geom", "geom", postgresql_using="gist"),
        Index("ix_admin_boundaries_version_active", "boundary_version", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    admin_unit_id: Mapped[str] = mapped_column(
        ForeignKey("administrative_units.id", ondelete="CASCADE"), index=True, nullable=False
    )
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    geom: Mapped[object] = mapped_column(MultiPolygonGeometry(), nullable=False)
    geojson: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    bbox_min_lat: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_min_lon: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_max_lat: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_max_lon: Mapped[float] = mapped_column(Float, nullable=False)
    crs: Mapped[str] = mapped_column(String(24), default="EPSG:4326", server_default="EPSG:4326", nullable=False)
    source_name: Mapped[str] = mapped_column(String(160), default="osm_odbl_pilot", nullable=False)
    license: Mapped[str] = mapped_column(String(120), default="ODbL-1.0", nullable=False)
    validation_status: Mapped[str] = mapped_column(
        String(32), default="valid", server_default="valid", nullable=False
    )
    validation_errors: Mapped[list[str]] = mapped_column(JSON_DOC, default=list, nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    published_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class AdministrativeUnitMapping(Base):
    """M1-35: Many-to-many historical ward merger / split crosswalk across boundary versions."""

    __tablename__ = "administrative_unit_mappings"
    __table_args__ = (
        UniqueConstraint(
            "old_unit_id", "new_unit_id", "mapping_version", name="uq_admin_unit_mappings_pair_version"
        ),
        CheckConstraint(
            "relation_type IN ('merged_into', 'split_from', 'renamed', 'unchanged')",
            name="ck_admin_unit_mappings_relation",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    old_unit_id: Mapped[str] = mapped_column(
        ForeignKey("administrative_units.id", ondelete="CASCADE"), index=True, nullable=False
    )
    new_unit_id: Mapped[str] = mapped_column(
        ForeignKey("administrative_units.id", ondelete="CASCADE"), index=True, nullable=False
    )
    mapping_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    relation_type: Mapped[str] = mapped_column(String(24), nullable=False)
    overlap_ratio: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class AdminH3Lookup(Base):
    """M1-38 & M1-39: Versioned H3 <-> Administrative Unit lookup supporting multi-ward border cells."""

    __tablename__ = "admin_h3_lookup"
    __table_args__ = (
        UniqueConstraint(
            "h3_cell", "resolution", "admin_unit_id", "boundary_version", name="uq_admin_h3_lookup_cell_unit_ver"
        ),
        CheckConstraint("relation_type IN ('core', 'border')", name="ck_admin_h3_lookup_relation"),
        CheckConstraint("resolution BETWEEN 7 AND 11", name="ck_admin_h3_lookup_resolution"),
        CheckConstraint("overlap_ratio > 0 AND overlap_ratio <= 1.0001", name="ck_admin_h3_lookup_overlap"),
        Index("ix_admin_h3_lookup_unit_ver_res", "boundary_version", "admin_unit_id", "resolution", "relation_type"),
        Index("ix_admin_h3_lookup_cell_ver", "h3_cell", "boundary_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    h3_cell: Mapped[str] = mapped_column(String(24), nullable=False)
    resolution: Mapped[int] = mapped_column(Integer, nullable=False)
    admin_unit_id: Mapped[str] = mapped_column(
        ForeignKey("administrative_units.id", ondelete="CASCADE"), nullable=False
    )
    boundary_version: Mapped[str] = mapped_column(String(64), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(16), nullable=False)
    overlap_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    eligible_for_coverage: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    exclusion_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class POIFootprintLink(Base):
    """M1-02: Many-to-many link allowing multiple POIs to share a single building footprint."""

    __tablename__ = "poi_footprint_links"
    __table_args__ = (UniqueConstraint("poi_id", "footprint_id", name="uq_poi_footprint_links_pair"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    poi_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    footprint_id: Mapped[str] = mapped_column(
        ForeignKey("poi_footprints.id", ondelete="CASCADE"), index=True, nullable=False
    )
    relation_role: Mapped[str] = mapped_column(String(32), default="tenant", server_default="tenant", nullable=False)
    floor_label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class POIAlias(Base):
    """M1-01, M1-05, M1-23, M1-46: Legacy ID crosswalk, source IDs, name aliases, and merged POI redirects."""

    __tablename__ = "poi_aliases"
    __table_args__ = (
        UniqueConstraint("alias_type", "alias_value", name="uq_poi_aliases_type_value"),
        CheckConstraint(
            "alias_type IN ('name_alias', 'legacy_id', 'trip_place_id', 'merged_redirect', 'source_id')",
            name="ck_poi_aliases_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    poi_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    alias_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    alias_value: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    source_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class POIVersion(Base):
    """M1-01, M1-20, M1-21, M1-23: Immutable POI draft/published/rolled-back version snapshots."""

    __tablename__ = "poi_versions"
    __table_args__ = (
        UniqueConstraint("poi_id", "version_number", name="uq_poi_versions_poi_ver"),
        CheckConstraint(
            "status IN ('draft', 'pending_review', 'published', 'archived', 'rolled_back', 'rejected')",
            name="ck_poi_versions_status",
        ),
        Index("ix_poi_versions_poi_status", "poi_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    poi_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    diff_from_prev: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    catalog_version: Mapped[str] = mapped_column(String(64), default="v1", nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class CatalogOutboxEvent(Base):
    """M1-21, M1-22, M1-63: Transactional domain event outbox with idempotent processing."""

    __tablename__ = "catalog_outbox_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_catalog_outbox_idempotency"),
        CheckConstraint(
            "event_type IN ('PoiPublished', 'EntranceChanged', 'SlotChanged', 'BoundaryVersionUpdated', 'PoiMerged')",
            name="ck_catalog_outbox_event_type",
        ),
        CheckConstraint("status IN ('pending', 'processed', 'failed')", name="ck_catalog_outbox_status"),
        Index("ix_catalog_outbox_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(32), default="poi", nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    catalog_version: Mapped[str] = mapped_column(String(64), nullable=False)
    boundary_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    old_h3_r9: Mapped[str | None] = mapped_column(String(24), nullable=True)
    new_h3_r9: Mapped[str | None] = mapped_column(String(24), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(140), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", server_default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class DuplicateCandidate(Base):
    """M1-44..46: Cross-border duplicate candidate pairs with weighted similarity breakdown and review decision."""

    __tablename__ = "duplicate_candidates"
    __table_args__ = (
        UniqueConstraint("poi_a_id", "poi_b_id", name="uq_duplicate_candidates_pair"),
        CheckConstraint("poi_a_id < poi_b_id", name="ck_duplicate_candidates_canonical_order"),
        CheckConstraint(
            "classification IN ('likely_duplicate', 'same_building_distinct', 'distinct_branch', 'uncertain')",
            name="ck_duplicate_candidates_classification",
        ),
        CheckConstraint(
            "status IN ('pending', 'merged', 'kept_separate', 'split')",
            name="ck_duplicate_candidates_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    poi_a_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    poi_b_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    distance_m: Mapped[float] = mapped_column(Float, nullable=False)
    cross_border: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="pending", server_default="pending", index=True, nullable=False
    )
    canonical_poi_id: Mapped[str | None] = mapped_column(
        ForeignKey("pois.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class MapOpsTask(Base):
    """M1-15, M1-16, M1-51: Territory/H3 cell cluster or POI review work package with conflict control."""

    __tablename__ = "mapops_tasks"
    __table_args__ = (
        CheckConstraint(
            "scope_type IN ('h3_cluster', 'cell_unit_intersection', 'poi_record')",
            name="ck_mapops_tasks_scope_type",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'in_review', 'completed', 'cancelled')",
            name="ck_mapops_tasks_status",
        ),
        Index("ix_mapops_tasks_status_priority", "status", "priority"),
        Index("ix_mapops_tasks_scope_key_status", "scope_key", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(160), nullable=False)
    h3_cells: Mapped[list[str]] = mapped_column(JSON_DOC, default=list, nullable=False)
    admin_unit_id: Mapped[str | None] = mapped_column(
        ForeignKey("administrative_units.id", ondelete="SET NULL"), nullable=True, index=True
    )
    poi_id: Mapped[str | None] = mapped_column(ForeignKey("pois.id", ondelete="SET NULL"), nullable=True, index=True)
    boundary_version: Mapped[str] = mapped_column(String(64), default="hcmc-pilot-2026.1", nullable=False)
    border_rule: Mapped[str] = mapped_column(
        String(40), default="dominant_overlap", server_default="dominant_overlap", nullable=False
    )
    missing_fields_focus: Mapped[list[str]] = mapped_column(JSON_DOC, default=list, nullable=False)
    assignee_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reviewer_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    priority: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    priority_breakdown: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", server_default="open", nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    audit_trail: Mapped[list[dict]] = mapped_column(JSON_DOC, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class MapOpsKpiSnapshot(Base):
    """M1-55: Locked-period KPI measurement snapshot preventing double counting of POIs or covered R9 cells."""

    __tablename__ = "mapops_kpi_snapshots"
    __table_args__ = (
        UniqueConstraint("period_key", "actor_id", "boundary_version", name="uq_mapops_kpi_period_actor_ver"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    period_key: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    admin_unit_id: Mapped[str | None] = mapped_column(
        ForeignKey("administrative_units.id", ondelete="SET NULL"), nullable=True
    )
    boundary_version: Mapped[str] = mapped_column(String(64), nullable=False)
    catalog_version: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_pois_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    new_covered_cells_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    kpi_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    formula_config: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    explanation: Mapped[dict] = mapped_column(JSON_DOC, default=dict, nullable=False)
    locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
