"""Public viewport-bounded 2D/3D Digital Twin scene and approved asset manifest routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.guards import public
from app.db.session import get_db
from app.models.entities import LandmarkAsset
from app.schemas.digital_twin import DigitalTwinSceneResponse, LandmarkAssetView
from app.services.catalog_h3_geometry import validate_lat_lon
from app.services.models_3d_registry import (
    build_digital_twin_scene,
    ensure_digital_twin_assets_seeded,
    serialize_landmark_asset,
)

router = APIRouter(prefix="/api/digital-twin", tags=["digital-twin"])


def _parse_required_bbox(bbox: str) -> tuple[float, float, float, float]:
    parts = [p.strip() for p in bbox.split(",")]
    if len(parts) != 4:
        raise HTTPException(
            status_code=422,
            detail="bbox must contain 4 comma-separated numbers: min_lat,min_lon,max_lat,max_lon",
        )
    try:
        min_lat, min_lon, max_lat, max_lon = (
            float(parts[0]),
            float(parts[1]),
            float(parts[2]),
            float(parts[3]),
        )
        validate_lat_lon(min_lat, min_lon)
        validate_lat_lon(max_lat, max_lon)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="bbox min values must not exceed max values")
    return min_lat, min_lon, max_lat, max_lon


@router.get(
    "/scene",
    response_model=DigitalTwinSceneResponse,
    dependencies=[Depends(public("public viewport-bounded 2D/3D digital twin scene"))],
)
def api_get_digital_twin_scene(
    bbox: str = Query(
        default="10.7680,106.6880,10.7860,106.7100",
        description="Viewport min_lat,min_lon,max_lat,max_lon",
    ),
    zoom: float = Query(default=15.5, ge=1.0, le=22.0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=60, ge=1, le=200),
    include_h3: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    parsed_bbox = _parse_required_bbox(bbox)
    return build_digital_twin_scene(
        db,
        bbox=parsed_bbox,
        zoom=zoom,
        page=page,
        page_size=page_size,
        include_h3=include_h3,
    )


@router.get(
    "/assets",
    response_model=list[LandmarkAssetView],
    dependencies=[Depends(public("public approved 3D landmark asset manifest"))],
)
def api_list_public_digital_twin_assets(
    zoom: float = Query(default=16.0, ge=1.0, le=22.0),
    db: Session = Depends(get_db),
):
    if db.scalars(select(LandmarkAsset.glb_id).limit(1)).first() is None:
        ensure_digital_twin_assets_seeded(db)
    rows = db.scalars(
        select(LandmarkAsset)
        .where(LandmarkAsset.review_status.in_(["approved", "missing", "invalid"]))
        .order_by(LandmarkAsset.glb_id.asc())
    ).all()
    return [serialize_landmark_asset(a, zoom=zoom) for a in rows]
