"""Tests for M2-05..M2-10: provider selection, circuit breaker, entrances, maneuvers, matrix, cache & invalidation."""

from __future__ import annotations

from datetime import datetime, timezone

from geoalchemy2.elements import WKTElement

from app.adapters.routing.provider import NoRouteFound, RouteEstimate, RoutingProviderError
from app.core.config import settings
from app.models.entities import POI, Itinerary, ItineraryStop, POIEntrance
from app.schemas.routing import (
    DetailedRouteRequest,
    InvalidationEventRequest,
    MatrixEndpoint,
    MatrixRequest,
    RouteEndpoint,
    RouteRequest,
)
from app.services.routing_cache import (
    build_route_cache_key,
    departure_time_bucket,
    process_invalidation_event,
    routing_cache,
)
from app.services.routing_entrances import select_entrance_for_poi, validate_polyline_endpoints
from app.services.routing_matrix import compute_directed_matrix
from app.services.routing_registry import (
    CircuitBreaker,
    execute_with_resilience,
    select_provider_id,
)
from app.services.routing_service import RoutingService, resolve_detailed_route, resolve_route
from tests.helpers import bearer_for, make_user


def _make_poi(db_session, *, name="Test POI", lat=10.7799, lon=106.6999, opening_hours=None) -> POI:
    poi = POI(
        name=name,
        description="Test POI",
        district="Quận 1",
        latitude=lat,
        longitude=lon,
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
        category="culture",
        address="1 Test St",
        opening_hours=opening_hours,
        verification_status="verified",
    )
    db_session.add(poi)
    db_session.flush()
    return poi


def test_m2_05_provider_selection_never_falls_back_walking_to_driving():
    pid, reason = select_provider_id(
        "walking",
        configured_primary="goong",
        has_goong_key=True,
        walking_ready=False,
        allow_mock=False,
    )
    assert pid is None and reason == "UNSUPPORTED_TRAVEL_MODE"

    pid_ok, reason_ok = select_provider_id(
        "walking",
        configured_primary="goong",
        has_goong_key=False,
        walking_ready=True,
        allow_mock=False,
    )
    assert pid_ok == "valhalla_pedestrian" and reason_ok is None

    pid_moto, _ = select_provider_id(
        "motorcycle",
        configured_primary="goong",
        has_goong_key=True,
        walking_ready=False,
        allow_mock=False,
    )
    assert pid_moto == "goong_directions_v2"


def test_m2_05_circuit_breaker_and_bounded_retry():
    breaker = CircuitBreaker(failure_threshold=2, cooldown_seconds=10)
    assert breaker.allow_request() == (True, None)
    breaker.record_failure("ROUTING_TIMEOUT")
    assert breaker.snapshot()["state"] == "closed"
    breaker.record_failure("ROUTING_TIMEOUT")
    assert breaker.snapshot()["state"] == "open"
    allowed, retry_after = breaker.allow_request()
    assert not allowed and retry_after and retry_after >= 1
    breaker.record_success()
    assert breaker.snapshot()["state"] == "closed"

    calls = 0

    def flaky():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RoutingProviderError("temp timeout", code="ROUTING_TIMEOUT")
        return "ok"

    assert execute_with_resilience("test_retry_provider", flaky, max_attempts=2, sleep_fn=lambda _: None) == "ok"
    assert calls == 2

    non_retry_calls = 0

    def quota_fail():
        nonlocal non_retry_calls
        non_retry_calls += 1
        raise RoutingProviderError("quota", code="ROUTING_QUOTA_EXCEEDED", retry_after_sec=60)

    try:
        execute_with_resilience("test_quota_provider", quota_fail, max_attempts=3, sleep_fn=lambda _: None)
        raise AssertionError("Expected quota failure")
    except RoutingProviderError as err:
        assert err.code == "ROUTING_QUOTA_EXCEEDED"
    assert non_retry_calls == 1


def test_m2_06_entrance_selection_hours_wheelchair_and_center_warning(db_session):
    poi = _make_poi(db_session, opening_hours="08:00-17:00")
    # Without entrances -> explicit fallback warning, never silent center substitution
    res_no_ent = select_entrance_for_poi(db_session, poi.id, "walking")
    assert res_no_ent.used_poi_center_fallback is True
    assert res_no_ent.warning == "POI_CENTER_FALLBACK_NO_ACTIVE_ENTRANCE"
    assert res_no_ent.status == "fallback_center"

    ped = POIEntrance(
        poi_id=poi.id,
        label="Pedestrian Gate",
        access_type="pedestrian",
        latitude=10.7800,
        longitude=106.7000,
        geom=WKTElement("POINT(106.7000 10.7800)", srid=4326),
        is_primary=False,
        active=True,
    )
    dropoff = POIEntrance(
        poi_id=poi.id,
        label="Dropoff Gate",
        access_type="dropoff",
        latitude=10.7801,
        longitude=106.7002,
        geom=WKTElement("POINT(106.7002 10.7801)", srid=4326),
        is_primary=True,
        active=True,
    )
    closed_wheel = POIEntrance(
        poi_id=poi.id,
        label="Wheelchair Gate",
        access_type="wheelchair",
        latitude=10.7802,
        longitude=106.7001,
        geom=WKTElement("POINT(106.7001 10.7802)", srid=4326),
        is_primary=False,
        active=False,
    )
    db_session.add_all([ped, dropoff, closed_wheel])
    db_session.flush()

    assert select_entrance_for_poi(db_session, poi.id, "walking").entrance_id == ped.id
    assert select_entrance_for_poi(db_session, poi.id, "car").entrance_id == dropoff.id

    wheel_res = select_entrance_for_poi(db_session, poi.id, "walking", require_wheelchair=True)
    assert wheel_res.status == "unavailable" and wheel_res.warning == "NO_WHEELCHAIR_ENTRANCE"

    closed_explicit = select_entrance_for_poi(
        db_session, poi.id, "walking", explicit_entrance_id=closed_wheel.id
    )
    assert closed_explicit.status == "unavailable" and closed_explicit.warning == "ENTRANCE_CLOSED"

    after_hours = datetime(2026, 12, 19, 20, 0, tzinfo=timezone(datetime.now(timezone.utc).utcoffset() or timezone.utc.utcoffset(None)))
    # 20:00 UTC is 03:00+07, definitely outside 08:00-17:00
    closed_hours = select_entrance_for_poi(db_session, poi.id, "walking", at_time=after_hours)
    assert closed_hours.used_poi_center_fallback is True
    assert closed_hours.warning == "POI_CENTER_FALLBACK_ENTRANCES_CLOSED"


def test_m2_07_detailed_route_maneuvers_and_endpoint_check(db_session, monkeypatch):
    poi_a = _make_poi(db_session, name="Origin POI", lat=10.7799, lon=106.6999)
    poi_b = _make_poi(db_session, name="Dest POI", lat=10.7725, lon=106.6980)
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "goong_api_key", "fake-key")
    monkeypatch.setattr(settings, "real_data_only", True)

    def fake_get_route(self, origin, destination, mode, *, include_maneuvers=False):
        return RouteEstimate(
            distance_m=950,
            duration_min=4,
            duration_sec=210,
            provider="goong_directions_v2",
            geometry=[(10.7799, 106.6999), (10.7760, 106.6990), (10.7725, 106.6980)],
            network_version="goong-v2",
            attribution="Goong Directions",
            maneuvers=({"instruction": "Turn left onto Le Duan", "distance_m": 400, "duration_sec": 90},),
        )

    monkeypatch.setattr(RoutingService, "get_route", fake_get_route)

    req = DetailedRouteRequest(
        origin=RouteEndpoint(id=poi_a.id, latitude=poi_a.latitude, longitude=poi_a.longitude),
        destination=RouteEndpoint(id=poi_b.id, latitude=poi_b.latitude, longitude=poi_b.longitude),
        mode="motorcycle",
        departure_at="2026-12-19T09:00:00+07:00",
        include_maneuvers=True,
        include_context=True,
    )
    res = resolve_detailed_route(req, db_session)
    assert res.route.status == "ok"
    assert res.route.distance_m == 950 and res.route.duration_sec == 210
    assert res.endpoint_check is not None and res.endpoint_check.within_threshold is True
    assert len(res.maneuvers) == 1 and "Le Duan" in res.maneuvers[0].instruction
    assert "POI_CENTER_FALLBACK_NO_ACTIVE_ENTRANCE" in res.warnings
    assert res.context is not None and res.context.traffic["status"] == "unknown"

    bad_check = validate_polyline_endpoints(
        (10.7799, 106.6999),
        (10.7725, 106.6980),
        [(106.6999, 10.7799), (106.7100, 10.7725)],
        threshold_m=60.0,
    )
    assert bad_check.within_threshold is False and bad_check.warnings


def test_m2_08_directed_asymmetric_matrix(db_session, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "goong_api_key", "fake-key")
    a, b = (10.7799, 106.6999), (10.7725, 106.6980)

    def asymmetric_route(self, origin, destination, mode, *, include_maneuvers=False):
        if origin[0] > destination[0]:
            return RouteEstimate(distance_m=900, duration_min=4, duration_sec=200, provider="goong_directions_v2", network_version="v1")
        if origin[0] < destination[0]:
            return RouteEstimate(distance_m=1650, duration_min=7, duration_sec=410, provider="goong_directions_v2", network_version="v1")
        raise NoRouteFound("No route", network_version="v1")

    monkeypatch.setattr(RoutingService, "get_route", asymmetric_route)

    req = MatrixRequest(
        origins=[
            MatrixEndpoint(id="A", latitude=a[0], longitude=a[1]),
            MatrixEndpoint(id="B", latitude=b[0], longitude=b[1]),
        ],
        destinations=[
            MatrixEndpoint(id="A", latitude=a[0], longitude=a[1]),
            MatrixEndpoint(id="B", latitude=b[0], longitude=b[1]),
        ],
        mode="motorcycle",
        departure_at="2026-12-19T09:00:00+07:00",
    )
    mat = compute_directed_matrix(req, db_session)
    by_pair = {(c.origin_id, c.destination_id): c for c in mat.cells}
    assert [(c.origin_id, c.destination_id) for c in mat.cells] == [("A", "A"), ("A", "B"), ("B", "A"), ("B", "B")]
    assert by_pair[("A", "A")].distance_m == 0 and by_pair[("B", "B")].duration_sec == 0
    assert by_pair[("A", "B")].duration_sec == 200
    assert by_pair[("B", "A")].duration_sec == 410
    assert by_pair[("A", "B")].duration_sec != by_pair[("B", "A")].duration_sec


def test_m2_09_and_m2_10_cache_hits_versioned_keys_and_idempotent_invalidation(client, db_session, monkeypatch):
    poi = _make_poi(db_session, name="Cache POI")
    ent = POIEntrance(
        poi_id=poi.id,
        label="Main Gate",
        access_type="main",
        latitude=10.7799,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7799)", srid=4326),
        is_primary=True,
        active=True,
    )
    db_session.add(ent)
    itin = Itinerary(
        user_id=None,
        status="confirmed",
        group_size=2,
        budget_vnd=500_000,
        start_at=datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc),
        end_at=datetime(2026, 12, 19, 5, 0, tzinfo=timezone.utc),
        constraints={"route_snapshot": [{"network_version": "hcmc-old-v1"}]},
    )
    db_session.add(itin)
    db_session.flush()
    t0 = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 19, 3, 0, tzinfo=timezone.utc)
    stop = ItineraryStop(
        itinerary_id=itin.id,
        stop_type="poi_visit",
        poi_id=poi.id,
        entrance_id=ent.id,
        stop_order=0,
        position=0,
        cost_vnd=0,
        arrival_at=t0,
        departure_at=t1,
        start_at=t0,
        end_at=t1,
    )
    db_session.add(stop)
    db_session.commit()

    calls = 0

    def counted_route(self, origin, destination, mode, *, include_maneuvers=False):
        nonlocal calls
        calls += 1
        return RouteEstimate(
            distance_m=1200,
            duration_min=5,
            duration_sec=280,
            provider="mock",
            network_version="hcmc-old-v1",
        )

    monkeypatch.setattr(RoutingService, "get_route", counted_route)
    req = RouteRequest(
        origin=RouteEndpoint(entrance_id=ent.id),
        destination=RouteEndpoint(latitude=10.7725, longitude=106.6980),
        mode="motorcycle",
        departure_at="2026-12-19T09:00:00+07:00",
    )
    first = resolve_route(req, db_session)
    second = resolve_route(req, db_session)
    assert first.distance_m == 1200 and second.distance_m == 1200
    assert calls == 1
    assert routing_cache.stats()["hits"] >= 1

    # Different departure bucket yields different cache key
    k1 = build_route_cache_key(
        origin_token=f"ent:{ent.id}",
        destination_token="pt:10.7725,106.6980",
        mode="motorcycle",
        departure_bucket=departure_time_bucket(datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)),
        provider="mock",
        network_version="v1",
    )
    k2 = build_route_cache_key(
        origin_token=f"ent:{ent.id}",
        destination_token="pt:10.7725,106.6980",
        mode="motorcycle",
        departure_bucket=departure_time_bucket(datetime(2026, 12, 19, 9, 30, tzinfo=timezone.utc)),
        provider="mock",
        network_version="v1",
    )
    assert k1 != k2

    # Invalidation event flags itinerary stale & clears cache idempotently
    ev = InvalidationEventRequest(
        event_id="evt-ent-change-1",
        event_type="EntranceChanged",
        poi_id=poi.id,
        entrance_id=ent.id,
        old_network_version="hcmc-old-v1",
        new_network_version="hcmc-new-v2",
    )
    out1 = process_invalidation_event(db_session, ev)
    assert out1.duplicate_ignored is False
    assert out1.cache_entries_invalidated >= 1
    assert itin.id in out1.affected_itinerary_ids
    assert out1.stale_flagged is True

    db_session.refresh(itin)
    assert itin.constraints["routing_stale"] is True

    # Replay same event ID -> ignored idempotently
    out2 = process_invalidation_event(db_session, ev)
    assert out2.duplicate_ignored is True
    assert out2.cache_entries_invalidated == 0

    # Admin HTTP endpoint enforced
    admin_hdr = bearer_for(make_user(db_session, "admin"))
    traveler_hdr = bearer_for(make_user(db_session, "traveler"))
    assert client.post("/api/routing/invalidation/events", json=ev.model_dump(), headers=traveler_hdr).status_code == 403
    ok_http = client.post("/api/routing/invalidation/events", json=ev.model_dump(), headers=admin_hdr)
    assert ok_http.status_code == 200 and ok_http.json()["duplicate_ignored"] is True
