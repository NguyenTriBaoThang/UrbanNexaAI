"""M0-29 Cross-module governance & 5-module (M1-M5) mock contract tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from app.modules import ALLOWED_MODULE_DEPENDENCIES, MODULE_OWNERS

REPO_ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PATH = REPO_ROOT / "docs" / "contracts" / "module_contracts.json"
FIXTURES_PATH = REPO_ROOT / "docs" / "contracts" / "fixtures" / "m0_contracts.json"
OPENAPI_PATH = REPO_ROOT / "docs" / "openapi.json"
CODEOWNERS_PATH = REPO_ROOT / ".github" / "CODEOWNERS"
PR_TEMPLATE_PATH = REPO_ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md"
GOVERNANCE_DOC_PATH = REPO_ROOT / "docs" / "contracts" / "GOVERNANCE.md"


def _load_mock_server():
    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import mock_api_server

    return mock_api_server


def test_m1_m5_registry_owners_apis_and_breaking_governance():
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    fixtures = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    codeowners = CODEOWNERS_PATH.read_text(encoding="utf-8")
    pr_template = PR_TEMPLATE_PATH.read_text(encoding="utf-8")

    assert registry["contract_version"] == "1.0.0-m0"
    assert registry["schema_head_revision"] == "0038_m1_quality_coverage_kpi"

    policy = registry["breaking_change_policy"]
    assert policy["require_adr"] is True
    assert policy["require_codeowner_review"] is True
    assert policy["require_version_bump"] is True
    assert policy["require_migration_window"] is True
    assert (REPO_ROOT / policy["migration_adr"]).is_file()
    assert GOVERNANCE_DOC_PATH.is_file()

    # Governance hooks verified in CODEOWNERS & PR template
    assert "/docs/contracts/" in codeowners
    assert "/packages/shared/" in codeowners
    assert (
        "ADR" in pr_template and "CODEOWNERS" in pr_template and "version" in pr_template and "migration" in pr_template
    )

    modules = registry["modules"]
    assert list(modules.keys()) == ["M1", "M2", "M3", "M4", "M5"]

    owner_by_code = {code: domain for domain, code in MODULE_OWNERS.items()}
    openapi_ops = {
        f"{method.upper()} {path}"
        for path, ops in openapi["paths"].items()
        for method in ops
        if method in {"get", "post", "put", "patch", "delete"}
    }

    for mod_code, spec in modules.items():
        assert spec["owner_role"]
        assert spec["codeowner_handle"] in codeowners
        assert spec["domain_key"] == owner_by_code[mod_code]
        allowed_deps = {MODULE_OWNERS[d] for d in ALLOWED_MODULE_DEPENDENCIES[spec["domain_key"]]}
        assert set(spec["consumed_modules"]).issubset(allowed_deps)
        for endpoint in spec["live_openapi_endpoints"]:
            assert endpoint in openapi_ops, f"{mod_code} endpoint missing from OpenAPI: {endpoint}"
        for fixture_key in spec["fixtures"]:
            assert fixture_key in fixtures, f"{mod_code} fixture missing: {fixture_key}"


@pytest.mark.parametrize("module_code", ["M1", "M2", "M3", "M4", "M5"])
def test_each_module_runs_contract_suite_against_mock(module_code: str):
    mock_api_server = _load_mock_server()
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    spec = registry["modules"][module_code]

    if module_code == "M1":
        s_pois, pois = mock_api_server.dispatch_mock_request("GET", "/api/pois?category=heritage")
        assert s_pois == 200 and len(pois) >= 2 and all(p["h3_r9"] for p in pois)
        s_ent, ents = mock_api_server.dispatch_mock_request("GET", "/api/pois/poi-buu-dien-trung-tam/entrances")
        assert s_ent == 200 and ents[0]["entrance_id"] == "ent-buu-dien-main-gate"
        s_exp, exps = mock_api_server.dispatch_mock_request("GET", "/api/experiences")
        assert s_exp == 200 and exps[0]["verification_status"] == "verified"
    elif module_code == "M2":
        s_cap, cap = mock_api_server.dispatch_mock_request("GET", "/api/routing/capabilities")
        assert s_cap == 200 and cap["network_version"]
        s_mat, mat = mock_api_server.dispatch_mock_request("POST", "/api/routing/matrix")
        assert s_mat == 200 and mat["cells"][0]["distance_m"] == 620 and mat["cells"][0]["duration_s"] == 480
        assert mat["cells"][1]["status"] == "unavailable"
    elif module_code == "M3":
        s_st, st = mock_api_server.dispatch_mock_request("GET", "/api/chat/status")
        assert s_st == 200 and st["assistant_mode"] == "mock_offline"
        s_chat, chat = mock_api_server.dispatch_mock_request(
            "POST", "/api/chat/message", body={"message": "Saigon walk"}
        )
        assert s_chat == 200 and chat["session_revision"] == 2
        s_tr, tr = mock_api_server.dispatch_mock_request("POST", "/api/trips/structured")
        assert s_tr == 200 and tr["request"]["session_revision"] == 2
    elif module_code == "M4":
        s_cal, cal = mock_api_server.dispatch_mock_request("GET", "/api/models-3d/calibration")
        assert s_cal == 200 and cal["nhathoducba"]["file_url"].endswith(".glb")
        s_pil, pil = mock_api_server.dispatch_mock_request("GET", "/api/journey/pilot")
        assert s_pil == 200 and pil["ready_experiences"] >= 4
    elif module_code == "M5":
        s_plan, plan = mock_api_server.dispatch_mock_request("POST", "/api/itineraries/preview")
        assert s_plan == 200 and plan["feasibility_status"] == "feasible"
        assert isinstance(plan["estimated_cost_vnd"], int) and plan["stops"][1]["slot_id"] is None
        s_pay, pay = mock_api_server.dispatch_mock_request("GET", "/api/payments/status")
        assert s_pay == 200 and pay["environment"] == "sandbox" and pay["payment_live_approved"] is False
        s_b1, b1 = mock_api_server.dispatch_mock_request(
            "POST", "/api/bookings", body={"slot_id": "s1"}, idempotency_key="m5-id"
        )
        s_b2, b2 = mock_api_server.dispatch_mock_request(
            "POST", "/api/bookings", body={"slot_id": "s1"}, idempotency_key="m5-id"
        )
        assert s_b1 == 201 and s_b2 == 201 and b1 == b2
        assert spec["shared_store_fields"] if "shared_store_fields" in spec else True
