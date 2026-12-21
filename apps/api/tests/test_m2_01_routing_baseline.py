"""M2-01 records legacy behavior. Every Directions request is intercepted locally."""

import json
from itertools import pairwise
from pathlib import Path

import httpx
import pytest

from app.adapters.routing import goong
from app.adapters.routing.provider import NoRouteFound, RoutingProviderError
from app.core.config import settings
from app.db.spatial import geodesic_distance_meters
from tests.helpers import bearer_for, make_user

ARTIFACTS = Path(__file__).resolve().parents[3] / "docs" / "baselines" / "artifacts"
A = (10.7799, 106.6999)
B = (10.7725, 106.698)
ROAD = "/api/routing/road"


def request_body(mode, start=A, end=B):
    return {
        "origin": {"lat": start[0], "lon": start[1]},
        "destination": {"lat": end[0], "lon": end[1]},
        "mode": mode,
    }


@pytest.fixture
def upstream(monkeypatch):
    goong._quota_window.cache_clear()
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "goong_api_key", "offline-fixture")
    monkeypatch.setattr(settings, "goong_api_base_url", "https://routing.invalid")
    calls = []

    def intercept(result):
        def get(url, *, params, timeout):
            calls.append((url, params, timeout))
            if isinstance(result, Exception):
                raise result
            status, body = result
            return httpx.Response(status, json=body, request=httpx.Request("GET", url))

        monkeypatch.setattr(goong.httpx, "get", get)
        return calls

    intercept(AssertionError("Unexpected Directions call"))
    return intercept


def directions(distance, seconds, points):
    leg = {"distance": {"value": distance}, "duration": {"value": seconds}}
    return {"routes": [{"legs": [leg], "overview_polyline": {"points": points}}]}


@pytest.mark.parametrize(
    ("case", "mode", "vehicle", "meters", "minutes", "vertices"),
    [("hcmc", "motorcycle", "bike", 1437, 7, 39), ("goong-example", "car", "car", 2828, 9, 43)],
)
def test_replay_legacy_geometry(client, db_session, upstream, case, mode, vehicle, meters, minutes, vertices):
    feature = json.loads((ARTIFACTS / f"m2-01-{case}.geojson").read_text(encoding="utf-8"))
    props = feature["properties"]
    coords = feature["geometry"]["coordinates"]
    assert feature["geometry"]["type"] == "LineString"
    assert (props["mode"], props["vehicle"]) == (mode, vehicle)
    assert len(coords) == props["vertex_count"] == vertices
    if case == "hcmc":
        assert props["provider_duration_s"] is None
        # The archived ETA is rounded. Use the upper bound for replay only.
        seconds = minutes * 60
        start, end = props["poi_origin_lat_lon"], props["poi_destination_lat_lon"]
    else:
        seconds = props["provider_duration_s"]
        assert seconds == 502
        start, end = coords[0][::-1], coords[-1][::-1]

    calls = upstream((200, directions(props["distance_m"], seconds, props["polyline_e5"])))
    headers = bearer_for(make_user(db_session, "traveler"))
    result = client.post(ROAD, json=request_body(mode, start, end), headers=headers)
    assert result.status_code == 200, result.text
    assert len(calls) == 1
    url, params, timeout = calls[0]
    assert url == "https://routing.invalid/v2/direction"
    assert params["vehicle"] == vehicle and params["alternatives"] == "false"
    assert params["origin"] == f"{start[0]},{start[1]}"
    assert params["destination"] == f"{end[0]},{end[1]}"
    assert timeout == settings.goong_timeout_seconds
    route = result.json()
    assert route["provider"] == props["provider"] == "goong_directions_v2"
    assert route["mode"] == mode and route["is_realtime"] is False
    assert route["distance_m"] == props["distance_m"] == meters
    assert route["duration_min"] == props["duration_min"] == minutes
    assert route["coordinates"] == coords
    # An independent length check for these two fixed polylines only.
    path = [(lat, lon) for lon, lat in coords]
    length = sum(geodesic_distance_meters(*a, *b) for a, b in pairwise(path))
    assert length == pytest.approx(meters, abs=1)
    if case == "hcmc":
        assert geodesic_distance_meters(*start, *path[0]) == pytest.approx(45.26, abs=0.02)
        assert geodesic_distance_meters(*end, *path[-1]) == pytest.approx(56.09, abs=0.02)


def test_public_modes_and_rejections_do_not_spend_quota(client, db_session, upstream):
    calls = upstream(AssertionError("Mode validation must precede HTTP"))
    capabilities = client.get("/api/routing/capabilities").json()
    assert capabilities["provider"] == "goong"
    assert set(capabilities["supported_modes"]) == {"car", "motorcycle"}
    assert capabilities["eta_is_realtime"] is False
    headers = bearer_for(make_user(db_session, "traveler"))
    for mode in ("walking", "bike", "bicycling", "transit", "driving"):
        assert client.post(ROAD, json=request_body(mode), headers=headers).status_code == 422
    assert calls == []


def test_directed_cache_alias_and_identical_points(upstream):
    calls = upstream((200, directions(100, 61, "")))
    provider = goong.GoongDirectionsProvider("offline-fixture", eta_ttl_seconds=1)
    same = provider.get_route(A, A, "car")
    assert (same.distance_m, same.duration_min, len(same.geometry)) == (0, 0, 1)
    assert calls == []
    first = provider.get_route(A, B, "driving")
    assert (first.valid_until - first.calculated_at).total_seconds() == 30
    assert provider.get_route(A, B, "car") == first
    provider.get_route(B, A, "car")
    provider.get_route(A, B, "motorcycle")
    assert [params["vehicle"] for _, params, _ in calls] == ["car", "car", "bike"]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ((429, {"error": {"code": "OVER_RATE_LIMIT"}}), RoutingProviderError),
        ((403, {"error": {"code": "DENIED"}}), RoutingProviderError),
        ((200, {"status": "OVER_QUERY_LIMIT"}), RoutingProviderError),
        ((200, {"status": "ZERO_RESULTS"}), NoRouteFound),
        ((200, {"routes": []}), NoRouteFound),
        ((200, directions(-1, 10, "")), RoutingProviderError),
        (httpx.ReadTimeout("offline timeout"), RoutingProviderError),
    ],
)
def test_provider_errors_and_legacy_road_status(client, db_session, upstream, reply, expected):
    calls = upstream(reply)
    with pytest.raises(expected) as exc:
        goong.GoongDirectionsProvider("offline-fixture").get_route(A, B, "car")
    assert type(exc.value) is expected
    headers = bearer_for(make_user(db_session, "traveler"))
    result = client.post(ROAD, json=request_body("car"), headers=headers)
    assert result.status_code == 503
    assert "coordinates" not in result.json() and "offline-fixture" not in result.text
    assert len(calls) == 2  # The direct adapter and test API use different base URLs, with no retries.
    if exc.value.code == "ROUTING_QUOTA_EXCEEDED":
        assert int(result.headers["Retry-After"]) > 0


def test_bad_polyline_keeps_eta_but_road_refuses_to_draw(client, db_session, upstream):
    upstream((200, directions(100, 61, "_")))
    estimate = goong.GoongDirectionsProvider("offline-fixture").get_route(A, B, "car")
    assert estimate.geometry is None and estimate.duration_min == 2
    headers = bearer_for(make_user(db_session, "traveler"))
    assert client.post(ROAD, json=request_body("car"), headers=headers).status_code == 503
