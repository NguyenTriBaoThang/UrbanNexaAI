"""Pydantic v2 contracts for Interactive 2D/3D Map, Asset Registry, Transform Versioning & Footprint/Gate QC."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.geo_catalog import CatalogPOIItem, H3CellSummary


class LandmarkAssetView(BaseModel):
    glb_id: str
    display_name: str
    poi_id: str | None = None
    footprint_id: str | None = None
    uri: str
    versioned_uri: str
    anchor_lat: float
    anchor_lon: float
    altitude_m: float
    heading_deg: float
    pitch_deg: float
    roll_deg: float
    scale_m: float
    lod_min_zoom: float
    lod_mode: Literal["glb", "extrusion"] = "glb"
    version: int
    file_size_bytes: int | None = None
    glb_valid: bool
    validation_summary: dict = Field(default_factory=dict)
    license: str
    source_name: str
    source_url: str | None = None
    review_status: Literal["approved", "draft", "missing", "invalid", "archived"]
    fallback_to_extrusion: bool = False
    description: str = ""
    updated_at: datetime | None = None


class FootprintFeatureProperties(BaseModel):
    footprint_id: str
    poi_id: str
    linked_poi_ids: list[str] = Field(default_factory=list)
    glb_id: str | None = None
    height_m: float | None = None
    render_height_m: float
    height_estimated: bool
    levels: int | None = None
    source_ref: str | None = None


class DigitalTwinSceneResponse(BaseModel):
    catalog_version: str
    boundary_version: str | None = None
    zoom: float
    bbox: list[float]
    page: int
    page_size: int
    total_pois_in_bbox: int
    assets: list[LandmarkAssetView]
    footprints: dict
    pois: list[CatalogPOIItem]
    h3_cells: list[H3CellSummary] = Field(default_factory=list)
    evaluated_at: datetime


class TransformUpdateRequest(BaseModel):
    anchor_lat: float = Field(..., ge=-90.0, le=90.0)
    anchor_lon: float = Field(..., ge=-180.0, le=180.0)
    altitude_m: float = Field(default=0.0, ge=-50.0, le=300.0)
    heading_deg: float = Field(default=0.0, ge=0.0, lt=360.0)
    pitch_deg: float = Field(default=0.0, ge=-45.0, le=45.0)
    roll_deg: float = Field(default=0.0, ge=-45.0, le=45.0)
    scale_m: float = Field(..., gt=0.5, le=1500.0)
    reason: str = Field(default="Hiệu chỉnh vị trí và tỷ lệ mô hình 3D", min_length=2, max_length=500)


class TransformRollbackRequest(BaseModel):
    target_version_number: int = Field(..., ge=1)
    reason: str = Field(..., min_length=3, max_length=500)


class AssetRegisterOrUpdateRequest(BaseModel):
    glb_id: str = Field(..., pattern=r"^[a-z0-9_-]{2,64}$")
    display_name: str = Field(..., min_length=2, max_length=180)
    poi_id: str | None = None
    footprint_id: str | None = None
    uri: str = Field(..., min_length=5, max_length=500)
    anchor_lat: float = Field(..., ge=-90.0, le=90.0)
    anchor_lon: float = Field(..., ge=-180.0, le=180.0)
    altitude_m: float = Field(default=0.0, ge=-50.0, le=300.0)
    heading_deg: float = Field(default=0.0, ge=0.0, lt=360.0)
    scale_m: float = Field(default=28.0, gt=0.5, le=1500.0)
    lod_min_zoom: float = Field(default=14.8, ge=10.0, le=20.0)
    license: str = Field(default="CC-BY-4.0 / Project Asset", min_length=2, max_length=120)
    source_name: str = Field(default="urbannexa_3d_studio", min_length=2, max_length=160)
    source_url: str | None = Field(default=None, max_length=500)
    review_status: Literal["approved", "draft", "archived"] = "draft"
    description: str = ""
