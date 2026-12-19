"""Walking on the HCMC pilot. Set M2_TEST_VALHALLA_URL to replay against the local container."""

import hashlib
import json
import os
from pathlib import Path

import httpx
import pytest
from geoalchemy2.elements import WKTElement

from app.adapters.routing.goong import GoongDirectionsProvider
from app.adapters.routing.provider import RoutingProviderError, UnsupportedTravelMode
from app.adapters.routing.valhalla import CREDIT, LICENSE_URL, SOURCE, ValhallaWalkingProvider
from app.core.config import settings
from app.models.entities import Itinerary, POIEntrance
from app.schemas.planner import PlanRequest
from app.schemas.routing import RouteRequest
from app.services.planner_service import PlannerService
from app.services.routing_service import RoutingService, resolve_route, routing_reason
from tests.conftest import add_slot
from tests.helpers import bearer_for, make_user

ROOT = Path(__file__).resolve().parents[3]
FEATURES = json.loads((ROOT / "docs/baselines/artifacts/m2-04-walking.geojson").read_text(encoding="utf-8"))["features"]
URL = "/api/routing/route"
CAPS = "/api/routing/capabilities"
LIVE = os.getenv("M2_TEST_VALHALLA_URL")
VERSION = FEATURES[0]["properties"]["network_version"]


def request_for(feature):
    props = feature["properties"]
    return {
        **{key: {"latitude": props[key][1], "longitude": props[key][0]} for key in ("origin", "destination")},
        "departure_at": "2030-10-01T06:30:00+07:00",
        "mode": "walking",
        "network_version": props["network_version"],
    }


@pytest.fixture
def walking(monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "goong_api_key", None)
    monkeypatch.setattr(settings, "valhalla_base_url", "http://walking.invalid/")

    def reject(*args, **kwargs):
        pytest.fail("Walking must never send coordinates to Goong")

    monkeypatch.setattr(GoongDirectionsProvider, "_request_json", reject)


def test_pilot_extract_and_attribution():
    folder = ROOT / "deploy/valhalla"
    source = json.loads((folder / "source.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((folder / "pilot.osm.pbf").read_bytes()).hexdigest() == source["extract_sha256"]
    assert source["attribution"] in CREDIT and source["license_url"] == LICENSE_URL
    assert source["osm_timestamp"][:10] in VERSION
    assert {f["properties"]["network_version"] for f in FEATURES} == {VERSION}


def test_walking_capabilities_require_a_working_graph(client, walking, monkeypatch):
    data = {"has_tiles": True, "costing": "pedestrian", "network_version": VERSION}

    def status(method, url, **kwargs):
        assert method == "GET" and url == "http://walking.invalid/status"
        assert kwargs["timeout"] <= 1.5 and not kwargs["trust_env"]
        return httpx.Response(200, json=data)

    monkeypatch.setattr(httpx, "request", status)
    caps = client.get(CAPS).json()
    assert caps["provider"] == "valhalla" and caps["configured"] and not caps["geocoding_configured"]
    assert caps["supported_modes"] == ["walking"] and caps["walking_network_version"] == VERSION
    monkeypatch.setattr(settings, "goong_api_key", "offline")
    assert client.get(CAPS).json()["supported_modes"] == ["motorcycle", "car", "walking"]
    data["has_tiles"] = False
    assert "walking" not in client.get(CAPS).json()["supported_modes"]
    monkeypatch.setattr(httpx, "request", lambda *a, **kw: httpx.Response(503))
    assert client.get(CAPS).json()["walking_network_version"] is None


def test_pedestrian_units_axis_order_and_planner_snapshot(walking, monkeypatch):
    bridge = next(f for f in FEATURES if f["id"] == "river")
    body = request_for(bridge)
    request = RouteRequest(**body)

    def route(method, url, **kwargs):
        assert method == "POST" and url == "http://walking.invalid/route"
        assert kwargs["json"] == {
            "costing": "pedestrian",
            "locations": [{"lat": body[k]["latitude"], "lon": body[k]["longitude"]} for k in ("origin", "destination")],
        }
        return httpx.Response(
            200,
            json={
                "network_version": VERSION,
                "trip": {
                    "status": 0,
                    "units": "kilometers",
                    "legs": [{"shape": bridge["geometry"]}],
                    "summary": {"time": 594.72, "length": 0.826},
                },
            },
        )

    monkeypatch.setattr(httpx, "request", route)
    service = RoutingService()
    start, end = (tuple(reversed(bridge["properties"][k])) for k in ("origin", "destination"))
    estimate = service.get_route(start, end, "walking")
    leg = service.planner_leg(estimate, "walking", request.departure_at, start, end)
    assert leg["provider"] == SOURCE and routing_reason(leg["provider"]) == "VALHALLA_ROUTING"
    assert leg["network_version"] == VERSION and leg["distance_m"] == 826
    assert leg["duration_sec"] == 595 and leg["duration_min"] == 10
    assert leg["geometry"][0] == (10.788806, 106.716736)
    assert not leg["is_realtime"] and not leg["departure_applied"]
    assert (
        resolve_route(request.model_copy(update={"network_version": "old"}), None).reason_code
        == "NETWORK_VERSION_UNAVAILABLE"
    )
    with pytest.raises(UnsupportedTravelMode):
        ValhallaWalkingProvider("http://walking.invalid").get_route(start, end, "car")


@pytest.mark.parametrize("code", [170, 171, 442, "OUTSIDE_PILOT", 500])
def test_missing_connection_is_distinct_from_unavailable(walking, monkeypatch, code):
    def fail(*args, **kwargs):
        return httpx.Response(500 if code == 500 else 400, json={"network_version": VERSION, "error_code": code})

    monkeypatch.setattr(httpx, "request", fail)
    request = RouteRequest(**request_for(FEATURES[0]))
    result = resolve_route(request, None)
    if code in (170, 171, 442):
        assert result.status == "unreachable" and result.reason_code == "NO_ROUTE" and result.network_version == VERSION
        old = request.model_copy(update={"network_version": "old"})
        assert resolve_route(old, None).reason_code == "NETWORK_VERSION_UNAVAILABLE"
    else:
        assert result.status == "unavailable"
        assert result.reason_code == ("OUTSIDE_PILOT" if code == "OUTSIDE_PILOT" else "ROUTING_PROVIDER_ERROR")
    assert result.distance_m is result.duration_sec is result.geometry is None


def test_timed_out_service_hides_walking_and_never_fabricates_a_route(walking, monkeypatch):
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("private upstream message")

    monkeypatch.setattr(httpx, "request", timeout)
    assert RoutingService().walking.ready_version() is None
    result = resolve_route(RouteRequest(**request_for(FEATURES[0])), None)
    assert result.reason_code == "ROUTING_TIMEOUT" and result.status == "unavailable"
    assert result.geometry is result.distance_m is result.duration_sec is None
    assert "private" not in result.model_dump_json()


@pytest.mark.parametrize(
    "change",
    [
        {"units": "miles"},
        {"legs": []},
        {"summary": {"length": -1, "time": 10}},
        {"legs": [{"shape": {"type": "LineString", "coordinates": [[1, 1], [2, 106]]}}]},
    ],
)
def test_reject_invalid_walking_response(monkeypatch, change):
    trip = {
        "units": "kilometers",
        "status": 0,
        "summary": {"length": 1, "time": 720},
        "legs": [{"shape": FEATURES[0]["geometry"]}],
        **change,
    }
    provider = ValhallaWalkingProvider("http://walking.invalid")
    monkeypatch.setattr(provider, "_request", lambda *a: {"network_version": VERSION, "trip": trip})
    with pytest.raises(RoutingProviderError) as error:
        provider.get_route((10.78, 106.7), (10.77, 106.7), "walking")
    assert error.value.code == "ROUTING_INVALID_RESPONSE"


@pytest.mark.skipif(not LIVE, reason="Run with M2_TEST_VALHALLA_URL set to the pilot container")
def test_pilot_routes_and_disconnected_entrance(client, db_session, sample_experience, walking, monkeypatch):
    monkeypatch.setattr(settings, "valhalla_base_url", LIVE)
    headers = bearer_for(make_user(db_session, "traveler"))
    assert client.get(CAPS).json()["walking_network_version"] == VERSION
    source = json.loads((ROOT / "deploy/valhalla/source.json").read_text(encoding="utf-8"))
    with httpx.Client(base_url=LIVE, trust_env=False) as service:
        status = service.get("/status").raise_for_status().json()
        for key in ("osm_timestamp", "bbox", "attribution"):
            assert status[key] == source[key]
        locations = [{"lat": 10.7799, "lon": 106.6999}, {"lat": 10.7725, "lon": 106.698}]
        assert service.post("/route", json={"costing": "auto", "locations": locations}).status_code == 422
        too_far = service.post("/route", json={"costing": "pedestrian", "locations": locations})
        assert too_far.status_code == 400 and too_far.json()["error_code"] == 171
    for feature in FEATURES:
        props = feature["properties"]
        body = request_for(feature)
        if feature["id"] == "gate":
            lon, lat = props["destination"]
            gate = POIEntrance(
                id="gate-1771088765",
                poi_id=sample_experience.poi.id,
                label="OSM gate",
                latitude=lat,
                longitude=lon,
                geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
            )
            db_session.add(gate)
            db_session.commit()
            body["destination"] = {"entrance_id": gate.id}
        response = client.post(URL, json=body, headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        for key in ("status", "mode", "distance_m", "duration_sec", "network_version"):
            assert data[key] == props[key], (feature["id"], key, data)
        if feature["id"] == "gate":
            assert data["reason_code"] == "NO_ROUTE" and data["geometry"] is None
            assert data["destination"]["entrance_id"] == gate.id
        else:
            assert data["source"] == SOURCE and data["attribution"] == CREDIT and data["source_uri"] == LICENSE_URL
            assert data["geometry"] == feature["geometry"]
            assert not data["is_realtime"] and not data["departure_applied"]
    outside = dict(request_for(FEATURES[0]), destination={"latitude": 11.01, "longitude": 106.71})
    assert client.post(URL, json=outside, headers=headers).json()["reason_code"] == "OUTSIDE_PILOT"


@pytest.mark.skipif(not LIVE, reason="Run with M2_TEST_VALHALLA_URL set to the pilot container")
def test_pilot_round_trip_in_planner(db_session, sample_experience, walking, monkeypatch):
    monkeypatch.setattr(settings, "valhalla_base_url", LIVE)
    monkeypatch.setattr("app.services.planner_service.daily_forecast", lambda *args: None)
    sample_experience.poi.latitude = 10.772
    sample_experience.poi.longitude = 106.698
    sample_experience.poi.geom = WKTElement("POINT(106.698 10.772)", srid=4326)
    add_slot(db_session, sample_experience)
    request = PlanRequest(
        start_at="2030-10-01T08:00:00+07:00",
        end_at="2030-10-01T16:00:00+07:00",
        group_size=2,
        budget_vnd=1_000_000,
        transport_mode="walking",
        origin_latitude=10.7799,
        origin_longitude=106.6999,
        destination_latitude=10.7799,
        destination_longitude=106.6999,
    )
    plan = PlannerService(db_session).plan(request)
    assert len(plan["routes"]) == 2
    assert plan["routes"][0]["distance_m"] == 1158 and plan["routes"][0]["duration_sec"] == 840
    for leg in plan["routes"]:
        assert leg["provider"] == SOURCE and leg["network_version"] == VERSION
        assert leg["mode"] == "walking" and len(leg["geometry"]) > 2
    reasons = plan["explanation"]["reason_codes"]
    assert "VALHALLA_ROUTING" in reasons and "GOONG_ROUTING" not in reasons
    snapshot = db_session.get(Itinerary, plan["itinerary_id"]).constraints["route_snapshot"]
    assert [leg["network_version"] for leg in snapshot] == [VERSION, VERSION]
