"""Contract tests for M0-12: OpenAPI snapshot, headers, error envelope, compatibility routes, and M1-M5 fixtures."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[3]
OPENAPI_SNAPSHOT = REPO_ROOT / "docs" / "openapi.json"
CONTRACT_FIXTURES = REPO_ROOT / "docs" / "contracts" / "fixtures" / "m0_contracts.json"


def test_openapi_snapshot_matches_live_paths():
    assert OPENAPI_SNAPSHOT.is_file(), "docs/openapi.json snapshot must exist"
    snapshot = json.loads(OPENAPI_SNAPSHOT.read_text(encoding="utf-8"))
    live = app.openapi()
    assert live["info"]["title"] == "UrbanNexaAI API"
    assert snapshot["info"]["title"] == live["info"]["title"]
    assert live["paths"].keys() == snapshot["paths"].keys()
    for path, operations in live["paths"].items():
        assert operations.keys() == snapshot["paths"][path].keys(), path
        for method, operation in operations.items():
            documented = snapshot["paths"][path][method]
            for status, response in operation["responses"].items():
                expected = documented["responses"][status].get("content", {})
                assert response.get("content", {}).keys() == expected.keys(), (path, method, status)
    for schema in ("ChatReply", "M3ConciergeResponse", "Brief", "TurnIn", "SpeechIn"):
        assert live["components"]["schemas"][schema] == snapshot["components"]["schemas"][schema], schema


def test_trip_streams_are_documented_as_sse():
    for path in (
        "/api/assistant/messages",
        "/api/trips",
        "/api/trips/{trip_id}/plan",
        "/api/trips/{trip_id}/replan",
        "/api/trips/{trip_id}/group-reviews",
    ):
        response = app.openapi()["paths"][path]["post"]["responses"]["200"]
        assert set(response["content"]) == {"text/event-stream"}, path


def test_module_hubs_reference_live_endpoints():
    paths = app.openapi()["paths"]
    for source in ("web/src/pages/ModulesHubPage.tsx", "portal/src/pages/admin/AdminModuleHubPage.tsx"):
        page = (REPO_ROOT / "apps" / source).read_text(encoding="utf-8")
        examples = re.findall(r"'(?:(GET|POST|PUT|PATCH|DELETE) )?(/api/[^']+)'", page)
        assert examples, source
        for verb, path in examples:
            assert path in paths, (source, path)
            assert not verb or verb.lower() in paths[path], (source, verb, path)


def test_docs_site_endpoints_exist():
    source = (REPO_ROOT / "docs-site" / "src" / "data" / "api.ts").read_text(encoding="utf-8")
    endpoints = re.findall(r"method:\s*'([^']+)',\s*path:\s*'([^']+)'", source)
    assert endpoints, "No API entries found in the documentation"

    def normalize(path):
        return re.sub(r"\{[^}]+\}", "{}", path.rstrip("/"))

    live = {
        (method.upper(), normalize(path))
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }
    assert not {(method, normalize(path)) for method, path in endpoints} - live


def test_request_id_and_standard_error_envelope(client):
    ok = client.get("/health", headers={"X-Request-ID": "m0-contract-trace-1"})
    assert ok.status_code == 200
    assert ok.headers["X-Request-ID"] == "m0-contract-trace-1"

    not_found = client.get("/api/does-not-exist", headers={"X-Request-ID": "m0-contract-404"})
    assert not_found.status_code == 404
    assert not_found.headers["X-Request-ID"] == "m0-contract-404"
    err = not_found.json()["error"]
    assert {"code", "message", "details", "request_id"}.issubset(err.keys())
    assert err["request_id"] == "m0-contract-404"

    unauth = client.get("/api/bookings")
    assert unauth.status_code == 401
    assert "error" in unauth.json()
    assert "request_id" in unauth.json()["error"]

    bad_validation = client.post("/api/chat/message", json={})
    assert bad_validation.status_code in (401, 422)
    assert "error" in bad_validation.json()


def test_legacy_compatibility_endpoints_present_and_shaped(client):
    for path in (
        "/",
        "/health",
        "/ready",
        "/api/pois",
        "/api/experiences",
        "/api/models-3d/calibration",
        "/api/chat/status",
        "/api/payments/status",
    ):
        res = client.get(path)
        assert res.status_code == 200, f"{path} returned {res.status_code}"
        assert "X-Request-ID" in res.headers

    root = client.get("/").json()
    assert root["name"] == "UrbanNexaAI API"


def test_m0_m5_contract_fixtures_and_mock_dispatcher():
    fixtures = json.loads(CONTRACT_FIXTURES.read_text(encoding="utf-8"))
    for key in (
        "error_envelope",
        "m1_poi_slot",
        "m2_route_request",
        "m2_matrix_result",
        "m3_structured_trip_request",
        "m4_geoviz_registry",
        "m5_plan_preview",
    ):
        assert key in fixtures

    # Verify M2 units (meters and seconds) and unavailable state
    cells = fixtures["m2_matrix_result"]["cells"]
    assert cells[0]["distance_m"] > 0 and cells[0]["duration_s"] > 0 and cells[0]["status"] == "ok"
    assert cells[1]["status"] == "unavailable"

    # Verify mock dispatcher executes cleanly without DB
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import mock_api_server

    status, pois = mock_api_server.dispatch_mock_request("GET", "/api/pois")
    assert status == 200 and isinstance(pois, list) and pois[0]["h3_r9"]
    assert len(pois) >= 4

    s_ent, ents = mock_api_server.dispatch_mock_request("GET", "/api/pois/poi-buu-dien-trung-tam/entrances")
    assert s_ent == 200 and ents[0]["entrance_id"] == "ent-buu-dien-main-gate"

    s_mat, mat = mock_api_server.dispatch_mock_request("POST", "/api/routing/matrix")
    assert s_mat == 200 and mat["cells"][0]["distance_m"] == 620 and mat["cells"][0]["duration_s"] == 480

    s_plan, plan = mock_api_server.dispatch_mock_request("POST", "/api/itineraries/preview")
    assert s_plan == 200 and plan["stops"][1]["slot_id"] is None and plan["legs"][0]["id"] == "leg-1-buu-dien-to-dinh"

    s_chat, chat = mock_api_server.dispatch_mock_request("POST", "/api/chat/message", body={"message": "Saigon walk"})
    assert s_chat == 200 and chat["session_revision"] == 2 and chat["echo_prompt"] == "Saigon walk"

    s1, b1 = mock_api_server.dispatch_mock_request(
        "POST", "/api/bookings", body={"slot_id": "s1"}, idempotency_key="idem-1"
    )
    s2, b2 = mock_api_server.dispatch_mock_request(
        "POST", "/api/bookings", body={"slot_id": "s2"}, idempotency_key="idem-1"
    )
    assert s1 == 201 and s2 == 201 and b1 == b2
