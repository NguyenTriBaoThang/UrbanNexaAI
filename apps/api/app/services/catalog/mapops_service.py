"""MapOps backend service for Cụm 5: boundary tree/preview/publish, H3 overlay, work packages, and staging (M1-49..52)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import HTTPException
from geoalchemy2.elements import WKTElement
from shapely.geometry import Point
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.admin_geo_entities import (
    BoundaryManifest,
    BoundaryValidationIssue,
    M1AdministrativeUnit,
    M1AdminH3Lookup,
    MapStagingRow,
    MapWorkPackage,
    MapWorkPackageEvent,
    MapWorkPackageScopeLock,
    POIAdminSnapshot,
)
from app.models.entities import AuditLog, Evidence, POI
from app.schemas.catalog_admin import (
    MapStagingImportRequest,
    MapStagingRowReviewRequest,
    WorkPackageCompleteRequest,
    WorkPackageCreateRequest,
    WorkPackageDisputeRequest,
    WorkPackageReassignRequest,
)
from app.services.catalog.admin_boundary_service import normalize_admin_name
from app.services.catalog.dedup_service import _fold_text
from app.services.catalog.h3_lookup_service import cover_polygon_with_h3
from app.services.catalog.h3_service import (
    PRIMARY_RES,
    cell_boundary_geojson,
    get_cell_resolution,
    grid_disk_cells,
    latlng_to_h3,
    resolution_for_zoom,
    validate_h3_cell,
)
from app.services.catalog.index_rebuild_service import rebuild_version_index, sync_poi_spatial_fields
from app.services.catalog.spatial_join_service import evaluate_point_assignment, load_valid_boundaries
from app.services.evidence_service import REQUIRED_FIELDS

_ACTIVE_PACKAGE_STATUSES = {"open", "in_progress", "in_review", "disputed"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fail(code: str, message: str, status_code: int = 409, **extra: Any) -> None:
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message, **extra})


def _sha256(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _audit(db: Session, actor_id: str | None, action: str, target_type: str, target_id: str, details: dict) -> None:
    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            created_at=_now(),
        )
    )


# ---------------------------------------------------------------------------
# M1-49: Administrative Unit Tree, Preview Impact & Manifest Publish
# ---------------------------------------------------------------------------


def get_admin_unit_tree(db: Session, *, version: str, q: str | None = None) -> dict[str, Any]:
    """Return hierarchical tree of administrative units for a boundary version with POI counts (M1-49)."""
    units = db.scalars(
        select(M1AdministrativeUnit)
        .where(M1AdministrativeUnit.version == version)
        .order_by(M1AdministrativeUnit.code)
    ).all()
    if not units:
        return {"version": version, "total_units": 0, "items": []}

    snap_counts = dict(
        db.execute(
            select(POIAdminSnapshot.admin_unit_id, func.count(POIAdminSnapshot.id))
            .where(
                POIAdminSnapshot.boundary_version == version,
                POIAdminSnapshot.admin_unit_id.is_not(None),
            )
            .group_by(POIAdminSnapshot.admin_unit_id)
        ).all()
    )
    fallback_counts = dict(
        db.execute(
            select(POI.m1_admin_unit_id, func.count(POI.id))
            .where(POI.m1_boundary_version == version, POI.m1_admin_unit_id.is_not(None))
            .group_by(POI.m1_admin_unit_id)
        ).all()
    )
    counts = snap_counts or fallback_counts

    needle = normalize_admin_name(q) if q and q.strip() else ""
    raw_needle = q.strip().casefold() if q and q.strip() else ""

    by_id = {u.id: u for u in units}
    children_map: dict[str | None, list[M1AdministrativeUnit]] = defaultdict(list)
    for u in units:
        children_map[u.parent_id].append(u)

    visible_ids: set[str] | None = None
    if needle:
        matched_ids = {
            u.id
            for u in units
            if needle in u.normalized_name or raw_needle in u.code.casefold()
        }
        visible_ids = set(matched_ids)
        for mid in matched_ids:
            cur = by_id.get(mid)
            while cur and cur.parent_id and cur.parent_id in by_id:
                visible_ids.add(cur.parent_id)
                cur = by_id[cur.parent_id]
        stack = list(matched_ids)
        while stack:
            nid = stack.pop()
            for ch in children_map.get(nid, ()):
                if ch.id not in visible_ids:
                    visible_ids.add(ch.id)
                    stack.append(ch.id)

    def _build_node(unit: M1AdministrativeUnit) -> dict[str, Any]:
        child_nodes = [
            _build_node(ch)
            for ch in children_map.get(unit.id, ())
            if visible_ids is None or ch.id in visible_ids
        ]
        direct_pois = int(counts.get(unit.id, 0))
        subtree_pois = direct_pois + sum(int(c["subtree_poi_count"]) for c in child_nodes)
        return {
            "id": unit.id,
            "code": unit.code,
            "name": unit.name,
            "level": unit.level,
            "parent_id": unit.parent_id,
            "version": unit.version,
            "is_historical": unit.is_historical,
            "status": unit.status,
            "direct_poi_count": direct_pois,
            "subtree_poi_count": subtree_pois,
            "children": child_nodes,
        }

    roots = [
        _build_node(u)
        for u in units
        if (u.parent_id is None or u.parent_id not in by_id) and (visible_ids is None or u.id in visible_ids)
    ]
    return {
        "version": version,
        "total_units": len(units),
        "matched_count": len(visible_ids) if visible_ids is not None else len(units),
        "items": roots,
    }


def preview_boundary_impact(
    db: Session,
    *,
    target_version: str,
    baseline_version: str | None = None,
) -> dict[str, Any]:
    """Preview affected POIs and unit count deltas before publishing a boundary version (M1-49)."""
    manifest = db.scalar(select(BoundaryManifest).where(BoundaryManifest.version == target_version))
    if manifest is None:
        _fail("BOUNDARY_VERSION_NOT_FOUND", f"Boundary version {target_version!r} not found.", 404)

    open_error_issues = (
        db.scalar(
            select(func.count(BoundaryValidationIssue.id)).where(
                BoundaryValidationIssue.version == target_version,
                BoundaryValidationIssue.status == "open",
                BoundaryValidationIssue.severity == "error",
            )
        )
        or 0
    )
    open_warning_issues = (
        db.scalar(
            select(func.count(BoundaryValidationIssue.id)).where(
                BoundaryValidationIssue.version == target_version,
                BoundaryValidationIssue.status == "open",
                BoundaryValidationIssue.severity == "warning",
            )
        )
        or 0
    )

    loaded_target = load_valid_boundaries(db, target_version)
    pois = db.scalars(
        select(POI).where(~POI.verification_status.in_(("hidden", "rejected"))).order_by(POI.name)
    ).all()

    baseline_snaps: dict[str, POIAdminSnapshot] = {}
    if baseline_version:
        baseline_snaps = {
            row.poi_id: row
            for row in db.scalars(
                select(POIAdminSnapshot).where(POIAdminSnapshot.boundary_version == baseline_version)
            ).all()
        }

    target_unit_ids = {
        row.id: row
        for row in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.version == target_version)).all()
    }
    baseline_units = {
        row.id: row
        for row in db.scalars(
            select(M1AdministrativeUnit).where(
                M1AdministrativeUnit.version == baseline_version
                if baseline_version
                else M1AdministrativeUnit.id.in_({p.m1_admin_unit_id for p in pois if p.m1_admin_unit_id})
            )
        ).all()
    }

    before_counts: dict[str, int] = defaultdict(int)
    after_counts: dict[str, int] = defaultdict(int)
    assigned_count = ambiguous_count = outside_count = changed_count = 0
    sample_changes: list[dict[str, Any]] = []

    for poi in pois:
        old_snap = baseline_snaps.get(poi.id)
        old_unit_id = old_snap.admin_unit_id if old_snap else poi.m1_admin_unit_id
        old_unit = baseline_units.get(old_unit_id) if old_unit_id else None
        old_code = old_snap.admin_unit_code if old_snap else (old_unit.code if old_unit else None)
        old_name = old_snap.admin_unit_name if old_snap else (old_unit.name if old_unit else poi.district)
        old_label = f"{old_code or '—'} · {old_name or 'Chưa gán'}"
        before_counts[old_label] += 1

        outcome = evaluate_point_assignment(poi.latitude, poi.longitude, loaded_target)
        if outcome.assignment_status == "assigned" and outcome.unit is not None:
            assigned_count += 1
            after_label = f"{outcome.unit.code} · {outcome.unit.name}"
        elif outcome.assignment_status == "ambiguous":
            ambiguous_count += 1
            after_label = "Mơ hồ (gần biên / chồng lấn)"
        else:
            outside_count += 1
            after_label = "Ngoài phạm vi"
        after_counts[after_label] += 1

        new_code = outcome.unit.code if outcome.unit else None
        new_name = outcome.unit.name if outcome.unit else None
        old_status = old_snap.assignment_status if old_snap else poi.admin_assignment_status
        is_changed = (old_code != new_code) or (old_status != outcome.assignment_status)
        if is_changed:
            changed_count += 1
            if len(sample_changes) < 100:
                sample_changes.append(
                    {
                        "poi_id": poi.id,
                        "poi_name": poi.name,
                        "old_unit_code": old_code,
                        "old_unit_name": old_name,
                        "old_status": old_status,
                        "new_unit_code": new_code,
                        "new_unit_name": new_name,
                        "new_status": outcome.assignment_status,
                        "reason": outcome.assignment_reason,
                    }
                )

    return {
        "target_version": target_version,
        "target_status": manifest.status,
        "baseline_version": baseline_version,
        "target_unit_count": len(target_unit_ids),
        "valid_polygon_count": len(loaded_target),
        "open_error_issues": int(open_error_issues),
        "open_warning_issues": int(open_warning_issues),
        "can_publish": open_error_issues == 0 and len(loaded_target) > 0,
        "total_pois_evaluated": len(pois),
        "affected_poi_count": changed_count,
        "projected_counts": {
            "assigned": assigned_count,
            "ambiguous": ambiguous_count,
            "outside": outside_count,
        },
        "before_by_unit": dict(sorted(before_counts.items())),
        "after_by_unit": dict(sorted(after_counts.items())),
        "sample_changes": sample_changes,
    }


def publish_boundary_manifest(
    db: Session,
    *,
    version: str,
    actor_id: str,
    resolutions: list[int] | None = None,
) -> dict[str, Any]:
    """Validate and publish a boundary version as active, triggering H3 + POI snapshot rebuild (M1-49)."""
    manifest = db.scalar(select(BoundaryManifest).where(BoundaryManifest.version == version))
    if manifest is None:
        _fail("BOUNDARY_VERSION_NOT_FOUND", f"Boundary version {version!r} not found.", 404)

    open_errors = (
        db.scalar(
            select(func.count(BoundaryValidationIssue.id)).where(
                BoundaryValidationIssue.version == version,
                BoundaryValidationIssue.status == "open",
                BoundaryValidationIssue.severity == "error",
            )
        )
        or 0
    )
    if open_errors > 0:
        _fail(
            "OPEN_BOUNDARY_ISSUES",
            f"Cannot publish boundary version {version!r} while {open_errors} error-level geometry issue(s) remain open.",
        )

    other_published = db.scalars(
        select(BoundaryManifest).where(BoundaryManifest.status == "published", BoundaryManifest.version != version)
    ).all()
    archived_versions = [m.version for m in other_published]
    for prev in other_published:
        prev.status = "archived"

    manifest.status = "published"
    manifest.published_by = actor_id
    manifest.published_at = _now()

    rebuild_summary = rebuild_version_index(
        db,
        boundary_version=version,
        resolutions=resolutions or [8, 9],
        scope="full",
        activate_version=True,
        near_border_meters=2.0,
        preserve_manual_reviews=True,
        actor_id=actor_id,
    )
    _audit(
        db,
        actor_id,
        "boundary_manifest.published",
        "boundary_manifest",
        version,
        {"archived_versions": archived_versions, "rebuild_job_id": rebuild_summary["job_id"]},
    )
    return {
        "version": version,
        "status": manifest.status,
        "published_at": manifest.published_at,
        "archived_versions": archived_versions,
        "rebuild": rebuild_summary,
    }


# ---------------------------------------------------------------------------
# M1-50: H3 Overlay GeoJSON + Multi-Unit Border Cell Inspector
# ---------------------------------------------------------------------------


def _bbox_contains(cell_geojson: dict, bbox: list[float]) -> bool:
    min_lon, min_lat, max_lon, max_lat = bbox
    ring = (cell_geojson.get("coordinates") or [[]])[0]
    for lon, lat in ring:
        if min_lon <= lon <= max_lon and min_lat <= lat <= max_lat:
            return True
    return False


def get_h3_overlay_geojson(
    db: Session,
    *,
    version: str,
    zoom: float | None = None,
    res: int | None = None,
    intersection_type: str | None = None,
    bbox: list[float] | None = None,
) -> dict[str, Any]:
    """Return H3 hex GeoJSON overlay colored by `core` / `border` with intersecting units per hex (M1-50)."""
    active_res = res if res is not None else resolution_for_zoom(zoom if zoom is not None else 15.0)
    rows = db.execute(
        select(M1AdminH3Lookup, M1AdministrativeUnit.code, M1AdministrativeUnit.name)
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdminH3Lookup.unit_id)
        .where(M1AdminH3Lookup.boundary_version == version, M1AdminH3Lookup.res == active_res)
        .order_by(M1AdminH3Lookup.cell, M1AdministrativeUnit.code)
    ).all()

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if rows:
        for item, code, name in rows:
            grouped[item.cell].append(
                {
                    "unit_id": item.unit_id,
                    "unit_code": code,
                    "unit_name": name,
                    "intersection_type": item.intersection_type,
                    "overlap_ratio": item.overlap_ratio,
                }
            )
    else:
        # Dynamically compute cover for zoom resolutions not stored directly in AdminH3Lookup (e.g. R7 or R10)
        loaded = load_valid_boundaries(db, version)
        if loaded and active_res <= 10:
            for bnd in loaded:
                for cell_id, (itype, ratio) in cover_polygon_with_h3(bnd.geom, active_res).items():
                    grouped[str(cell_id)].append(
                        {
                            "unit_id": bnd.unit.id,
                            "unit_code": bnd.unit.code,
                            "unit_name": bnd.unit.name,
                            "intersection_type": itype,
                            "overlap_ratio": ratio,
                        }
                    )

    pois = db.scalars(
        select(POI).where(~POI.verification_status.in_(("hidden", "rejected")))
    ).all()
    poi_counts: dict[str, int] = defaultdict(int)
    for poi in pois:
        cell_id = (poi.h3_r9 or latlng_to_h3(poi.latitude, poi.longitude, PRIMARY_RES)) if active_res == 9 else latlng_to_h3(poi.latitude, poi.longitude, active_res)
        poi_counts[cell_id] += 1

    features = []
    for cell_id, units in sorted(grouped.items()):
        has_border = any(u["intersection_type"] == "border" for u in units) or len(units) > 1
        cell_type = "border" if has_border else "core"
        if intersection_type and cell_type != intersection_type:
            continue
        geom = cell_boundary_geojson(cell_id)
        if bbox and not _bbox_contains(geom, bbox):
            continue
        features.append(
            {
                "type": "Feature",
                "id": cell_id,
                "geometry": geom,
                "properties": {
                    "h3_cell": cell_id,
                    "res": active_res,
                    "intersection_type": cell_type,
                    "unit_count": len(units),
                    "units": units,
                    "poi_count": int(poi_counts.get(cell_id, 0)),
                },
            }
        )
        if len(features) >= 2500:
            break

    return {
        "boundary_version": version,
        "res": active_res,
        "feature_count": len(features),
        "feature_collection": {"type": "FeatureCollection", "features": features},
    }


def get_h3_cell_detail(db: Session, *, cell: str, version: str) -> dict[str, Any]:
    """Inspect a clicked H3 hex: intersecting admin units + actual POIs with coordinate-true unit labels (M1-50)."""
    try:
        valid = validate_h3_cell(cell)
    except ValueError as exc:
        _fail("INVALID_H3_CELL", str(exc), 422)
    res = get_cell_resolution(valid)

    lookup_rows = db.execute(
        select(M1AdminH3Lookup, M1AdministrativeUnit.code, M1AdministrativeUnit.name)
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdminH3Lookup.unit_id)
        .where(
            M1AdminH3Lookup.boundary_version == version,
            M1AdminH3Lookup.cell == valid,
            M1AdminH3Lookup.res == res,
        )
        .order_by(M1AdminH3Lookup.overlap_ratio.desc(), M1AdministrativeUnit.code)
    ).all()

    units: list[dict[str, Any]] = [
        {
            "unit_id": item.unit_id,
            "unit_code": code,
            "unit_name": name,
            "intersection_type": item.intersection_type,
            "overlap_ratio": item.overlap_ratio,
        }
        for item, code, name in lookup_rows
    ]
    if not units:
        # Compute intersection dynamically on the fly for any resolution
        from shapely.geometry import shape

        cell_poly = shape(cell_boundary_geojson(valid))
        cell_area = max(cell_poly.area, 1e-18)
        for bnd in load_valid_boundaries(db, version):
            if not bnd.geom.intersects(cell_poly):
                continue
            inter = bnd.geom.intersection(cell_poly)
            if inter.area <= 1e-12:
                continue
            ratio = min(1.0, round(inter.area / cell_area, 6))
            units.append(
                {
                    "unit_id": bnd.unit.id,
                    "unit_code": bnd.unit.code,
                    "unit_name": bnd.unit.name,
                    "intersection_type": "core" if bnd.geom.covers(cell_poly) else "border",
                    "overlap_ratio": ratio,
                }
            )
        units.sort(key=lambda u: (-float(u["overlap_ratio"]), str(u["unit_code"])))

    pois = db.scalars(
        select(POI).where(~POI.verification_status.in_(("hidden", "rejected"))).order_by(POI.name)
    ).all()
    matching_pois = [
        p
        for p in pois
        if ((p.h3_r9 or latlng_to_h3(p.latitude, p.longitude, PRIMARY_RES)) if res == 9 else latlng_to_h3(p.latitude, p.longitude, res)) == valid
    ]
    poi_ids = [p.id for p in matching_pois]
    snaps = (
        {
            s.poi_id: s
            for s in db.scalars(
                select(POIAdminSnapshot).where(
                    POIAdminSnapshot.boundary_version == version,
                    POIAdminSnapshot.poi_id.in_(poi_ids),
                )
            ).all()
        }
        if poi_ids
        else {}
    )

    cell_type = "border" if any(u["intersection_type"] == "border" for u in units) or len(units) > 1 else ("core" if units else "outside")
    return {
        "cell": valid,
        "res": res,
        "boundary_version": version,
        "intersection_type": cell_type,
        "units": units,
        "pois": [
            {
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "h3_r9": p.h3_r9,
                "verification_status": p.verification_status,
                "true_admin_unit_id": snaps[p.id].admin_unit_id if p.id in snaps else p.m1_admin_unit_id,
                "true_admin_unit_code": snaps[p.id].admin_unit_code if p.id in snaps else None,
                "true_admin_unit_name": snaps[p.id].admin_unit_name if p.id in snaps else p.district,
                "assignment_status": snaps[p.id].assignment_status if p.id in snaps else p.admin_assignment_status,
            }
            for p in matching_pois
        ],
    }


# ---------------------------------------------------------------------------
# M1-51: Work Packages, Exclusive Scope Locks, Reassignment & Disputes
# ---------------------------------------------------------------------------


def _serialize_package(
    pkg: MapWorkPackage,
    unit_map: dict[str, M1AdministrativeUnit] | None = None,
    staging_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    unit = unit_map.get(pkg.unit_id) if (unit_map and pkg.unit_id) else None
    return {
        "id": pkg.id,
        "title": pkg.title,
        "boundary_version": pkg.boundary_version,
        "scope_type": pkg.scope_type,
        "unit_id": pkg.unit_id,
        "unit_code": unit.code if unit else None,
        "unit_name": unit.name if unit else None,
        "cell_ids": pkg.cell_ids,
        "owner_team": pkg.owner_team,
        "owner_user_id": pkg.owner_user_id,
        "reviewer_id": pkg.reviewer_id,
        "deadline": pkg.deadline,
        "status": pkg.status,
        "dispute_note": pkg.dispute_note,
        "reassignment_reason": pkg.reassignment_reason,
        "notes": pkg.notes,
        "staging_counts": staging_counts or {},
        "created_at": pkg.created_at,
        "updated_at": pkg.updated_at,
        "completed_at": pkg.completed_at,
    }


def _check_and_create_locks(
    db: Session,
    *,
    package: MapWorkPackage,
    cell_ids: list[str],
    unit_scope: str,
) -> None:
    """Acquire exclusive scope locks for a work package, failing with 409 on any overlap with open packages."""
    existing_locks = db.scalars(
        select(MapWorkPackageScopeLock).where(
            MapWorkPackageScopeLock.boundary_version == package.boundary_version,
            MapWorkPackageScopeLock.cell.in_(cell_ids),
            MapWorkPackageScopeLock.package_id != package.id,
        )
    ).all()

    conflicts: list[dict[str, Any]] = []
    for lock in existing_locks:
        if unit_scope == "*" or lock.unit_scope == "*" or lock.unit_scope == unit_scope:
            other_pkg = db.get(MapWorkPackage, lock.package_id)
            conflicts.append(
                {
                    "cell": lock.cell,
                    "unit_scope": lock.unit_scope,
                    "existing_package_id": lock.package_id,
                    "existing_owner_team": other_pkg.owner_team if other_pkg else None,
                    "existing_status": other_pkg.status if other_pkg else None,
                }
            )
    if conflicts:
        _fail(
            "WORK_PACKAGE_SCOPE_CONFLICT",
            f"Scope conflicts with {len(conflicts)} active work package lock(s); two teams cannot claim overlapping open scopes.",
            409,
            conflicts=conflicts,
        )

    for cell in cell_ids:
        db.add(
            MapWorkPackageScopeLock(
                id=str(uuid4()),
                package_id=package.id,
                boundary_version=package.boundary_version,
                cell=cell,
                unit_scope=unit_scope,
                created_at=_now(),
            )
        )
    try:
        db.flush()
    except IntegrityError as exc:
        _fail("WORK_PACKAGE_SCOPE_CONFLICT", "Concurrent package claimed an overlapping scope.", 409)
        raise exc


def create_work_package(db: Session, payload: WorkPackageCreateRequest, *, actor_id: str) -> dict[str, Any]:
    """Create a MapOps spatial work package over cell clusters or cell-unit intersections (M1-51)."""
    normalized_cells: list[str] = []
    seen_cells: set[str] = set()
    for raw_cell in payload.cell_ids:
        try:
            valid = validate_h3_cell(raw_cell)
        except ValueError as exc:
            _fail("INVALID_H3_CELL", str(exc), 422)
        if valid not in seen_cells:
            seen_cells.add(valid)
            normalized_cells.append(valid)
    normalized_cells.sort()

    unit: M1AdministrativeUnit | None = None
    if payload.scope_type == "cell_unit_intersection":
        if not payload.unit_id:
            _fail("UNIT_ID_REQUIRED", "cell_unit_intersection packages require unit_id.", 422)
        unit = db.get(M1AdministrativeUnit, payload.unit_id)
        if unit is None or unit.version != payload.boundary_version:
            _fail(
                "ADMIN_UNIT_NOT_FOUND",
                f"Unit {payload.unit_id!r} does not exist in version {payload.boundary_version!r}.",
                404,
            )
    elif payload.unit_id:
        unit = db.get(M1AdministrativeUnit, payload.unit_id)

    unit_scope = unit.id if (payload.scope_type == "cell_unit_intersection" and unit is not None) else "*"

    pkg = MapWorkPackage(
        id=str(uuid4()),
        title=payload.title.strip(),
        boundary_version=payload.boundary_version,
        scope_type=payload.scope_type,
        unit_id=unit.id if unit else payload.unit_id,
        cell_ids=normalized_cells,
        owner_team=payload.owner_team.strip(),
        owner_user_id=payload.owner_user_id,
        reviewer_id=payload.reviewer_id,
        deadline=payload.deadline,
        status="open",
        notes=payload.notes.strip(),
        created_by=actor_id,
    )
    db.add(pkg)
    db.flush()

    _check_and_create_locks(db, package=pkg, cell_ids=normalized_cells, unit_scope=unit_scope)

    db.add(
        MapWorkPackageEvent(
            id=str(uuid4()),
            package_id=pkg.id,
            event_type="created",
            actor_id=actor_id,
            to_owner=pkg.owner_team,
            note=pkg.notes or "Created MapOps work package",
            details={"scope_type": pkg.scope_type, "cell_ids": normalized_cells, "unit_scope": unit_scope},
            created_at=_now(),
        )
    )
    _audit(
        db,
        actor_id,
        "map_work_package.created",
        "map_work_package",
        pkg.id,
        {"owner_team": pkg.owner_team, "scope_type": pkg.scope_type, "cell_ids": normalized_cells},
    )
    return _serialize_package(pkg, {unit.id: unit} if unit else {})


def list_work_packages(
    db: Session,
    *,
    boundary_version: str | None = None,
    status: str | None = None,
    owner_team: str | None = None,
) -> list[dict[str, Any]]:
    query = select(MapWorkPackage)
    if boundary_version:
        query = query.where(MapWorkPackage.boundary_version == boundary_version)
    if status:
        query = query.where(MapWorkPackage.status == status)
    if owner_team and owner_team.strip():
        query = query.where(MapWorkPackage.owner_team == owner_team.strip())
    rows = db.scalars(query.order_by(MapWorkPackage.created_at.desc())).all()
    unit_ids = {r.unit_id for r in rows if r.unit_id}
    unit_map = {u.id: u for u in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.id.in_(unit_ids))).all()} if unit_ids else {}
    pkg_ids = [r.id for r in rows]
    counts_by_pkg: dict[str, dict[str, int]] = defaultdict(dict)
    if pkg_ids:
        for pid, st, cnt in db.execute(
            select(MapStagingRow.package_id, MapStagingRow.status, func.count(MapStagingRow.id))
            .where(MapStagingRow.package_id.in_(pkg_ids))
            .group_by(MapStagingRow.package_id, MapStagingRow.status)
        ).all():
            counts_by_pkg[pid][st] = int(cnt)
    return [_serialize_package(r, unit_map, counts_by_pkg.get(r.id)) for r in rows]


def get_work_package_detail(db: Session, package_id: str) -> dict[str, Any]:
    pkg = db.get(MapWorkPackage, package_id)
    if pkg is None:
        _fail("WORK_PACKAGE_NOT_FOUND", "Work package not found.", 404)
    unit = db.get(M1AdministrativeUnit, pkg.unit_id) if pkg.unit_id else None
    events = db.scalars(
        select(MapWorkPackageEvent)
        .where(MapWorkPackageEvent.package_id == pkg.id)
        .order_by(MapWorkPackageEvent.created_at.desc())
    ).all()
    staging_rows = list_package_staging_rows(db, pkg.id)
    counts: dict[str, int] = defaultdict(int)
    for r in staging_rows:
        counts[str(r["status"])] += 1
    return {
        **_serialize_package(pkg, {unit.id: unit} if unit else {}, dict(counts)),
        "events": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "actor_id": ev.actor_id,
                "from_owner": ev.from_owner,
                "to_owner": ev.to_owner,
                "note": ev.note,
                "details": ev.details,
                "created_at": ev.created_at,
            }
            for ev in events
        ],
        "staging_rows": staging_rows,
    }


def reassign_work_package(
    db: Session,
    package_id: str,
    payload: WorkPackageReassignRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    pkg = db.get(MapWorkPackage, package_id)
    if pkg is None:
        _fail("WORK_PACKAGE_NOT_FOUND", "Work package not found.", 404)
    if pkg.status not in _ACTIVE_PACKAGE_STATUSES:
        _fail("WORK_PACKAGE_CLOSED", f"Cannot reassign package with status {pkg.status!r}.", 409)

    old_owner = pkg.owner_team
    pkg.owner_team = payload.owner_team.strip()
    pkg.owner_user_id = payload.owner_user_id
    if payload.reviewer_id is not None:
        pkg.reviewer_id = payload.reviewer_id
    if payload.deadline is not None:
        pkg.deadline = payload.deadline
    pkg.reassignment_reason = payload.note.strip()

    db.add(
        MapWorkPackageEvent(
            id=str(uuid4()),
            package_id=pkg.id,
            event_type="reassigned",
            actor_id=actor_id,
            from_owner=old_owner,
            to_owner=pkg.owner_team,
            note=pkg.reassignment_reason,
            details={"reviewer_id": pkg.reviewer_id},
            created_at=_now(),
        )
    )
    _audit(
        db,
        actor_id,
        "map_work_package.reassigned",
        "map_work_package",
        pkg.id,
        {"from_owner": old_owner, "to_owner": pkg.owner_team, "note": pkg.reassignment_reason},
    )
    unit = db.get(M1AdministrativeUnit, pkg.unit_id) if pkg.unit_id else None
    return _serialize_package(pkg, {unit.id: unit} if unit else {})


def manage_work_package_dispute(
    db: Session,
    package_id: str,
    payload: WorkPackageDisputeRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    pkg = db.get(MapWorkPackage, package_id)
    if pkg is None:
        _fail("WORK_PACKAGE_NOT_FOUND", "Work package not found.", 404)
    if pkg.status in {"completed", "cancelled"}:
        _fail("WORK_PACKAGE_CLOSED", f"Package is already {pkg.status!r}.", 409)

    old_owner = pkg.owner_team
    if payload.action == "open":
        pkg.status = "disputed"
        pkg.dispute_note = payload.note.strip()
        event_type = "dispute_opened"
        details: dict[str, Any] = {"dispute_note": pkg.dispute_note}
    else:
        if payload.new_unit_id and payload.new_unit_id != pkg.unit_id:
            new_unit = db.get(M1AdministrativeUnit, payload.new_unit_id)
            if new_unit is None or new_unit.version != pkg.boundary_version:
                _fail("ADMIN_UNIT_NOT_FOUND", "Target dispute unit not found in package version.", 404)
            db.execute(delete(MapWorkPackageScopeLock).where(MapWorkPackageScopeLock.package_id == pkg.id))
            db.flush()
            pkg.unit_id = new_unit.id
            unit_scope = new_unit.id if pkg.scope_type == "cell_unit_intersection" else "*"
            _check_and_create_locks(db, package=pkg, cell_ids=pkg.cell_ids, unit_scope=unit_scope)

        if payload.new_owner_team:
            pkg.owner_team = payload.new_owner_team.strip()
        pkg.status = payload.resolved_status
        pkg.dispute_note = f"[Resolved] {payload.note.strip()}"
        event_type = "dispute_resolved"
        details = {"resolved_status": pkg.status, "unit_id": pkg.unit_id, "owner_team": pkg.owner_team}

    db.add(
        MapWorkPackageEvent(
            id=str(uuid4()),
            package_id=pkg.id,
            event_type=event_type,
            actor_id=actor_id,
            from_owner=old_owner,
            to_owner=pkg.owner_team,
            note=payload.note.strip(),
            details=details,
            created_at=_now(),
        )
    )
    _audit(db, actor_id, f"map_work_package.{event_type}", "map_work_package", pkg.id, details)
    unit = db.get(M1AdministrativeUnit, pkg.unit_id) if pkg.unit_id else None
    return _serialize_package(pkg, {unit.id: unit} if unit else {})


# ---------------------------------------------------------------------------
# M1-52: Staging CSV/GeoJSON Import, Diff Before/After & Package Acceptance
# ---------------------------------------------------------------------------


def _parse_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    return num if math.isfinite(num) else None


def _parse_staging_records(payload: MapStagingImportRequest) -> list[tuple[int, dict[str, Any]]]:
    if payload.format == "csv":
        if not payload.raw_text:
            _fail("RAW_TEXT_REQUIRED", "CSV import requires raw_text content.", 422)
        cleaned = payload.raw_text.lstrip("\ufeff")
        reader = csv.DictReader(io.StringIO(cleaned))
        if not reader.fieldnames:
            _fail("EMPTY_CSV", "CSV header row is missing.", 422)
        records = []
        for idx, row in enumerate(reader, 1):
            # Keep every source column verbatim (including extra columns in `None` if malformed)
            clean_row = {str(k): v for k, v in row.items() if k is not None}
            if None in row and row[None]:
                clean_row["_extra_columns"] = row[None]
            records.append((idx, clean_row))
        if not records:
            _fail("EMPTY_CSV", "CSV contains no data rows.", 422)
        return records

    if payload.format == "geojson":
        if not payload.raw_text:
            _fail("RAW_TEXT_REQUIRED", "GeoJSON import requires raw_text content.", 422)
        try:
            doc = json.loads(payload.raw_text)
        except json.JSONDecodeError as exc:
            _fail("INVALID_GEOJSON", f"Invalid GeoJSON JSON: {exc}", 422)
        features = doc.get("features") if isinstance(doc, dict) else None
        if not isinstance(features, list) or not features:
            _fail("INVALID_GEOJSON", "GeoJSON must be a FeatureCollection with non-empty features list.", 422)
        records = []
        for idx, feat in enumerate(features, 1):
            if not isinstance(feat, dict):
                records.append((idx, {"_raw": str(feat)}))
                continue
            props = dict(feat.get("properties") or {})
            geom = feat.get("geometry")
            if feat.get("id") and "external_id" not in props:
                props["external_id"] = str(feat["id"])
            if isinstance(geom, dict) and geom.get("type") == "Point":
                coords = geom.get("coordinates")
                if isinstance(coords, list) and len(coords) >= 2:
                    props.setdefault("longitude", coords[0])
                    props.setdefault("latitude", coords[1])
            elif isinstance(geom, dict):
                props["_geometry_type"] = geom.get("type")
            props["_geojson_geometry"] = geom
            records.append((idx, props))
        return records

    # format == "json"
    rows = payload.rows
    if rows is None and payload.raw_text:
        try:
            parsed = json.loads(payload.raw_text)
            rows = parsed if isinstance(parsed, list) else parsed.get("rows") if isinstance(parsed, dict) else None
        except json.JSONDecodeError as exc:
            _fail("INVALID_JSON", f"Invalid JSON payload: {exc}", 422)
    if not rows:
        _fail("EMPTY_IMPORT", "Provide non-empty rows for JSON import.", 422)
    return [(idx, dict(r)) for idx, r in enumerate(rows, 1)]


def _match_existing_poi(
    db: Session,
    *,
    external_id: str | None,
    poi_id_hint: str | None,
    source_url: str | None,
    name: str,
    lat: float | None,
    lon: float | None,
) -> POI | None:
    if poi_id_hint:
        found = db.get(POI, poi_id_hint)
        if found is not None:
            return found
    if external_id:
        found = db.scalar(select(POI).where(POI.stable_key == external_id))
        if found is not None:
            return found
    if source_url:
        found = db.scalar(select(POI).where(POI.source_url == source_url))
        if found is not None:
            return found
    if name and lat is not None and lon is not None and -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
        disk = grid_disk_cells(latlng_to_h3(lat, lon, PRIMARY_RES), 1)
        candidates = db.scalars(
            select(POI).where(POI.h3_r9.in_(disk), ~POI.verification_status.in_(("hidden", "rejected")))
        ).all()
        fn = _fold_text(name)
        best: tuple[float, POI] | None = None
        for cand in candidates:
            sim = SequenceMatcher(None, fn, _fold_text(cand.name)).ratio()
            if sim >= 0.85 and (best is None or sim > best[0]):
                best = (sim, cand)
        if best is not None:
            return best[1]
    return None


def _compute_diff(existing: POI | None, norm: dict[str, Any]) -> dict[str, Any]:
    fields = ("name", "category", "address", "latitude", "longitude", "district", "description", "source_url")
    if existing is None:
        return {
            "mode": "new_poi",
            "changed_fields": [f for f in fields if norm.get(f) not in (None, "")],
            "fields": {
                f: {"before": None, "after": norm.get(f), "changed": norm.get(f) not in (None, "")}
                for f in fields
            },
        }
    field_diffs: dict[str, dict[str, Any]] = {}
    changed_fields: list[str] = []
    for f in fields:
        before_val = getattr(existing, f, None)
        after_val = norm.get(f)
        if after_val in (None, ""):
            changed = False
        elif isinstance(before_val, float) and isinstance(after_val, float):
            changed = abs(before_val - after_val) > 1e-6
        else:
            changed = str(before_val or "").strip() != str(after_val).strip()
        if changed:
            changed_fields.append(f)
        field_diffs[f] = {"before": before_val, "after": after_val if after_val not in (None, "") else before_val, "changed": changed}
    return {"mode": "update_existing", "changed_fields": changed_fields, "fields": field_diffs}


def _serialize_staging_row(row: MapStagingRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "package_id": row.package_id,
        "import_format": row.import_format,
        "source_name": row.source_name,
        "row_number": row.row_number,
        "external_key": row.external_key,
        "raw_payload": row.raw_payload,
        "normalized_fields": row.normalized_fields,
        "h3_r9": row.h3_r9,
        "in_package_scope": row.in_package_scope,
        "matched_poi_id": row.matched_poi_id,
        "diff_summary": row.diff_summary,
        "validation_errors": row.validation_errors,
        "status": row.status,
        "target_poi_id": row.target_poi_id,
        "reviewed_by": row.reviewed_by,
        "reviewed_at": row.reviewed_at,
        "review_note": row.review_note,
        "created_at": row.created_at,
    }


def import_package_staging(
    db: Session,
    package_id: str,
    payload: MapStagingImportRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    """Import CSV/GeoJSON records into package staging, preserving raw columns & diffs without overwriting catalog (M1-52)."""
    pkg = db.get(MapWorkPackage, package_id)
    if pkg is None:
        _fail("WORK_PACKAGE_NOT_FOUND", "Work package not found.", 404)
    if pkg.status in {"completed", "cancelled"}:
        _fail("WORK_PACKAGE_CLOSED", f"Cannot import staging rows into {pkg.status!r} work package.", 409)

    records = _parse_staging_records(payload)
    batch_sha = _sha256({"package_id": pkg.id, "format": payload.format, "records": records})
    existing_by_ext = {
        r.external_key: r
        for r in db.scalars(select(MapStagingRow).where(MapStagingRow.package_id == pkg.id)).all()
    }
    loaded_boundaries = load_valid_boundaries(db, pkg.boundary_version)
    pkg_cells = set(pkg.cell_ids or [])

    imported_count = skipped_duplicates = updated_count = invalid_count = 0
    row_errors: list[dict[str, Any]] = []
    affected_rows: list[MapStagingRow] = []

    for row_num, raw in records:
        raw_clean = {k: v for k, v in raw.items() if k != "_geojson_geometry"}
        name = str(raw.get("name") or raw.get("title") or "").strip()
        lat = _parse_float(raw.get("latitude") if "latitude" in raw else raw.get("lat"))
        lon = _parse_float(raw.get("longitude") if "longitude" in raw else raw.get("lon"))
        address = str(raw.get("address") or "").strip()
        category = str(raw.get("category") or raw.get("kind") or "attraction").strip() or "attraction"
        district = str(raw.get("district") or "").strip()
        description = str(raw.get("description") or "").strip()
        source_url_raw = str(raw.get("source_url") or raw.get("source_uri") or "").strip()
        source_type = str(raw.get("source_type") or "field_survey").strip()
        source_label = str(raw.get("source_label") or payload.source_name).strip()
        ext_id_raw = str(raw.get("external_id") or raw.get("stable_key") or raw.get("id") or "").strip()
        poi_hint = str(raw.get("poi_id") or raw.get("target_poi_id") or "").strip() or None

        errors: list[str] = []
        if "_extra_columns" in raw:
            errors.append("Malformed CSV column count.")
        if not name:
            errors.append("Missing required POI name.")
        if lat is None or not (-90.0 <= lat <= 90.0):
            errors.append("Invalid or missing latitude in [-90, 90].")
        if lon is None or not (-180.0 <= lon <= 180.0):
            errors.append("Invalid or missing longitude in [-180, 180].")
        if lat is not None and lon is not None and lat == 0.0 and lon == 0.0:
            errors.append("Coordinates cannot be (0, 0).")
        if source_url_raw:
            parsed_url = urlparse(source_url_raw)
            if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username or parsed_url.password:
                errors.append("source_url must be a public HTTPS URL without credentials.")

        cell_r9: str | None = None
        in_scope = False
        if not errors and lat is not None and lon is not None:
            cell_r9 = latlng_to_h3(lat, lon, PRIMARY_RES)
            in_scope = cell_r9 in pkg_cells
            if in_scope and pkg.scope_type == "cell_unit_intersection" and pkg.unit_id and loaded_boundaries:
                target_bounds = [b for b in loaded_boundaries if b.unit.id == pkg.unit_id]
                if target_bounds:
                    pt = Point(lon, lat)
                    in_scope = any(b.geom.covers(pt) for b in target_bounds)

        if ext_id_raw:
            ext_key = ext_id_raw[:160]
        elif name or (lat is not None and lon is not None):
            ext_key = f"fp:{_sha256({'name': _fold_text(name), 'lat': round(lat, 5) if lat is not None else None, 'lon': round(lon, 5) if lon is not None else None})[:24]}"
        else:
            ext_key = f"row:{row_num}:{_sha256(raw_clean)[:16]}"
        content_hash = _sha256(
            {
                "name": name,
                "category": category,
                "address": address,
                "latitude": lat,
                "longitude": lon,
                "district": district,
                "description": description,
                "source_url": source_url_raw,
                "raw": raw_clean,
            }
        )

        existing = existing_by_ext.get(ext_key)
        if existing is not None and existing.content_sha256 == content_hash:
            skipped_duplicates += 1
            affected_rows.append(existing)
            if existing.validation_errors:
                row_errors.append({"row_number": row_num, "external_key": ext_key, "errors": existing.validation_errors})
            continue

        norm_fields = {
            "name": name,
            "category": category,
            "address": address,
            "latitude": lat,
            "longitude": lon,
            "district": district,
            "description": description,
            "source_url": source_url_raw or None,
            "source_type": source_type,
            "source_label": source_label,
        }
        matched_poi = (
            _match_existing_poi(
                db,
                external_id=ext_id_raw or None,
                poi_id_hint=poi_hint,
                source_url=source_url_raw or None,
                name=name,
                lat=lat,
                lon=lon,
            )
            if name
            else None
        )
        diff_summary = _compute_diff(matched_poi, norm_fields)
        row_status = "invalid" if errors else "pending_review"
        if errors:
            invalid_count += 1
            row_errors.append({"row_number": row_num, "external_key": ext_key, "errors": errors})

        if existing is not None:
            existing.import_format = payload.format
            existing.source_name = payload.source_name.strip()
            existing.batch_sha256 = batch_sha
            existing.row_number = row_num
            existing.content_sha256 = content_hash
            existing.raw_payload = raw_clean
            existing.normalized_fields = norm_fields
            existing.h3_r9 = cell_r9
            existing.in_package_scope = in_scope
            existing.matched_poi_id = matched_poi.id if matched_poi else None
            existing.diff_summary = diff_summary
            existing.validation_errors = errors
            existing.status = row_status
            updated_count += 1
            affected_rows.append(existing)
        else:
            row_obj = MapStagingRow(
                id=str(uuid4()),
                package_id=pkg.id,
                import_format=payload.format,
                source_name=payload.source_name.strip(),
                batch_sha256=batch_sha,
                row_number=row_num,
                external_key=ext_key,
                content_sha256=content_hash,
                raw_payload=raw_clean,
                normalized_fields=norm_fields,
                h3_r9=cell_r9,
                in_package_scope=in_scope,
                matched_poi_id=matched_poi.id if matched_poi else None,
                diff_summary=diff_summary,
                validation_errors=errors,
                status=row_status,
            )
            db.add(row_obj)
            existing_by_ext[ext_key] = row_obj
            imported_count += 1
            affected_rows.append(row_obj)

    if pkg.status == "open" and (imported_count > 0 or updated_count > 0):
        pkg.status = "in_progress"

    db.flush()
    db.add(
        MapWorkPackageEvent(
            id=str(uuid4()),
            package_id=pkg.id,
            event_type="staging_imported",
            actor_id=actor_id,
            note=f"Imported {payload.format.upper()} batch '{payload.source_name}'",
            details={
                "format": payload.format,
                "imported": imported_count,
                "updated": updated_count,
                "skipped_duplicates": skipped_duplicates,
                "invalid_rows": invalid_count,
            },
            created_at=_now(),
        )
    )
    _audit(
        db,
        actor_id,
        "map_staging.imported",
        "map_work_package",
        pkg.id,
        {
            "source_name": payload.source_name,
            "imported": imported_count,
            "skipped_duplicates": skipped_duplicates,
            "invalid_rows": invalid_count,
        },
    )
    return {
        "package_id": pkg.id,
        "format": payload.format,
        "total_records": len(records),
        "imported_count": imported_count,
        "updated_count": updated_count,
        "skipped_duplicate_count": skipped_duplicates,
        "invalid_count": invalid_count,
        "row_errors": row_errors,
        "rows": [_serialize_staging_row(r) for r in affected_rows],
    }


def list_package_staging_rows(db: Session, package_id: str, *, status: str | None = None) -> list[dict[str, Any]]:
    query = select(MapStagingRow).where(MapStagingRow.package_id == package_id)
    if status:
        query = query.where(MapStagingRow.status == status)
    rows = db.scalars(query.order_by(MapStagingRow.row_number, MapStagingRow.created_at)).all()
    return [_serialize_staging_row(r) for r in rows]


def review_staging_row(
    db: Session,
    package_id: str,
    row_id: str,
    payload: MapStagingRowReviewRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    row = db.scalar(
        select(MapStagingRow).where(MapStagingRow.id == row_id, MapStagingRow.package_id == package_id)
    )
    if row is None:
        _fail("STAGING_ROW_NOT_FOUND", "Staging row not found in this work package.", 404)
    if row.status == "accepted_into_catalog":
        _fail("STAGING_ROW_ALREADY_ACCEPTED", "Staging row was already accepted into catalog.", 409)

    if payload.decision != "reject" and row.validation_errors:
        _fail("STAGING_ROW_INVALID", "Cannot approve a staging row that still has validation errors.", 422)
    if payload.decision == "approve_update" and not row.matched_poi_id:
        _fail("MATCHED_POI_REQUIRED", "approve_update requires an existing matched_poi_id.", 422)

    row.status = {
        "approve_new": "approved_new",
        "approve_update": "approved_update",
        "reject": "rejected",
    }[payload.decision]
    row.reviewed_by = actor_id
    row.reviewed_at = _now()
    row.review_note = payload.note.strip()
    return _serialize_staging_row(row)


def complete_work_package(
    db: Session,
    package_id: str,
    payload: WorkPackageCompleteRequest,
    *,
    actor_id: str,
) -> dict[str, Any]:
    """Accept reviewed staging rows for a work package into pending/draft catalog and release scope locks (M1-52)."""
    pkg = db.get(MapWorkPackage, package_id)
    if pkg is None:
        _fail("WORK_PACKAGE_NOT_FOUND", "Work package not found.", 404)
    if pkg.status == "disputed":
        _fail("OPEN_BORDER_DISPUTE", "Resolve open border dispute before completing this work package.", 409)
    if pkg.status in {"completed", "cancelled"}:
        _fail("WORK_PACKAGE_CLOSED", f"Work package is already {pkg.status!r}.", 409)

    rows = db.scalars(
        select(MapStagingRow).where(MapStagingRow.package_id == pkg.id).order_by(MapStagingRow.row_number)
    ).all()
    if not payload.allow_unreviewed:
        pending_count = sum(1 for r in rows if r.status == "pending_review")
        if pending_count > 0:
            _fail(
                "STAGING_ROWS_PENDING",
                f"{pending_count} staging row(s) are still pending review.",
                409,
            )

    loaded_boundaries = load_valid_boundaries(db, pkg.boundary_version)
    now = _now()
    created_pois: list[str] = []
    updated_pois: list[str] = []

    for row in rows:
        if row.status not in {"approved_new", "approved_update"}:
            continue
        fields = row.normalized_fields
        lat = float(fields["latitude"])
        lon = float(fields["longitude"])

        if row.status == "approved_new":
            poi = POI(
                id=str(uuid4()),
                stable_key=row.external_key[:64] if not row.external_key.startswith("row:") else None,
                name=str(fields["name"]).strip(),
                description=str(fields.get("description") or "").strip(),
                district=str(fields.get("district") or "").strip() or None,
                address=str(fields.get("address") or "").strip(),
                category=str(fields.get("category") or "attraction").strip(),
                latitude=lat,
                longitude=lon,
                geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
                source_url=fields.get("source_url"),
                source_attribution=str(fields.get("source_label") or row.source_name).strip(),
                details={"staging_raw": row.raw_payload, "work_package_id": pkg.id},
                verification_status="pending",
                data_revision=1,
            )
            db.add(poi)
            db.flush()
            created_pois.append(poi.id)
        else:
            poi = db.get(POI, row.matched_poi_id) if row.matched_poi_id else None
            if poi is None:
                _fail("MATCHED_POI_NOT_FOUND", f"Matched POI {row.matched_poi_id!r} missing.", 404)
            if fields.get("name"):
                poi.name = str(fields["name"]).strip()
            if fields.get("address"):
                poi.address = str(fields["address"]).strip()
            if fields.get("category"):
                poi.category = str(fields["category"]).strip()
            if fields.get("description"):
                poi.description = str(fields["description"]).strip()
            poi.latitude = lat
            poi.longitude = lon
            poi.geom = WKTElement(f"POINT({lon} {lat})", srid=4326)
            poi.data_revision += 1
            poi.verification_status = "pending"
            details = dict(poi.details or {})
            details["last_staging_raw"] = row.raw_payload
            details["last_work_package_id"] = pkg.id
            poi.details = details
            updated_pois.append(poi.id)

        sync_poi_spatial_fields(
            db,
            poi,
            boundary_version=pkg.boundary_version,
            boundaries=loaded_boundaries,
            activate=True,
            preserve_manual_review=True,
        )
        if fields.get("source_url"):
            db.add(
                Evidence(
                    id=str(uuid4()),
                    source_uri=str(fields["source_url"]),
                    source_type=str(fields.get("source_type") or "field_survey"),
                    source_label=str(fields.get("source_label") or row.source_name),
                    notes=f"Staged from MapOps work package {pkg.id} (row {row.row_number}); awaits moderation.",
                    submitted_by=actor_id,
                    target_type="poi",
                    target_id=poi.id,
                    target_revision=poi.data_revision,
                    fields_covered=sorted(REQUIRED_FIELDS["poi"]),
                    observed_at=now,
                    valid_from=now,
                    verification_status="pending",
                )
            )
        row.target_poi_id = poi.id
        row.status = "accepted_into_catalog"

    db.execute(delete(MapWorkPackageScopeLock).where(MapWorkPackageScopeLock.package_id == pkg.id))
    pkg.status = "completed"
    pkg.completed_at = now
    db.add(
        MapWorkPackageEvent(
            id=str(uuid4()),
            package_id=pkg.id,
            event_type="completed",
            actor_id=actor_id,
            from_owner=pkg.owner_team,
            to_owner=pkg.owner_team,
            note=payload.note.strip(),
            details={"created_poi_ids": created_pois, "updated_poi_ids": updated_pois},
            created_at=now,
        )
    )
    _audit(
        db,
        actor_id,
        "map_work_package.completed",
        "map_work_package",
        pkg.id,
        {"created_pois": len(created_pois), "updated_pois": len(updated_pois)},
    )
    unit = db.get(M1AdministrativeUnit, pkg.unit_id) if pkg.unit_id else None
    return {
        "package": _serialize_package(pkg, {unit.id: unit} if unit else {}),
        "created_poi_ids": created_pois,
        "updated_poi_ids": updated_pois,
    }
