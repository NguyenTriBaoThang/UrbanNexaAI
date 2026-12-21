"""Pydantic request/response schemas for M1 administrative units, boundaries, history, and H3."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdminUnitImportItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=180)
    level: Literal["province", "district", "ward"]
    parent_code: str | None = Field(default=None, min_length=1, max_length=32)
    version: str | None = Field(default=None, min_length=1, max_length=64)
    is_historical: bool = False
    status: Literal["active", "historical", "draft", "archived"] | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    source_name: str | None = Field(default=None, max_length=180)
    source_uri: str | None = Field(default=None, max_length=1000)
    metadata_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("code", "parent_code", mode="before")
    @classmethod
    def require_text_code(cls, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Administrative unit code must be passed as text to preserve leading zeros.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Administrative unit code cannot be empty.")
        return cleaned


class AdminUnitImportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1, max_length=64)
    source_name: str = Field(min_length=2, max_length=180)
    source_uri: str | None = Field(default=None, max_length=1000)
    units: list[AdminUnitImportItem] = Field(min_length=1, max_length=5000)


class BoundaryFeatureInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_code: str = Field(min_length=1, max_length=32)
    geometry: dict[str, Any]
    source_name: str | None = Field(default=None, max_length=180)
    source_uri: str | None = Field(default=None, max_length=1000)
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @field_validator("unit_code", mode="before")
    @classmethod
    def require_text_unit_code(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("unit_code must be a non-empty text code.")
        return value.strip()


class BoundaryDatasetImportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1, max_length=64)
    source_name: str = Field(min_length=2, max_length=180)
    source_uri: str | None = Field(default=None, max_length=1000)
    license: str | None = Field(default=None, max_length=120)
    crs: str = Field(default="EPSG:4326", min_length=3, max_length=32)
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    check_overlaps: bool = True
    check_gaps: bool = True
    publish: bool = False
    features: list[BoundaryFeatureInput] = Field(min_length=1, max_length=5000)


class UnitTransitionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    old_unit_code: str = Field(min_length=1, max_length=32)
    new_unit_code: str = Field(min_length=1, max_length=32)
    transition_type: Literal["merge", "split", "rename", "boundary_adjust", "abolish"]
    share_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    notes: str = Field(default="", max_length=1000)

    @field_validator("old_unit_code", "new_unit_code", mode="before")
    @classmethod
    def require_text_codes(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Unit codes must be non-empty text strings.")
        return value.strip()


class UnitTransitionBatchPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    old_version: str = Field(min_length=1, max_length=64)
    new_version: str = Field(min_length=1, max_length=64)
    effective_at: datetime
    legal_ref: str | None = Field(default=None, max_length=255)
    apply_to_pois: bool = True
    transitions: list[UnitTransitionItem] = Field(min_length=1, max_length=2000)


class BoundaryIssueResolvePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["resolved", "ignored"]
    note: str = Field(min_length=2, max_length=1000)


class IndexRebuildRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    boundary_version: str = Field(min_length=1, max_length=64)
    resolutions: list[int] = Field(default_factory=lambda: [8, 9], min_length=1, max_length=5)
    scope: Literal["full", "lookup_only", "poi_only"] = "full"
    activate_version: bool = True
    near_border_meters: float = Field(default=2.0, ge=0.0, le=500.0)
    preserve_manual_reviews: bool = True


class BoundaryRollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_version: str = Field(min_length=1, max_length=64)


class POIAssignmentReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    boundary_version: str = Field(min_length=1, max_length=64)
    action: Literal["approve_unit", "confirm_outside"]
    unit_id: str | None = Field(default=None, min_length=1, max_length=36)
    note: str = Field(min_length=2, max_length=1000)


class BoundaryPublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolutions: list[int] = Field(default_factory=lambda: [8, 9], min_length=1, max_length=5)


class WorkPackageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=180)
    boundary_version: str = Field(min_length=1, max_length=64)
    scope_type: Literal["cell_cluster", "cell_unit_intersection"]
    unit_id: str | None = Field(default=None, min_length=1, max_length=36)
    cell_ids: list[str] = Field(min_length=1, max_length=200)
    owner_team: str = Field(min_length=2, max_length=120)
    owner_user_id: str | None = Field(default=None, min_length=1, max_length=36)
    reviewer_id: str | None = Field(default=None, min_length=1, max_length=36)
    deadline: datetime | None = None
    notes: str = Field(default="", max_length=2000)


class WorkPackageReassignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner_team: str = Field(min_length=2, max_length=120)
    owner_user_id: str | None = Field(default=None, min_length=1, max_length=36)
    reviewer_id: str | None = Field(default=None, min_length=1, max_length=36)
    deadline: datetime | None = None
    note: str = Field(min_length=2, max_length=1000)


class WorkPackageDisputeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["open", "resolve"]
    note: str = Field(min_length=2, max_length=1000)
    resolved_status: Literal["open", "in_progress", "in_review"] = "in_review"
    new_owner_team: str | None = Field(default=None, min_length=2, max_length=120)
    new_unit_id: str | None = Field(default=None, min_length=1, max_length=36)


class MapStagingImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["csv", "geojson", "json"]
    source_name: str = Field(min_length=2, max_length=180)
    raw_text: str | None = Field(default=None, min_length=1, max_length=2_000_000)
    rows: list[dict[str, Any]] | None = Field(default=None, max_length=2000)


class MapStagingRowReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve_new", "approve_update", "reject"]
    note: str = Field(min_length=2, max_length=1000)


class WorkPackageCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(default="Nghiệm thu gói việc MapOps", min_length=2, max_length=1000)
    allow_unreviewed: bool = False


class H3EligibilityUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    boundary_version: str = Field(min_length=1, max_length=64)
    cell: str = Field(min_length=5, max_length=15)
    unit_id: str | None = Field(default=None, min_length=1, max_length=36)
    is_eligible: bool
    exclusion_reason: str = Field(min_length=2, max_length=64)
    note: str = Field(default="", max_length=1000)


class KPIPeriodCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_key: str = Field(min_length=2, max_length=64)
    boundary_version: str = Field(min_length=1, max_length=64)
    starts_at: datetime
    ends_at: datetime
    new_cell_weight: float = Field(default=2.0, ge=0.0, le=50.0)
    close_period: bool = False


class KPIAdjustmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delta_points: float = Field(ge=-1000.0, le=1000.0)
    reason: str = Field(min_length=3, max_length=1000)
