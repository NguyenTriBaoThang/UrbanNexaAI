"""Single-leg API, shared M2 units, and compatibility with M0 and the planner."""

import json
from pathlib import Path

import pytest
from geoalchemy2.elements import WKTElement
from pydantic import ValidationError

from app.adapters.routing.goong import GoongDirectionsProvider
from app.adapters.routing.provider import RouteEstimate, RoutingProviderError
from app.core.config import settings
from app.models.entities import POIEntrance
from app.schemas.planner import RouteLeg
from app.schemas.routing import MatrixRequest, MatrixResult, RouteRequest, RouteResult
from app.services.routing_service import RoutingService, route_result
from scripts.export_routing_contract import artifacts
from tests.helpers import bearer_for, make_user

ROOT = Path(__file__).resolve().parents[3]
URL = "/api/routing/route"
ORIGIN = {"id": "a", "latitude": 10.7799, "longitude": 106.6999}
DESTINATION = {"id": "b", "latitude": 10.7725, "longitude": 106.698}
CONTEXT = {"departure_at": "2030-10-01T06:30:00+07:00", "mode": "motorcycle"}
BODY = {**CONTEXT, "origin": ORIGIN, "destination": DESTINATION}


@pytest.fixture
def traveler(db_session, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "goong")
    monkeypatch.setattr(settings, "goong_api_key", "offline")
    monkeypatch.setattr(settings, "goong_api_base_url", "https://routing.invalid")
    return bearer_for(make_user(db_session, "traveler"))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("This contract test must never use the network")

    monkeypatch.setattr(GoongDirectionsProvider, "_request_json", reject)


def test_artifacts_are_current():
    for path, content in artifacts().items():
        assert path.read_text(encoding="utf-8") == content, "Run python -m scripts.export_routing_contract"
    schema = json.loads((ROOT / "docs/openapi.json").read_text(encoding="utf-8"))
    assert "post" in schema["paths"][URL] and "post" in schema["paths"]["/api/routing/road"]
    assert "duration_sec" in schema["components"]["schemas"]["RouteResult"]["properties"]


def test_matrix_reads_frozen_m0_and_emits_seconds_without_rounded_minutes():
    old = json.loads((ROOT / "docs/contracts/fixtures/m0_contracts.json").read_text(encoding="utf-8"))
    request = MatrixRequest.model_validate(old["m2_route_request"])
    result = MatrixResult.model_validate(old["m2_matrix_result"])
    assert request.mode == result.mode == "walking"
    assert request.origins[0].id == result.cells[0].origin_id
    cell, absent = result.model_dump(mode="json")["cells"]
    assert cell["duration_sec"] == 480 and cell["distance_m"] == 620
    assert "duration_s" not in cell and "duration_min" not in cell
    assert absent["duration_sec"] is absent["distance_m"] is None


def test_matrix_ids_order_and_failed_cell_invariants():
    gate = {"id": "c", "entrance_id": "gate-1"}
    request = MatrixRequest(**CONTEXT, origins=[ORIGIN, gate], destinations=[gate, ORIGIN])
    assert [item.id for item in request.destinations] == ["c", "a"]
    for origins in ([], [ORIGIN, ORIGIN], [{"entrance_id": "gate-1"}]):
        with pytest.raises(ValidationError):
            MatrixRequest(**CONTEXT, origins=origins, destinations=[gate])
    cell = {"origin_id": "a", "destination_id": "b", "status": "ok", "distance_m": 5, "duration_sec": 2}
    reverse = dict(cell, origin_id="b", destination_id="a", distance_m=12)
    assert MatrixResult(**CONTEXT, network_version="v2", cells=[cell, reverse]).cells[1].distance_m == 12
    for cells in (
        [cell, cell],
        [dict(cell, status="unreachable")],
        [dict(cell, duration_sec=None)],
        [dict(cell, duration_sec=-1)],
        [dict(cell, duration_s=3)],
    ):
        with pytest.raises(ValidationError):
            MatrixResult(**CONTEXT, network_version="v2", cells=cells)


@pytest.mark.parametrize(
    "patch",
    [
        {"origin": {}},
        {"origin": {"id": "poi-only"}},
        {"origin": {"entrance_id": " "}},
        {"origin": {"latitude": 10}},
        {"origin": {"entrance_id": "gate-1", "latitude": 10}},
        {"destination": dict(DESTINATION, longitude=181)},
        {"origin": dict(ORIGIN, latitude=True)},
        {"mode": "bike"},
        {"departure_at": "2030-10-01T10:00:00"},
        {"departure_at": 1780200000},
        {"network_version": " "},
    ],
)
def test_invalid_request_does_not_contact_provider(client, traveler, patch):
    assert client.post(URL, json={**BODY, **patch}, headers=traveler).status_code == 422


def test_auth_and_disabled_module(client, traveler, monkeypatch):
    assert client.post(URL, json=BODY).status_code == 401
    monkeypatch.setattr(settings, "feature_m2_enabled", False)
    assert client.post(URL, json=BODY, headers=traveler).status_code == 503


def test_explicit_entrance_and_exact_seconds(client, db_session, traveler, sample_experience, monkeypatch):
    gate = POIEntrance(
        id="gate-1",
        poi_id=sample_experience.poi.id,
        label="Main",
        latitude=10.7799,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7799)", srid=4326),
    )
    db_session.add(gate)
    db_session.commit()
    sample = json.loads((ROOT / "docs/baselines/artifacts/m2-01-hcmc.geojson").read_text(encoding="utf-8"))
    calls = []

    def replay(self, path, params):
        calls.append(params)
        # Test seconds are synthetic. The saved geometry is the M2-01 public example.
        return {
            "routes": [
                {
                    "legs": [{"distance": {"value": 1437}, "duration": {"value": 361}}],
                    "overview_polyline": {"points": sample["properties"]["polyline_e5"]},
                }
            ]
        }

    monkeypatch.setattr(GoongDirectionsProvider, "_request_json", replay)
    request = {**BODY, "origin": {"entrance_id": gate.id, "id": "a"}}
    response = client.post(URL, json=request, headers=traveler)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["origin"]["entrance_id"] == gate.id and data["destination"]["id"] == "b"
    assert data["geometry"] == sample["geometry"]
    assert data["distance_m"] == 1437 and data["duration_sec"] == 361
    assert data["status"] == "ok" and data["source"] == "goong_directions_v2"
    assert data["network_version"] is None and data["duration_precision"] == "second"
    assert data["departure_at"] == CONTEXT["departure_at"]
    assert not data["is_realtime"] and not data["departure_applied"]
    assert calls[0]["origin"] == "10.7799,106.6999" and calls[0]["vehicle"] == "bike"
    conflict = {**BODY, "origin": dict(DESTINATION, entrance_id=gate.id)}
    assert client.post(URL, json=conflict, headers=traveler).json()["reason_code"] == "ENTRANCE_UNAVAILABLE"
    gate.active = False
    db_session.commit()
    assert client.post(URL, json=request, headers=traveler).json()["status"] == "unavailable"
    assert len(calls) == 1


def test_unreachable_distinct_from_provider_failure_and_unsupported_mode(client, traveler, monkeypatch):
    walking = client.post(URL, json=dict(BODY, mode="walking"), headers=traveler).json()
    assert walking["reason_code"] == "UNSUPPORTED_TRAVEL_MODE"
    monkeypatch.setattr(GoongDirectionsProvider, "_request_json", lambda *args: {"status": "ZERO_RESULTS"})
    missing = client.post(URL, json=BODY, headers=traveler).json()
    assert missing["status"] == "unreachable" and missing["reason_code"] == "NO_ROUTE"

    def fail(*args):
        raise RoutingProviderError("sensitive upstream message")

    monkeypatch.setattr(GoongDirectionsProvider, "_request_json", fail)
    failed = client.post(URL, json=BODY, headers=traveler).json()
    assert failed["status"] == "unavailable" and "sensitive" not in str(failed)
    for row in (missing, failed, walking):
        assert row["duration_sec"] is row["distance_m"] is row["geometry"] is None


def test_version_and_geometry_contract_and_legacy_planner():
    request = RouteRequest(**BODY, network_version="v2")
    estimate = RouteEstimate(
        2828,
        9,
        provider="goong_directions_v2",
        duration_sec=502,
        network_version="v2",
        geometry=[(10.7799, 106.6999), (10.7725, 106.698)],
    )
    result = route_result(request, estimate)
    assert result.duration_sec == 502 and result.network_version == "v2"
    assert result.geometry.coordinates[0] == (106.6999, 10.7799)
    mismatch = route_result(request.model_copy(update={"network_version": "v3"}), estimate)
    assert mismatch.status == "unavailable" and mismatch.duration_sec is None
    assert mismatch.network_version != "v3"
    with pytest.raises(ValidationError):
        RouteResult.model_validate({**mismatch.model_dump(), "geometry": result.geometry})
    leg = RoutingService(GoongDirectionsProvider(None)).planner_leg(
        estimate,
        request.mode,
        request.departure_at,
        (10.7799, 106.6999),
        (10.7725, 106.698),
    )
    assert leg["duration_sec"] == 502 and leg["duration_min"] == 9
    assert leg["geometry"][0] == (10.7799, 106.6999)
    legacy = RouteLeg(from_experience_id=None, to_experience_id="b", distance_m=2828, duration_min=9)
    assert legacy.duration_sec is None


def test_demo_does_not_claim_road_geometry(client, traveler, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    result = client.post(URL, json=BODY, headers=traveler).json()
    assert result["status"] == "fallback_haversine" and result["source"] == "mock"
    assert result["geometry"] is None and result["duration_precision"] == "minute"


def test_python_mock_returns_only_the_requested_pairs(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from mock_api_server import dispatch_mock_request

    sample = json.loads((ROOT / "docs/contracts/fixtures/m0_contracts.json").read_text(encoding="utf-8"))
    body = sample["m2_route_request"]
    body["mode"] = body.pop("travel_mode")
    path = "/api/routing/matrix"
    code, matrix = dispatch_mock_request("POST", path, body=body)
    cells = MatrixResult.model_validate(matrix).cells
    assert code == 200 and len(cells) == 1
    assert cells[0].distance_m == 620 and cells[0].duration_sec == 480
    reverse = dict(body, mode="car", origins=body["destinations"], destinations=body["origins"])
    code, matrix = dispatch_mock_request("POST", path, body=reverse)
    assert code == 200 and matrix["mode"] == "car" and matrix["network_version"] is None
    assert MatrixResult.model_validate(matrix).cells[0].status == "unavailable"
    code, route = dispatch_mock_request("POST", URL, body=BODY)
    assert code == 200 and RouteResult.model_validate(route).status == "unavailable"


def test_zero_leg_and_missing_geometry_are_distinct_from_failure(client, traveler, monkeypatch):
    same = client.post(URL, json=dict(BODY, destination=ORIGIN), headers=traveler).json()
    assert same["distance_m"] == same["duration_sec"] == 0
    assert same["status"] == "ok" and same["geometry"] is None
    leg = {"distance": {"value": 45}, "duration": {"value": 18}}
    monkeypatch.setattr(
        GoongDirectionsProvider,
        "_request_json",
        lambda *args: {"routes": [{"legs": [leg], "overview_polyline": "bad"}]},
    )
    data = client.post(URL, json=BODY, headers=traveler).json()
    assert data["status"] == "ok" and data["duration_sec"] == 18 and data["geometry"] is None
