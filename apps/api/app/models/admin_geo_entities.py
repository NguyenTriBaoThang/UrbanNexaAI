"""M1 Hybrid GeoAI entities: versioned administrative units, boundaries, validation queue, and merge history."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.spatial import MultiPolygonGeometry
from app.db.types import UTCDateTime


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


_JSON_DOCUMENT = JSON().with_variant(JSONB(), "postgresql")


class M1AdministrativeUnit(Base):
    """Versioned administrative unit catalog (M1-33).

    Supports current 2-tier (province -> ward) without forcing a district row,
    while preserving historical 3-tier district units (`is_historical=True`).
    Codes are stored strictly as text so leading zeros remain intact.
    """

    __tablename__ = "m1_administrative_units"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_m1_admin_units_code_version"),
        CheckConstraint("level IN ('province', 'district', 'ward')", name="ck_m1_admin_units_level"),
        CheckConstraint("status IN ('active', 'historical', 'draft', 'archived')", name="ck_m1_admin_units_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    code: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    level: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("m1_administrative_units.id", ondelete="SET NULL"), nullable=True, index=True
    )
    version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    is_historical: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", server_default="active", nullable=False)
    valid_from: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    source_name: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    source_uri: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    parent: Mapped["M1AdministrativeUnit | None"] = relationship(remote_side=[id], back_populates="children")
    children: Mapped[list["M1AdministrativeUnit"]] = relationship(back_populates="parent")
    boundaries: Mapped[list["M1AdministrativeBoundary"]] = relationship(back_populates="unit", cascade="all, delete-orphan")


class BoundaryManifest(Base):
    """Source manifest and validation summary for a versioned boundary dataset (M1-34)."""

    __tablename__ = "boundary_manifests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'validated', 'published', 'archived', 'rolled_back')",
            name="ck_boundary_manifests_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    version: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    source_name: Mapped[str] = mapped_column(String(180), nullable=False)
    source_uri: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    license: Mapped[str | None] = mapped_column(String(120), nullable=True)
    crs: Mapped[str] = mapped_column(String(32), default="EPSG:4326", server_default="EPSG:4326", nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", server_default="draft", nullable=False)
    summary: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    valid_from: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    published_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class M1AdministrativeBoundary(Base):
    """Versioned polygon geometry for an administrative unit (M1-34).

    Invalid geometries are never silently repaired (`buffer(0)`/`ST_MakeValid`);
    they remain `geom=None` with `validation_status='invalid'` and are queued for review.
    """

    __tablename__ = "m1_administrative_boundaries"
    __table_args__ = (
        UniqueConstraint("unit_id", "version", name="uq_m1_admin_boundaries_unit_version"),
        CheckConstraint("validation_status IN ('valid', 'invalid', 'pending_review')", name="ck_m1_admin_boundaries_val_status"),
        Index("ix_m1_administrative_boundaries_geom", "geom", postgresql_using="gist"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    unit_id: Mapped[str] = mapped_column(ForeignKey("m1_administrative_units.id", ondelete="CASCADE"), index=True, nullable=False)
    manifest_id: Mapped[str | None] = mapped_column(
        ForeignKey("boundary_manifests.id", ondelete="SET NULL"), nullable=True, index=True
    )
    version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    crs: Mapped[str] = mapped_column(String(32), default="EPSG:4326", server_default="EPSG:4326", nullable=False)
    srid: Mapped[int] = mapped_column(Integer, default=4326, server_default="4326", nullable=False)
    geom: Mapped[object | None] = mapped_column(MultiPolygonGeometry(), nullable=True)
    raw_geojson: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    bbox: Mapped[list[float]] = mapped_column(_JSON_DOCUMENT, default=list, nullable=False)
    area_sqkm: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_valid_geom: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    validation_status: Mapped[str] = mapped_column(
        String(24), default="valid", server_default="valid", nullable=False
    )
    source_name: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    source_uri: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    valid_from: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    unit: Mapped[M1AdministrativeUnit] = relationship(back_populates="boundaries")


class BoundaryValidationIssue(Base):
    """Queue of geometry validation defects, overlaps, and gaps (M1-34)."""

    __tablename__ = "boundary_validation_issues"
    __table_args__ = (
        CheckConstraint(
            "issue_type IN ('invalid_geometry', 'self_intersection', 'overlap', 'gap', 'crs_mismatch', 'empty_geometry')",
            name="ck_boundary_validation_issue_type",
        ),
        CheckConstraint("severity IN ('error', 'warning')", name="ck_boundary_validation_severity"),
        CheckConstraint("status IN ('open', 'resolved', 'ignored')", name="ck_boundary_validation_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    manifest_id: Mapped[str | None] = mapped_column(
        ForeignKey("boundary_manifests.id", ondelete="SET NULL"), nullable=True, index=True
    )
    boundary_id: Mapped[str | None] = mapped_column(
        ForeignKey("m1_administrative_boundaries.id", ondelete="SET NULL"), nullable=True, index=True
    )
    unit_id: Mapped[str | None] = mapped_column(ForeignKey("m1_administrative_units.id", ondelete="SET NULL"), nullable=True)
    related_unit_id: Mapped[str | None] = mapped_column(
        ForeignKey("m1_administrative_units.id", ondelete="SET NULL"), nullable=True
    )
    issue_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="error", server_default="error", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", server_default="open", index=True, nullable=False)
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class AdministrativeUnitHistory(Base):
    """Many-to-many lineage mapping across administrative merges and splits (M1-35)."""

    __tablename__ = "administrative_unit_history"
    __table_args__ = (
        UniqueConstraint("old_unit_id", "new_unit_id", "old_version", "new_version", name="uq_admin_unit_history_edge"),
        CheckConstraint(
            "transition_type IN ('merge', 'split', 'rename', 'boundary_adjust', 'abolish')",
            name="ck_admin_unit_history_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    old_unit_id: Mapped[str] = mapped_column(ForeignKey("m1_administrative_units.id", ondelete="CASCADE"), index=True, nullable=False)
    new_unit_id: Mapped[str] = mapped_column(ForeignKey("m1_administrative_units.id", ondelete="CASCADE"), index=True, nullable=False)
    transition_type: Mapped[str] = mapped_column(String(24), nullable=False)
    old_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    new_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    effective_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    share_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    legal_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class POIAdminSnapshot(Base):
    """Per-version administrative unit & address snapshot preserving immutable POI IDs (M1-35)."""

    __tablename__ = "poi_admin_snapshots"
    __table_args__ = (
        UniqueConstraint("poi_id", "boundary_version", name="uq_poi_admin_snapshot_version"),
        CheckConstraint(
            "assignment_status IN ('assigned', 'ambiguous', 'outside', 'unassigned')",
            name="ck_poi_admin_snapshot_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    poi_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    admin_unit_id: Mapped[str | None] = mapped_column(
        ForeignKey("m1_administrative_units.id", ondelete="SET NULL"), nullable=True, index=True
    )
    admin_unit_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    admin_unit_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    parent_unit_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    address_snapshot: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    assignment_status: Mapped[str] = mapped_column(
        String(24), default="unassigned", server_default="unassigned", nullable=False
    )
    assignment_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    candidate_units: Mapped[list[dict]] = mapped_column(_JSON_DOCUMENT, default=list, nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class M1AdminH3Lookup(Base):
    """Many-to-many H3 cell <-> administrative unit lookup with core/border classification (M1-38, M1-39)."""

    __tablename__ = "m1_admin_h3_lookup"
    __table_args__ = (
        UniqueConstraint("cell", "res", "unit_id", "boundary_version", name="uq_m1_admin_h3_lookup_cell_unit_ver"),
        CheckConstraint("intersection_type IN ('core', 'border')", name="ck_m1_admin_h3_lookup_type"),
        CheckConstraint("overlap_ratio > 0.0 AND overlap_ratio <= 1.000001", name="ck_m1_admin_h3_lookup_overlap_ratio"),
        Index("ix_m1_admin_h3_lookup_ver_res_cell", "boundary_version", "res", "cell"),
        Index("ix_m1_admin_h3_lookup_ver_unit_res", "boundary_version", "unit_id", "res"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    cell: Mapped[str] = mapped_column(String(15), index=True, nullable=False)
    res: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    unit_id: Mapped[str] = mapped_column(ForeignKey("m1_administrative_units.id", ondelete="CASCADE"), index=True, nullable=False)
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    intersection_type: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    overlap_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    cell_geom: Mapped[object | None] = mapped_column(MultiPolygonGeometry(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class IndexRebuildJob(Base):
    """Versioned spatial index & POI assignment rebuild audit record (M1-40)."""

    __tablename__ = "index_rebuild_jobs"
    __table_args__ = (
        CheckConstraint("scope IN ('full', 'lookup_only', 'poi_only', 'rollback')", name="ck_index_rebuild_scope"),
        CheckConstraint("status IN ('completed', 'failed', 'rolled_back')", name="ck_index_rebuild_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    resolutions: Mapped[list[int]] = mapped_column(_JSON_DOCUMENT, default=list, nullable=False)
    scope: Mapped[str] = mapped_column(String(24), default="full", server_default="full", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="completed", server_default="completed", nullable=False)
    lookup_rows_written: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    pois_processed: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    pois_assigned: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    pois_ambiguous: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    pois_outside: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    triggered_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    details: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class POIDuplicateCandidate(Base):
    """Cross-border duplicate candidate pair with multi-signal score and human review queue (M1-44..46)."""

    __tablename__ = "poi_duplicate_candidates"
    __table_args__ = (
        UniqueConstraint("poi_a_id", "poi_b_id", name="uq_poi_dup_pair"),
        CheckConstraint("poi_a_id < poi_b_id", name="ck_poi_dup_canonical_order"),
        CheckConstraint(
            "classification IN ('likely_duplicate', 'needs_review', 'same_building', 'different_branch', 'distinct')",
            name="ck_poi_dup_classification",
        ),
        CheckConstraint("status IN ('open', 'merged', 'split_distinct', 'dismissed')", name="ck_poi_dup_status"),
        Index("ix_poi_dup_status_score", "status", "score"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    poi_a_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    poi_b_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    distance_m: Mapped[float] = mapped_column(Float, nullable=False)
    score: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    classification: Mapped[str] = mapped_column(String(32), default="needs_review", server_default="needs_review", nullable=False)
    reasons: Mapped[list[str]] = mapped_column(_JSON_DOCUMENT, default=list, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    threshold_version: Mapped[str] = mapped_column(String(32), default="dedup-v1", server_default="dedup-v1", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", server_default="open", index=True, nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class POIRedirect(Base):
    """Canonical redirect preserving bookings, itineraries, and old POI links after merge (M1-46)."""

    __tablename__ = "poi_redirects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    source_poi_id: Mapped[str] = mapped_column(
        ForeignKey("pois.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    target_poi_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    duplicate_candidate_id: Mapped[str | None] = mapped_column(
        ForeignKey("poi_duplicate_candidates.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    merged_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    relinked_counts: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class MapWorkPackage(Base):
    """MapOps spatial work package over H3 cells or cell-unit intersections (M1-51)."""

    __tablename__ = "map_work_packages"
    __table_args__ = (
        CheckConstraint(
            "scope_type IN ('cell_cluster', 'cell_unit_intersection')",
            name="ck_map_pkg_scope_type",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'in_review', 'disputed', 'completed', 'cancelled')",
            name="ck_map_pkg_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_id: Mapped[str | None] = mapped_column(
        ForeignKey("m1_administrative_units.id", ondelete="SET NULL"), nullable=True, index=True
    )
    cell_ids: Mapped[list[str]] = mapped_column(_JSON_DOCUMENT, default=list, nullable=False)
    owner_team: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="open", server_default="open", index=True, nullable=False)
    dispute_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reassignment_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class MapWorkPackageScopeLock(Base):
    """Active exclusive scope locks preventing two teams from claiming overlapping open scopes (M1-51)."""

    __tablename__ = "map_work_package_locks"
    __table_args__ = (
        UniqueConstraint("boundary_version", "cell", "unit_scope", name="uq_map_pkg_lock_scope"),
        Index("ix_map_pkg_lock_ver_cell", "boundary_version", "cell"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    package_id: Mapped[str] = mapped_column(
        ForeignKey("map_work_packages.id", ondelete="CASCADE"), index=True, nullable=False
    )
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    cell: Mapped[str] = mapped_column(String(15), index=True, nullable=False)
    unit_scope: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class MapWorkPackageEvent(Base):
    """Immutable audit log of assignments, reassignments, border disputes, and completion (M1-51, M1-52)."""

    __tablename__ = "map_work_package_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('created', 'reassigned', 'dispute_opened', 'dispute_resolved', "
            "'status_changed', 'staging_imported', 'completed', 'cancelled')",
            name="ck_map_pkg_event_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    package_id: Mapped[str] = mapped_column(
        ForeignKey("map_work_packages.id", ondelete="CASCADE"), index=True, nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    from_owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    to_owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    details: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class MapStagingRow(Base):
    """Staged CSV/GeoJSON POI row tied to a MapOps work package with before/after diff (M1-52)."""

    __tablename__ = "map_staging_rows"
    __table_args__ = (
        UniqueConstraint("package_id", "external_key", name="uq_map_staging_pkg_ext_key"),
        CheckConstraint(
            "import_format IN ('csv', 'geojson', 'json')",
            name="ck_map_staging_format",
        ),
        CheckConstraint(
            "status IN ('pending_review', 'approved_new', 'approved_update', "
            "'rejected', 'invalid', 'accepted_into_catalog')",
            name="ck_map_staging_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    package_id: Mapped[str] = mapped_column(
        ForeignKey("map_work_packages.id", ondelete="CASCADE"), index=True, nullable=False
    )
    import_format: Mapped[str] = mapped_column(String(16), nullable=False)
    source_name: Mapped[str] = mapped_column(String(180), nullable=False)
    batch_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    external_key: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    normalized_fields: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    h3_r9: Mapped[str | None] = mapped_column(String(15), nullable=True, index=True)
    in_package_scope: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    matched_poi_id: Mapped[str | None] = mapped_column(
        ForeignKey("pois.id", ondelete="SET NULL"), nullable=True, index=True
    )
    diff_summary: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    validation_errors: Mapped[list[str]] = mapped_column(_JSON_DOCUMENT, default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending_review", server_default="pending_review", index=True, nullable=False
    )
    target_poi_id: Mapped[str | None] = mapped_column(
        ForeignKey("pois.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class POIQualitySnapshot(Base):
    """Versioned POI quality breakdown snapshot (M1-53)."""

    __tablename__ = "poi_quality_snapshots"
    __table_args__ = (
        UniqueConstraint("poi_id", "formula_version", "boundary_version", name="uq_poi_quality_ver"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    poi_id: Mapped[str] = mapped_column(ForeignKey("pois.id", ondelete="CASCADE"), index=True, nullable=False)
    formula_version: Mapped[str] = mapped_column(String(32), default="poi-q-v1", server_default="poi-q-v1", nullable=False)
    boundary_version: Mapped[str] = mapped_column(String(64), default="none", server_default="none", index=True, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    normalized_score: Mapped[float] = mapped_column(Float, nullable=False)
    eligible_for_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    counted_as_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    components: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    missing_requirements: Mapped[list[str]] = mapped_column(_JSON_DOCUMENT, default=list, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class H3CellEligibilityOverride(Base):
    """Explicit denominator inclusion/exclusion rules per H3 R9 cell with documented reason (M1-54)."""

    __tablename__ = "h3_cell_eligibility_overrides"
    __table_args__ = (
        UniqueConstraint("boundary_version", "cell", "unit_scope", name="uq_h3_elig_ver_cell_unit"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    cell: Mapped[str] = mapped_column(String(15), index=True, nullable=False)
    unit_scope: Mapped[str] = mapped_column(String(36), default="*", server_default="*", nullable=False)
    is_eligible: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    exclusion_reason: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class KPIPeriod(Base):
    """Closed or draft MapOps KPI measurement period tied strictly to a boundary_version (M1-55)."""

    __tablename__ = "kpi_periods"
    __table_args__ = (
        UniqueConstraint("period_key", "boundary_version", name="uq_kpi_period_key_ver"),
        CheckConstraint("status IN ('draft', 'closed')", name="ck_kpi_period_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    period_key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    boundary_version: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    formula_version: Mapped[str] = mapped_column(String(32), default="kpi-v1", server_default="kpi-v1", nullable=False)
    new_cell_weight: Mapped[float] = mapped_column(Float, default=2.0, server_default="2.0", nullable=False)
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", server_default="draft", index=True, nullable=False)
    closed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    summary: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class KPILeaderboardEntry(Base):
    """Per-actor/team KPI score row with full component explanation (M1-55)."""

    __tablename__ = "kpi_leaderboard_entries"
    __table_args__ = (
        UniqueConstraint("period_id", "actor_key", name="uq_kpi_entry_period_actor"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    period_id: Mapped[str] = mapped_column(
        ForeignKey("kpi_periods.id", ondelete="CASCADE"), index=True, nullable=False
    )
    actor_key: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    valid_poi_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    new_covered_cell_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    poi_points: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cell_points: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    manual_adjustment: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_points: Mapped[float] = mapped_column(Float, default=0.0, index=True, nullable=False)
    explanation: Mapped[dict] = mapped_column(_JSON_DOCUMENT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class KPIRewardClaim(Base):
    """Deduplication ledger preventing the same POI ID or H3 R9 cell from being rewarded twice (M1-55)."""

    __tablename__ = "kpi_reward_claims"
    __table_args__ = (
        UniqueConstraint("claim_type", "entity_key", name="uq_kpi_single_reward_claim"),
        CheckConstraint("claim_type IN ('poi', 'h3_r9')", name="ck_kpi_claim_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    claim_type: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    period_id: Mapped[str] = mapped_column(
        ForeignKey("kpi_periods.id", ondelete="CASCADE"), index=True, nullable=False
    )
    boundary_version: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False)
    points_awarded: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)


class KPIAdjustmentLog(Base):
    """Immutable audit log of KPI manual adjustments or recalculation notes (M1-55)."""

    __tablename__ = "kpi_adjustment_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    period_id: Mapped[str] = mapped_column(
        ForeignKey("kpi_periods.id", ondelete="CASCADE"), index=True, nullable=False
    )
    entry_id: Mapped[str] = mapped_column(
        ForeignKey("kpi_leaderboard_entries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    delta_points: Mapped[float] = mapped_column(Float, nullable=False)
    previous_total: Mapped[float] = mapped_column(Float, nullable=False)
    new_total: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_utcnow, nullable=False)
