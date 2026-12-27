"""Admin GeoAI MapOps, Approval, Outbox Propagation & Analytics APIs."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.guards import require_user
from app.api.permissions import P
from app.db.session import get_db
from app.db.spatial import geodesic_distance_meters
from app.models.entities import (
    POI,
    AdministrativeBoundary,
    AdministrativeUnit,
    AuditLog,
    Booking,
    CatalogOutboxEvent,
    Experience,
    Itinerary,
    ItineraryStop,
    POIVersion,
    User,
)
from app.schemas.geo_catalog import (
    BoundaryImportRequest,
    CatalogSearchResponse,
    DuplicateDecisionRequest,
    DuplicateScanRequest,
    EntranceInput,
    EntranceUpdateInput,
    FootprintInput,
    FootprintLinkInput,
    H3CatalogPoint,
    HistoricalRemapRequest,
    MapOpsTaskCreateRequest,
    MapOpsTaskUpdateRequest,
    POIDraftCreateOrEditRequest,
    POIPublishRequest,
    POIRollbackRequest,
    StagingPackageImportRequest,
)
from app.schemas.routing import InvalidationEventRequest, RouteEndpoint, RouteRequest
from app.services.catalog_boundaries import (
    ensure_pilot_boundaries_seeded,
    import_boundary_version,
    rebuild_admin_h3_lookup,
    remap_historical_pois,
)
from app.services.catalog_dedup import (
    decide_duplicate_candidate,
    import_staging_package,
    list_duplicate_candidates,
    scan_cross_border_duplicates,
    sync_legacy_trip_place_aliases,
)
from app.services.catalog_h3_geometry import lat_lon_to_cell, validate_lat_lon
from app.services.catalog_hybrid_query import run_hybrid_spatial_benchmark_and_ablation, search_catalog_pois
from app.services.catalog_mapops import (
    OptimisticLockConflictError,
    TaskScopeConflictError,
    build_catalog_dashboard,
    compute_mapops_kpi,
    compute_poi_quality_score,
    compute_spatial_coverage,
    create_footprint_and_link,
    create_mapops_task,
    create_poi_entrance,
    export_catalog_dashboard_csv,
    inspect_poi_dependents,
    link_shared_footprint_to_poi,
    list_mapops_tasks,
    list_poi_versions,
    publish_poi_atomic,
    rollback_poi_version,
    save_poi_draft,
    soft_delete_poi_entrance,
    update_mapops_task,
    update_poi_entrance,
)
from app.services.routing_cache import process_invalidation_event, routing_cache
from app.services.routing_service import resolve_route

router = APIRouter(prefix="/api/admin/geo-catalog", tags=["admin-geo-catalog"])


# ---------------------------------------------------------------------------
# Drafts, Impact Preview, Atomic Publish & Rollback
# ---------------------------------------------------------------------------


@router.get("/h3/reference", dependencies=[Depends(require_user(P.ADMIN_PLACES))], response_class=FileResponse)
def h3_district_reference():
    """Sanitized ODbL comparison layer, never used as a route graph or live inventory."""
    path = Path(__file__).resolve().parents[3] / "data" / "h3_q1.json"
    if not path.is_file():
        raise HTTPException(status_code=503, detail="District 1 H3 reference data unavailable")
    return FileResponse(path, media_type="application/json", headers={"Cache-Control": "private, no-store"})


@router.get("/h3/points", dependencies=[Depends(require_user(P.ADMIN_PLACES))], response_model=list[H3CatalogPoint])
def h3_catalog_points(db: Session = Depends(get_db)):
    """One lightweight row per catalog point, including new drafts. No truncation to search page size."""
    rows = db.execute(
        select(
            POI.id, POI.name, POI.latitude.label("lat"), POI.longitude.label("lon"), POI.category,
            POI.address, POI.opening_hours.label("hours"), POI.catalog_status.label("status"),
            POI.verification_status.label("verification"), POI.data_revision.label("revision"),
            POI.h3_r9.label("internal_cell"), POI.source_url,
        ).where(POI.catalog_status.in_(("published", "draft"))).order_by(POI.id)
    )
    return rows.mappings().all()


@router.get("/pois", response_model=CatalogSearchResponse, dependencies=[Depends(require_user(P.ADMIN_PLACES))])
def api_admin_search_catalog_pois(
    id: str | None = Query(default=None, description="Direct POI id, stable_key, or redirect alias"),
    q: str | None = Query(default=None, max_length=160),
    admin_unit_id: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """The public catalog search plus the places travelers may not see (hidden, draft, rejected, pending, simulated)."""
    return search_catalog_pois(
        db, poi_id=id, q=q, admin_unit_id=admin_unit_id, page=page, page_size=page_size, include_hidden=True,
    )


@router.post("/pois/draft")
def api_save_poi_draft(
    req: POIDraftCreateOrEditRequest,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    try:
        return save_poi_draft(db, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OptimisticLockConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/pois/{poi_id}/versions", dependencies=[Depends(require_user(P.ADMIN_PLACES))])
def api_list_poi_versions(poi_id: str, db: Session = Depends(get_db)):
    poi = db.get(POI, poi_id)
    if poi is None:
        raise HTTPException(status_code=404, detail=f"POI not found: {poi_id}")
    return {
        "poi_id": poi.id,
        "catalog_status": poi.catalog_status,
        "published_version": poi.published_version,
        "data_revision": poi.data_revision,
        "versions": list_poi_versions(db, poi_id),
    }


@router.get("/pois/{poi_id}/impact-preview", dependencies=[Depends(require_user(P.ADMIN_PLACES))])
def api_preview_poi_impact(
    poi_id: str,
    proposed_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    proposed_lon: float | None = Query(default=None, ge=-180.0, le=180.0),
    mode: str = Query(default="walking", pattern="^(walking|motorbike|car)$"),
    db: Session = Depends(get_db),
):
    """Preview coordinate/entrance H3 shift, route snap/ETA delta and dependent plans/bookings."""
    poi = db.scalars(select(POI).options(selectinload(POI.entrances)).where(POI.id == poi_id)).first()
    if poi is None:
        raise HTTPException(status_code=404, detail=f"POI not found: {poi_id}")

    if proposed_lat is None or proposed_lon is None:
        latest_draft = db.scalars(
            select(POIVersion)
            .where(POIVersion.poi_id == poi.id, POIVersion.status.in_(["draft", "pending_review"]))
            .order_by(POIVersion.version_number.desc())
            .limit(1)
        ).first()
        if latest_draft and latest_draft.snapshot:
            proposed_lat = float(latest_draft.snapshot.get("latitude", poi.latitude))
            proposed_lon = float(latest_draft.snapshot.get("longitude", poi.longitude))
        else:
            proposed_lat, proposed_lon = poi.latitude, poi.longitude

    validate_lat_lon(proposed_lat, proposed_lon)
    old_r9 = poi.h3_r9 or lat_lon_to_cell(poi.latitude, poi.longitude, 9)
    new_r9 = lat_lon_to_cell(proposed_lat, proposed_lon, 9)
    shift_m = round(geodesic_distance_meters(poi.latitude, poi.longitude, proposed_lat, proposed_lon), 2)

    dependents = inspect_poi_dependents(db, poi.id)
    # Reference origin: previous stop in first dependent itinerary if available, else Saigon Central Post Office
    origin_lat, origin_lon, origin_label = 10.7798, 106.6999, "ref-saigon-post-office"
    if dependents["dependent_itinerary_ids"]:
        first_itin_id = dependents["dependent_itinerary_ids"][0]
        stops = db.scalars(
            select(ItineraryStop)
            .where(ItineraryStop.itinerary_id == first_itin_id)
            .order_by(ItineraryStop.stop_order.asc())
        ).all()
        for idx, st in enumerate(stops):
            if st.poi_id == poi.id and idx > 0:
                prev_poi = db.get(POI, stops[idx - 1].poi_id)
                if prev_poi is not None:
                    origin_lat, origin_lon, origin_label = prev_poi.latitude, prev_poi.longitude, prev_poi.id
                break

    dep_time = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    origin_ep = RouteEndpoint(id=origin_label, latitude=origin_lat, longitude=origin_lon)
    before_res = resolve_route(
        RouteRequest(
            origin=origin_ep,
            destination=RouteEndpoint(id=f"{poi.id}-before", latitude=poi.latitude, longitude=poi.longitude),
            mode=mode,  # type: ignore[arg-type]
            departure_at=dep_time,
        ),
        db,
        use_cache=False,
    )
    after_res = resolve_route(
        RouteRequest(
            origin=origin_ep,
            destination=RouteEndpoint(id=f"{poi.id}-after", latitude=proposed_lat, longitude=proposed_lon),
            mode=mode,  # type: ignore[arg-type]
            departure_at=dep_time,
        ),
        db,
        use_cache=False,
    )

    eta_delta = None
    dist_delta = None
    if before_res.duration_sec is not None and after_res.duration_sec is not None:
        eta_delta = after_res.duration_sec - before_res.duration_sec
    if before_res.distance_m is not None and after_res.distance_m is not None:
        dist_delta = after_res.distance_m - before_res.distance_m

    return {
        "poi_id": poi.id,
        "spatial_shift": {
            "old_coordinates": [poi.latitude, poi.longitude],
            "new_coordinates": [proposed_lat, proposed_lon],
            "shift_meters": shift_m,
            "old_h3_r9": old_r9,
            "new_h3_r9": new_r9,
            "cell_changed": old_r9 != new_r9,
        },
        "routing_eta_preview": {
            "mode": mode,
            "reference_origin": {"id": origin_label, "latitude": origin_lat, "longitude": origin_lon},
            "before_status": before_res.status,
            "after_status": after_res.status,
            "duration_sec_before": before_res.duration_sec,
            "duration_sec_after": after_res.duration_sec,
            "eta_delta_sec": eta_delta,
            "distance_m_before": before_res.distance_m,
            "distance_m_after": after_res.distance_m,
            "distance_delta_m": dist_delta,
            "reason": after_res.reason if after_res.status != "ok" else "route_computed",
        },
        "dependents": dependents,
    }


@router.post("/pois/{poi_id}/publish")
def api_publish_poi(
    poi_id: str,
    req: POIPublishRequest,
    user: User = Depends(require_user(P.ADMIN_MODERATION)),
    db: Session = Depends(get_db),
):
    try:
        return publish_poi_atomic(db, poi_id, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OptimisticLockConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/pois/{poi_id}/rollback")
def api_rollback_poi(
    poi_id: str,
    req: POIRollbackRequest,
    user: User = Depends(require_user(P.ADMIN_MODERATION)),
    db: Session = Depends(get_db),
):
    try:
        return rollback_poi_version(db, poi_id, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OptimisticLockConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/pois/{poi_id}/quality", dependencies=[Depends(require_user(P.ADMIN_PLACES))])
def api_get_poi_quality_score(poi_id: str, db: Session = Depends(get_db)):
    poi = db.scalars(select(POI).options(selectinload(POI.entrances)).where(POI.id == poi_id)).first()
    if poi is None:
        raise HTTPException(status_code=404, detail=f"POI not found: {poi_id}")
    res = compute_poi_quality_score(db, poi)
    poi.quality_score = res["score"]
    poi.quality_version = res["formula_version"]
    poi.quality_breakdown = res["components"]
    db.commit()
    return {"poi_id": poi.id, **res}


# ---------------------------------------------------------------------------
# Entrances & Shared Footprints
# ---------------------------------------------------------------------------


@router.post("/pois/{poi_id}/entrances")
def api_create_entrance(
    poi_id: str,
    req: EntranceInput,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    try:
        ent = create_poi_entrance(db, poi_id, req, actor_id=user.id)
        return {"id": ent.id, "poi_id": ent.poi_id, "label": ent.label, "access_type": ent.access_type, "active": ent.active}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/entrances/{entrance_id}")
def api_update_entrance(
    entrance_id: str,
    req: EntranceUpdateInput,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    try:
        ent = update_poi_entrance(db, entrance_id, req, actor_id=user.id)
        return {
            "id": ent.id,
            "poi_id": ent.poi_id,
            "label": ent.label,
            "latitude": ent.latitude,
            "longitude": ent.longitude,
            "active": ent.active,
        }
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/entrances/{entrance_id}")
def api_delete_entrance(
    entrance_id: str,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    try:
        return soft_delete_poi_entrance(db, entrance_id, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/footprints")
def api_create_footprint(
    req: FootprintInput,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    try:
        return create_footprint_and_link(db, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/footprints/{footprint_id}/link")
def api_link_shared_footprint(
    footprint_id: str,
    req: FootprintLinkInput,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    try:
        return link_shared_footprint_to_poi(db, footprint_id, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Staging Ingestion, Legacy Crosswalk & Cross-Border Deduplication
# ---------------------------------------------------------------------------


@router.post("/imports/staging")
def api_import_staging_package(
    req: StagingPackageImportRequest,
    user: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)),
    db: Session = Depends(get_db),
):
    return import_staging_package(db, req, actor_id=user.id)


@router.post("/aliases/sync-legacy", dependencies=[Depends(require_user(P.ADMIN_PLACES))])
def api_sync_legacy_aliases(db: Session = Depends(get_db)):
    return sync_legacy_trip_place_aliases(db)


@router.get("/duplicates", dependencies=[Depends(require_user(P.ADMIN_DUPLICATES))])
def api_list_duplicates(
    status: str | None = Query(default=None),
    cross_border_only: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return {"items": list_duplicate_candidates(db, status=status, cross_border_only=cross_border_only)}


@router.post("/duplicates/scan")
def api_scan_duplicates(
    req: DuplicateScanRequest,
    user: User = Depends(require_user(P.ADMIN_DUPLICATES)),
    db: Session = Depends(get_db),
):
    return scan_cross_border_duplicates(db, req, actor_id=user.id)


@router.post("/duplicates/{candidate_id}/decide")
def api_decide_duplicate(
    candidate_id: str,
    req: DuplicateDecisionRequest,
    user: User = Depends(require_user(P.ADMIN_DUPLICATES)),
    db: Session = Depends(get_db),
):
    try:
        return decide_duplicate_candidate(db, candidate_id, req, actor_id=user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Administrative Boundaries, Multi-Res H3 Lookup & Historical Remap
# ---------------------------------------------------------------------------


@router.get("/boundaries", dependencies=[Depends(require_user(P.ADMIN_PLACES))])
def api_list_admin_boundaries(
    boundary_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = (
        select(AdministrativeBoundary, AdministrativeUnit)
        .join(AdministrativeUnit, AdministrativeUnit.id == AdministrativeBoundary.admin_unit_id)
        .order_by(AdministrativeBoundary.boundary_version.desc(), AdministrativeUnit.code.asc())
    )
    if boundary_version:
        stmt = stmt.where(AdministrativeBoundary.boundary_version == boundary_version)
    rows = db.execute(stmt).all()
    return {
        "items": [
            {
                "boundary_id": b.id,
                "admin_unit_id": u.id,
                "code": u.code,
                "name": u.name,
                "level": u.level,
                "status": u.status,
                "boundary_version": b.boundary_version,
                "validation_status": b.validation_status,
                "validation_errors": b.validation_errors,
                "is_active": b.is_active,
                "source_name": b.source_name,
                "license": b.license,
            }
            for b, u in rows
        ]
    }


@router.post("/boundaries/seed-pilot", dependencies=[Depends(require_user(P.ADMIN_PLACES))])
def api_seed_pilot_boundaries(db: Session = Depends(get_db)):
    return ensure_pilot_boundaries_seeded(db, rebuild_lookup=True)


@router.post("/boundaries/import")
def api_import_boundaries(
    req: BoundaryImportRequest,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return import_boundary_version(db, req, actor_id=user.id)


@router.post("/boundaries/rebuild-lookup")
def api_rebuild_h3_lookup(
    boundary_version: str | None = Query(default=None),
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return rebuild_admin_h3_lookup(db, boundary_version=boundary_version, actor_id=user.id)


@router.post("/boundaries/remap-history")
def api_remap_historical_units(
    req: HistoricalRemapRequest,
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return remap_historical_pois(db, req, actor_id=user.id)


# ---------------------------------------------------------------------------
# Territory / Cell Task Assignments, Outbox Propagation, Dashboard, KPI & CSV
# ---------------------------------------------------------------------------


@router.get("/tasks", dependencies=[Depends(require_user(P.ADMIN_MODERATION))])
def api_list_mapops_tasks(
    status: str | None = Query(default=None),
    assignee_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return {"items": list_mapops_tasks(db, status=status, assignee_id=assignee_id)}


@router.post("/tasks")
def api_create_mapops_task(
    req: MapOpsTaskCreateRequest,
    user: User = Depends(require_user(P.ADMIN_MODERATION)),
    db: Session = Depends(get_db),
):
    try:
        t = create_mapops_task(db, req, actor_id=user.id)
        return {"id": t.id, "title": t.title, "scope_type": t.scope_type, "priority": t.priority, "status": t.status}
    except TaskScopeConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/tasks/{task_id}")
def api_update_mapops_task(
    task_id: str,
    req: MapOpsTaskUpdateRequest,
    user: User = Depends(require_user(P.ADMIN_MODERATION)),
    db: Session = Depends(get_db),
):
    try:
        t = update_mapops_task(db, task_id, req, actor_id=user.id)
        return {"id": t.id, "status": t.status, "assignee_id": t.assignee_id, "audit_trail": t.audit_trail}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def process_pending_catalog_outbox(db: Session, *, actor_id: str | None = None, limit: int = 100) -> dict:
    """Idempotent outbox worker propagating catalog changes to routing and planner safely."""
    pending_events = db.scalars(
        select(CatalogOutboxEvent)
        .where(CatalogOutboxEvent.status == "pending")
        .order_by(CatalogOutboxEvent.created_at.asc())
        .limit(limit)
    ).all()

    processed_ids: list[str] = []
    affected_itineraries: set[str] = set()
    preserved_confirmed_bookings: set[str] = set()
    invalidated_cache_entries = 0

    for ev in pending_events:
        ev.attempts = (ev.attempts or 0) + 1
        poi_id = str((ev.payload or {}).get("poi_id") or (ev.aggregate_id if ev.aggregate_type == "poi" else ""))
        ent_id = str((ev.payload or {}).get("entrance_id") or "") or None

        # 1. Propagate route cache invalidation & routing_stale flag via the routing consumer
        if ev.event_type in {"PoiPublished", "EntranceChanged", "PoiMerged"} and poi_id:
            routing_event_type = "EntranceChanged" if ev.event_type == "EntranceChanged" else "PoiPublished"
            inv_res = process_invalidation_event(
                db,
                InvalidationEventRequest(
                    event_id=f"catalog-outbox-{ev.id}",
                    event_type=routing_event_type,  # type: ignore[arg-type]
                    poi_id=poi_id,
                    entrance_id=ent_id,
                ),
            )
            invalidated_cache_entries += inv_res.cache_entries_invalidated
            affected_itineraries.update(inv_res.affected_itinerary_ids)

            # Stamp catalog_stale & catalog_version on draft/preview/planned itineraries
            stop_itin_ids = db.scalars(
                select(ItineraryStop.itinerary_id).where(ItineraryStop.poi_id == poi_id)
            ).all()
            for itin_id in set(stop_itin_ids):
                itin = db.get(Itinerary, itin_id)
                if itin is None:
                    continue
                constraints = dict(itin.constraints or {})
                constraints["catalog_stale"] = True
                constraints["stale_catalog_version"] = ev.catalog_version
                constraints["stale_reason"] = ev.event_type
                itin.constraints = constraints
                affected_itineraries.add(itin.id)

            # CRITICAL: Confirmed bookings MUST NEVER be auto-cancelled!
            exp_ids = list(db.scalars(select(Experience.id).where(Experience.poi_id == poi_id)).all())
            if exp_ids:
                conf_bookings = db.scalars(
                    select(Booking).where(Booking.experience_id.in_(exp_ids), Booking.status == "confirmed")
                ).all()
                for bk in conf_bookings:
                    preserved_confirmed_bookings.add(bk.id)
                    db.add(
                        AuditLog(
                            id=str(uuid4()),
                            actor_id=actor_id,
                            action="catalog.booking.preserved_with_warning",
                            target_type="booking",
                            target_id=bk.id,
                            details={
                                "poi_id": poi_id,
                                "outbox_event_id": ev.id,
                                "event_type": ev.event_type,
                                "booking_status_preserved": bk.status,
                            },
                        )
                    )
        elif ev.event_type == "BoundaryVersionUpdated":
            invalidated_cache_entries += routing_cache.invalidate_by_tags({f"bver:{ev.boundary_version}"})

        ev.status = "processed"
        ev.processed_at = datetime.now(timezone.utc)
        processed_ids.append(ev.id)

    db.commit()
    return {
        "processed_count": len(processed_ids),
        "processed_event_ids": processed_ids,
        "cache_entries_invalidated": invalidated_cache_entries,
        "affected_itinerary_ids": sorted(affected_itineraries),
        "preserved_confirmed_booking_ids": sorted(preserved_confirmed_bookings),
    }


@router.post("/outbox/process")
def api_process_outbox(
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return process_pending_catalog_outbox(db, actor_id=user.id, limit=limit)


@router.get("/dashboard", dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))])
def api_get_catalog_dashboard(
    boundary_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return build_catalog_dashboard(db, boundary_version=boundary_version)


@router.get("/coverage", dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))])
def api_get_spatial_coverage(
    boundary_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return compute_spatial_coverage(db, boundary_version=boundary_version)


@router.get("/kpi", dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))])
def api_get_mapops_kpi(
    period_key: str = Query(default="2026-12", max_length=40),
    boundary_version: str | None = Query(default=None),
    lock_period: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return compute_mapops_kpi(db, period_key=period_key, boundary_version=boundary_version, lock_period=lock_period)


@router.get(
    "/export.csv",
    response_class=PlainTextResponse,
    dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))],
)
def api_export_catalog_csv(
    boundary_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    csv_body = export_catalog_dashboard_csv(db, boundary_version=boundary_version)
    return PlainTextResponse(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="urbannexa_geo_catalog_report.csv"'},
    )


@router.get("/benchmark", dependencies=[Depends(require_user(P.ADMIN_DASHBOARD))])
def api_run_catalog_benchmark(
    iterations: int = Query(default=10, ge=3, le=50),
    db: Session = Depends(get_db),
):
    return run_hybrid_spatial_benchmark_and_ablation(db, iterations=iterations)
