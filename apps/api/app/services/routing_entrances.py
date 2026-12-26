"""M2-06 & M2-07: Entrance selection by mode/hours/accessibility, snap checks, and polyline validation."""

from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.spatial import geodesic_distance_meters
from app.models.entities import POI, POIEntrance
from app.schemas.routing import EndpointCheck, EntranceSelectionResult
from app.services.place_facts import hours_lapsed
from app.services.place_insights import visible_poi_statuses

_VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_HOURS_RANGE_RE = re.compile(r"(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})")

_MODE_ACCESS_PRIORITY: dict[str, tuple[str, ...]] = {
    "walking": ("pedestrian", "main", "ticket_gate", "wheelchair", "dropoff"),
    "motorcycle": ("dropoff", "main", "wheelchair", "ticket_gate", "pedestrian"),
    "car": ("dropoff", "main", "wheelchair"),
    "driving": ("dropoff", "main", "wheelchair"),
    "bicycling": ("pedestrian", "main", "dropoff", "ticket_gate"),
    "transit": ("main", "pedestrian", "dropoff", "ticket_gate"),
}


def is_open_at_hours(opening_hours: str | None, at_time: datetime | None) -> bool:
    """Return True when unknown/24-7 or when local HH:MM lies inside a simple HH:MM-HH:MM window."""
    if not opening_hours or at_time is None:
        return True
    raw = opening_hours.strip().lower()
    if not raw or raw in {"24/7", "mo-su 00:00-24:00", "open 24 hours"}:
        return True
    if "closed" in raw and not _HOURS_RANGE_RE.search(raw):
        return False
    local_dt = at_time.astimezone(_VN_TZ)
    current_min = local_dt.hour * 60 + local_dt.minute
    matches = _HOURS_RANGE_RE.findall(raw)
    if not matches:
        return True
    for h1, m1, h2, m2 in matches:
        start_min = int(h1) * 60 + int(m1)
        end_min = int(h2) * 60 + int(m2)
        if end_min <= start_min:
            # Overnight range (e.g. 18:00-02:00)
            if current_min >= start_min or current_min <= end_min:
                return True
        elif start_min <= current_min <= end_min:
            return True
    return False


def _entrance_hours_map(poi: POI) -> dict[str, str]:
    details = poi.details if isinstance(poi.details, dict) else {}
    raw = details.get("entrance_hours")
    return raw if isinstance(raw, dict) else {}


def select_entrance_for_poi(
    db: Session,
    poi_id: str,
    mode: str,
    *,
    at_time: datetime | None = None,
    require_wheelchair: bool = False,
    explicit_entrance_id: str | None = None,
    snap_threshold_m: float | None = None,
) -> EntranceSelectionResult:
    """Choose the best active entrance for mode/hours/accessibility without silently substituting POI center."""
    threshold = snap_threshold_m if snap_threshold_m is not None else settings.routing_entrance_snap_threshold_m
    visible = visible_poi_statuses()
    poi = db.scalar(select(POI).where(POI.id == poi_id, POI.verification_status.in_(visible)))
    if poi is None:
        return EntranceSelectionResult(
            poi_id=poi_id,
            status="unavailable",
            warning="POI_UNAVAILABLE",
            within_snap_threshold=False,
        )

    entrances = list(db.scalars(select(POIEntrance).where(POIEntrance.poi_id == poi.id)).all())
    hours_map = _entrance_hours_map(poi)

    def is_open(entrance: POIEntrance) -> bool:
        """Hours whose source lapsed are unknown, and unknown hours never close an entrance."""
        return is_open_at_hours(hours_map.get(entrance.id) or poi.opening_hours, at_time) or hours_lapsed(db, poi)

    if explicit_entrance_id is not None:
        match = next((e for e in entrances if e.id == explicit_entrance_id), None)
        if match is None:
            return EntranceSelectionResult(
                poi_id=poi.id,
                entrance_id=explicit_entrance_id,
                status="unavailable",
                warning="ENTRANCE_NOT_FOUND",
                within_snap_threshold=False,
            )
        if not match.active:
            return EntranceSelectionResult(
                poi_id=poi.id,
                entrance_id=match.id,
                access_type=match.access_type,
                label=match.label,
                status="unavailable",
                warning="ENTRANCE_CLOSED",
                within_snap_threshold=False,
            )
        if not is_open(match):
            return EntranceSelectionResult(
                poi_id=poi.id,
                entrance_id=match.id,
                access_type=match.access_type,
                label=match.label,
                status="unavailable",
                warning="ENTRANCE_OUTSIDE_HOURS",
                within_snap_threshold=False,
            )
        if require_wheelchair and match.access_type != "wheelchair":
            return EntranceSelectionResult(
                poi_id=poi.id,
                entrance_id=match.id,
                access_type=match.access_type,
                label=match.label,
                status="unavailable",
                warning="ENTRANCE_NOT_WHEELCHAIR_ACCESSIBLE",
                within_snap_threshold=False,
            )
        snap_dist = round(geodesic_distance_meters(poi.latitude, poi.longitude, match.latitude, match.longitude), 2)
        return EntranceSelectionResult(
            poi_id=poi.id,
            entrance_id=match.id,
            access_type=match.access_type,
            label=match.label,
            latitude=match.latitude,
            longitude=match.longitude,
            used_poi_center_fallback=False,
            warning="SNAP_DISTANCE_EXCEEDED" if snap_dist > threshold else None,
            status="ok",
            snap_distance_m=snap_dist,
            within_snap_threshold=snap_dist <= threshold,
        )

    active_open = [
        e
        for e in entrances
        if e.active and is_open(e)
    ]
    if require_wheelchair:
        eligible = [e for e in active_open if e.access_type == "wheelchair"]
        if not eligible:
            return EntranceSelectionResult(
                poi_id=poi.id,
                status="unavailable",
                warning="NO_WHEELCHAIR_ENTRANCE",
                within_snap_threshold=False,
            )
    else:
        priorities = _MODE_ACCESS_PRIORITY.get(mode, ("main", "pedestrian", "dropoff"))
        eligible = [e for e in active_open if e.access_type in priorities]

    if eligible:
        priorities = ("wheelchair",) if require_wheelchair else _MODE_ACCESS_PRIORITY.get(mode, ("main",))
        eligible.sort(
            key=lambda e: (
                priorities.index(e.access_type) if e.access_type in priorities else 99,
                0 if e.is_primary else 1,
                e.id,
            )
        )
        chosen = eligible[0]
        snap_dist = round(geodesic_distance_meters(poi.latitude, poi.longitude, chosen.latitude, chosen.longitude), 2)
        return EntranceSelectionResult(
            poi_id=poi.id,
            entrance_id=chosen.id,
            access_type=chosen.access_type,
            label=chosen.label,
            latitude=chosen.latitude,
            longitude=chosen.longitude,
            used_poi_center_fallback=False,
            warning="SNAP_DISTANCE_EXCEEDED" if snap_dist > threshold else None,
            status="ok",
            snap_distance_m=snap_dist,
            within_snap_threshold=snap_dist <= threshold,
        )

    # No active compatible entrance: only fall back to POI center with an explicit warning flag!
    if entrances and not active_open:
        reason = "POI_CENTER_FALLBACK_ENTRANCES_CLOSED"
    elif require_wheelchair:
        reason = "NO_WHEELCHAIR_ENTRANCE"
    else:
        reason = "POI_CENTER_FALLBACK_NO_ACTIVE_ENTRANCE"
    return EntranceSelectionResult(
        poi_id=poi.id,
        entrance_id=None,
        access_type=None,
        label=None,
        latitude=poi.latitude,
        longitude=poi.longitude,
        used_poi_center_fallback=True,
        warning=reason,
        status="fallback_center",
        snap_distance_m=0.0,
        within_snap_threshold=True,
    )


def validate_polyline_endpoints(
    origin: tuple[float, float],
    destination: tuple[float, float],
    coordinates_lonlat: list[tuple[float, float]] | None,
    *,
    threshold_m: float | None = None,
) -> EndpointCheck:
    """Verify LineString start/end against requested WGS84 (lat, lon) endpoints."""
    limit = threshold_m if threshold_m is not None else settings.routing_entrance_snap_threshold_m
    if not coordinates_lonlat or len(coordinates_lonlat) < 2:
        return EndpointCheck(
            origin_offset_m=None,
            destination_offset_m=None,
            threshold_m=limit,
            within_threshold=False,
            warnings=["MISSING_ROUTE_GEOMETRY"],
        )
    start_lon, start_lat = coordinates_lonlat[0]
    end_lon, end_lat = coordinates_lonlat[-1]
    origin_off = round(geodesic_distance_meters(origin[0], origin[1], start_lat, start_lon), 2)
    dest_off = round(geodesic_distance_meters(destination[0], destination[1], end_lat, end_lon), 2)
    warnings: list[str] = []
    if origin_off > limit:
        warnings.append(f"ORIGIN_SNAP_OFFSET_{int(round(origin_off))}M")
    if dest_off > limit:
        warnings.append(f"DESTINATION_SNAP_OFFSET_{int(round(dest_off))}M")
    return EndpointCheck(
        origin_offset_m=origin_off,
        destination_offset_m=dest_off,
        threshold_m=limit,
        within_threshold=origin_off <= limit and dest_off <= limit,
        warnings=warnings,
    )
