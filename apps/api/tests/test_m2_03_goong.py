"""Offline contract tests for the real HTTPX request path and the public M2 errors."""

import logging
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest
from cryptography.fernet import Fernet

from app.adapters.routing import goong
from app.adapters.routing.goong import GoongDirectionsProvider, GoongGeocodingProvider
from app.adapters.routing.provider import RoutingConfigurationError, RoutingProviderError
from app.core.config import settings
from app.services import bot_service as bot_module
from tests.helpers import bearer_for, make_user, sign_in

KEY = "fake-secret-m2-03"
BASE = "https://routing.invalid"
A, B = (10.7799, 106.6999), (10.7725, 106.698)
BODY = {
    "origin": {"latitude": A[0], "longitude": A[1]},
    "destination": {"latitude": B[0], "longitude": B[1]},
    "mode": "motorcycle",
    "departure_at": "2026-12-17T08:00:00+07:00",
}
URL = "/api/routing/route"
LEG = {"distance": {"value": 1437}, "duration": {"value": 361}}
OK = {"status": "OK", "routes": [{"legs": [LEG], "overview_polyline": {"points": "??AA"}}]}


@pytest.fixture(autouse=True)
def http(monkeypatch):
    requests, replies = [], []
    monkeypatch.setattr(settings, "goong_api_key", KEY)
    monkeypatch.setattr(settings, "goong_api_base_url", BASE)
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "geocoding_provider", "goong")
    goong._quota_window.cache_clear()

    def intercept(self, request):
        requests.append(request)
        assert replies, "Unexpected external request or retry"
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    # Run HTTPX URL construction, timeout propagation and logging, with no network.
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", intercept)
    yield requests, replies
    goong._quota_window.cache_clear()


@pytest.fixture
def traveler(db_session):
    return bearer_for(make_user(db_session, "traveler"))


@pytest.mark.parametrize(("mode", "vehicle"), [("motorcycle", "bike"), ("car", "car"), ("driving", "car")])
def test_http_contract_and_credit(http, mode, vehicle, caplog):
    requests, replies = http
    replies.append(httpx.Response(200, json=OK))
    caplog.set_level(logging.INFO, logger="httpx")
    provider = GoongDirectionsProvider("  " + KEY + "  ", timeout_seconds=2.5)
    result = provider.get_route(A, B, mode)
    assert result == provider.get_route(A, B, mode)
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "GET" and request.url.path == "/v2/direction"
    assert request.url.params["api_key"] == KEY and request.url.params["vehicle"] == vehicle
    assert request.extensions["timeout"]["read"] == 2.5
    assert (result.distance_m, result.duration_sec, result.duration_min) == (1437, 361, 7)
    assert result.attribution == "Goong Directions" and result.source_uri == goong.GOONG_DIRECTIONS_DOCS
    assert not result.is_realtime and KEY not in repr(result)
    assert KEY not in caplog.text and "api_key=" not in caplog.text


@pytest.mark.parametrize(
    "options",
    [
        {"api_key": "   "},
        {"api_key": KEY, "timeout_seconds": 0},
        {"api_key": KEY, "timeout_seconds": float("nan")},
        {"api_key": KEY, "base_url": "http://routing.invalid"},
        {"api_key": KEY, "base_url": "https://routing.invalid/?api_key=bad"},
        {"api_key": KEY, "base_url": "https://user:pw@routing.invalid"},
    ],
)
def test_invalid_configuration_never_sends_request(http, options):
    with pytest.raises(RoutingConfigurationError):
        GoongDirectionsProvider(**options).get_route(A, B, "car")
    assert not http[0]


@pytest.mark.parametrize(
    ("status", "payload", "expected"),
    [
        (400, {"error": {"message": KEY}}, "ROUTING_INVALID_REQUEST"),
        (401, None, "ROUTING_ACCESS_DENIED"),
        (403, {"error": {"code": "API_KEY_INVALID", "message": KEY}}, "ROUTING_ACCESS_DENIED"),
        (429, None, "ROUTING_QUOTA_EXCEEDED"),
        (503, None, "ROUTING_PROVIDER_ERROR"),
        (504, {}, "ROUTING_TIMEOUT"),
        (200, {"status": "OVER_QUERY_LIMIT"}, "ROUTING_QUOTA_EXCEEDED"),
        (200, {"error": {"code": "OVER_RATE_LIMIT", "message": KEY}}, "ROUTING_QUOTA_EXCEEDED"),
        (200, {"status": "REQUEST_DENIED"}, "ROUTING_ACCESS_DENIED"),
        (200, {"status": KEY}, "ROUTING_PROVIDER_ERROR"),
        (200, {"error": {"message": KEY}}, "ROUTING_PROVIDER_ERROR"),
        (200, None, "ROUTING_INVALID_RESPONSE"),
        (200, [], "ROUTING_INVALID_RESPONSE"),
        (200, {}, "ROUTING_INVALID_RESPONSE"),
        (200, {"routes": [{}]}, "ROUTING_INVALID_RESPONSE"),
        (200, {"routes": [{"legs": [dict(LEG, duration={"value": True})]}]}, "ROUTING_INVALID_RESPONSE"),
    ],
)
def test_safe_error_codes(client, traveler, http, status, payload, expected, caplog):
    requests, replies = http
    caplog.set_level(logging.INFO, logger="httpx")
    replies.append(httpx.Response(status, json=payload) if payload is not None else httpx.Response(status, text=KEY))
    response = client.post(URL, json=BODY, headers=traveler)
    assert response.status_code == 200 and len(requests) == 1
    item = response.json()
    assert item["reason_code"] == expected and item["status"] == "unavailable"
    assert item["geometry"] is item["distance_m"] is item["duration_sec"] is None
    assert item["attribution"] is item["source_uri"] is None
    assert (item["retry_after_sec"] == 60) == (expected == "ROUTING_QUOTA_EXCEEDED")
    assert KEY not in response.text and KEY not in caplog.text


def test_explicit_limit_pauses_same_key_across_clients_and_then_recovers(client, traveler, http, monkeypatch):
    requests, replies = http
    clock = [10.0]
    monkeypatch.setattr(goong, "monotonic", lambda: clock[0])
    replies.extend(
        [
            httpx.Response(429, headers={"Retry-After": "17"}),
            httpx.Response(200, json=OK),
            httpx.Response(200, json=OK),
            httpx.Response(200, json=OK),
        ]
    )
    first = client.post(URL, json=BODY, headers=traveler).json()
    assert first["retry_after_sec"] == 17
    clock[0] += 5
    second = client.get("/api/geocoding/forward", params={"address": "Test address"})
    assert second.status_code == 503 and second.headers["Retry-After"] == "12"
    assert second.json()["error"]["code"] == "GEOCODING_QUOTA_EXCEEDED"
    assert len(requests) == 1
    GoongDirectionsProvider("other-key", BASE).get_route(A, B, "car")
    GoongDirectionsProvider(KEY, "https://different.invalid").get_route(A, B, "car")
    clock[0] += 12
    last = client.post(URL, json=BODY, headers=traveler).json()
    assert len(requests) == 4 and last["status"] == "ok"
    assert last["attribution"] == "Goong Directions" and last["source_uri"] == goong.GOONG_DIRECTIONS_DOCS
    assert last["retry_after_sec"] is None and KEY not in str(last)


def test_retry_after_http_date_and_invalid_headers():
    date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=45), usegmt=True)
    assert 40 <= goong._retry_seconds(date) <= 45
    assert goong._retry_seconds("bad-header") == 60


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ConnectTimeout(KEY), "ROUTING_TIMEOUT"),
        (httpx.ReadTimeout(KEY), "ROUTING_TIMEOUT"),
        (httpx.ConnectError(KEY), "ROUTING_PROVIDER_ERROR"),
    ],
)
def test_transport_failure_never_retries_or_caches_an_error(http, failure, expected):
    requests, replies = http
    replies.extend([failure, httpx.Response(200, json=OK)])
    provider = GoongDirectionsProvider(KEY)
    with pytest.raises(RoutingProviderError) as exc:
        provider.get_route(A, B, "car")
    assert exc.value.code == expected and KEY not in str(exc.value)
    assert len(requests) == 1
    assert provider.get_route(A, B, "car").duration_sec == 361 and len(requests) == 2


def test_empty_key_makes_capabilities_and_route_consistent(client, traveler, http, monkeypatch):
    monkeypatch.setattr(settings, "goong_api_key", "  ")
    info = client.get("/api/routing/capabilities").json()
    assert not info["configured"] and not info["geocoding_configured"]
    response = client.post(URL, json=BODY, headers=traveler)
    assert response.json()["reason_code"] == "ROUTING_NOT_CONFIGURED"
    assert not http[0]


def test_geocode_cache_respects_limit_and_zero_results(http):
    requests, replies = http
    point = {"geometry": {"location": {"lat": A[0], "lng": A[1]}}, "formatted_address": "Test"}
    replies.extend(
        [
            httpx.Response(200, json={"results": [point, point]}),
            httpx.Response(200, json={"results": [point, point]}),
            httpx.Response(200, json={"status": "ZERO_RESULTS"}),
        ]
    )
    provider = GoongGeocodingProvider(KEY)
    assert len(provider.forward("Test", limit=1).results) == 1
    assert len(provider.forward("test", limit=2).results) == 2
    assert not provider.forward("Empty").results and len(requests) == 3


def test_admin_settings_and_connection_errors_never_echo_keys(client, db_session, monkeypatch, http, tmp_path):
    sign_in(client, make_user(db_session, "admin"))
    monkeypatch.setattr(bot_module, "STORE_FILE", tmp_path / "bot.json")
    request = client.post("/api/admin/system/settings", json={"planner_max_stops": 4})
    assert request.status_code == 200
    assert request.json()["settings"]["goong_api_key_configured"]
    assert KEY not in request.text and KEY not in bot_module.STORE_FILE.read_text(encoding="utf-8")
    for url in ("/api/admin/system/test-maps", "/api/admin/integrations/routing/test"):
        http[1].append(httpx.Response(403, json={"error": {"code": "API_KEY_INVALID", "message": KEY}}))
        response = client.post(url, json={})
        assert response.status_code == 200 and not response.json()["ok"]
        assert KEY not in response.text
    assert len(http[0]) == 2


def test_geocoding_rejects_credential_echo_in_success_body(client, http):
    payload = {
        "results": [{"geometry": {"location": {"lat": 10.77, "lng": 106.7}}, "formatted_address": "response " + KEY}]
    }
    http[1].append(httpx.Response(200, json=payload))
    response = client.get("/api/geocoding/forward", params={"address": "Test address"})
    assert response.status_code == 502 and response.json()["error"]["code"] == "GEOCODING_INVALID_RESPONSE"
    assert KEY not in response.text


def test_quota_blocks_only_uncached_legs_and_does_not_forge_geometry(http):
    requests, replies = http
    replies.extend([httpx.Response(200, json=OK), httpx.Response(429)])
    provider = GoongDirectionsProvider(KEY)
    cached = provider.get_route(A, B, "car")
    with pytest.raises(RoutingProviderError) as exc:
        provider.get_route(B, A, "car")
    assert exc.value.code == "ROUTING_QUOTA_EXCEEDED"
    assert provider.get_route(A, B, "car") == cached
    with pytest.raises(RoutingProviderError) as blocked:
        provider.get_route(A, B, "motorcycle")
    assert blocked.value.retry_after_sec and len(requests) == 2


def test_out_of_bounds_polyline_keeps_eta_only(http):
    # First latitude decodes to 100 degrees.
    http[1].append(httpx.Response(200, json={"routes": [{"legs": [LEG], "overview_polyline": {"points": "_gjaR?AA"}}]}))
    result = GoongDirectionsProvider(KEY).get_route(A, B, "car")
    assert result.geometry is None and result.duration_sec == 361


def test_encrypted_key_used_only_on_outbound_requests(client, db_session, monkeypatch, http, tmp_path):
    user = make_user(db_session, "admin")
    sign_in(client, user)
    monkeypatch.setattr(bot_module, "STORE_FILE", tmp_path / "legacy.json")
    monkeypatch.setattr(settings, "goong_api_key", None)
    monkeypatch.setattr(settings, "integration_secrets_key", Fernet.generate_key().decode())
    url = "/api/admin/integrations/routing"
    for bad_url in ("http://routing.invalid", "https://routing.invalid?api_key=bad"):
        invalid = client.put(url, json={"values": {"goong_api_base_url": bad_url}})
        assert invalid.status_code == 422
    saved = client.put(url, json={"values": {"goong_api_key": KEY}})
    assert saved.status_code == 200 and KEY not in saved.text
    info = client.get("/api/admin/system/settings")
    assert info.json()["goong_api_key_configured"] and KEY not in info.text
    http[1].append(httpx.Response(200, json={"results": []}))
    geocoded = client.get("/api/geocoding/forward", params={"address": "Test address"})
    assert geocoded.status_code == 200 and KEY not in geocoded.text
    assert http[0][0].url.params["api_key"] == KEY


def test_quota_pause_is_not_rounded_up_by_float_error(monkeypatch):
    from app.adapters.routing import goong
    for now in (0.1 * n for n in range(1, 5000)):
        monkeypatch.setattr(goong, "monotonic", lambda now=now: now)
        assert goong._QuotaWindow().remaining(60) == 60
