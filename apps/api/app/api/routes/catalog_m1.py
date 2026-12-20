"""Work Package M1 & M1-Supplement public catalog, H3, boundary & provider proposal routes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.guards import public, require_user
from app.api.permissions import P
from app.db.session import get_db
from app.models.entities import AdministrativeBoundary, AdministrativeUnit, User
from app.schemas.m1_catalog import (
    AdministrativeUnitView,
    CatalogSearchResponse,
    CorridorSearchRequest,
    H3CellDetailResponse,
    H3CellsResponse,
    ProviderProposalRequest,
)
from app.services.catalog_boundaries import active_boundary_version, ensure_pilot_boundaries_seeded
from app.services.catalog_h3_geometry import is_valid_h3_cell, resolution_for_zoom, validate_lat_lon
from app.services.catalog_hybrid_query import (
    get_h3_cell_detail,
    search_catalog_pois,
    search_corridor_pois,
    summarize_h3_cells,
)
from app.services.catalog_mapops import OwnershipPermissionError, submit_provider_proposal

router = APIRouter(prefix="/api", tags=["m1-geoai-catalog"])


def _parse_bbox_param(bbox: str | None) -> tuple[float, float, float, float] | None:
    if not bbox:
        return None
    parts = [p.strip() for p in bbox.split(",")]
    if len(parts) != 4:
        raise HTTPException(status_code=422, detail="bbox must have 4 comma-separated floats: min_lat,min_lon,max_lat,max_lon")
    try:
        min_lat, min_lon, max_lat, max_lon = (float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]))
        validate_lat_lon(min_lat, min_lon)
        validate_lat_lon(max_lat, max_lon)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if min_lat > max_lat or min_lon > max_lon:
        raise HTTPException(status_code=422, detail="bbox min values must not exceed max values")
    return min_lat, min_lon, max_lat, max_lon


@router.get(
    "/catalog/pois",
    response_model=CatalogSearchResponse,
    dependencies=[Depends(public("public GeoAI hybrid POI catalog search with H3 and boundary filters"))],
)
def api_search_catalog_pois(
    id: str | None = Query(default=None, description="Direct POI id, stable_key, or redirect alias"),
    q: str | None = Query(default=None, max_length=160),
    category: str | None = Query(default=None, max_length=60),
    admin_unit_id: str | None = Query(default=None, max_length=64),
    boundary_version: str | None = Query(default=None, max_length=64),
    bbox: str | None = Query(default=None, description="min_lat,min_lon,max_lat,max_lon"),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lon: float | None = Query(default=None, ge=-180.0, le=180.0),
    radius_m: float | None = Query(default=None, gt=0.0, le=50000.0),
    open_at: datetime | None = Query(default=None),
    party_size: int | None = Query(default=None, ge=1, le=200),
    max_budget_vnd: int | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=200),
    db: Session = Depends(get_db),
):
    parsed_bbox = _parse_bbox_param(bbox)
    return search_catalog_pois(
        db,
        poi_id=id,
        q=q,
        category=category,
        admin_unit_id=admin_unit_id,
        boundary_version=boundary_version,
        bbox=parsed_bbox,
        center_lat=lat,
        center_lon=lon,
        radius_m=radius_m,
        open_at=open_at,
        party_size=party_size,
        max_budget_vnd=max_budget_vnd,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/catalog/corridor",
    response_model=CatalogSearchResponse,
    dependencies=[Depends(public("public route polyline corridor POI search across wards"))],
)
def api_search_corridor_pois(req: CorridorSearchRequest, db: Session = Depends(get_db)):
    try:
        for lat, lon in req.coordinates:
            validate_lat_lon(lat, lon)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return search_corridor_pois(db, req)


@router.get(
    "/h3/cells",
    response_model=H3CellsResponse,
    dependencies=[Depends(public("public multi-resolution H3 cell summary and border metadata"))],
)
def api_list_h3_cells(
    resolution: int | None = Query(default=None, ge=7, le=11),
    zoom: float | None = Query(default=None, ge=1.0, le=22.0),
    bbox: str | None = Query(default=None, description="min_lat,min_lon,max_lat,max_lon"),
    admin_unit_id: str | None = Query(default=None, max_length=64),
    boundary_version: str | None = Query(default=None, max_length=64),
    open_at: datetime | None = Query(default=None),
    party_size: int | None = Query(default=None, ge=1, le=200),
    include_empty: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    effective_res = resolution if resolution is not None else (resolution_for_zoom(zoom) if zoom is not None else 9)
    parsed_bbox = _parse_bbox_param(bbox)
    return summarize_h3_cells(
        db,
        resolution=effective_res,
        bbox=parsed_bbox,
        admin_unit_id=admin_unit_id,
        boundary_version=boundary_version,
        open_at=open_at,
        party_size=party_size,
        include_empty_lookup_cells=include_empty,
    )


@router.get(
    "/h3/cells/{cell_id}",
    response_model=H3CellDetailResponse,
    dependencies=[Depends(public("public single H3 cell detail with intersecting wards and POIs"))],
)
def api_get_h3_cell_detail(
    cell_id: str,
    boundary_version: str | None = Query(default=None, max_length=64),
    open_at: datetime | None = Query(default=None),
    party_size: int | None = Query(default=None, ge=1, le=200),
    db: Session = Depends(get_db),
):
    if not is_valid_h3_cell(cell_id):
        raise HTTPException(status_code=422, detail=f"Invalid 15-character H3 cell id: {cell_id}")
    return get_h3_cell_detail(
        db,
        cell_id.strip().lower(),
        boundary_version=boundary_version,
        open_at=open_at,
        party_size=party_size,
    )


@router.get(
    "/boundaries/units",
    response_model=list[AdministrativeUnitView],
    dependencies=[Depends(public("public administrative unit hierarchy and pilot ward metadata"))],
)
def api_list_administrative_units(
    status: str | None = Query(default=None, pattern="^(active|historical|merged)$"),
    level: str | None = Query(default=None, pattern="^(province|district|ward)$"),
    q: str | None = Query(default=None, max_length=100),
    seed_pilot_if_empty: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    existing_any = db.scalars(select(AdministrativeUnit.id).limit(1)).first()
    if existing_any is None and seed_pilot_if_empty:
        ensure_pilot_boundaries_seeded(db)

    stmt = select(AdministrativeUnit).order_by(AdministrativeUnit.level.asc(), AdministrativeUnit.code.asc())
    if status:
        stmt = stmt.where(AdministrativeUnit.status == status)
    if level:
        stmt = stmt.where(AdministrativeUnit.level == level)
    units = db.scalars(stmt).all()
    if q:
        q_low = q.strip().casefold()
        units = [u for u in units if q_low in u.code.casefold() or q_low in u.name.casefold() or q_low in u.normalized_name]

    active_b = {
        b.admin_unit_id: b.boundary_version
        for b in db.scalars(
            select(AdministrativeBoundary).where(
                AdministrativeBoundary.is_active.is_(True),
                AdministrativeBoundary.validation_status != "quarantined_invalid",
            )
        ).all()
    }
    return [
        AdministrativeUnitView(
            id=u.id,
            code=u.code,
            name=u.name,
            level=u.level,
            parent_id=u.parent_id,
            status=u.status,
            valid_from=u.valid_from,
            valid_to=u.valid_to,
            source_name=u.source_name,
            has_active_boundary=u.id in active_b,
            active_boundary_version=active_b.get(u.id),
        )
        for u in units
    ]


@router.get(
    "/boundaries/geojson",
    dependencies=[Depends(public("public GeoJSON FeatureCollection of active administrative boundaries"))],
)
def api_get_boundaries_geojson(
    boundary_version: str | None = Query(default=None, max_length=64),
    seed_pilot_if_empty: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    b_ver = active_boundary_version(db, boundary_version)
    if b_ver is None and seed_pilot_if_empty:
        ensure_pilot_boundaries_seeded(db)
        b_ver = active_boundary_version(db)

    if not b_ver:
        return {"type": "FeatureCollection", "boundary_version": None, "features": []}

    rows = db.execute(
        select(AdministrativeBoundary, AdministrativeUnit)
        .join(AdministrativeUnit, AdministrativeUnit.id == AdministrativeBoundary.admin_unit_id)
        .where(
            AdministrativeBoundary.boundary_version == b_ver,
            AdministrativeBoundary.validation_status != "quarantined_invalid",
        )
        .order_by(AdministrativeUnit.code.asc())
    ).all()

    features = [
        {
            "type": "Feature",
            "id": u.id,
            "properties": {
                "admin_unit_id": u.id,
                "code": u.code,
                "name": u.name,
                "level": u.level,
                "status": u.status,
                "boundary_version": b.boundary_version,
                "validation_status": b.validation_status,
                "source_name": b.source_name,
                "license": b.license,
            },
            "geometry": b.geojson,
        }
        for b, u in rows
    ]
    return {"type": "FeatureCollection", "boundary_version": b_ver, "features": features}


@router.post("/provider/m1/proposals")
def api_submit_provider_proposal(
    req: ProviderProposalRequest,
    user: User = Depends(require_user(P.PROVIDER_POI)),
    db: Session = Depends(get_db),
):
    try:
        return submit_provider_proposal(db, user, req)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OwnershipPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
