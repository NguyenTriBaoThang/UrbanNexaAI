"""Tests for M2-25..M2-30: topology cases, API contract, departure/gate changes, privacy, and cross-module flow."""

from __future__ import annotations

import logging

from geoalchemy2.elements import WKTElement

from app.adapters.routing.provider import NoRouteFound, RouteEstimate, RoutingProviderError
from app.core.config import settings
from app.core.logging import redact_sensitive_text, sanitize_log_payload
from app.models.entities import POI, POIEntrance
from app.schemas.routing import RouteEndpoint, RouteRequest
from app.services.routing_service import RoutingService, resolve_route
from tests.helpers import bearer_for, make_user


def test_m2_25_topology_cases_never_fabricate_fake_routes(db_session, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "goong_api_key", "fake")
    monkeypatch.setattr(settings, "real_data_only", True)

    def topo_router(self, origin, destination, mode, *, include_maneuvers=False):
        if origin == (10.7799, 106.6999) and destination == (10.7799, 106.7100):
            raise NoRouteFound("One-way or dead-end unreachable", network_version="hcmc-topo")
        if destination[0] > 11.0:
            raise RoutingProviderError("Outside pilot", code="OUTSIDE_PILOT")
        return RouteEstimate(distance_m=500, duration_min=2, duration_sec=120, provider="goong_directions_v2", network_version="hcmc-topo")

    monkeypatch.setattr(RoutingService, "get_route", topo_router)

    # 1. One-way / river / dead-end unreachable -> NO_ROUTE with null metrics & geometry
    unreach = resolve_route(
        RouteRequest(
            origin=RouteEndpoint(latitude=10.7799, longitude=106.6999),
            destination=RouteEndpoint(latitude=10.7799, longitude=106.7100),
            mode="car",
            departure_at="2026-12-19T09:00:00+07:00",
        ),
        db_session,
    )
    assert unreach.status == "unreachable" and unreach.reason_code == "NO_ROUTE"
    assert unreach.distance_m is None and unreach.duration_sec is None and unreach.geometry is None

    # 2. Outside pilot bounds -> OUTSIDE_PILOT
    outside = resolve_route(
        RouteRequest(
            origin=RouteEndpoint(latitude=10.7799, longitude=106.6999),
            destination=RouteEndpoint(latitude=11.05, longitude=106.71),
            mode="car",
            departure_at="2026-12-19T09:00:00+07:00",
        ),
        db_session,
    )
    assert outside.status == "unavailable" and outside.reason_code == "OUTSIDE_PILOT"

    # 3. Closed gate -> ENTRANCE_UNAVAILABLE
    poi = POI(
        name="Closed Gate POI",
        description="Gate test",
        district="Quận 1",
        latitude=10.7799,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7799)", srid=4326),
        category="culture",
        address="1 St",
        verification_status="verified",
    )
    db_session.add(poi)
    db_session.flush()
    gate = POIEntrance(
        poi_id=poi.id,
        label="Locked Gate",
        access_type="main",
        latitude=10.7799,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7799)", srid=4326),
        active=False,
    )
    db_session.add(gate)
    db_session.commit()
    closed = resolve_route(
        RouteRequest(
            origin=RouteEndpoint(entrance_id=gate.id),
            destination=RouteEndpoint(latitude=10.7725, longitude=106.6980),
            mode="car",
            departure_at="2026-12-19T09:00:00+07:00",
        ),
        db_session,
    )
    assert closed.status == "unavailable" and closed.reason_code == "ENTRANCE_UNAVAILABLE"


def test_m2_26_and_m2_30_api_auth_validation_and_cross_module_matrix(client, db_session):
    traveler = bearer_for(make_user(db_session, "traveler"))
    # Unauthenticated calls blocked with 401
    assert client.post("/api/routing/matrix", json={}).status_code == 401
    assert client.post("/api/routing/corridor/search", json={}).status_code == 401
    assert client.get("/api/routing/gps-dataset/manifest").status_code == 401

    # Invalid coordinates rejected with 422 and request_id echoed
    bad = client.post(
        "/api/routing/route/detailed",
        json={
            "origin": {"latitude": 999, "longitude": 106.7},
            "destination": {"latitude": 10.77, "longitude": 106.7},
            "mode": "motorcycle",
            "departure_at": "2026-12-19T09:00:00+07:00",
        },
        headers={**traveler, "X-Request-ID": "m2-26-req-1"},
    )
    assert bad.status_code == 422
    assert bad.headers["X-Request-ID"] == "m2-26-req-1"

    # Matrix returns exact shape and units for M5
    mat = client.post(
        "/api/routing/matrix",
        json={
            "origins": [{"id": "A", "latitude": 10.7799, "longitude": 106.6999}],
            "destinations": [
                {"id": "A", "latitude": 10.7799, "longitude": 106.6999},
                {"id": "B", "latitude": 10.7725, "longitude": 106.6980},
            ],
            "mode": "motorcycle",
            "departure_at": "2026-12-19T09:00:00+07:00",
        },
        headers=traveler,
    )
    assert mat.status_code == 200
    body = mat.json()
    assert len(body["cells"]) == 2
    assert body["cells"][0]["origin_id"] == "A" and body["cells"][0]["destination_id"] == "A"
    assert body["cells"][1]["origin_id"] == "A" and body["cells"][1]["destination_id"] == "B"


def test_m2_29_privacy_gps_redaction_and_trip_hash_validation(client, db_session, caplog):
    sanitized = sanitize_log_payload({"latitude": 10.7799, "longitude": 106.6999, "api_key": "secret"})
    assert sanitized["latitude"] == "[REDACTED_GPS]"
    assert sanitized["longitude"] == "[REDACTED_GPS]"
    assert sanitized["api_key"] == "[REDACTED]"

    masked_text = redact_sensitive_text('{"lat": 10.7799, "lon": 106.6999}')
    assert "10.7799" not in masked_text and "106.6999" not in masked_text

    traveler = bearer_for(make_user(db_session, "traveler"))
    caplog.set_level(logging.INFO)
    bad_hash = client.delete("/api/routing/gps-dataset/records/INVALID_PATH!", headers=traveler)
    assert bad_hash.status_code == 422
