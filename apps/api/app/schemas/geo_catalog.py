"""Pydantic v2 contracts for (GeoAI Catalog, H3, Boundaries & MapOps)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class HoursWindowSchema(BaseModel):
    open: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    close: str = Field(..., pattern=r"^\d{2}:\d{2}$")


class StructuredHoursSchema(BaseModel):
    timezone: str = "Asia/Ho_Chi_Minh"
    temporarily_closed: bool = False
    closure_reason: str | None = None
    days: dict[str, list[HoursWindowSchema]] = Field(default_factory=dict)
    holiday_overrides: dict[str, list[HoursWindowSchema]] = Field(default_factory=dict)
    notes: str | None = None


class EntranceInput(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    access_type: Literal["main", "pedestrian", "dropoff", "wheelchair", "ticket_gate"] = "main"
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    allowed_modes: list[str] = Field(default_factory=lambda: ["walk", "motorbike", "car"])
    opening_hours: dict = Field(default_factory=dict)
    priority: int = Field(default=1, ge=1, le=100)
    wheelchair_accessible: bool = False
    is_primary: bool = True
    active: bool = True


class EntranceUpdateInput(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    access_type: Literal["main", "pedestrian", "dropoff", "wheelchair", "ticket_gate"] | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    allowed_modes: list[str] | None = None
    opening_hours: dict | None = None
    priority: int | None = Field(default=None, ge=1, le=100)
    wheelchair_accessible: bool | None = None
    is_primary: bool | None = None
    active: bool | None = None


class EntranceView(BaseModel):
    id: str
    poi_id: str
    label: str
    access_type: str
    latitude: float
    longitude: float
    allowed_modes: list[str]
    opening_hours: dict
    priority: int
    wheelchair_accessible: bool
    is_primary: bool
    active: bool


class FootprintInput(BaseModel):
    poi_id: str
    geojson: dict
    height_m: float | None = Field(default=None, ge=0.0, le=1000.0)
    levels: int | None = Field(default=None, ge=1, le=200)
    glb_model_id: str | None = None
    source_ref: str | None = None


class FootprintLinkInput(BaseModel):
    poi_id: str
    relation_role: str = Field(default="tenant", max_length=32)
    floor_label: str | None = Field(default=None, max_length=40)


class CatalogPOIItem(BaseModel):
    id: str
    resolved_from_alias: str | None = None
    stable_key: str | None = None
    name: str
    aliases: list[str] = Field(default_factory=list)
    category: str
    latitude: float
    longitude: float
    address: str
    district: str | None = None
    admin_unit_id: str | None = None
    ward_code: str | None = None
    boundary_version: str | None = None
    boundary_ambiguous: bool = False
    h3_r9: str | None = None
    h3_r8: str | None = None
    tags: list[str] = Field(default_factory=list)
    catalog_status: str = "published"
    verification_status: str
    evidence_state: str = "missing_evidence"
    published_version: int = 1
    data_revision: int = 1
    data_version: str = "v1"
    opening_hours: str | None = None
    open_state: Literal["open", "closed", "temporarily_closed", "unknown"] = "unknown"
    visit_mode: Literal["FREE_VISIT", "BOOKED_SLOT", "HYBRID"] = "FREE_VISIT"
    min_price_vnd: int | None = None
    quality_score: float | None = None
    quality_version: str | None = None
    distance_m: float | None = None
    source_attribution: str | None = None
    source_url: str | None = None
    entrances: list[EntranceView] = Field(default_factory=list)
    updated_at: datetime | None = None


class CatalogSearchResponse(BaseModel):
    items: list[CatalogPOIItem]
    total: int
    page: int
    page_size: int
    query_strategy: str
    catalog_version: str
    boundary_version: str | None = None
    evaluated_at: datetime


class CorridorSearchRequest(BaseModel):
    coordinates: list[tuple[float, float]] = Field(..., min_length=2)
    buffer_m: float = Field(default=250.0, gt=0.0, le=5000.0)
    mandatory_poi_ids: list[str] = Field(default_factory=list)
    category: str | None = None
    open_at: datetime | None = None
    party_size: int | None = Field(default=None, ge=1, le=200)
    max_budget_vnd: int | None = Field(default=None, ge=0)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)


class H3CellUnitRef(BaseModel):
    admin_unit_id: str
    code: str
    name: str
    relation_type: Literal["core", "border"]
    overlap_ratio: float


class H3CellSummary(BaseModel):
    h3_cell: str
    resolution: int
    parent_r8: str | None = None
    center_lat: float
    center_lon: float
    boundary_geojson: dict
    relation_type: Literal["core", "border", "unindexed"] = "unindexed"
    admin_units: list[H3CellUnitRef] = Field(default_factory=list)
    published_poi_count: int = 0
    verified_poi_count: int = 0
    open_at_count: int | None = None
    capacity_ok_count: int | None = None
    missing_hours_count: int = 0
    missing_entrance_count: int = 0
    avg_quality_score: float | None = None


class H3CellsResponse(BaseModel):
    cells: list[H3CellSummary]
    resolution: int
    total_unique_pois: int
    catalog_version: str
    boundary_version: str | None = None
    evaluated_at: datetime


class H3CellDetailResponse(BaseModel):
    cell: H3CellSummary
    pois: list[CatalogPOIItem]
    catalog_version: str
    boundary_version: str | None = None
    evaluated_at: datetime


class AdministrativeUnitView(BaseModel):
    id: str
    code: str
    name: str
    level: str
    parent_id: str | None = None
    status: str
    valid_from: date | None = None
    valid_to: date | None = None
    source_name: str
    has_active_boundary: bool = False
    active_boundary_version: str | None = None


class BoundaryImportUnitItem(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=180)
    level: Literal["province", "district", "ward"] = "ward"
    parent_code: str | None = None
    status: Literal["active", "historical", "merged"] = "active"
    valid_from: date | None = None
    valid_to: date | None = None
    geojson: dict


class BoundaryImportRequest(BaseModel):
    boundary_version: str = Field(..., min_length=2, max_length=64)
    source_name: str = Field(default="vn_admin_import", max_length=160)
    license: str = Field(default="ODbL-1.0", max_length=120)
    activate: bool = True
    units: list[BoundaryImportUnitItem] = Field(..., min_length=1)


class HistoricalMappingItem(BaseModel):
    old_code: str
    new_code: str
    relation_type: Literal["merged_into", "split_from", "renamed", "unchanged"] = "merged_into"
    overlap_ratio: float = Field(default=1.0, gt=0.0, le=1.0)
    notes: str = ""


class HistoricalRemapRequest(BaseModel):
    mapping_version: str = Field(..., min_length=2, max_length=64)
    target_boundary_version: str = Field(..., min_length=2, max_length=64)
    mappings: list[HistoricalMappingItem] = Field(default_factory=list)


class H3CatalogPoint(BaseModel):
    """Coordinates and editor fields, without personal contact tags or operating data."""

    id: str
    name: str
    lat: float
    lon: float
    category: str
    address: str | None
    hours: str | None
    status: str
    verification: str
    revision: int
    internal_cell: str | None
    source_url: str | None


class POIDraftCreateOrEditRequest(BaseModel):
    poi_id: str | None = None
    expected_revision: int | None = None
    name: str = Field(..., min_length=1, max_length=180)
    aliases: list[str] = Field(default_factory=list)
    category: str = Field(..., min_length=1, max_length=40)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    address: str = Field(default="", max_length=300)
    description: str = ""
    opening_hours: str | None = Field(default=None, max_length=200)
    structured_hours: dict | None = None
    ticket_info: str | None = Field(default=None, max_length=200)
    tags: list[str] = Field(default_factory=list)
    source_url: str | None = Field(default=None, max_length=1000)
    source_attribution: str | None = None
    entrances: list[EntranceInput] | None = None
    reason: str = Field(default="Admin draft edit", max_length=500)


class POIPublishRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)
    version_number: int | None = None
    verification_status: Literal["verified", "unverified", "simulated", "pending_review"] | None = None
    reason: str = Field(default="Approved for catalog release", min_length=2, max_length=500)


class POIRollbackRequest(BaseModel):
    target_version_number: int = Field(..., ge=1)
    expected_revision: int = Field(..., ge=1)
    reason: str = Field(..., min_length=3, max_length=500)


class ProviderProposalRequest(BaseModel):
    poi_id: str
    proposed_changes: dict
    source_uri: str = Field(..., min_length=5, max_length=1000)
    source_label: str = Field(default="Partner field submission", max_length=180)
    license: str = Field(default="partner-supplied", max_length=120)
    fields_covered: list[str] = Field(default_factory=list)
    reason: str = Field(default="Partner update proposal", max_length=500)


class StagingImportRecord(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=180)
    category: str = Field(default="attraction", max_length=80)
    latitude: float | None = None
    longitude: float | None = None
    address: str = ""
    opening_hours: str | None = None
    structured_hours: dict | None = None
    price_vnd: int | None = None
    tags: list[str] = Field(default_factory=list)
    source_url: str | None = None
    license: str | None = None
    raw_tags: dict = Field(default_factory=dict)


class StagingPackageImportRequest(BaseModel):
    source_name: str = Field(..., min_length=2, max_length=255)
    task_id: str | None = None
    records: list[StagingImportRecord] = Field(..., min_length=1)


class DuplicateScanRequest(BaseModel):
    radius_m: float = Field(default=120.0, gt=5.0, le=1000.0)
    min_score: float = Field(default=0.45, ge=0.1, le=1.0)
    weights: dict[str, float] | None = None


class DuplicateDecisionRequest(BaseModel):
    decision: Literal["merge", "keep_both", "split"]
    canonical_poi_id: str | None = None
    note: str = Field(default="", max_length=500)


class MapOpsTaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    scope_type: Literal["h3_cluster", "cell_unit_intersection", "poi_record"]
    h3_cells: list[str] = Field(default_factory=list)
    admin_unit_id: str | None = None
    poi_id: str | None = None
    boundary_version: str = "hcmc-pilot-2026.1"
    border_rule: Literal["dominant_overlap", "explicit_intersection", "primary_ward"] = "dominant_overlap"
    missing_fields_focus: list[str] = Field(default_factory=list)
    assignee_id: str | None = None
    reviewer_id: str | None = None
    deadline: datetime | None = None


class MapOpsTaskUpdateRequest(BaseModel):
    assignee_id: str | None = None
    reviewer_id: str | None = None
    status: Literal["open", "in_progress", "in_review", "completed", "cancelled"] | None = None
    deadline: datetime | None = None
    note: str = Field(default="", max_length=500)
