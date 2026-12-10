"""M0-30 Continuous integration tests: shared staging seed, feature flags, and M1-M5 milestone demo."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.core.errors import register_core_exception_handlers
from app.core.feature_flags import (
    describe_feature_flags,
    feature_flags_snapshot,
    is_feature_enabled,
    require_feature,
)
from tests.helpers import bearer_for, make_user

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_script(rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shared_staging_seed_is_idempotent_and_blocked_in_production(db_session, monkeypatch):
    seeder = _load_script("apps/api/scripts/seed_staging_shared.py")

    first = seeder.seed_shared_staging(db_session)
    assert first["pois"] == 5
    assert first["entrances"] == 2
    assert first["providers"] == 1
    assert first["experiences"] == 1
    assert first["slots"] == 2
    assert first["evidence"] == 8
    assert first["users"] == 4

    second = seeder.seed_shared_staging(db_session)
    assert second == {
        "pois": 0,
        "entrances": 0,
        "providers": 0,
        "experiences": 0,
        "slots": 0,
        "evidence": 0,
        "users": 0,
    }

    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="never run in production"):
        seeder.seed_shared_staging(db_session)


def test_feature_flags_defaults_guard_and_ops_api(client: TestClient, db_session, monkeypatch):
    cfg = Settings(_env_file=None, app_env="production")
    assert is_feature_enabled("feature_m1_enabled", cfg) is True
    assert is_feature_enabled("feature_m1_h3_experimental", cfg) is False
    assert len(describe_feature_flags(cfg)) >= 11

    root = client.get("/")
    assert root.status_code == 200
    assert "features" in root.json()
    assert root.json()["features"] == feature_flags_snapshot()

    assert client.get("/api/ops/features").status_code == 401
    traveler = make_user(db_session, "traveler", email="ff-traveler@example.test")
    assert client.get("/api/ops/features", headers=bearer_for(traveler)).status_code == 403

    admin = make_user(db_session, "admin", email="ff-admin@example.test")
    ops_res = client.get("/api/ops/features", headers=bearer_for(admin, amr=("pwd", "otp")))
    assert ops_res.status_code == 200
    assert any(item["key"] == "feature_m2_matrix_v2" for item in ops_res.json()["catalog"])

    mini = FastAPI()
    register_core_exception_handlers(mini)

    @mini.get("/experimental-m2", dependencies=[require_feature("feature_m2_matrix_v2")])
    def guarded_experimental():
        return {"ok": True}

    c = TestClient(mini)
    monkeypatch.setattr(settings, "feature_m2_matrix_v2", False)
    off_res = c.get("/experimental-m2")
    assert off_res.status_code == 503
    assert off_res.json()["error"]["code"] == "FEATURE_DISABLED"

    monkeypatch.setattr(settings, "feature_m2_matrix_v2", True)
    on_res = c.get("/experimental-m2")
    assert on_res.status_code == 200 and on_res.json() == {"ok": True}


def test_end_to_end_milestone_demo_works_with_mock_and_hybrid_smoke(client: TestClient, db_session, monkeypatch):
    demo = _load_script("scripts/run_milestone_demo.py")

    mock_out = demo.run_mock_demo()
    assert mock_out["mode"] == "mock"
    assert mock_out["steps_passed"] >= 10

    # Keep unstable experimental flags OFF to prove demo succeeds without all 5 groups live
    monkeypatch.setattr(settings, "feature_m1_h3_experimental", False)
    monkeypatch.setattr(settings, "feature_m2_matrix_v2", False)
    monkeypatch.setattr(settings, "feature_m4_geoviz_3d_tiles", False)
    monkeypatch.setattr(settings, "feature_m5_b2b_quotes_live", False)

    hybrid_out = demo.run_hybrid_smoke_demo(client=client, db_session=db_session)
    assert hybrid_out["mode"] == "hybrid-smoke"
    assert hybrid_out["booking_status_after_cleanup"] == "cancelled"
    assert hybrid_out["features"]["feature_m1_enabled"] is True
    assert hybrid_out["features"]["feature_m2_matrix_v2"] is False

    manifest_path = REPO_ROOT / ".github" / "workflows" / "milestone-integration.yml"
    assert manifest_path.is_file()
    assert json.dumps(hybrid_out)
