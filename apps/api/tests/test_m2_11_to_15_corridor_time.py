"""Tests for M2-11..M2-15: corridor search, insertion cost, position sim, departure windows, and GPS delay."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from geoalchemy2.elements import WKTElement

from app.adapters.routing.provider import NoRouteFound, RouteEstimate
from app.core.config import settings
from app.models.entities import POI
from app.schemas.routing import (
    CorridorSearchRequest,
    DepartureWindowRequest,
    DepartureWindowStop,
    GpsDelayReplanRequest,
    InsertionCostRequest,
    RouteEndpoint,
    RouteGeometry,
    SimulatedPositionRequest,
    SimulationLeg,
    SimulationStop,
)
from app.services.routing_corridor import (
    build_gps_delay_replan,
    compute_insertion_cost,
    evaluate_departure_windows,
    search_corridor_pois,
    simulate_position_at_time,
)
from app.services.routing_service import RoutingService
from tests.helpers import bearer_for, make_user


def _poi(db_session, name: str, lat: float, lon: float, *, category="cafe", opening_hours=None) -> POI:
    row = POI(
        name=name,
        description=name,
        district="Quận 1",
        latitude=lat,
        longitude=lon,
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
        category=category,
        address="Saigon",
        opening_hours=opening_hours,
        verification_status="verified",
    )
    db_session.add(row)
    db_session.flush()
    return row


def test_m2_11_corridor_excludes_unreachable_nearby_poi(db_session, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "goong_api_key", "fake")
    good = _poi(db_session, "Reachable Cafe", 10.7765, 106.6995)
    blocked = _poi(db_session, "River Blocked Cafe", 10.7762, 106.6991)
    closed = _poi(db_session, "Closed Night Bar", 10.7760, 106.6990, opening_hours="19:00-23:00")
    archived = _poi(db_session, "Merged Cafe", 10.7764, 106.6994)
    archived.catalog_status = "archived"
    db_session.commit()

    def fake_route(self, origin, destination, mode, *, include_maneuvers=False):
        if round(destination[0], 4) == 10.7762 or round(origin[0], 4) == 10.7762:
            raise NoRouteFound("No crossing", network_version="v1")
        return RouteEstimate(distance_m=600, duration_min=3, duration_sec=180, provider="goong_directions_v2", network_version="v1")

    monkeypatch.setattr(RoutingService, "get_route", fake_route)

    req = CorridorSearchRequest(
        origin=RouteEndpoint(latitude=10.7799, longitude=106.6999),
        destination=RouteEndpoint(latitude=10.7725, longitude=106.6980),
        mode="motorcycle",
        departure_at="2026-12-19T09:00:00+07:00",
        buffer_m=400,
    )
    res = search_corridor_pois(req, db_session)
    assert res.spatial_index_mode in {"h3_r9", "approx_grid_fallback"}
    assert [c.poi_id for c in res.candidates] == [good.id]
    excluded_map = {e.poi_id: e.reason for e in res.excluded}
    assert excluded_map[blocked.id] == "UNREACHABLE_ROUTE"
    assert excluded_map[closed.id] == "CLOSED_AT_TIME"
    assert archived.id not in excluded_map


@pytest.mark.parametrize("status, real, over_budget", [
    ("verified", True, True), ("simulated", False, True),
    ("simulated", True, False), ("pending", False, False), ("rejected", False, False),
])
def test_corridor_budget_reads_only_prices_travelers_may_book(db_session, sample_experience, monkeypatch, status, real, over_budget):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    monkeypatch.setattr(settings, "real_data_only", real)
    place = _poi(db_session, "Quán ven đường", 10.7765, 106.6995)
    sample_experience.poi, sample_experience.verification_status, sample_experience.price_vnd = place, status, 500_000
    db_session.commit()
    res = search_corridor_pois(CorridorSearchRequest(
        origin=RouteEndpoint(latitude=10.7799, longitude=106.6999), destination=RouteEndpoint(latitude=10.7725, longitude=106.6980),
        mode="motorcycle", departure_at="2026-12-19T09:00:00+07:00", buffer_m=400, max_price_vnd=100_000,
    ), db_session)
    assert ({e.poi_id: e.reason for e in res.excluded}.get(place.id) == "OVER_BUDGET") == over_budget


def test_corridor_counts_lapsed_hours_as_unknown(db_session, evidence_for):
    place = _poi(db_session, "Quán ven đường", 10.7765, 106.6995, opening_hours="19:00-23:00")
    source = evidence_for(place, "opening_hours")
    request = CorridorSearchRequest(
        origin=RouteEndpoint(latitude=10.7799, longitude=106.6999), destination=RouteEndpoint(latitude=10.7725, longitude=106.6980),
        mode="motorcycle", departure_at="2026-12-19T09:00:00+07:00", buffer_m=400,
    )
    assert [e.reason for e in search_corridor_pois(request, db_session).excluded] == ["CLOSED_AT_TIME"]
    source.expires_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.commit()
    result = search_corridor_pois(request, db_session)
    assert [c.poi_id for c in result.candidates] == [place.id] and result.excluded == []


def test_m2_12_insertion_cost_returns_detour_and_wait(db_session):
    req = InsertionCostRequest(
        from_point=RouteEndpoint(latitude=10.7799, longitude=106.6999),
        to_point=RouteEndpoint(latitude=10.7725, longitude=106.6980),
        candidate_poi=RouteEndpoint(latitude=10.7760, longitude=106.7050),
        mode="motorcycle",
        departure_at="2026-12-19T09:00:00+07:00",
        visit_duration_sec=1800,
        candidate_open_at="2026-12-19T09:20:00+07:00",
        downstream_deadline_at="2026-12-19T09:40:00+07:00",
    )
    res = compute_insertion_cost(req, db_session)
    assert res.status == "ok"
    assert res.delta_travel_sec is not None and res.delta_travel_sec >= 0
    assert res.wait_sec > 0
    assert res.visit_duration_sec == 1800
    assert res.total_impact_sec == res.delta_travel_sec + res.wait_sec + 1800
    assert res.haversine_delta_m is not None
    assert res.downstream_feasible is False
    assert res.reason_code == "DOWNSTREAM_DEADLINE_EXCEEDED"


def test_m2_13_time_simulation_distinguishes_travelling_waiting_visiting():
    req_base = {
        "stops": [
            SimulationStop(
                stop_id="s1",
                latitude=10.7799,
                longitude=106.6999,
                arrive_at="2026-12-19T09:00:00+07:00",
                visit_start_at="2026-12-19T09:00:00+07:00",
                visit_end_at="2026-12-19T09:10:00+07:00",
            ),
            SimulationStop(
                stop_id="s2",
                latitude=10.7725,
                longitude=106.6980,
                arrive_at="2026-12-19T09:20:00+07:00",
                visit_start_at="2026-12-19T09:30:00+07:00",
                visit_end_at="2026-12-19T10:00:00+07:00",
            ),
        ],
        "legs": [
            SimulationLeg(
                leg_order=0,
                from_stop_id="s1",
                to_stop_id="s2",
                departure_at="2026-12-19T09:10:00+07:00",
                arrival_at="2026-12-19T09:20:00+07:00",
                geometry=RouteGeometry(type="LineString", coordinates=[(106.6999, 10.7799), (106.6980, 10.7725)]),
            )
        ],
    }

    travelling = simulate_position_at_time(SimulatedPositionRequest(at_time="2026-12-19T09:15:00+07:00", **req_base))
    assert travelling.state == "travelling" and travelling.is_estimated is True
    assert abs(travelling.progress_ratio - 0.5) < 0.01
    assert 10.7725 < travelling.latitude < 10.7799

    waiting = simulate_position_at_time(SimulatedPositionRequest(at_time="2026-12-19T09:25:00+07:00", **req_base))
    assert waiting.state == "waiting" and waiting.active_stop_id == "s2" and waiting.is_estimated is True

    visiting = simulate_position_at_time(SimulatedPositionRequest(at_time="2026-12-19T09:40:00+07:00", **req_base))
    assert visiting.state == "visiting" and visiting.active_stop_id == "s2" and visiting.is_estimated is True


def test_m2_14_departure_windows_never_guarantee(db_session):
    req = DepartureWindowRequest(
        mode="motorcycle",
        window_start="2026-12-19T08:00:00+07:00",
        window_end="2026-12-19T10:00:00+07:00",
        step_minutes=30,
        max_departures=4,
        deadline_at="2026-12-19T10:15:00+07:00",
        stops=[
            DepartureWindowStop(id="s1", latitude=10.7799, longitude=106.6999, visit_duration_sec=1800),
            DepartureWindowStop(id="s2", latitude=10.7725, longitude=106.6980, visit_duration_sec=1800),
        ],
    )
    res = evaluate_departure_windows(req, db_session)
    assert res.is_guarantee is False
    assert res.search_truncated is True
    assert res.evaluated_departures == 4
    assert res.candidates[0].feasible is True
    assert res.candidates[-1].feasible is False
    assert res.candidates[-1].reason_code == "DEADLINE_EXCEEDED"


def test_m2_15_gps_delay_replan_enforces_consent_and_preserves_completed(client, db_session):
    req = GpsDelayReplanRequest(
        itinerary_id="itin-demo",
        input_source="gps",
        consent_granted=False,
        current_position=RouteEndpoint(latitude=10.7760, longitude=106.6990),
        current_time="2026-12-19T09:30:00+07:00",
        mode="motorcycle",
        completed_stop_ids=["done-stop-1"],
        remaining_stops=[DepartureWindowStop(id="next-stop-2", latitude=10.7725, longitude=106.6980)],
        planned_next_arrival_at=datetime(2026, 12, 19, 2, 20, tzinfo=timezone.utc),
    )
    denied = build_gps_delay_replan(req, db_session)
    assert denied.status == "consent_required" and denied.reason_code == "GPS_CONSENT_REQUIRED"

    traveler = bearer_for(make_user(db_session, "traveler"))
    http_denied = client.post("/api/routing/replan/gps-delay", json=req.model_dump(mode="json"), headers=traveler)
    assert http_denied.status_code == 403

    consented = req.model_copy(update={"consent_granted": True})
    ok = build_gps_delay_replan(consented, db_session)
    assert ok.status == "ok"
    assert ok.preserved_completed_stop_ids == ["done-stop-1"]
    assert ok.m5_replan_payload["remaining_stop_ids"] == ["next-stop-2"]
    assert ok.delay_sec is not None and ok.delay_sec > 0
