"""M2-11..M2-15: Corridor search, insertion cost, position simulation, departure grid, and delay replan."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.spatial import geodesic_distance_meters
from app.models.entities import POI, Experience
from app.schemas.routing import (
    CorridorCandidate,
    CorridorSearchRequest,
    CorridorSearchResponse,
    DepartureWindowCandidate,
    DepartureWindowRequest,
    DepartureWindowResponse,
    ExcludedCorridorCandidate,
    GpsDelayReplanRequest,
    GpsDelayReplanResponse,
    InsertionCostRequest,
    InsertionCostResponse,
    RouteEndpoint,
    RouteRequest,
    RouteResult,
    SimulatedPositionRequest,
    SimulatedPositionResponse,
)
from app.services.place_facts import hours_lapsed
from app.services.place_insights import bookable_statuses, schedulable
from app.services.routing_entrances import is_open_at_hours, select_entrance_for_poi
from app.services.routing_service import resolve_route

try:  # pragma: no cover - optional C extension
    import h3 as _h3_lib  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    _h3_lib = None


def _point_to_segment_meters(
    lat: float,
    lon: float,
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Project (lat, lon) onto segment (lat1,lon1)-(lat2,lon2) using local equirectangular metres."""
    ref_lat = math.radians((lat1 + lat2) / 2.0)
    mx = 111_320.0 * math.cos(ref_lat)
    my = 111_320.0
    px, py = (lon - lon1) * mx, (lat - lat1) * my
    dx, dy = (lon2 - lon1) * mx, (lat2 - lat1) * my
    denom = dx * dx + dy * dy
    if denom <= 1e-9:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * dx + py * dy) / denom))
    return math.hypot(px - t * dx, py - t * dy)


def distance_to_polyline_meters(
    lat: float,
    lon: float,
    coords_lonlat: list[tuple[float, float]],
) -> float:
    if not coords_lonlat:
        return float("inf")
    if len(coords_lonlat) == 1:
        return geodesic_distance_meters(lat, lon, coords_lonlat[0][1], coords_lonlat[0][0])
    best = float("inf")
    for idx in range(len(coords_lonlat) - 1):
        lon1, lat1 = coords_lonlat[idx]
        lon2, lat2 = coords_lonlat[idx + 1]
        best = min(best, _point_to_segment_meters(lat, lon, lat1, lon1, lat2, lon2))
    return best


def _cover_corridor_cells(
    coords_lonlat: list[tuple[float, float]],
    buffer_m: float,
) -> tuple[Literal["h3_r9", "approx_grid_fallback"], list[str]]:
    cells: set[str] = set()
    if _h3_lib is not None:
        k_ring = max(1, min(6, math.ceil(buffer_m / 300.0)))
        for lon, lat in coords_lonlat:
            center = _h3_lib.latlng_to_cell(lat, lon, 9)
            cells.update(_h3_lib.grid_disk(center, k_ring))
        return "h3_r9", sorted(cells)

    # Deterministic ~175m WGS84 hex-equivalent grid bucket when optional `h3` wheel is absent.
    step = 0.0016
    pad = max(1, min(12, math.ceil(buffer_m / 175.0)))
    for lon, lat in coords_lonlat:
        base_r = round(lat / step)
        base_c = round(lon / step)
        for dr in range(-pad, pad + 1):
            for dc in range(-pad, pad + 1):
                cells.add(f"r9approx_{base_r + dr}_{base_c + dc}")
    return "approx_grid_fallback", sorted(cells)[:256]


def search_corridor_pois(request: CorridorSearchRequest, db: Session) -> CorridorSearchResponse:
    """M2-11: Filter POIs inside polyline buffer & H3 cover, ranking strictly by routed detour."""
    base_res = resolve_route(
        RouteRequest(
            origin=request.origin,
            destination=request.destination,
            mode=request.mode,
            departure_at=request.departure_at,
            network_version=request.network_version,
        ),
        db,
    )
    coords: list[tuple[float, float]] = []
    if request.polyline is not None:
        coords = list(request.polyline.coordinates)
    elif base_res.geometry is not None:
        coords = list(base_res.geometry.coordinates)
    elif (
        request.origin.latitude is not None
        and request.origin.longitude is not None
        and request.destination.latitude is not None
        and request.destination.longitude is not None
    ):
        coords = [
            (request.origin.longitude, request.origin.latitude),
            (request.destination.longitude, request.destination.latitude),
        ]

    spatial_mode, h3_cells = _cover_corridor_cells(coords, request.buffer_m)
    if not coords:
        return CorridorSearchResponse(
            mode=request.mode,
            network_version=base_res.network_version,
            spatial_index_mode=spatial_mode,
            h3_cells=h3_cells,
            base_route_status=base_res.status,
            base_duration_sec=base_res.duration_sec,
            base_distance_m=base_res.distance_m,
            candidates=[],
            excluded=[],
            truncated=False,
        )

    lats = [c[1] for c in coords]
    lons = [c[0] for c in coords]
    lat_pad = (request.buffer_m + 50.0) / 111_320.0
    lon_pad = (request.buffer_m + 50.0) / (111_320.0 * max(0.2, math.cos(math.radians(sum(lats) / len(lats)))))

    query = select(POI).where(
        schedulable(),
        POI.latitude.between(min(lats) - lat_pad, max(lats) + lat_pad),
        POI.longitude.between(min(lons) - lon_pad, max(lons) + lon_pad),
    )
    if request.categories:
        query = query.where(POI.category.in_(request.categories))
    pois = list(db.scalars(query).all())

    # Pre-filter by polyline buffer + hours + budget
    excluded: list[ExcludedCorridorCandidate] = []
    near_pois: list[tuple[float, POI]] = []
    for poi in pois:
        dist_m = distance_to_polyline_meters(poi.latitude, poi.longitude, coords)
        if dist_m > request.buffer_m:
            continue
        # Hours whose source lapsed are unknown, and unknown hours never exclude a place.
        if not is_open_at_hours(poi.opening_hours, request.departure_at) and not hours_lapsed(db, poi):
            excluded.append(
                ExcludedCorridorCandidate(
                    poi_id=poi.id,
                    name=poi.name,
                    spatial_distance_m=round(dist_m, 1),
                    reason="CLOSED_AT_TIME",
                )
            )
            continue
        if request.max_price_vnd is not None:
            min_price = db.scalar(
                select(Experience.price_vnd)
                .where(Experience.poi_id == poi.id, Experience.verification_status.in_(bookable_statuses()))
                .order_by(Experience.price_vnd.asc())
                .limit(1)
            )
            if min_price is not None and min_price > request.max_price_vnd:
                excluded.append(
                    ExcludedCorridorCandidate(
                        poi_id=poi.id,
                        name=poi.name,
                        spatial_distance_m=round(dist_m, 1),
                        reason="OVER_BUDGET",
                    )
                )
                continue
        near_pois.append((dist_m, poi))

    near_pois.sort(key=lambda item: item[0])
    limit = min(request.max_candidates, settings.routing_max_candidates)
    truncated = len(near_pois) > limit
    near_pois = near_pois[:limit]

    candidates: list[CorridorCandidate] = []
    visit_sec = request.visit_duration_min * 60
    for dist_m, poi in near_pois:
        ent = select_entrance_for_poi(db, poi.id, request.mode, at_time=request.departure_at)
        if ent.status == "unavailable" or ent.latitude is None or ent.longitude is None:
            excluded.append(
                ExcludedCorridorCandidate(
                    poi_id=poi.id,
                    name=poi.name,
                    spatial_distance_m=round(dist_m, 1),
                    reason=ent.warning or "ENTRANCE_CLOSED",
                )
            )
            continue
        cand_ep = RouteEndpoint(id=poi.id, entrance_id=ent.entrance_id, latitude=ent.latitude, longitude=ent.longitude)
        leg_to = resolve_route(
            RouteRequest(
                origin=request.origin,
                destination=cand_ep,
                mode=request.mode,
                departure_at=request.departure_at,
                network_version=request.network_version,
            ),
            db,
        )
        depart_after = request.departure_at + timedelta(seconds=(leg_to.duration_sec or 0) + visit_sec)
        leg_from = resolve_route(
            RouteRequest(
                origin=cand_ep,
                destination=request.destination,
                mode=request.mode,
                departure_at=depart_after,
                network_version=request.network_version,
            ),
            db,
        )
        if (
            leg_to.status not in {"ok", "fallback_haversine"}
            or leg_from.status not in {"ok", "fallback_haversine"}
            or base_res.status not in {"ok", "fallback_haversine"}
            or leg_to.duration_sec is None
            or leg_from.duration_sec is None
            or base_res.duration_sec is None
            or leg_to.distance_m is None
            or leg_from.distance_m is None
            or base_res.distance_m is None
        ):
            reason = (
                "UNREACHABLE_ROUTE"
                if "unreachable" in (leg_to.status, leg_from.status, base_res.status)
                else (leg_to.reason_code or leg_from.reason_code or base_res.reason_code or "ROUTE_UNAVAILABLE")
            )
            excluded.append(
                ExcludedCorridorCandidate(
                    poi_id=poi.id,
                    name=poi.name,
                    spatial_distance_m=round(dist_m, 1),
                    reason=reason,
                )
            )
            continue

        detour_dist = (leg_to.distance_m + leg_from.distance_m) - base_res.distance_m
        detour_dur = (leg_to.duration_sec + leg_from.duration_sec) - base_res.duration_sec
        candidates.append(
            CorridorCandidate(
                poi_id=poi.id,
                name=poi.name,
                category=poi.category,
                latitude=poi.latitude,
                longitude=poi.longitude,
                entrance_id=ent.entrance_id,
                used_poi_center_fallback=ent.used_poi_center_fallback,
                spatial_distance_m=round(dist_m, 1),
                h3_r9=poi.h3_r9,
                detour_distance_m=detour_dist,
                detour_duration_sec=detour_dur,
                total_impact_sec=detour_dur + visit_sec,
                leg_to_poi_status=leg_to.status,
                leg_from_poi_status=leg_from.status,
            )
        )

    candidates.sort(key=lambda c: (c.detour_duration_sec, c.detour_distance_m))
    return CorridorSearchResponse(
        mode=request.mode,
        network_version=base_res.network_version,
        spatial_index_mode=spatial_mode,
        h3_cells=h3_cells,
        base_route_status=base_res.status,
        base_duration_sec=base_res.duration_sec,
        base_distance_m=base_res.distance_m,
        candidates=candidates,
        excluded=excluded,
        truncated=truncated,
    )


def compute_insertion_cost(request: InsertionCostRequest, db: Session) -> InsertionCostResponse:
    """M2-12: Exact detour cost delta_tau = tau(i,p) + tau(p,j) - tau(i,j), plus wait & downstream check."""
    direct = resolve_route(
        RouteRequest(
            origin=request.from_point,
            destination=request.to_point,
            mode=request.mode,
            departure_at=request.departure_at,
            network_version=request.network_version,
        ),
        db,
    )
    leg_to = resolve_route(
        RouteRequest(
            origin=request.from_point,
            destination=request.candidate_poi,
            mode=request.mode,
            departure_at=request.departure_at,
            network_version=request.network_version,
        ),
        db,
    )

    est_arrive_cand = (
        request.departure_at + timedelta(seconds=leg_to.duration_sec)
        if leg_to.duration_sec is not None
        else None
    )
    wait_sec = 0
    if est_arrive_cand is not None and request.candidate_open_at is not None:
        if est_arrive_cand < request.candidate_open_at:
            wait_sec = round((request.candidate_open_at - est_arrive_cand).total_seconds())
    depart_from_cand = (
        est_arrive_cand + timedelta(seconds=wait_sec + request.visit_duration_sec)
        if est_arrive_cand is not None
        else request.departure_at + timedelta(seconds=request.visit_duration_sec)
    )

    leg_from = resolve_route(
        RouteRequest(
            origin=request.candidate_poi,
            destination=request.to_point,
            mode=request.mode,
            departure_at=depart_from_cand,
            network_version=request.network_version,
        ),
        db,
    )

    hav_delta: int | None = None
    if all(
        p.latitude is not None and p.longitude is not None
        for p in (request.from_point, request.to_point, request.candidate_poi)
    ):
        d_ij = geodesic_distance_meters(
            request.from_point.latitude,  # type: ignore[arg-type]
            request.from_point.longitude,  # type: ignore[arg-type]
            request.to_point.latitude,  # type: ignore[arg-type]
            request.to_point.longitude,  # type: ignore[arg-type]
        )
        d_ip = geodesic_distance_meters(
            request.from_point.latitude,  # type: ignore[arg-type]
            request.from_point.longitude,  # type: ignore[arg-type]
            request.candidate_poi.latitude,  # type: ignore[arg-type]
            request.candidate_poi.longitude,  # type: ignore[arg-type]
        )
        d_pj = geodesic_distance_meters(
            request.candidate_poi.latitude,  # type: ignore[arg-type]
            request.candidate_poi.longitude,  # type: ignore[arg-type]
            request.to_point.latitude,  # type: ignore[arg-type]
            request.to_point.longitude,  # type: ignore[arg-type]
        )
        hav_delta = round((d_ip + d_pj) - d_ij)

    usable = (
        direct.status in {"ok", "fallback_haversine"}
        and leg_to.status in {"ok", "fallback_haversine"}
        and leg_from.status in {"ok", "fallback_haversine"}
        and direct.duration_sec is not None
        and leg_to.duration_sec is not None
        and leg_from.duration_sec is not None
        and direct.distance_m is not None
        and leg_to.distance_m is not None
        and leg_from.distance_m is not None
    )
    if not usable:
        is_unreachable = "unreachable" in (direct.status, leg_to.status, leg_from.status)
        return InsertionCostResponse(
            status="unreachable" if is_unreachable else "unavailable",
            reason_code=leg_to.reason_code or leg_from.reason_code or direct.reason_code or "ROUTE_UNAVAILABLE",
            direct_leg=direct,
            leg_to_poi=leg_to,
            leg_from_poi=leg_from,
            haversine_delta_m=hav_delta,
            visit_duration_sec=request.visit_duration_sec,
            wait_sec=wait_sec,
        )

    delta_dist = (leg_to.distance_m + leg_from.distance_m) - direct.distance_m  # type: ignore[operator]
    delta_travel = (leg_to.duration_sec + leg_from.duration_sec) - direct.duration_sec  # type: ignore[operator]
    total_impact = delta_travel + wait_sec + request.visit_duration_sec
    est_arrive_dest = depart_from_cand + timedelta(seconds=leg_from.duration_sec)  # type: ignore[arg-type]

    feasible = True
    reason: str | None = None
    if (
        request.candidate_close_at is not None
        and est_arrive_cand is not None
        and est_arrive_cand + timedelta(seconds=wait_sec + request.visit_duration_sec) > request.candidate_close_at
    ):
        feasible = False
        reason = "CANDIDATE_CLOSES_BEFORE_VISIT_END"
    elif request.downstream_deadline_at is not None and est_arrive_dest > request.downstream_deadline_at:
        feasible = False
        reason = "DOWNSTREAM_DEADLINE_EXCEEDED"

    return InsertionCostResponse(
        status="ok",
        reason_code=reason,
        direct_leg=direct,
        leg_to_poi=leg_to,
        leg_from_poi=leg_from,
        haversine_delta_m=hav_delta,
        delta_distance_m=delta_dist,
        delta_travel_sec=delta_travel,
        wait_sec=wait_sec,
        visit_duration_sec=request.visit_duration_sec,
        downstream_shift_sec=total_impact,
        total_impact_sec=total_impact,
        estimated_arrival_at_candidate=est_arrive_cand,
        estimated_arrival_at_destination=est_arrive_dest,
        downstream_feasible=feasible,
    )


def _interpolate_along_polyline(
    coords_lonlat: list[tuple[float, float]],
    ratio: float,
) -> tuple[float, float]:
    """Return (lat, lon) interpolated by geodesic distance fraction along LineString."""
    if len(coords_lonlat) == 1 or ratio <= 0.0:
        return coords_lonlat[0][1], coords_lonlat[0][0]
    if ratio >= 1.0:
        return coords_lonlat[-1][1], coords_lonlat[-1][0]
    seg_lengths = [
        geodesic_distance_meters(
            coords_lonlat[i][1], coords_lonlat[i][0], coords_lonlat[i + 1][1], coords_lonlat[i + 1][0]
        )
        for i in range(len(coords_lonlat) - 1)
    ]
    total = sum(seg_lengths)
    if total <= 1e-6:
        return coords_lonlat[0][1], coords_lonlat[0][0]
    target = total * ratio
    acc = 0.0
    for idx, seg_len in enumerate(seg_lengths):
        if acc + seg_len >= target:
            local_t = (target - acc) / (seg_len or 1.0)
            lon1, lat1 = coords_lonlat[idx]
            lon2, lat2 = coords_lonlat[idx + 1]
            return lat1 + (lat2 - lat1) * local_t, lon1 + (lon2 - lon1) * local_t
        acc += seg_len
    return coords_lonlat[-1][1], coords_lonlat[-1][0]


def simulate_position_at_time(request: SimulatedPositionRequest) -> SimulatedPositionResponse:
    """M2-13: Interpolate travelling/waiting/visiting state at a given timestamp."""
    t = request.at_time
    stops = sorted(request.stops, key=lambda s: s.arrive_at)
    legs = sorted(request.legs, key=lambda leg: leg.departure_at)

    # Check active travel leg first
    for leg in legs:
        if leg.departure_at <= t < leg.arrival_at:
            total_sec = (leg.arrival_at - leg.departure_at).total_seconds()
            ratio = (t - leg.departure_at).total_seconds() / total_sec if total_sec > 0 else 0.0
            ratio = max(0.0, min(1.0, ratio))
            lat, lon = _interpolate_along_polyline(leg.geometry.coordinates, ratio)
            return SimulatedPositionResponse(
                at_time=t,
                state="travelling",
                latitude=round(lat, 6),
                longitude=round(lon, 6),
                is_estimated=True,
                active_leg_order=leg.leg_order,
                progress_ratio=round(ratio, 4),
            )

    # Check waiting or visiting window at each stop
    for stop in stops:
        if stop.arrive_at <= t < stop.visit_start_at:
            return SimulatedPositionResponse(
                at_time=t,
                state="waiting",
                latitude=stop.latitude,
                longitude=stop.longitude,
                is_estimated=True,
                active_stop_id=stop.stop_id,
                progress_ratio=0.0,
            )
        if stop.visit_start_at <= t <= stop.visit_end_at:
            visit_len = (stop.visit_end_at - stop.visit_start_at).total_seconds()
            ratio = (t - stop.visit_start_at).total_seconds() / visit_len if visit_len > 0 else 1.0
            return SimulatedPositionResponse(
                at_time=t,
                state="visiting",
                latitude=stop.latitude,
                longitude=stop.longitude,
                is_estimated=True,
                active_stop_id=stop.stop_id,
                progress_ratio=round(max(0.0, min(1.0, ratio)), 4),
            )

    if t < stops[0].arrive_at:
        return SimulatedPositionResponse(
            at_time=t,
            state="before_start",
            latitude=stops[0].latitude,
            longitude=stops[0].longitude,
            is_estimated=True,
            active_stop_id=stops[0].stop_id,
            progress_ratio=0.0,
        )
    if t > stops[-1].visit_end_at:
        return SimulatedPositionResponse(
            at_time=t,
            state="completed",
            latitude=stops[-1].latitude,
            longitude=stops[-1].longitude,
            is_estimated=True,
            active_stop_id=stops[-1].stop_id,
            progress_ratio=1.0,
        )
    return SimulatedPositionResponse(at_time=t, state="unavailable", is_estimated=True)


def evaluate_departure_windows(request: DepartureWindowRequest, db: Session) -> DepartureWindowResponse:
    """M2-14: Probe departure-time grid across stops; never promises guaranteed slot/traffic outcome."""
    if request.window_end < request.window_start:
        raise ValueError("window_end must be on or after window_start")

    departures: list[datetime] = []
    cursor = request.window_start
    step = timedelta(minutes=request.step_minutes)
    while cursor <= request.window_end and len(departures) < request.max_departures:
        departures.append(cursor)
        cursor += step
    truncated = cursor <= request.window_end

    total_cost = sum(s.cost_vnd for s in request.stops)
    candidates: list[DepartureWindowCandidate] = []
    actual_version: str | None = None

    for dep in departures:
        if request.max_budget_vnd is not None and total_cost > request.max_budget_vnd:
            candidates.append(
                DepartureWindowCandidate(
                    departure_at=dep,
                    total_cost_vnd=total_cost,
                    feasible=False,
                    reason_code="BUDGET_EXCEEDED",
                )
            )
            continue

        cur_time = dep
        total_dist = 0
        total_travel = 0
        total_wait = 0
        feasible = True
        reason: str | None = None

        for idx, stop in enumerate(request.stops):
            if idx > 0:
                prev = request.stops[idx - 1]
                leg = resolve_route(
                    RouteRequest(
                        origin=RouteEndpoint(
                            id=prev.id,
                            entrance_id=prev.entrance_id,
                            latitude=prev.latitude,
                            longitude=prev.longitude,
                        ),
                        destination=RouteEndpoint(
                            id=stop.id,
                            entrance_id=stop.entrance_id,
                            latitude=stop.latitude,
                            longitude=stop.longitude,
                        ),
                        mode=request.mode,
                        departure_at=cur_time,
                        network_version=request.network_version,
                    ),
                    db,
                )
                actual_version = actual_version or leg.network_version
                if leg.status not in {"ok", "fallback_haversine"} or leg.duration_sec is None or leg.distance_m is None:
                    feasible = False
                    reason = leg.reason_code or leg.status.upper()
                    break
                total_dist += leg.distance_m
                total_travel += leg.duration_sec
                cur_time += timedelta(seconds=leg.duration_sec)

            if stop.open_at is not None and cur_time < stop.open_at:
                wait = round((stop.open_at - cur_time).total_seconds())
                total_wait += wait
                cur_time = stop.open_at
            visit_end = cur_time + timedelta(seconds=stop.visit_duration_sec)
            if stop.close_at is not None and visit_end > stop.close_at:
                feasible = False
                reason = "STOP_CLOSES_BEFORE_VISIT_END"
                break
            cur_time = visit_end

        if feasible and request.deadline_at is not None and cur_time > request.deadline_at:
            feasible = False
            reason = "DEADLINE_EXCEEDED"

        candidates.append(
            DepartureWindowCandidate(
                departure_at=dep,
                estimated_finish_at=cur_time if feasible else None,
                total_distance_m=total_dist if feasible else None,
                total_travel_sec=total_travel if feasible else None,
                total_wait_sec=total_wait,
                total_cost_vnd=total_cost,
                feasible=feasible,
                reason_code=reason,
            )
        )

    return DepartureWindowResponse(
        mode=request.mode,
        network_version=actual_version,
        is_guarantee=False,
        search_truncated=truncated,
        evaluated_departures=len(departures),
        candidates=candidates,
    )


def build_gps_delay_replan(request: GpsDelayReplanRequest, db: Session) -> GpsDelayReplanResponse:
    """M2-15: Consent-gated GPS/manual delay handoff to M5 preserving completed stops untouched."""
    if request.input_source == "gps" and not request.consent_granted:
        return GpsDelayReplanResponse(
            status="consent_required",
            reason_code="GPS_CONSENT_REQUIRED",
            input_source=request.input_source,
            preserved_completed_stop_ids=list(request.completed_stop_ids),
            delay_sec=None,
            remaining_legs=[],
            m5_replan_payload=None,
        )

    remaining_legs: list[RouteResult] = []
    cur_endpoint = request.current_position
    cur_time = request.current_time
    first_arrival: datetime | None = None

    for idx, stop in enumerate(request.remaining_stops):
        dest_ep = RouteEndpoint(
            id=stop.id,
            entrance_id=stop.entrance_id,
            latitude=stop.latitude,
            longitude=stop.longitude,
        )
        leg = resolve_route(
            RouteRequest(
                origin=cur_endpoint,
                destination=dest_ep,
                mode=request.mode,
                departure_at=cur_time,
                network_version=request.network_version,
            ),
            db,
        )
        remaining_legs.append(leg)
        if leg.status not in {"ok", "fallback_haversine"} or leg.duration_sec is None:
            return GpsDelayReplanResponse(
                status="unavailable",
                reason_code=leg.reason_code or leg.status.upper(),
                input_source=request.input_source,
                preserved_completed_stop_ids=list(request.completed_stop_ids),
                delay_sec=None,
                remaining_legs=remaining_legs,
                m5_replan_payload=None,
            )
        cur_time = cur_time + timedelta(seconds=leg.duration_sec)
        if idx == 0:
            first_arrival = cur_time
        cur_time = cur_time + timedelta(seconds=stop.visit_duration_sec)
        cur_endpoint = dest_ep

    delay_sec: int | None = None
    if request.planned_next_arrival_at is not None and first_arrival is not None:
        delay_sec = round((first_arrival - request.planned_next_arrival_at).total_seconds())

    payload = {
        "itinerary_id": request.itinerary_id,
        "preserved_completed_stop_ids": list(request.completed_stop_ids),
        "remaining_stop_ids": [s.id for s in request.remaining_stops],
        "replan_start_time": request.current_time.isoformat(),
        "input_source": request.input_source,
        "delay_sec": delay_sec,
        "mode": request.mode,
        "replan_needed": bool(delay_sec is not None and delay_sec > 300),
    }
    return GpsDelayReplanResponse(
        status="ok",
        reason_code=None,
        input_source=request.input_source,
        preserved_completed_stop_ids=list(request.completed_stop_ids),
        delay_sec=delay_sec,
        remaining_legs=remaining_legs,
        m5_replan_payload=payload,
    )
