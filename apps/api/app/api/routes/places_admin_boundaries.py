"""Admin API endpoints for versioned administrative units, boundary manifests/validation, history, and H3 (M1-33..35, M1-37)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.api.guards import require_user
from app.api.permissions import P
from app.models.admin_geo_entities import (
    BoundaryManifest,
    BoundaryValidationIssue,
    IndexRebuildJob,
    M1AdministrativeBoundary,
    M1AdministrativeUnit,
    M1AdminH3Lookup,
    POIAdminSnapshot,
)
from app.models.entities import POI, User
from app.schemas.catalog_admin import (
    AdminUnitImportPayload,
    BoundaryDatasetImportPayload,
    BoundaryIssueResolvePayload,
    BoundaryPublishRequest,
    BoundaryRollbackRequest,
    H3EligibilityUpdateRequest,
    IndexRebuildRequest,
    KPIAdjustmentRequest,
    KPIPeriodCreateRequest,
    MapStagingImportRequest,
    MapStagingRowReviewRequest,
    POIAssignmentReviewRequest,
    UnitTransitionBatchPayload,
    WorkPackageCompleteRequest,
    WorkPackageCreateRequest,
    WorkPackageDisputeRequest,
    WorkPackageReassignRequest,
)
from app.services.catalog.admin_boundary_service import (
    aggregate_report_by_version,
    get_poi_history_by_version,
    import_administrative_units,
    import_boundary_dataset,
    normalize_admin_name,
    record_and_apply_transitions,
    resolve_boundary_issue,
    trace_unit_lineage,
)
from app.services.catalog.h3_service import (
    cell_boundary_geojson,
    children_cells,
    compute_h3_hierarchy,
    get_cell_resolution,
    parent_cell,
    validate_h3_cell,
)
from app.services.catalog.index_rebuild_service import rebuild_version_index, rollback_to_boundary_version
from app.services.catalog.index_strategy_service import inspect_index_strategy
from app.services.catalog.mapops_service import (
    complete_work_package,
    create_work_package,
    get_admin_unit_tree,
    get_h3_cell_detail,
    get_h3_overlay_geojson,
    get_work_package_detail,
    import_package_staging,
    list_package_staging_rows,
    list_work_packages,
    manage_work_package_dispute,
    preview_boundary_impact,
    publish_boundary_manifest,
    reassign_work_package,
    review_staging_row,
)
from app.services.catalog.pilot_boundaries_fixture import (
    PILOT_HISTORICAL_VERSION,
    build_current_pilot_boundaries_payload,
    build_current_pilot_units_payload,
    build_historical_units_payload,
    build_pilot_transition_payload,
)
from app.services.catalog.quality_kpi_service import (
    adjust_kpi_entry,
    compute_spatial_coverage,
    create_or_evaluate_kpi_period,
    evaluate_catalog_quality,
    export_mapops_report_csv,
    get_kpi_period_detail,
    get_mapops_dashboard,
    list_kpi_periods,
    score_poi_quality,
    set_h3_cell_eligibility,
)
from app.services.catalog.spatial_join_service import review_poi_admin_assignment

router = APIRouter(prefix="/api/admin/boundaries", tags=["M1 boundaries & H3"])


@router.post("/units/import", status_code=201)
def import_units(
    payload: AdminUnitImportPayload,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = import_administrative_units(db, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/units")
def list_units(
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
    version: str | None = Query(default=None, max_length=64),
    level: str | None = Query(default=None, pattern="^(province|district|ward)$"),
    parent_id: str | None = Query(default=None, max_length=36),
    q: str | None = Query(default=None, max_length=120),
):
    query = select(M1AdministrativeUnit)
    if version:
        query = query.where(M1AdministrativeUnit.version == version)
    if level:
        query = query.where(M1AdministrativeUnit.level == level)
    if parent_id:
        query = query.where(M1AdministrativeUnit.parent_id == parent_id)
    if q and q.strip():
        needle = f"%{normalize_admin_name(q)}%"
        raw_needle = f"%{q.strip()}%"
        query = query.where(
            M1AdministrativeUnit.normalized_name.ilike(needle) | M1AdministrativeUnit.code.ilike(raw_needle)
        )
    rows = db.scalars(query.order_by(M1AdministrativeUnit.version.desc(), M1AdministrativeUnit.code)).all()
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "level": row.level,
            "parent_id": row.parent_id,
            "version": row.version,
            "is_historical": row.is_historical,
            "status": row.status,
            "source_name": row.source_name,
            "source_uri": row.source_uri,
            "valid_from": row.valid_from,
            "valid_to": row.valid_to,
        }
        for row in rows
    ]


@router.get("/units/tree")
def get_units_tree(
    version: str = Query(min_length=1, max_length=64),
    q: str | None = Query(default=None, max_length=120),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return get_admin_unit_tree(db, version=version, q=q)


@router.post("/datasets/import", status_code=201)
def import_boundaries(
    payload: BoundaryDatasetImportPayload,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = import_boundary_dataset(db, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/manifests")
def list_manifests(
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(BoundaryManifest).order_by(BoundaryManifest.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "version": row.version,
            "source_name": row.source_name,
            "source_uri": row.source_uri,
            "license": row.license,
            "crs": row.crs,
            "checksum_sha256": row.checksum_sha256,
            "status": row.status,
            "summary": row.summary,
            "valid_from": row.valid_from,
            "valid_to": row.valid_to,
            "published_at": row.published_at,
        }
        for row in rows
    ]


@router.get("/preview-impact")
def preview_version_impact(
    target_version: str = Query(min_length=1, max_length=64),
    baseline_version: str | None = Query(default=None, max_length=64),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return preview_boundary_impact(db, target_version=target_version, baseline_version=baseline_version)


@router.post("/manifests/{version}/publish")
def publish_manifest(
    version: str,
    payload: BoundaryPublishRequest | None = None,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = publish_boundary_manifest(
        db,
        version=version,
        actor_id=actor.id,
        resolutions=payload.resolutions if payload else None,
    )
    db.commit()
    return result


@router.post("/pilot/load", status_code=201)
def load_pilot_boundaries(
    include_legacy: bool = True,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    """Convenience MapOps seed loader for Pilot 4-ward (and historical 2016.01) Saigon boundaries."""
    legacy_summary = None
    if include_legacy:
        import_administrative_units(db, build_historical_units_payload(), actor_id=actor.id)
        legacy_payload = BoundaryDatasetImportPayload(
            version=PILOT_HISTORICAL_VERSION,
            source_name="UrbanNexaAI Pilot Historical Boundaries (2016)",
            crs="EPSG:4326",
            publish=False,
            features=[
                {
                    "unit_code": "26734",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.684, 10.784], [106.715, 10.784], [106.715, 10.796], [106.684, 10.796], [106.684, 10.784]]],
                    },
                },
                {
                    "unit_code": "26740",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.697, 10.774], [106.715, 10.774], [106.715, 10.784], [106.697, 10.784], [106.697, 10.774]]],
                    },
                },
                {
                    "unit_code": "26743",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.684, 10.771], [106.697, 10.771], [106.697, 10.784], [106.684, 10.784], [106.684, 10.771]]],
                    },
                },
                {
                    "unit_code": "26752",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.684, 10.764], [106.715, 10.764], [106.715, 10.774], [106.697, 10.774], [106.697, 10.771], [106.684, 10.771], [106.684, 10.764]]],
                    },
                },
            ],
        )
        legacy_summary = import_boundary_dataset(db, legacy_payload, actor_id=actor.id)
    import_administrative_units(db, build_current_pilot_units_payload(), actor_id=actor.id)
    current_summary = import_boundary_dataset(
        db, build_current_pilot_boundaries_payload(publish=True), actor_id=actor.id
    )
    if include_legacy:
        record_and_apply_transitions(db, build_pilot_transition_payload(), actor_id=actor.id)
    rebuild_summary = rebuild_version_index(
        db,
        boundary_version=current_summary["version"],
        resolutions=[8, 9],
        scope="full",
        activate_version=True,
        actor_id=actor.id,
    )
    db.commit()
    return {
        "legacy": legacy_summary,
        "current": current_summary,
        "rebuild": rebuild_summary,
    }


@router.get("/polygons")
def list_boundary_polygons(
    version: str = Query(min_length=1, max_length=64),
    include_invalid: bool = False,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    query = (
        select(M1AdministrativeBoundary, M1AdministrativeUnit)
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdministrativeBoundary.unit_id)
        .where(M1AdministrativeBoundary.version == version)
    )
    if not include_invalid:
        query = query.where(M1AdministrativeBoundary.is_valid_geom.is_(True))
    rows = db.execute(query.order_by(M1AdministrativeUnit.code)).all()
    return [
        {
            "id": bnd.id,
            "unit_id": unit.id,
            "unit_code": unit.code,
            "unit_name": unit.name,
            "level": unit.level,
            "version": bnd.version,
            "crs": bnd.crs,
            "bbox": bnd.bbox,
            "area_sqkm": bnd.area_sqkm,
            "is_valid_geom": bnd.is_valid_geom,
            "validation_status": bnd.validation_status,
            "geometry": bnd.raw_geojson,
        }
        for bnd, unit in rows
    ]


@router.get("/issues")
def list_validation_issues(
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
    version: str | None = Query(default=None, max_length=64),
    status: str | None = Query(default="open", pattern="^(open|resolved|ignored)$"),
):
    query = select(BoundaryValidationIssue)
    if version:
        query = query.where(BoundaryValidationIssue.version == version)
    if status:
        query = query.where(BoundaryValidationIssue.status == status)
    rows = db.scalars(query.order_by(BoundaryValidationIssue.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "version": row.version,
            "boundary_id": row.boundary_id,
            "unit_id": row.unit_id,
            "related_unit_id": row.related_unit_id,
            "issue_type": row.issue_type,
            "severity": row.severity,
            "description": row.description,
            "details": row.details,
            "status": row.status,
            "resolution_note": row.resolution_note,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.post("/issues/{issue_id}/resolve")
def resolve_issue(
    issue_id: str,
    payload: BoundaryIssueResolvePayload,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = resolve_boundary_issue(db, issue_id, payload, actor_id=actor.id)
    db.commit()
    return result


@router.post("/transitions", status_code=201)
def create_and_apply_transitions(
    payload: UnitTransitionBatchPayload,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = record_and_apply_transitions(db, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/units/{unit_id}/lineage")
def get_unit_lineage(
    unit_id: str,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return trace_unit_lineage(db, unit_id)


@router.get("/pois/{poi_id}/history")
def get_poi_admin_history(
    poi_id: str,
    version: str | None = Query(default=None, max_length=64),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return get_poi_history_by_version(db, poi_id, version=version)


@router.get("/reports")
def get_versioned_report(
    version: str = Query(min_length=1, max_length=64),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return aggregate_report_by_version(db, version)


@router.get("/h3/inspect")
def inspect_h3_cell(
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    cell: str | None = Query(default=None, max_length=16),
    zoom: float | None = Query(default=None, ge=0, le=22),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
):
    if cell is not None:
        try:
            valid = validate_h3_cell(cell)
            res = get_cell_resolution(valid)
            return {
                "cell": valid,
                "resolution": res,
                "parent_r7": parent_cell(valid, 7) if res >= 7 else None,
                "parent_r8": parent_cell(valid, 8) if res >= 8 else None,
                "children_r9": children_cells(valid, 9) if res <= 9 else [],
                "geometry": cell_boundary_geojson(valid),
            }
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "INVALID_H3_CELL", "message": str(exc)}) from exc

    if latitude is None or longitude is None:
        raise HTTPException(
            status_code=422,
            detail={"code": "COORDINATES_OR_CELL_REQUIRED", "message": "Provide latitude/longitude or an H3 cell."},
        )
    hierarchy = compute_h3_hierarchy(latitude, longitude, zoom=zoom)
    active_cell = str(hierarchy["active_cell"])
    return {
        **hierarchy,
        "active_geometry": cell_boundary_geojson(active_cell),
    }


@router.post("/rebuild")
def rebuild_spatial_index(
    payload: IndexRebuildRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = rebuild_version_index(
        db,
        boundary_version=payload.boundary_version,
        resolutions=payload.resolutions,
        scope=payload.scope,
        activate_version=payload.activate_version,
        near_border_meters=payload.near_border_meters,
        preserve_manual_reviews=payload.preserve_manual_reviews,
        actor_id=actor.id,
    )
    db.commit()
    return result


@router.post("/rollback")
def rollback_boundary_version(
    payload: BoundaryRollbackRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = rollback_to_boundary_version(db, target_version=payload.target_version, actor_id=actor.id)
    db.commit()
    return result


@router.get("/lookup")
def list_h3_lookup(
    version: str = Query(min_length=1, max_length=64),
    res: int | None = Query(default=None, ge=7, le=11),
    cell: str | None = Query(default=None, max_length=16),
    unit_id: str | None = Query(default=None, max_length=36),
    intersection_type: str | None = Query(default=None, pattern="^(core|border)$"),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    query = (
        select(M1AdminH3Lookup, M1AdministrativeUnit.code, M1AdministrativeUnit.name)
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdminH3Lookup.unit_id)
        .where(M1AdminH3Lookup.boundary_version == version)
    )
    if res is not None:
        query = query.where(M1AdminH3Lookup.res == res)
    if cell:
        query = query.where(M1AdminH3Lookup.cell == cell.strip().lower())
    if unit_id:
        query = query.where(M1AdminH3Lookup.unit_id == unit_id)
    if intersection_type:
        query = query.where(M1AdminH3Lookup.intersection_type == intersection_type)
    rows = db.execute(query.order_by(M1AdminH3Lookup.res, M1AdminH3Lookup.cell, M1AdministrativeUnit.code).offset(offset).limit(limit)).all()
    return [
        {
            "cell": item.cell,
            "res": item.res,
            "unit_id": item.unit_id,
            "unit_code": code,
            "unit_name": name,
            "boundary_version": item.boundary_version,
            "intersection_type": item.intersection_type,
            "overlap_ratio": item.overlap_ratio,
        }
        for item, code, name in rows
    ]


@router.get("/assignments")
def list_poi_assignments(
    version: str = Query(min_length=1, max_length=64),
    status: str | None = Query(default=None, pattern="^(assigned|ambiguous|outside|unassigned)$"),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    query = (
        select(POIAdminSnapshot, POI.name, POI.latitude, POI.longitude, POI.h3_r9)
        .join(POI, POI.id == POIAdminSnapshot.poi_id)
        .where(POIAdminSnapshot.boundary_version == version)
    )
    if status:
        query = query.where(POIAdminSnapshot.assignment_status == status)
    rows = db.execute(query.order_by(POI.name).offset(offset).limit(limit)).all()
    return [
        {
            "poi_id": snap.poi_id,
            "poi_name": poi_name,
            "latitude": lat,
            "longitude": lon,
            "h3_r9": h3_r9,
            "boundary_version": snap.boundary_version,
            "admin_unit_id": snap.admin_unit_id,
            "admin_unit_code": snap.admin_unit_code,
            "admin_unit_name": snap.admin_unit_name,
            "assignment_status": snap.assignment_status,
            "assignment_reason": snap.assignment_reason,
            "candidate_units": snap.candidate_units,
            "is_current": snap.is_current,
            "reviewed_at": snap.reviewed_at,
            "review_note": snap.review_note,
        }
        for snap, poi_name, lat, lon, h3_r9 in rows
    ]


@router.post("/assignments/{poi_id}/review")
def adjudicate_poi_assignment(
    poi_id: str,
    payload: POIAssignmentReviewRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = review_poi_admin_assignment(
        db,
        poi_id=poi_id,
        boundary_version=payload.boundary_version,
        action=payload.action,
        unit_id=payload.unit_id,
        note=payload.note,
        actor_id=actor.id,
    )
    db.commit()
    return result


@router.get("/rebuild-jobs")
def list_rebuild_jobs(
    version: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    query = select(IndexRebuildJob)
    if version:
        query = query.where(IndexRebuildJob.boundary_version == version)
    rows = db.scalars(query.order_by(IndexRebuildJob.created_at.desc()).limit(limit)).all()
    return [
        {
            "id": row.id,
            "boundary_version": row.boundary_version,
            "resolutions": row.resolutions,
            "scope": row.scope,
            "status": row.status,
            "lookup_rows_written": row.lookup_rows_written,
            "pois_processed": row.pois_processed,
            "pois_assigned": row.pois_assigned,
            "pois_ambiguous": row.pois_ambiguous,
            "pois_outside": row.pois_outside,
            "created_at": row.created_at,
            "completed_at": row.completed_at,
        }
        for row in rows
    ]


@router.get("/index-strategy")
def get_index_strategy(
    version: str | None = Query(default=None, max_length=64),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return inspect_index_strategy(db, boundary_version=version)


@router.get("/h3/overlay")
def get_boundary_h3_overlay(
    version: str = Query(min_length=1, max_length=64),
    zoom: float | None = Query(default=None, ge=0, le=22),
    res: int | None = Query(default=None, ge=7, le=11),
    intersection_type: str | None = Query(default=None, pattern="^(core|border)$"),
    min_lon: float | None = Query(default=None, ge=-180, le=180),
    min_lat: float | None = Query(default=None, ge=-90, le=90),
    max_lon: float | None = Query(default=None, ge=-180, le=180),
    max_lat: float | None = Query(default=None, ge=-90, le=90),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    bbox = (
        [min_lon, min_lat, max_lon, max_lat]
        if None not in (min_lon, min_lat, max_lon, max_lat)
        else None
    )
    return get_h3_overlay_geojson(
        db,
        version=version,
        zoom=zoom,
        res=res,
        intersection_type=intersection_type,
        bbox=bbox,
    )


@router.get("/h3/cells/{cell}")
def inspect_h3_cell_multi_unit_detail(
    cell: str,
    version: str = Query(min_length=1, max_length=64),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return get_h3_cell_detail(db, cell=cell, version=version)


@router.get("/work-packages")
def list_map_work_packages(
    version: str | None = Query(default=None, max_length=64),
    status: str | None = Query(
        default=None,
        pattern="^(open|in_progress|in_review|disputed|completed|cancelled)$",
    ),
    owner_team: str | None = Query(default=None, max_length=120),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return list_work_packages(db, boundary_version=version, status=status, owner_team=owner_team)


@router.post("/work-packages", status_code=201)
def create_map_work_package(
    payload: WorkPackageCreateRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = create_work_package(db, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/work-packages/{package_id}")
def get_map_work_package_detail(
    package_id: str,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return get_work_package_detail(db, package_id)


@router.post("/work-packages/{package_id}/reassign")
def reassign_map_work_package(
    package_id: str,
    payload: WorkPackageReassignRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = reassign_work_package(db, package_id, payload, actor_id=actor.id)
    db.commit()
    return result


@router.post("/work-packages/{package_id}/dispute")
def handle_map_work_package_dispute(
    package_id: str,
    payload: WorkPackageDisputeRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = manage_work_package_dispute(db, package_id, payload, actor_id=actor.id)
    db.commit()
    return result


@router.post("/work-packages/{package_id}/staging/import")
def import_map_staging(
    package_id: str,
    payload: MapStagingImportRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)),
    db: Session = Depends(get_db),
):
    result = import_package_staging(db, package_id, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/work-packages/{package_id}/staging")
def get_map_staging_rows(
    package_id: str,
    status: str | None = Query(
        default=None,
        pattern="^(pending_review|approved_new|approved_update|rejected|invalid|accepted_into_catalog)$",
    ),
    actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)),
    db: Session = Depends(get_db),
):
    return list_package_staging_rows(db, package_id, status=status)


@router.post("/work-packages/{package_id}/staging/{row_id}/review")
def review_map_staging_row(
    package_id: str,
    row_id: str,
    payload: MapStagingRowReviewRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACE_IMPORT)),
    db: Session = Depends(get_db),
):
    result = review_staging_row(db, package_id, row_id, payload, actor_id=actor.id)
    db.commit()
    return result


@router.post("/work-packages/{package_id}/complete")
def accept_and_complete_map_work_package(
    package_id: str,
    payload: WorkPackageCompleteRequest | None = None,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = complete_work_package(
        db,
        package_id,
        payload or WorkPackageCompleteRequest(),
        actor_id=actor.id,
    )
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Cụm 6: Quality Scores, Spatial Coverage, KPI Leaderboard & CSV Reports
# ---------------------------------------------------------------------------


@router.get("/quality/pois")
def list_poi_quality_scores(
    version: str | None = Query(default=None, max_length=64),
    persist: bool = False,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    rows = evaluate_catalog_quality(db, boundary_version=version, persist=persist)
    if persist:
        db.commit()
    return rows


@router.get("/quality/pois/{poi_id}")
def get_single_poi_quality(
    poi_id: str,
    version: str | None = Query(default=None, max_length=64),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    poi = db.get(POI, poi_id)
    if poi is None:
        raise HTTPException(status_code=404, detail={"code": "POI_NOT_FOUND", "message": "POI not found."})
    return score_poi_quality(db, poi, boundary_version=version)


@router.get("/coverage")
def get_spatial_coverage(
    version: str = Query(min_length=1, max_length=64),
    unit_id: str | None = Query(default=None, max_length=36),
    only_verified: bool = True,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return compute_spatial_coverage(db, boundary_version=version, unit_id=unit_id, only_verified=only_verified)


@router.post("/coverage/eligibility")
def update_h3_eligibility(
    payload: H3EligibilityUpdateRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = set_h3_cell_eligibility(db, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/kpi/periods")
def get_kpi_periods(
    version: str | None = Query(default=None, max_length=64),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return list_kpi_periods(db, boundary_version=version)


@router.post("/kpi/periods")
def compute_kpi_period(
    payload: KPIPeriodCreateRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = create_or_evaluate_kpi_period(db, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/kpi/periods/{period_id}")
def get_kpi_period(
    period_id: str,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return get_kpi_period_detail(db, period_id)


@router.post("/kpi/periods/{period_id}/entries/{entry_id}/adjust")
def adjust_kpi_score(
    period_id: str,
    entry_id: str,
    payload: KPIAdjustmentRequest,
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    result = adjust_kpi_entry(db, period_id, entry_id, payload, actor_id=actor.id)
    db.commit()
    return result


@router.get("/dashboard")
def get_mapops_quality_dashboard(
    version: str = Query(min_length=1, max_length=64),
    unit_id: str | None = Query(default=None, max_length=36),
    period_id: str | None = Query(default=None, max_length=36),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    return get_mapops_dashboard(db, boundary_version=version, unit_id=unit_id, period_id=period_id)


@router.get("/reports/export.csv")
def export_mapops_csv(
    version: str = Query(min_length=1, max_length=64),
    period_id: str | None = Query(default=None, max_length=36),
    actor: User = Depends(require_user(P.ADMIN_PLACES)),
    db: Session = Depends(get_db),
):
    csv_body = export_mapops_report_csv(db, boundary_version=version, period_id=period_id)
    return Response(
        content=csv_body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="mapops-report-{version}.csv"'},
    )
