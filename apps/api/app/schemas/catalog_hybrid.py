"""Pydantic schemas for M1 hybrid catalog queries (M1-41..43, M1-48)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CorridorQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    polyline: list[list[float]] = Field(min_length=2, max_length=2000)
    buffer_m: float = Field(gt=0.0, le=10_000.0)
    res: int = Field(default=9, ge=7, le=11)
    boundary_version: str | None = Field(default=None, max_length=64)
    admin_unit_id: str | None = Field(default=None, max_length=36)
    mandatory_poi_ids: list[str] = Field(default_factory=list, max_length=200)
    verified_only: bool = False
    category: str | None = Field(default=None, max_length=40)
    q: str | None = Field(default=None, max_length=200)
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)

    @field_validator("polyline")
    @classmethod
    def validate_polyline_points(cls, value: list[list[float]]) -> list[list[float]]:
        cleaned: list[list[float]] = []
        for idx, pt in enumerate(value):
            if len(pt) < 2:
                raise ValueError(f"Polyline point at index {idx} must have [longitude, latitude].")
            lon, lat = float(pt[0]), float(pt[1])
            if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                raise ValueError(f"Polyline point at index {idx} outside WGS84 bounds: ({lon}, {lat}).")
            cleaned.append([lon, lat])
        return cleaned


class POISourceSummary(BaseModel):
    attribution: str | None = None
    source_url: str | None = None
    evidence_count: int = 0
    verified_evidence_count: int = 0
    evidence: list[dict[str, Any]] = Field(default_factory=list)


class POIQualitySummary(BaseModel):
    verification_status: str
    data_mode: Literal["real", "simulated", "draft"]
    completeness_ratio: float
    has_coordinates: bool
    has_address: bool
    has_source_url: bool
    has_current_evidence: bool


class HybridPOIItem(BaseModel):
    id: str
    stable_key: str | None = None
    name: str
    description: str = ""
    category: str
    address: str = ""
    district: str | None = None
    latitude: float
    longitude: float
    h3_r9: str | None = None
    h3_cell: str
    res: int
    admin_unit_id: str | None = None
    admin_unit_code: str | None = None
    admin_unit_name: str | None = None
    boundary_version: str | None = None
    admin_assignment_status: str = "unassigned"
    data_revision: int = 1
    data_version: str = "v1"
    distance_m: float | None = None
    corridor_progress: float | None = None
    is_mandatory: bool = False
    source: POISourceSummary
    quality: POIQualitySummary


class HybridPOIResponse(BaseModel):
    items: list[HybridPOIItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    catalog_version: str
    boundary_version: str | None = None
    res: int
    query_strategy: str
    fallback_used: bool = False
    candidate_count: int = 0
