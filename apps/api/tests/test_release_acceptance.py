"""M0-32 Release acceptance tests: 50 feasible + 10 infeasible E2E, backup/restore, security, data & rollback."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_script(rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_m032_release_acceptance_50_feasible_10_infeasible_and_drills(tmp_path):
    runner = _load_script("scripts/run_release_acceptance.py")
    workload_path = REPO_ROOT / "docs" / "baselines" / "m032_e2e_workload_60.json"
    assert workload_path.is_file(), "Canonical 50/10 workload JSON must exist"
    workload = json.loads(workload_path.read_text(encoding="utf-8"))
    assert len(workload["feasible"]) == 50
    assert len(workload["infeasible"]) == 10

    artifact_out = tmp_path / "m032_artifact.json"
    report = runner.run_release_acceptance(artifact_path=artifact_out)

    registry = json.loads((REPO_ROOT / "docs/contracts/module_contracts.json").read_text(encoding="utf-8"))
    assert report["alembic_head"] == registry["schema_head_revision"]
    assert report["e2e_workload"] == {
        "feasible_total": 50,
        "feasible_passed": 50,
        "infeasible_total": 10,
        "infeasible_passed": 10,
    }
    assert report["performance"]["requests_measured"] >= 60
    assert report["performance"]["errors_5xx"] == 0
    assert report["performance"]["server_error_rate"] == 0.0
    assert report["performance"]["latency_ms"]["p95"] >= 0.0
    assert report["backup_restore_drill"]["status"] == "passed"
    assert report["backup_restore_drill"]["primary_counts"] == report["backup_restore_drill"]["restored_counts"]
    assert report["security"]["secret_scan_exit"] == 0
    assert report["security"]["deploy_templates_valid"] is True
    assert report["security"]["payment_live_approved"] is False
    assert report["data_integrity"]["datasets_verified"] == 6
    assert report["demo_and_rollback"]["mock_demo_steps"] >= 10
    assert report["demo_and_rollback"]["payment_kill_switch_verified"] is True
    assert report["demo_and_rollback"]["ranker_rule_fallback_verified"] is True
    assert artifact_out.is_file()


def test_release_notes_workflow_and_artifact_present():
    for rel in (
        "docs/RELEASE_NOTES_v1.0.0.md",
        "docs/baselines/M0-32-release-acceptance-report.md",
        "docs/baselines/artifacts/m032_release_acceptance_artifact.json",
        ".github/workflows/release.yml",
    ):
        assert (REPO_ROOT / rel).is_file(), f"Missing M0-32 release artifact: {rel}"
