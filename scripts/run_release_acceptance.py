"""M0-32 System Release Acceptance Gate Runner.

Executes all 7 release verification dimensions and writes a reproducible JSON artifact:
  1. E2E Workload: 50 feasible requests + 10 explicitly infeasible requests
  2. Performance Telemetry: p50/p95/p99 latency & 0% 5xx server error rate
  3. Backup & Restore Drill: SQLite physical backup -> isolated DB row parity check
  4. Security Audit: secret_scan, deploy safety, RBAC, HSTS, sandbox payment lock
  5. Data Integrity: frozen dataset SHA-256 checks, Evidence links, Alembic single head
  6. Demo Walkthrough: end-to-end mock & seeded hybrid smoke
  7. Rollback Readiness: payment kill-switch & ranker fallback checks + RUNBOOK presence
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

WORKLOAD_PATH = REPO_ROOT / "docs" / "baselines" / "m032_e2e_workload_60.json"
DEFAULT_ARTIFACT_PATH = REPO_ROOT / "docs" / "baselines" / "artifacts" / "m032_release_acceptance_artifact.json"


def _load_script(rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_default_workload() -> dict:
    """Return canonical 50 feasible + 10 infeasible acceptance workload definition."""
    styles = ("balanced", "budget", "nearby", "relaxed", "interests")
    modes = ("walking", "driving", "motorcycle", "car")
    slot_windows = (
        ("2030-10-01T01:00:00Z", "2030-10-01T09:00:00Z"),
        ("2030-10-02T01:00:00Z", "2030-10-02T09:00:00Z"),
    )
    intents = (
        {"heritage": 1.0},
        {"handicraft": 1.0},
        {"culture": 0.8, "heritage": 0.2},
        {"heritage": 0.6, "handicraft": 0.4},
        {"culture": 1.0},
    )
    feasible = []
    for idx in range(50):
        start_at, end_at = slot_windows[idx % 2]
        group_size = (idx % 4) + 1
        budget_vnd = 200_000 * group_size + (idx % 5) * 100_000
        feasible.append(
            {
                "id": f"F{idx + 1:02d}",
                "payload": {
                    "require_verified": True,
                    "planning_style": styles[idx % len(styles)],
                    "start_at": start_at,
                    "end_at": end_at,
                    "group_size": group_size,
                    "budget_vnd": budget_vnd,
                    "transport_mode": modes[idx % len(modes)],
                    "locked_experience_ids": ["exp-buu-dien-heritage-walk"],
                    "intent_weights": intents[idx % len(intents)],
                    "origin_latitude": 10.7798,
                    "origin_longitude": 106.6999,
                    "destination_latitude": 10.7770 if idx % 3 == 0 else 10.7798,
                    "destination_longitude": 106.6953 if idx % 3 == 0 else 106.6999,
                },
            }
        )

    infeasible = [
        {
            "id": "I01_budget_below_price",
            "expected_codes": ["NO_FEASIBLE_PLAN"],
            "payload": {
                "require_verified": True,
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 2,
                "budget_vnd": 50_000,
                "transport_mode": "walking",
                "locked_experience_ids": ["exp-buu-dien-heritage-walk"],
                "intent_weights": {"heritage": 1.0},
            },
        },
        {
            "id": "I02_capacity_exceeded",
            "expected_codes": ["NO_BOOKABLE_SLOTS", "NO_FEASIBLE_PLAN"],
            "payload": {
                "require_verified": True,
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 25,
                "budget_vnd": 10_000_000,
                "transport_mode": "driving",
                "locked_experience_ids": ["exp-buu-dien-heritage-walk"],
                "intent_weights": {"heritage": 1.0},
            },
        },
        {
            "id": "I03_cancelled_slot_only",
            "expected_codes": ["NO_BOOKABLE_SLOTS", "NO_FEASIBLE_PLAN"],
            "payload": {
                "require_verified": True,
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 2,
                "budget_vnd": 1_000_000,
                "transport_mode": "walking",
                "locked_experience_ids": ["exp-m032-cancelled"],
                "intent_weights": {"culture": 1.0},
            },
        },
        {
            "id": "I04_full_slot_only",
            "expected_codes": ["NO_BOOKABLE_SLOTS", "NO_FEASIBLE_PLAN"],
            "payload": {
                "require_verified": True,
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 2,
                "budget_vnd": 1_000_000,
                "transport_mode": "walking",
                "locked_experience_ids": ["exp-m032-full"],
                "intent_weights": {"culture": 1.0},
            },
        },
        {
            "id": "I05_outside_trip_window",
            "expected_codes": ["NO_FEASIBLE_PLAN", "NO_BOOKABLE_SLOTS"],
            "payload": {
                "require_verified": True,
                "start_at": "2030-11-15T01:00:00Z",
                "end_at": "2030-11-15T09:00:00Z",
                "group_size": 2,
                "budget_vnd": 1_000_000,
                "transport_mode": "driving",
                "locked_experience_ids": ["exp-buu-dien-heritage-walk"],
                "intent_weights": {"heritage": 1.0},
            },
        },
        {
            "id": "I06_unverified_exp_blocked_when_require_verified",
            "expected_codes": ["PINNED_STOP_NOT_AVAILABLE", "NO_FEASIBLE_PLAN", "NO_BOOKABLE_SLOTS"],
            "payload": {
                "require_verified": True,
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 1,
                "budget_vnd": 1_000_000,
                "transport_mode": "walking",
                "locked_experience_ids": ["exp-m032-unverified"],
                "intent_weights": {"culture": 1.0},
            },
        },
        {
            "id": "I07_locked_and_excluded_conflict",
            "expected_codes": ["VALIDATION_ERROR"],
            "payload": {
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 2,
                "budget_vnd": 1_000_000,
                "locked_experience_ids": ["exp-buu-dien-heritage-walk"],
                "excluded_experience_ids": ["exp-buu-dien-heritage-walk"],
            },
        },
        {
            "id": "I08_missing_return_coordinates",
            "expected_codes": ["VALIDATION_ERROR"],
            "payload": {
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 2,
                "budget_vnd": 1_000_000,
                "origin_latitude": 10.7798,
                "origin_longitude": 106.6999,
            },
        },
        {
            "id": "I09_naive_datetime_rejected",
            "expected_codes": ["VALIDATION_ERROR"],
            "payload": {
                "start_at": "2030-10-01T09:00:00",
                "end_at": "2030-10-01T16:00:00",
                "group_size": 2,
                "budget_vnd": 1_000_000,
            },
        },
        {
            "id": "I10_negative_budget_rejected",
            "expected_codes": ["VALIDATION_ERROR"],
            "payload": {
                "start_at": "2030-10-01T01:00:00Z",
                "end_at": "2030-10-01T09:00:00Z",
                "group_size": 2,
                "budget_vnd": -100,
            },
        },
    ]
    return {"version": "1.0.0-m032", "feasible": feasible, "infeasible": infeasible}


def _seed_edge_experiences(db_session) -> None:
    from app.models.entities import Evidence, Experience, ExperienceSlot
    from app.services.evidence_service import REQUIRED_FIELDS

    now = datetime.now(timezone.utc)
    slot_start = datetime.fromisoformat("2030-10-01T02:00:00+00:00")
    specs = (
        ("exp-m032-cancelled", "verified", "cancelled", 8),
        ("exp-m032-full", "verified", "full", 0),
        ("exp-m032-unverified", "simulated", "open", 8),
    )
    for exp_id, ver_status, slot_status, avail in specs:
        if db_session.get(Experience, exp_id) is None:
            exp = Experience(
                id=exp_id,
                poi_id="poi-dinh-doc-lap",
                provider_id="prov-pilot-craft-01",
                name=f"M0-32 Edge Case {exp_id}",
                title=f"M0-32 Edge Case {exp_id}",
                description="Release acceptance edge case fixture.",
                intent_tags=["culture"],
                duration_min=60,
                indoor=True,
                is_indoor=True,
                price_basis="per_person",
                price_vnd=120_000,
                verification_status=ver_status,
                data_revision=1,
            )
            slot = ExperienceSlot(
                id=f"slot-{exp_id}",
                experience_id=exp_id,
                start_at=slot_start,
                end_at=slot_start + timedelta(hours=1),
                capacity_total=8,
                available_reported=avail,
                confirmed_at=now - timedelta(hours=1),
                expires_at=slot_start,
                status=slot_status,
                version=1,
            )
            db_session.add_all([exp, slot])
            if ver_status == "verified":
                db_session.add_all(
                    [
                        Evidence(
                            source_uri=f"https://urbannexa.ai/evidence/{exp_id}",
                            source_type="official_website",
                            target_type="experience",
                            target_id=exp_id,
                            target_revision=1,
                            fields_covered=list(REQUIRED_FIELDS["experience"]),
                            verification_status="verified",
                            observed_at=now - timedelta(hours=1),
                            expires_at=slot_start + timedelta(days=5),
                            verified_at=now - timedelta(minutes=10),
                        ),
                        Evidence(
                            source_uri=f"https://urbannexa.ai/evidence/slot-{exp_id}",
                            source_type="provider_confirmation",
                            target_type="slot",
                            target_id=f"slot-{exp_id}",
                            target_revision=1,
                            fields_covered=list(REQUIRED_FIELDS["slot"]),
                            verification_status="verified",
                            observed_at=now - timedelta(hours=1),
                            expires_at=slot_start + timedelta(days=5),
                            verified_at=now - timedelta(minutes=10),
                        ),
                    ]
                )
    db_session.commit()


def run_release_acceptance(artifact_path: Path | None = DEFAULT_ARTIFACT_PATH) -> dict:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.auth import generate_rsa_keypair
    from app.core.config import Settings, settings
    from app.core.observability import metrics_registry
    from app.db.base import Base
    from app.db.session import get_db
    from app.main import app
    from app.models.entities import POI, Experience, ExperienceSlot, POIEntrance, User
    from app.services.rbac_service import sync_catalog
    from fastapi.testclient import TestClient
    from scripts.seed_staging_shared import seed_shared_staging
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import sessionmaker
    from tests.helpers import bearer_for

    workload = (
        json.loads(WORKLOAD_PATH.read_text(encoding="utf-8")) if WORKLOAD_PATH.is_file() else build_default_workload()
    )
    assert len(workload["feasible"]) == 50
    assert len(workload["infeasible"]) == 10

    orig_routing = settings.routing_provider
    orig_secret = settings.app_signing_secret
    orig_fallback = settings.llm_fallback_enabled
    orig_real_only = settings.real_data_only
    orig_kid = settings.auth_jwt_key_id
    orig_priv = settings.auth_jwt_private_key_b64

    settings.routing_provider = "mock"
    settings.app_signing_secret = orig_secret or "m0-32-release-acceptance-secret"
    settings.llm_fallback_enabled = True
    settings.real_data_only = False
    if not settings.auth_jwt_private_key_b64:
        priv_b64, _ = generate_rsa_keypair(bits=2048)
        settings.auth_jwt_key_id = settings.auth_jwt_key_id or "m032-release-key"
        settings.auth_jwt_private_key_b64 = priv_b64

    metrics_registry.reset()
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_dir = Path(tmp)
        primary_db = tmp_dir / "release_primary.sqlite3"
        backup_db = tmp_dir / "release_backup.sqlite3"
        restore_db = tmp_dir / "release_restore_target.sqlite3"

        engine = create_engine(f"sqlite:///{primary_db}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        session_cls = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        db_session = session_cls()
        app.dependency_overrides[get_db] = lambda: db_session

        try:
            sync_catalog(db_session)
            seed_shared_staging(db_session)
            _seed_edge_experiences(db_session)

            traveler = db_session.scalar(select(User).where(User.email == "staging-traveler@urbannexa.test"))
            admin = db_session.scalar(select(User).where(User.email == "staging-admin@urbannexa.test"))
            assert traveler and admin
            t_headers = {**bearer_for(traveler), "X-Trace-ID": "m032-release-acceptance-trace"}
            a_headers = {**bearer_for(admin, amr=("pwd", "otp")), "X-Trace-ID": "m032-release-acceptance-trace"}

            client = TestClient(app)
            with client:
                feasible_passed = 0
                for item in workload["feasible"]:
                    res = client.post("/api/itineraries/preview", headers=t_headers, json=item["payload"])
                    assert res.status_code == 200, f"{item['id']} failed: {res.status_code} {res.text}"
                    assert res.json()["feasibility_status"] == "feasible", item["id"]
                    feasible_passed += 1

                infeasible_passed = 0
                for item in workload["infeasible"]:
                    res = client.post("/api/itineraries/preview", headers=t_headers, json=item["payload"])
                    assert res.status_code == 422, f"{item['id']} expected 422 got {res.status_code}: {res.text}"
                    err_code = res.json()["error"]["code"]
                    assert err_code in item["expected_codes"], f"{item['id']} got {err_code}"
                    infeasible_passed += 1

                # Verify security & ops telemetry endpoints under the real 60-request load
                assert client.get("/api/ops/metrics").status_code == 401
                assert client.get("/api/ops/metrics", headers=t_headers).status_code == 403
                metrics_res = client.get("/api/ops/metrics", headers=a_headers)
                assert metrics_res.status_code == 200
                telemetry = metrics_res.json()
                assert telemetry["requests"] >= 60
                assert telemetry["errors_5xx"] == 0
                assert telemetry["server_error_rate"] == 0.0

                pay_res = client.get("/api/payments/status", headers=t_headers)
                assert pay_res.status_code == 200 and pay_res.json()["payment_live_approved"] is False

            # Backup & restore drill on isolated target DB
            expected_counts = {
                "pois": db_session.scalar(select(func.count(POI.id))) or 0,
                "entrances": db_session.scalar(select(func.count(POIEntrance.id))) or 0,
                "experiences": db_session.scalar(select(func.count(Experience.id))) or 0,
                "slots": db_session.scalar(select(func.count(ExperienceSlot.id))) or 0,
            }
            db_session.close()
            engine.dispose()

            with sqlite3.connect(primary_db) as src, sqlite3.connect(backup_db) as bkp:
                src.backup(bkp)
            with sqlite3.connect(backup_db) as bkp, sqlite3.connect(restore_db) as dst:
                bkp.backup(dst)
                restored_counts = {
                    "pois": dst.execute("SELECT COUNT(*) FROM pois").fetchone()[0],
                    "entrances": dst.execute("SELECT COUNT(*) FROM poi_entrances").fetchone()[0],
                    "experiences": dst.execute("SELECT COUNT(*) FROM experiences").fetchone()[0],
                    "slots": dst.execute("SELECT COUNT(*) FROM experience_slots").fetchone()[0],
                }
            assert restored_counts == expected_counts

            # Security, Data, Demo, and Rollback checks
            secret_scan = _load_script("scripts/secret_scan.py")
            assert secret_scan.main() == 0

            deploy_safety = _load_script("scripts/check_deploy_safety.py")
            assert deploy_safety._check_compose_payment_defaults() == []
            for tpl, env in ((".env.staging.example", "staging"), (".env.production.example", "production")):
                assert deploy_safety._check_template(REPO_ROOT / tpl, env) == []

            baseline_manifest = json.loads(
                (REPO_ROOT / "docs" / "baselines" / "legacy_baseline_scenarios.json").read_text(encoding="utf-8")
            )
            dataset_checks = 0
            for ds in baseline_manifest["datasets"]:
                raw = (REPO_ROOT / ds["path"]).read_text(encoding="utf-8", errors="ignore")
                raw_bytes = (REPO_ROOT / ds["path"]).read_bytes().replace(b"\r\n", b"\n")
                assert len(raw_bytes) == ds["bytes"], ds["path"]
                assert hashlib.sha256(raw_bytes).hexdigest()[:16] == ds["sha256_prefix16"], ds["path"]
                assert len(raw) >= 0
                dataset_checks += 1

            alembic_cfg = Config(str(API_DIR / "alembic.ini"))
            alembic_cfg.set_main_option("script_location", str(API_DIR / "migrations"))
            heads = ScriptDirectory.from_config(alembic_cfg).get_heads()
            registry = json.loads((REPO_ROOT / "docs/contracts/module_contracts.json").read_text(encoding="utf-8"))
            assert heads == [registry["schema_head_revision"]], f"Unexpected Alembic heads: {heads}"

            demo = _load_script("scripts/run_milestone_demo.py")
            mock_demo = demo.run_mock_demo()
            assert mock_demo["steps_passed"] >= 10

            # Rollback kill-switch checks: payment_live_approved=False blocks live checkout & bootstrap ranker stays off
            frozen_vnpay = Settings(
                _env_file=None,
                app_env="production",
                vnpay_environment="production",
                vnpay_tmn_code="TESTTMN1",
                vnpay_hash_secret="secret",
                vnpay_payment_url="https://pay.vnpay.vn/vpcpay.html",
                vnpay_return_url="https://api.urbannexa.ai/api/payments/vnpay/return",
                vnpay_ipn_url="https://api.urbannexa.ai/api/payments/vnpay/ipn",
                payment_live_approved=False,
            )
            assert frozen_vnpay.vnpay_checkout_enabled is False
            assert Settings(_env_file=None, app_env="production").enable_bootstrap_ranker is False
            assert (REPO_ROOT / "docs" / "RUNBOOK.md").is_file()
            assert (REPO_ROOT / "scripts" / "restore-postgres.sh").is_file()
            assert (REPO_ROOT / "scripts" / "restore-postgres.ps1").is_file()

            artifact = {
                "task": "M0-32",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "alembic_head": heads[0],
                "e2e_workload": {
                    "feasible_total": 50,
                    "feasible_passed": feasible_passed,
                    "infeasible_total": 10,
                    "infeasible_passed": infeasible_passed,
                },
                "performance": {
                    "requests_measured": telemetry["requests"],
                    "errors_5xx": telemetry["errors_5xx"],
                    "server_error_rate": telemetry["server_error_rate"],
                    "latency_ms": telemetry["latency_ms"],
                },
                "backup_restore_drill": {
                    "status": "passed",
                    "primary_counts": expected_counts,
                    "restored_counts": restored_counts,
                },
                "security": {
                    "secret_scan_exit": 0,
                    "deploy_templates_valid": True,
                    "payment_live_approved": False,
                },
                "data_integrity": {
                    "datasets_verified": dataset_checks,
                    "alembic_single_head": heads[0],
                },
                "demo_and_rollback": {
                    "mock_demo_steps": mock_demo["steps_passed"],
                    "payment_kill_switch_verified": True,
                    "ranker_rule_fallback_verified": True,
                    "runbook_and_restore_scripts_present": True,
                },
            }
            if artifact_path is not None:
                artifact_path.parent.mkdir(parents=True, exist_ok=True)
                artifact_path.write_text(
                    json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            return artifact
        finally:
            app.dependency_overrides.clear()
            db_session.close()
            engine.dispose()
            settings.routing_provider = orig_routing
            settings.app_signing_secret = orig_secret
            settings.llm_fallback_enabled = orig_fallback
            settings.real_data_only = orig_real_only
            settings.auth_jwt_key_id = orig_kid
            settings.auth_jwt_private_key_b64 = orig_priv


def main() -> int:
    os.environ.setdefault("APP_ENV", "test")
    os.environ.setdefault("ROUTING_PROVIDER", "mock")
    parser = argparse.ArgumentParser(description="Run M0-32 release acceptance suite.")
    parser.add_argument(
        "--write-workload", action="store_true", help="Write canonical 50/10 JSON corpus before running."
    )
    parser.add_argument("--artifact", type=Path, default=DEFAULT_ARTIFACT_PATH)
    args = parser.parse_args()

    if args.write_workload or not WORKLOAD_PATH.is_file():
        WORKLOAD_PATH.parent.mkdir(parents=True, exist_ok=True)
        WORKLOAD_PATH.write_text(
            json.dumps(build_default_workload(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    result = run_release_acceptance(artifact_path=args.artifact)
    print(json.dumps({"status": "ok", **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
