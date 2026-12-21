"""Two-tier H3 + boundary hybrid query, cross-border radius, and corridor filtering (M1-41..43, M1-48)."""

from __future__ import annotations

import math
from typing import Any

import h3
from fastapi import HTTPException
from shapely.geometry import LineString, Point, shape
from shapely.ops import nearest_points
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.spatial import SRID_WGS84, as_geography, geodesic_distance_meters
from app.models.admin_geo_entities import (
    BoundaryManifest,
    M1AdministrativeBoundary,
    M1AdministrativeUnit,
    M1AdminH3Lookup,
    POIAdminSnapshot,
)
from app.models.entities import Evidence, POI
from app.services.catalog.h3_lookup_service import cover_polygon_with_h3
from app.services.catalog.h3_service import (
    PRIMARY_RES,
    SUPPORTED_RESOLUTIONS,
    grid_disk_cells,
    latlng_to_h3,
)
from app.services.evidence_service import is_current_and_unexpired

CATALOG_VERSION_PREFIX = "m1-hybrid-v1"


def _fail(code: str, message: str, status_code: int = 422) -> None:
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message})


def build_postgis_dwithin_filter(center_lat: float, center_lon: float, radius_m: float):
    """Canonical PostGIS `ST_DWithin` predicate over `geography` in exact spheroidal meters."""
    center_geog = func.ST_GeogFromText(f"SRID={SRID_WGS84};POINT({center_lon} {center_lat})")
    return func.ST_DWithin(as_geography(POI.geom), center_geog, float(radius_m))


def _allowed_poi_statuses(verified_only: bool, include_all_statuses: bool = False) -> tuple[str, ...]:
    if include_all_statuses:
        return ("verified", "simulated", "pending", "draft")
    if verified_only or settings.real_data_only:
        return ("verified",)
    return ("verified", "simulated")


def _active_boundary_version(db: Session, requested: str | None) -> str | None:
    if requested:
        return requested
    return db.scalar(
        select(BoundaryManifest.version)
        .where(BoundaryManifest.status == "published")
        .order_by(BoundaryManifest.published_at.desc())
        .limit(1)
    )


def _expand_unit_ids(db: Session, root_unit: M1AdministrativeUnit) -> list[str]:
    """Expand a province/district unit into its descendant leaf units (or itself if leaf)."""
    all_units = db.scalars(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.version == root_unit.version)
    ).all()
    children_by_parent: dict[str | None, list[M1AdministrativeUnit]] = {}
    for u in all_units:
        children_by_parent.setdefault(u.parent_id, []).append(u)

    queue = [root_unit.id]
    leaves: list[str] = []
    visited: set[str] = set()
    while queue:
        uid = queue.pop(0)
        if uid in visited:
            continue
        visited.add(uid)
        children = children_by_parent.get(uid, [])
        if not children:
            leaves.append(uid)
        else:
            for ch in children:
                queue.append(ch.id)
    return leaves or [root_unit.id]


def _load_unit_geometries(db: Session, unit_ids: list[str], boundary_version: str) -> list[tuple[str, Any]]:
    rows = db.execute(
        select(M1AdministrativeBoundary.unit_id, M1AdministrativeBoundary.raw_geojson).where(
            M1AdministrativeBoundary.unit_id.in_(unit_ids),
            M1AdministrativeBoundary.version == boundary_version,
            M1AdministrativeBoundary.is_valid_geom.is_(True),
        )
    ).all()
    return [(uid, shape(raw)) for uid, raw in rows if raw]


def _bbox_filter_expr(bbox: tuple[float, float, float, float]):
    min_lon, min_lat, max_lon, max_lat = bbox
    return and_(
        POI.longitude >= min_lon,
        POI.longitude <= max_lon,
        POI.latitude >= min_lat,
        POI.latitude <= max_lat,
    )


def _base_poi_query(
    *,
    verified_only: bool = False,
    include_all_statuses: bool = False,
    category: str | None = None,
    q: str | None = None,
    bbox: tuple[float, float, float, float] | None = None,
):
    statuses = _allowed_poi_statuses(verified_only, include_all_statuses=include_all_statuses)
    query = select(POI).where(
        POI.verification_status.in_(statuses),
        ~POI.name.startswith("Điểm demo "),
    )
    if category and category.strip():
        query = query.where(POI.category == category.strip())
    if q and q.strip():
        needle = f"%{q.strip()}%"
        query = query.where(or_(POI.name.ilike(needle), POI.address.ilike(needle), POI.district.ilike(needle)))
    if bbox is not None:
        query = query.where(_bbox_filter_expr(bbox))
    return query


def _filter_by_admin_unit(
    db: Session,
    pois: list[POI],
    *,
    admin_unit_id: str,
    boundary_version: str | None,
    res: int,
    force_spatial_fallback: bool = False,
) -> tuple[list[POI], str, bool, str, int]:
    """Run two-tier H3 + boundary verification (M1-41), falling back to full spatial if lookup is absent."""
    unit = db.get(M1AdministrativeUnit, admin_unit_id)
    if unit is None:
        _fail("ADMIN_UNIT_NOT_FOUND", f"Administrative unit {admin_unit_id!r} not found.", 404)

    target_version = boundary_version or unit.version
    if unit.version != target_version:
        # Resolve unit by code in the requested boundary_version if unit ID came from another version.
        matched = db.scalar(
            select(M1AdministrativeUnit).where(
                M1AdministrativeUnit.code == unit.code,
                M1AdministrativeUnit.version == target_version,
            )
        )
        if matched is None:
            _fail(
                "UNIT_NOT_IN_VERSION",
                f"Unit {unit.code!r} does not exist in boundary_version {target_version!r}.",
                404,
            )
        unit = matched

    target_unit_ids = _expand_unit_ids(db, unit)
    target_unit_set = set(target_unit_ids)
    geometries = _load_unit_geometries(db, target_unit_ids, target_version)

    lookup_rows = []
    if not force_spatial_fallback:
        lookup_rows = db.scalars(
            select(M1AdminH3Lookup).where(
                M1AdminH3Lookup.boundary_version == target_version,
                M1AdminH3Lookup.res == res,
                M1AdminH3Lookup.unit_id.in_(target_unit_ids),
            )
        ).all()

    snapshots_by_poi: dict[str, POIAdminSnapshot] = {}
    if pois:
        snap_rows = db.scalars(
            select(POIAdminSnapshot).where(
                POIAdminSnapshot.poi_id.in_([p.id for p in pois]),
                POIAdminSnapshot.boundary_version == target_version,
            )
        ).all()
        snapshots_by_poi = {row.poi_id: row for row in snap_rows}

    def _matches_geometry_or_approval(poi: POI) -> bool:
        snap = snapshots_by_poi.get(poi.id)
        if snap is not None:
            if snap.assignment_reason == "admin_approved":
                return snap.admin_unit_id in target_unit_set
            if snap.assignment_reason == "admin_confirmed_outside":
                return False
        if geometries:
            pt = Point(poi.longitude, poi.latitude)
            return any(geom.covers(pt) for _, geom in geometries)
        if snap is not None:
            return snap.admin_unit_id in target_unit_set
        return poi.m1_admin_unit_id in target_unit_set and poi.m1_boundary_version == target_version

    # Fallback path when lookup is unavailable or explicitly bypassed
    if not lookup_rows or force_spatial_fallback:
        if geometries:
            minx = min(g.bounds[0] for _, g in geometries)
            miny = min(g.bounds[1] for _, g in geometries)
            maxx = max(g.bounds[2] for _, g in geometries)
            maxy = max(g.bounds[3] for _, g in geometries)
            bbox_candidates = [
                p for p in pois if minx <= p.longitude <= maxx and miny <= p.latitude <= maxy
            ]
        else:
            bbox_candidates = pois
        matched = [p for p in bbox_candidates if _matches_geometry_or_approval(p)]
        return matched, "spatial_fallback", True, target_version, len(bbox_candidates)

    # Two-tier H3 filter path
    lookup_cells = {row.cell for row in lookup_rows}
    core_cells = {row.cell for row in lookup_rows if row.intersection_type == "core"}

    # Cells that also intersect non-target units at the same version/res must still go through tier-2 border check
    shared_outside_cells = set(
        db.scalars(
            select(M1AdminH3Lookup.cell).where(
                M1AdminH3Lookup.boundary_version == target_version,
                M1AdminH3Lookup.res == res,
                M1AdminH3Lookup.cell.in_(lookup_cells),
                ~M1AdminH3Lookup.unit_id.in_(target_unit_ids),
            )
        ).all()
    ) if lookup_cells else set()
    pure_core_cells = core_cells - shared_outside_cells

    tier1_candidates: list[POI] = []
    for p in pois:
        p_cell = (p.h3_r9 or latlng_to_h3(p.latitude, p.longitude, 9)) if res == 9 else latlng_to_h3(p.latitude, p.longitude, res)
        if p_cell in lookup_cells:
            tier1_candidates.append(p)
        else:
            # Always keep explicitly admin-approved POIs for this unit in candidate set
            snap = snapshots_by_poi.get(p.id)
            if snap is not None and snap.assignment_reason == "admin_approved" and snap.admin_unit_id in target_unit_set:
                tier1_candidates.append(p)

    verified: list[POI] = []
    for p in tier1_candidates:
        p_cell = (p.h3_r9 or latlng_to_h3(p.latitude, p.longitude, 9)) if res == 9 else latlng_to_h3(p.latitude, p.longitude, res)
        snap = snapshots_by_poi.get(p.id)
        if p_cell in pure_core_cells and snap is not None and snap.assignment_status == "assigned":
            if snap.admin_unit_id in target_unit_set:
                verified.append(p)
        else:
            if _matches_geometry_or_approval(p):
                verified.append(p)

    return verified, "two_tier_h3", False, target_version, len(tier1_candidates)


def _serialize_hybrid_items(
    db: Session,
    pois_with_meta: list[tuple[POI, float | None, float | None, bool]],
    *,
    boundary_version: str | None,
    res: int,
) -> list[dict]:
    if not pois_with_meta:
        return []
    poi_ids = [p.id for p, _, _, _ in pois_with_meta]

    # Batch-load verified/current evidence & snapshots for target version
    ev_rows = db.scalars(
        select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id.in_(poi_ids))
    ).all()
    ev_by_poi: dict[str, list[Evidence]] = {}
    for ev in ev_rows:
        if ev.target_id:
            ev_by_poi.setdefault(ev.target_id, []).append(ev)

    snap_by_poi: dict[str, POIAdminSnapshot] = {}
    if boundary_version:
        for snap in db.scalars(
            select(POIAdminSnapshot).where(
                POIAdminSnapshot.poi_id.in_(poi_ids),
                POIAdminSnapshot.boundary_version == boundary_version,
            )
        ).all():
            snap_by_poi[snap.poi_id] = snap

    unit_ids = {
        uid
        for p, _, _, _ in pois_with_meta
        for uid in ((snap_by_poi[p.id].admin_unit_id if p.id in snap_by_poi else p.m1_admin_unit_id),)
        if uid
    }
    units_map = {
        u.id: u
        for u in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.id.in_(unit_ids))).all()
    } if unit_ids else {}

    serialized: list[dict] = []
    for poi, dist_m, corr_prog, is_mand in pois_with_meta:
        snap = snap_by_poi.get(poi.id)
        unit_id = snap.admin_unit_id if snap else poi.m1_admin_unit_id
        unit_obj = units_map.get(unit_id or "")
        unit_code = snap.admin_unit_code if snap else (unit_obj.code if unit_obj else None)
        unit_name = snap.admin_unit_name if snap else (unit_obj.name if unit_obj else poi.district)
        assign_status = snap.assignment_status if snap else poi.admin_assignment_status
        b_ver = boundary_version or poi.m1_boundary_version

        all_ev = ev_by_poi.get(poi.id, [])
        verified_ev = [
            ev
            for ev in all_ev
            if ev.verification_status == "verified"
            and ev.target_revision == poi.data_revision
            and is_current_and_unexpired(ev)
        ]

        has_coords = -90.0 <= poi.latitude <= 90.0 and -180.0 <= poi.longitude <= 180.0
        has_addr = bool((poi.address or "").strip())
        has_src = bool((poi.source_url or "").strip() or (poi.source_attribution or "").strip())
        has_ev = len(verified_ev) > 0
        checks = [bool(poi.name.strip()), has_coords, has_addr, bool(poi.category.strip()), has_src, has_ev]
        completeness = round(sum(1 for flag in checks if flag) / len(checks), 3)

        h3_r9 = poi.h3_r9 or latlng_to_h3(poi.latitude, poi.longitude, PRIMARY_RES)
        h3_cell = h3_r9 if res == PRIMARY_RES else latlng_to_h3(poi.latitude, poi.longitude, res)

        data_mode = "real" if poi.verification_status == "verified" else ("simulated" if poi.verification_status == "simulated" else "draft")

        serialized.append(
            {
                "id": poi.id,
                "stable_key": poi.stable_key,
                "name": poi.name,
                "description": poi.description,
                "category": poi.category,
                "address": poi.address,
                "district": poi.district,
                "latitude": poi.latitude,
                "longitude": poi.longitude,
                "h3_r9": h3_r9,
                "h3_cell": h3_cell,
                "res": res,
                "admin_unit_id": unit_id,
                "admin_unit_code": unit_code,
                "admin_unit_name": unit_name,
                "boundary_version": b_ver,
                "admin_assignment_status": assign_status,
                "data_revision": poi.data_revision,
                "data_version": poi.data_version,
                "distance_m": round(dist_m, 2) if dist_m is not None else None,
                "corridor_progress": round(corr_prog, 6) if corr_prog is not None else None,
                "is_mandatory": is_mand,
                "source": {
                    "attribution": poi.source_attribution,
                    "source_url": poi.source_url,
                    "evidence_count": len(all_ev),
                    "verified_evidence_count": len(verified_ev),
                    "evidence": [
                        {
                            "id": ev.id,
                            "source_uri": ev.source_uri,
                            "source_type": ev.source_type,
                            "source_label": ev.source_label,
                            "observed_at": ev.observed_at,
                            "expires_at": ev.expires_at,
                        }
                        for ev in verified_ev
                    ],
                },
                "quality": {
                    "verification_status": poi.verification_status,
                    "data_mode": data_mode,
                    "completeness_ratio": completeness,
                    "has_coordinates": has_coords,
                    "has_address": has_addr,
                    "has_source_url": has_src,
                    "has_current_evidence": has_ev,
                },
            }
        )
    return serialized


def query_hybrid_pois(
    db: Session,
    *,
    admin_unit_id: str | None = None,
    boundary_version: str | None = None,
    res: int = PRIMARY_RES,
    bbox: tuple[float, float, float, float] | None = None,
    center_latitude: float | None = None,
    center_longitude: float | None = None,
    radius_m: float | None = None,
    verified_only: bool = False,
    include_all_statuses: bool = False,
    category: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
    force_spatial_fallback: bool = False,
) -> dict[str, Any]:
    """Unified two-tier H3 + spatial hybrid POI query (M1-41, M1-42, M1-48)."""
    if res not in SUPPORTED_RESOLUTIONS:
        _fail("INVALID_H3_RESOLUTION", f"Unsupported resolution {res}; expected one of {SUPPORTED_RESOLUTIONS}.")

    if (center_latitude is None) != (center_longitude is None):
        _fail("CENTER_COORDINATES_REQUIRED", "Provide both center_latitude and center_longitude.")
    if radius_m is not None and center_latitude is None:
        _fail("CENTER_COORDINATES_REQUIRED", "radius_m requires center_latitude and center_longitude.")

    active_version = _active_boundary_version(db, boundary_version)

    # Cross-border radius query (M1-42) uses bounding box + H3 gridDisk candidate filter first
    disk_cells: set[str] | None = None
    disk_res = res
    effective_bbox = bbox
    if radius_m is not None and center_latitude is not None and center_longitude is not None:
        dlat = (radius_m / 110_574.0) * 1.05
        dlon = (radius_m / (111_320.0 * max(0.1, math.cos(math.radians(center_latitude))))) * 1.05
        rad_bbox = (center_longitude - dlon, center_latitude - dlat, center_longitude + dlon, center_latitude + dlat)
        if effective_bbox is None:
            effective_bbox = rad_bbox
        else:
            effective_bbox = (
                max(effective_bbox[0], rad_bbox[0]),
                max(effective_bbox[1], rad_bbox[1]),
                min(effective_bbox[2], rad_bbox[2]),
                min(effective_bbox[3], rad_bbox[3]),
            )

        disk_res = res if not (res >= 9 and radius_m > 25_000) else (8 if radius_m <= 100_000 else 7)
        edge_m = float(h3.average_hexagon_edge_length(disk_res, unit="m"))
        min_ring_step_m = 1.5 * edge_m * 0.85
        k = max(1, int(math.ceil(radius_m / min_ring_step_m)) + 1)
        center_cell = latlng_to_h3(center_latitude, center_longitude, disk_res)
        disk_cells = set(grid_disk_cells(center_cell, k))

    base_query = _base_poi_query(
        verified_only=verified_only,
        include_all_statuses=include_all_statuses,
        category=category,
        q=q,
        bbox=effective_bbox,
    )
    if disk_cells is not None and disk_res == 9:
        base_query = base_query.where(or_(POI.h3_r9.in_(disk_cells), POI.h3_r9.is_(None)))

    pois = db.scalars(base_query.order_by(POI.name, POI.id)).all()

    query_strategy = "catalog_scan"
    fallback_used = False
    candidate_count = len(pois)

    if admin_unit_id is not None:
        pois, query_strategy, fallback_used, active_version, candidate_count = _filter_by_admin_unit(
            db,
            pois,
            admin_unit_id=admin_unit_id,
            boundary_version=active_version,
            res=res,
            force_spatial_fallback=force_spatial_fallback,
        )

    results_with_dist: list[tuple[POI, float | None, float | None, bool]] = []
    if radius_m is not None and center_latitude is not None and center_longitude is not None:
        if admin_unit_id is None:
            query_strategy = "h3_radius"
        else:
            query_strategy = f"{query_strategy}+radius"

        filtered_by_disk: list[POI] = []
        for p in pois:
            if disk_cells is not None:
                p_cell = (p.h3_r9 or latlng_to_h3(p.latitude, p.longitude, 9)) if disk_res == 9 else latlng_to_h3(p.latitude, p.longitude, disk_res)
                if p_cell not in disk_cells:
                    continue
            filtered_by_disk.append(p)
        candidate_count = len(filtered_by_disk)

        for p in filtered_by_disk:
            dist = geodesic_distance_meters(center_latitude, center_longitude, p.latitude, p.longitude)
            if dist <= radius_m:
                results_with_dist.append((p, dist, None, False))
        results_with_dist.sort(key=lambda row: (row[1] or 0.0, row[0].name, row[0].id))
    else:
        results_with_dist = [(p, None, None, False) for p in pois]

    total = len(results_with_dist)
    page = results_with_dist[offset : offset + limit]
    items = _serialize_hybrid_items(db, page, boundary_version=active_version, res=res)

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "catalog_version": f"{CATALOG_VERSION_PREFIX}:{active_version or 'unversioned'}",
        "boundary_version": active_version,
        "res": res,
        "query_strategy": query_strategy,
        "fallback_used": fallback_used,
        "candidate_count": candidate_count,
    }


def query_pois_along_corridor(
    db: Session,
    *,
    polyline: list[list[float]],
    buffer_m: float,
    res: int = PRIMARY_RES,
    boundary_version: str | None = None,
    admin_unit_id: str | None = None,
    mandatory_poi_ids: list[str] | None = None,
    verified_only: bool = False,
    include_all_statuses: bool = False,
    category: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Filter POIs along an M2 polyline buffer using H3 corridor cover + exact metric geometry (M1-43)."""
    if res not in SUPPORTED_RESOLUTIONS:
        _fail("INVALID_H3_RESOLUTION", f"Unsupported resolution {res}; expected one of {SUPPORTED_RESOLUTIONS}.")

    line = LineString([(float(lon), float(lat)) for lon, lat in polyline])
    if line.is_empty:
        _fail("EMPTY_CORRIDOR_POLYLINE", "Corridor polyline cannot be empty.")

    mid_lat = sum(float(pt[1]) for pt in polyline) / len(polyline)
    meters_per_deg_lon = 111_320.0 * max(0.1, math.cos(math.radians(mid_lat)))
    buf_deg_safe = (buffer_m / min(110_574.0, meters_per_deg_lon)) * 1.15
    corridor_poly = line.buffer(buf_deg_safe)
    corridor_cells = set(cover_polygon_with_h3(corridor_poly, res=res).keys())

    mandatory_set = {pid.strip() for pid in (mandatory_poi_ids or []) if pid.strip()}
    active_version = _active_boundary_version(db, boundary_version)

    # Pull all active POIs matching text/category/verification filters, then apply H3 corridor OR mandatory union
    pois = db.scalars(
        _base_poi_query(
            verified_only=verified_only,
            include_all_statuses=include_all_statuses,
            category=category,
            q=q,
        ).order_by(POI.name, POI.id)
    ).all()

    if admin_unit_id is not None:
        # Optional unit scoping (still always retain mandatory POIs if requested)
        unit_matched, _, _, active_version, _ = _filter_by_admin_unit(
            db,
            pois,
            admin_unit_id=admin_unit_id,
            boundary_version=active_version,
            res=res,
        )
        allowed_ids = {p.id for p in unit_matched} | mandatory_set
        pois = [p for p in pois if p.id in allowed_ids]

    candidates: list[POI] = []
    for p in pois:
        if p.id in mandatory_set:
            candidates.append(p)
            continue
        p_cell = (p.h3_r9 or latlng_to_h3(p.latitude, p.longitude, 9)) if res == 9 else latlng_to_h3(p.latitude, p.longitude, res)
        if p_cell in corridor_cells:
            candidates.append(p)

    line_len = line.length or 1.0
    matched: list[tuple[POI, float | None, float | None, bool]] = []
    for p in candidates:
        pt = Point(p.longitude, p.latitude)
        nearest_on_line, _ = nearest_points(line, pt)
        dist_m = geodesic_distance_meters(p.latitude, p.longitude, nearest_on_line.y, nearest_on_line.x)
        is_mandatory = p.id in mandatory_set
        if dist_m <= buffer_m or is_mandatory:
            progress = min(1.0, max(0.0, float(line.project(pt) / line_len)))
            matched.append((p, dist_m, progress, is_mandatory))

    matched.sort(key=lambda row: (0 if row[3] else 1, row[1] or 0.0, row[2] or 0.0, row[0].id))
    total = len(matched)
    page = matched[offset : offset + limit]
    items = _serialize_hybrid_items(db, page, boundary_version=active_version, res=res)

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "catalog_version": f"{CATALOG_VERSION_PREFIX}:{active_version or 'unversioned'}",
        "boundary_version": active_version,
        "res": res,
        "query_strategy": "h3_corridor",
        "fallback_used": False,
        "candidate_count": len(candidates),
    }


def ground_truth_poi_ids_in_unit(
    db: Session,
    *,
    admin_unit_id: str,
    boundary_version: str | None = None,
    verified_only: bool = False,
    include_all_statuses: bool = False,
) -> set[str]:
    """Exact full-geometry ground truth helper for verifying recall/precision of H3 two-tier queries."""
    res = query_hybrid_pois(
        db,
        admin_unit_id=admin_unit_id,
        boundary_version=boundary_version,
        verified_only=verified_only,
        include_all_statuses=include_all_statuses,
        limit=10_000,
        offset=0,
        force_spatial_fallback=True,
    )
    return {item["id"] for item in res["items"]}
