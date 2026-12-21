"""Coordinate-to-administrative-unit spatial join (`ST_Covers` / Shapely) and ambiguity review (M1-36)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from shapely.geometry import Point, shape
from shapely.ops import nearest_points
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.spatial import geodesic_distance_meters
from app.models.admin_geo_entities import M1AdministrativeBoundary, M1AdministrativeUnit, POIAdminSnapshot
from app.models.entities import AuditLog, POI

DEFAULT_NEAR_BORDER_METERS = 2.0
EXACT_BOUNDARY_EPS_METERS = 0.25


@dataclass(frozen=True)
class LoadedBoundary:
    unit: M1AdministrativeUnit
    parent_name: str | None
    geom: object


@dataclass(frozen=True)
class SpatialJoinOutcome:
    assignment_status: str  # assigned | ambiguous | outside
    assignment_reason: str
    unit: M1AdministrativeUnit | None
    parent_name: str | None
    candidate_units: list[dict]


def build_postgis_covers_query(boundary_version: str, level: str = "ward") -> Select:
    """Canonical PostGIS spatial join using `ST_Covers` on SRID 4326 geometries."""
    return (
        select(POI.id, M1AdministrativeUnit.id, M1AdministrativeUnit.code, M1AdministrativeUnit.name)
        .join(
            M1AdministrativeBoundary,
            func.ST_Covers(M1AdministrativeBoundary.geom, POI.geom),
        )
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdministrativeBoundary.unit_id)
        .where(
            M1AdministrativeBoundary.version == boundary_version,
            M1AdministrativeBoundary.is_valid_geom.is_(True),
            M1AdministrativeUnit.level == level,
        )
    )


def load_valid_boundaries(
    db: Session,
    boundary_version: str,
    level: str = "ward",
) -> list[LoadedBoundary]:
    rows = db.execute(
        select(M1AdministrativeBoundary, M1AdministrativeUnit)
        .join(M1AdministrativeUnit, M1AdministrativeUnit.id == M1AdministrativeBoundary.unit_id)
        .where(
            M1AdministrativeBoundary.version == boundary_version,
            M1AdministrativeBoundary.is_valid_geom.is_(True),
            M1AdministrativeUnit.level == level,
        )
        .order_by(M1AdministrativeUnit.code)
    ).all()
    if not rows:
        return []
    parent_ids = {u.parent_id for _, u in rows if u.parent_id}
    parents = {
        row.id: row.name
        for row in db.scalars(select(M1AdministrativeUnit).where(M1AdministrativeUnit.id.in_(parent_ids))).all()
    } if parent_ids else {}

    loaded: list[LoadedBoundary] = []
    for bnd, unit in rows:
        if not bnd.raw_geojson:
            continue
        loaded.append(
            LoadedBoundary(
                unit=unit,
                parent_name=parents.get(unit.parent_id or ""),
                geom=shape(bnd.raw_geojson),
            )
        )
    return loaded


def _distance_to_boundary_meters(point: Point, geom) -> float:
    nearest_on_border, _ = nearest_points(geom.boundary, point)
    return round(geodesic_distance_meters(point.y, point.x, nearest_on_border.y, nearest_on_border.x), 3)


def evaluate_point_assignment(
    latitude: float,
    longitude: float,
    boundaries: list[LoadedBoundary],
    *,
    near_border_meters: float = DEFAULT_NEAR_BORDER_METERS,
) -> SpatialJoinOutcome:
    """Assign a point using `covers` and boundary proximity; never guess ambiguous/border cases (M1-36)."""
    if not boundaries:
        return SpatialJoinOutcome(
            assignment_status="outside",
            assignment_reason="no_valid_boundaries",
            unit=None,
            parent_name=None,
            candidate_units=[],
        )

    point = Point(float(longitude), float(latitude))
    covering: list[tuple[LoadedBoundary, float]] = []
    nearby_outside: list[tuple[LoadedBoundary, float]] = []

    for entry in boundaries:
        minx, miny, maxx, maxy = entry.geom.bounds
        # Fast bbox prefilter with ~0.001 deg (~110m) padding for near-border check
        pad = 0.001
        if not (minx - pad <= longitude <= maxx + pad and miny - pad <= latitude <= maxy + pad):
            continue
        is_covered = bool(entry.geom.covers(point))
        dist_m = _distance_to_boundary_meters(point, entry.geom)
        if is_covered:
            covering.append((entry, dist_m))
        elif dist_m <= near_border_meters:
            nearby_outside.append((entry, dist_m))

    def _candidate_dict(entry: LoadedBoundary, dist_m: float, covers: bool) -> dict:
        return {
            "unit_id": entry.unit.id,
            "code": entry.unit.code,
            "name": entry.unit.name,
            "parent_name": entry.parent_name,
            "covers": covers,
            "distance_to_border_m": dist_m,
        }

    if len(covering) > 1:
        candidates = [_candidate_dict(entry, dist_m, True) for entry, dist_m in covering]
        return SpatialJoinOutcome(
            assignment_status="ambiguous",
            assignment_reason="multiple_covering_units",
            unit=None,
            parent_name=None,
            candidate_units=candidates,
        )

    if len(covering) == 1:
        entry, dist_m = covering[0]
        if dist_m <= near_border_meters or nearby_outside:
            reason = "on_boundary" if dist_m <= EXACT_BOUNDARY_EPS_METERS else "near_boundary"
            candidates = [_candidate_dict(entry, dist_m, True)] + [
                _candidate_dict(nb, nb_dist, False) for nb, nb_dist in nearby_outside
            ]
            return SpatialJoinOutcome(
                assignment_status="ambiguous",
                assignment_reason=reason,
                unit=None,
                parent_name=None,
                candidate_units=candidates,
            )
        return SpatialJoinOutcome(
            assignment_status="assigned",
            assignment_reason="single_cover",
            unit=entry.unit,
            parent_name=entry.parent_name,
            candidate_units=[_candidate_dict(entry, dist_m, True)],
        )

    if nearby_outside:
        candidates = [_candidate_dict(nb, nb_dist, False) for nb, nb_dist in nearby_outside]
        return SpatialJoinOutcome(
            assignment_status="ambiguous",
            assignment_reason="near_boundary_outside",
            unit=None,
            parent_name=None,
            candidate_units=candidates,
        )

    return SpatialJoinOutcome(
        assignment_status="outside",
        assignment_reason="outside_all_boundaries",
        unit=None,
        parent_name=None,
        candidate_units=[],
    )


def _format_snapshot_address(poi: POI, unit: M1AdministrativeUnit, parent_name: str | None) -> str:
    base = (poi.address or "").strip()
    suffix = f"{unit.name}, {parent_name}" if parent_name else unit.name
    return f"{base} ({suffix})" if base else suffix


def review_poi_admin_assignment(
    db: Session,
    *,
    poi_id: str,
    boundary_version: str,
    action: str,
    unit_id: str | None,
    note: str,
    actor_id: str,
) -> dict[str, object]:
    """Manually adjudicate an ambiguous or outside POI administrative assignment (M1-36)."""
    poi = db.get(POI, poi_id)
    if poi is None:
        raise HTTPException(status_code=404, detail={"code": "POI_NOT_FOUND", "message": "POI not found."})

    snapshot = db.scalar(
        select(POIAdminSnapshot).where(
            POIAdminSnapshot.poi_id == poi.id,
            POIAdminSnapshot.boundary_version == boundary_version,
        )
    )
    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ASSIGNMENT_SNAPSHOT_NOT_FOUND",
                "message": f"No assignment snapshot found for POI {poi_id} at version {boundary_version}.",
            },
        )

    now = datetime.now(timezone.utc)
    if action == "approve_unit":
        if not unit_id:
            raise HTTPException(
                status_code=422,
                detail={"code": "UNIT_ID_REQUIRED", "message": "unit_id is required when approving a unit."},
            )
        unit = db.get(M1AdministrativeUnit, unit_id)
        if unit is None or unit.version != boundary_version:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "INVALID_ADMIN_UNIT",
                    "message": f"Unit {unit_id!r} does not belong to version {boundary_version!r}.",
                },
            )
        parent = db.get(M1AdministrativeUnit, unit.parent_id) if unit.parent_id else None
        parent_name = parent.name if parent else None
        snapshot.admin_unit_id = unit.id
        snapshot.admin_unit_code = unit.code
        snapshot.admin_unit_name = unit.name
        snapshot.parent_unit_name = parent_name
        snapshot.address_snapshot = _format_snapshot_address(poi, unit, parent_name)
        snapshot.assignment_status = "assigned"
        snapshot.assignment_reason = "admin_approved"
    elif action == "confirm_outside":
        snapshot.admin_unit_id = None
        snapshot.admin_unit_code = None
        snapshot.admin_unit_name = None
        snapshot.parent_unit_name = None
        snapshot.address_snapshot = poi.address
        snapshot.assignment_status = "outside"
        snapshot.assignment_reason = "admin_confirmed_outside"
    else:
        raise HTTPException(status_code=422, detail={"code": "INVALID_ACTION", "message": "Unsupported review action."})

    snapshot.reviewed_by = actor_id
    snapshot.reviewed_at = now
    snapshot.review_note = note.strip()

    if snapshot.is_current or poi.m1_boundary_version == boundary_version:
        poi.m1_admin_unit_id = snapshot.admin_unit_id
        poi.m1_boundary_version = boundary_version
        poi.admin_assignment_status = snapshot.assignment_status
        if snapshot.admin_unit_name:
            poi.district = snapshot.admin_unit_name

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action=f"poi_admin_assignment.{action}",
            target_type="poi",
            target_id=poi.id,
            details={
                "boundary_version": boundary_version,
                "unit_id": snapshot.admin_unit_id,
                "status": snapshot.assignment_status,
                "note": snapshot.review_note,
            },
            created_at=now,
        )
    )
    db.flush()
    return {
        "poi_id": poi.id,
        "boundary_version": boundary_version,
        "assignment_status": snapshot.assignment_status,
        "assignment_reason": snapshot.assignment_reason,
        "admin_unit_id": snapshot.admin_unit_id,
        "admin_unit_code": snapshot.admin_unit_code,
        "admin_unit_name": snapshot.admin_unit_name,
        "reviewed_at": snapshot.reviewed_at,
    }
