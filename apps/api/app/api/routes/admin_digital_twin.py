"""Admin Digital Twin asset governance, transform calibration, Footprint/Entrance QC & Before/After preview."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.guards import require_user
from app.api.permissions import P
from app.db.session import get_db
from app.db.spatial import geodesic_distance_meters
from app.models.entities import (
    POI,
    LandmarkAsset,
    POIEntrance,
    POIVersion,
    User,
)
from app.schemas.digital_twin import (
    AssetRegisterOrUpdateRequest,
    LandmarkAssetView,
    TransformRollbackRequest,
    TransformUpdateRequest,
)
from app.schemas.routing import RouteEndpoint, RouteRequest
from app.services.catalog_h3_geometry import cell_to_boundary_geojson, lat_lon_to_cell
from app.services.models_3d_registry import (
    _wkt_to_geojson_multipolygon,
    ensure_digital_twin_assets_seeded,
    evaluate_all_footprints_qc,
    export_footprint_qc_csv,
    list_landmark_transform_versions,
    register_or_update_landmark_asset,
    rollback_landmark_transform,
    serialize_landmark_asset,
    update_landmark_transform,
)
from app.services.routing_service import resolve_route

router = APIRouter(prefix="/api/admin/digital-twin", tags=["admin-digital-twin"])


@router.get(
    "/assets",
    response_model=list[LandmarkAssetView],
    dependencies=[Depends(require_user(P.ADMIN_MODELS_3D))],
)
def api_admin_list_digital_twin_assets(db: Session = Depends(get_db)):
    if db.scalars(select(LandmarkAsset.glb_id).limit(1)).first() is None:
        ensure_digital_twin_assets_seeded(db)
    rows = db.scalars(select(LandmarkAsset).order_by(LandmarkAsset.glb_id.asc())).all()
    return [serialize_landmark_asset(a, zoom=17.0) for a in rows]


@router.post("/assets", response_model=LandmarkAssetView)
def api_admin_upsert_digital_twin_asset(
    req: AssetRegisterOrUpdateRequest,
    user: User = Depends(require_user(P.ADMIN_MODELS_3D)),
    db: Session = Depends(get_db),
):
    try:
        return register_or_update_landmark_asset(db, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/assets/{glb_id}/versions",
    dependencies=[Depends(require_user(P.ADMIN_MODELS_3D))],
)
def api_admin_list_transform_versions(glb_id: str, db: Session = Depends(get_db)):
    asset = db.get(LandmarkAsset, glb_id)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"3D asset not found: {glb_id}")
    return {
        "glb_id": glb_id,
        "current_version": asset.version,
        "versions": list_landmark_transform_versions(db, glb_id),
    }


@router.post("/assets/{glb_id}/transform")
def api_admin_update_transform(
    glb_id: str,
    req: TransformUpdateRequest,
    user: User = Depends(require_user(P.ADMIN_MODELS_3D)),
    db: Session = Depends(get_db),
):
    try:
        return update_landmark_transform(db, glb_id, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/assets/{glb_id}/rollback")
def api_admin_rollback_transform(
    glb_id: str,
    req: TransformRollbackRequest,
    user: User = Depends(require_user(P.ADMIN_MODELS_3D)),
    db: Session = Depends(get_db),
):
    try:
        return rollback_landmark_transform(db, glb_id, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/qc/footprints",
    dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))],
)
def api_admin_footprints_qc(db: Session = Depends(get_db)):
    items = evaluate_all_footprints_qc(db)
    measured = [i["iou"] for i in items if i["iou"] is not None]
    return {
        "total_footprints": len(items),
        "with_reference_count": len(measured),
        "unknown_reference_count": len(items) - len(measured),
        "mean_iou": round(sum(measured) / len(measured), 4) if measured else None,
        "items": items,
    }


@router.get(
    "/qc/footprints.csv",
    response_class=PlainTextResponse,
    dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))],
)
def api_admin_footprints_qc_csv(db: Session = Depends(get_db)):
    body = export_footprint_qc_csv(db)
    return PlainTextResponse(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="footprint_iou_qc.csv"'},
    )


@router.get(
    "/qc/entrances",
    dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))],
)
def api_admin_entrances_qc(
    mode: str = Query(default="walking", pattern="^(walking|motorbike|car)$"),
    db: Session = Depends(get_db),
):
    """Evaluate entrance geodesic offset & road-network reachability separately from footprint IoU."""
    if db.scalars(select(LandmarkAsset.glb_id).limit(1)).first() is None:
        ensure_digital_twin_assets_seeded(db)

    rows = db.execute(
        select(POIEntrance, POI)
        .join(POI, POI.id == POIEntrance.poi_id)
        .where(POIEntrance.active.is_(True), POIEntrance.deleted_at.is_(None))
        .order_by(POI.name.asc(), POIEntrance.priority.asc())
    ).all()

    ref_hub = RouteEndpoint(id="ref-hub-post-office", latitude=10.7798, longitude=106.6999)
    dep_time = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    items: list[dict] = []

    for ent, poi in rows:
        offset_from_centroid_m = round(
            geodesic_distance_meters(poi.latitude, poi.longitude, ent.latitude, ent.longitude),
            2,
        )
        route_res = resolve_route(
            RouteRequest(
                origin=ref_hub,
                destination=RouteEndpoint(
                    id=poi.id,
                    entrance_id=ent.id,
                    latitude=ent.latitude,
                    longitude=ent.longitude,
                ),
                mode=mode,  # type: ignore[arg-type]
                departure_at=dep_time,
            ),
            db,
            use_cache=False,
        )
        snap_error_m = None
        if route_res.geometry and route_res.geometry.coordinates:
            end_lon, end_lat = route_res.geometry.coordinates[-1]
            snap_error_m = round(
                geodesic_distance_meters(ent.latitude, ent.longitude, end_lat, end_lon),
                2,
            )

        qc_status = (
            "pass"
            if (offset_from_centroid_m <= 250.0 and route_res.status in {"ok", "estimated"})
            else ("warning_far_from_poi" if offset_from_centroid_m > 250.0 else "routing_unverified")
        )
        items.append(
            {
                "entrance_id": ent.id,
                "poi_id": poi.id,
                "poi_name": poi.name,
                "label": ent.label,
                "access_type": ent.access_type,
                "is_primary": ent.is_primary,
                "offset_from_poi_center_m": offset_from_centroid_m,
                "road_network_status": route_res.status,
                "road_snap_offset_m": snap_error_m,
                "eta_from_hub_sec": route_res.duration_sec,
                "qc_status": qc_status,
            }
        )

    return {
        "mode": mode,
        "metric_separation_note": "Entrance accuracy is measured in geodesic meters and road-network connectivity, never substituted by footprint IoU.",
        "total_entrances": len(items),
        "items": items,
    }


@router.get(
    "/pois/{poi_id}/before-after",
    dependencies=[Depends(require_user(P.ADMIN_PLACES))],
)
def api_admin_before_after_overlay(
    poi_id: str,
    proposed_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    proposed_lon: float | None = Query(default=None, ge=-180.0, le=180.0),
    mode: str = Query(default="walking", pattern="^(walking|motorbike|car)$"),
    db: Session = Depends(get_db),
):
    """Render-only before/after visual overlay of old/new gate, footprint, route polyline, ETA diff & H3 cells."""
    poi = db.scalars(
        select(POI)
        .options(selectinload(POI.entrances), selectinload(POI.footprints))
        .where(POI.id == poi_id)
    ).first()
    if poi is None:
        raise HTTPException(status_code=404, detail=f"POI not found: {poi_id}")

    latest_draft = db.scalars(
        select(POIVersion)
        .where(POIVersion.poi_id == poi.id, POIVersion.status.in_(["draft", "pending_review"]))
        .order_by(POIVersion.version_number.desc())
        .limit(1)
    ).first()

    active_ents = [e for e in (poi.entrances or []) if e.active and e.deleted_at is None]
    primary_old = next((e for e in active_ents if e.is_primary), active_ents[0] if active_ents else None)
    old_lat = primary_old.latitude if primary_old else poi.latitude
    old_lon = primary_old.longitude if primary_old else poi.longitude

    draft_snap = (latest_draft.snapshot or {}) if latest_draft else {}
    draft_ents = draft_snap.get("entrances") if isinstance(draft_snap.get("entrances"), list) else []
    if proposed_lat is not None and proposed_lon is not None:
        new_lat, new_lon = proposed_lat, proposed_lon
    elif draft_ents and isinstance(draft_ents[0], dict) and "latitude" in draft_ents[0]:
        new_lat = float(draft_ents[0]["latitude"])
        new_lon = float(draft_ents[0]["longitude"])
    else:
        new_lat = float(draft_snap.get("latitude", old_lat))
        new_lon = float(draft_snap.get("longitude", old_lon))

    old_cell = lat_lon_to_cell(old_lat, old_lon, 9)
    new_cell = lat_lon_to_cell(new_lat, new_lon, 9)

    ref_origin = RouteEndpoint(id="ref-origin", latitude=10.7798, longitude=106.6999)
    dep_time = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    old_route = resolve_route(
        RouteRequest(
            origin=ref_origin,
            destination=RouteEndpoint(
                id=f"{poi.id}-old",
                entrance_id=primary_old.id if primary_old else None,
                latitude=old_lat,
                longitude=old_lon,
            ),
            mode=mode,  # type: ignore[arg-type]
            departure_at=dep_time,
        ),
        db,
        use_cache=False,
    )
    new_route = resolve_route(
        RouteRequest(
            origin=ref_origin,
            destination=RouteEndpoint(id=f"{poi.id}-new", latitude=new_lat, longitude=new_lon),
            mode=mode,  # type: ignore[arg-type]
            departure_at=dep_time,
        ),
        db,
        use_cache=False,
    )

    footprints_geo = [
        _wkt_to_geojson_multipolygon(fp.geom)
        for fp in (poi.footprints or [])
        if _wkt_to_geojson_multipolygon(fp.geom) is not None
    ]
    affected_cells = [
        {"h3_cell": cid, "role": "old" if cid == old_cell else "new", "geojson": cell_to_boundary_geojson(cid)}
        for cid in dict.fromkeys([old_cell, new_cell])
    ]
    eta_diff = (
        (new_route.duration_sec - old_route.duration_sec)
        if (old_route.duration_sec is not None and new_route.duration_sec is not None)
        else None
    )

    return {
        "poi_id": poi.id,
        "poi_name": poi.name,
        "publish_authority": "catalog",
        "draft_version_number": latest_draft.version_number if latest_draft else None,
        "before_target": {
            "entrance_id": primary_old.id if primary_old else None,
            "latitude": old_lat,
            "longitude": old_lon,
            "h3_r9": old_cell,
        },
        "after_target": {
            "latitude": new_lat,
            "longitude": new_lon,
            "h3_r9": new_cell,
            "shift_meters": round(geodesic_distance_meters(old_lat, old_lon, new_lat, new_lon), 2),
        },
        "footprints": footprints_geo,
        "routes": {
            "before": {
                "status": old_route.status,
                "duration_sec": old_route.duration_sec,
                "distance_m": old_route.distance_m,
                "geometry": old_route.geometry.model_dump() if old_route.geometry else None,
            },
            "after": {
                "status": new_route.status,
                "duration_sec": new_route.duration_sec,
                "distance_m": new_route.distance_m,
                "geometry": new_route.geometry.model_dump() if new_route.geometry else None,
            },
            "eta_delta_sec": eta_diff,
        },
        "affected_cells": affected_cells,
    }
