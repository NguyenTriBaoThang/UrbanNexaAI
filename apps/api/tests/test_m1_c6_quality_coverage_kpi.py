"""Functional tests for Cụm 6: Quality scores, H3 spatial coverage, KPI ledger, Dashboard & CSV (M1-53..56, M1-60)."""

from __future__ import annotations

import csv
import io
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.models.admin_geo_entities import M1AdministrativeUnit, M1AdminH3Lookup
from app.models.entities import Evidence, POI
from app.services.catalog.h3_service import latlng_to_h3
from app.services.catalog.pilot_boundaries_fixture import PILOT_CURRENT_VERSION, PILOT_HISTORICAL_VERSION
from tests.helpers import make_user, sign_in

API_ROOT = Path(__file__).resolve().parents[1]


def _seed_c6_fixture(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)
    assert client.post("/api/admin/boundaries/pilot/load?include_legacy=true").status_code == 201

    now = datetime.now(timezone.utc)
    # 1. Fully verified POI in Ward 07902 (Sài Gòn) near border lon=106.6992
    p_valid_1 = POI(
        id="poi-c6-v1",
        stable_key="c6-v1",
        name="Bưu điện Trung tâm",
        category="heritage",
        address="02 Công xã Paris",
        description="Kiến trúc cổ",
        opening_hours="07:00-18:00",
        image_urls=["https://urbannexa.ai/img/po.jpg"],
        tags=["heritage", "architecture"],
        latitude=10.7798,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7798)", srid=4326),
        h3_r9=latlng_to_h3(10.7798, 106.6999, 9),
        source_url="https://urbannexa.ai/sources/buu-dien",
        source_attribution="Sở Du lịch TP.HCM",
        details={"owner_team": "team-saigon"},
        verification_status="verified",
        data_revision=1,
    )
    # 2. Fully verified POI in Ward 07903 (Bến Thành core)
    p_valid_2 = POI(
        id="poi-c6-v2",
        stable_key="c6-v2",
        name="Chợ Bến Thành",
        category="market",
        address="Lê Lợi",
        description="Chợ biểu tượng",
        latitude=10.7725,
        longitude=106.6980,
        geom=WKTElement("POINT(106.6980 10.7725)", srid=4326),
        h3_r9=latlng_to_h3(10.7725, 106.6980, 9),
        source_url="https://urbannexa.ai/sources/ben-thanh",
        source_attribution="Ban quản lý chợ",
        details={"owner_team": "team-benthanh"},
        verification_status="verified",
        data_revision=1,
    )
    # 3. Incomplete POI marked 'verified' WITHOUT source_url or Evidence (must NEVER count as verified!)
    p_incomplete_tamper = POI(
        id="poi-c6-bad",
        name="Quán thiếu bằng chứng",
        category="food",
        address="",  # missing address too
        latitude=10.7760,
        longitude=106.7050,
        geom=WKTElement("POINT(106.7050 10.7760)", srid=4326),
        h3_r9=latlng_to_h3(10.7760, 106.7050, 9),
        source_url=None,
        details={"owner_team": "team-benthanh"},
        verification_status="verified",
        data_revision=1,
    )
    # 4. Rejected POI in another cell (must be excluded from coverage/KPI)
    p_rejected = POI(
        id="poi-c6-rej",
        name="Điểm bị bác",
        category="food",
        address="Không tồn tại",
        latitude=10.7880,
        longitude=106.6910,
        geom=WKTElement("POINT(106.6910 10.7880)", srid=4326),
        h3_r9=latlng_to_h3(10.7880, 106.6910, 9),
        details={"owner_team": "team-saigon"},
        verification_status="rejected",
        data_revision=1,
    )
    db_session.add_all([p_valid_1, p_valid_2, p_incomplete_tamper, p_rejected])
    db_session.flush()

    for pid, uri in (
        ("poi-c6-v1", "https://urbannexa.ai/ev/c6-v1"),
        ("poi-c6-v2", "https://urbannexa.ai/ev/c6-v2"),
    ):
        db_session.add(
            Evidence(
                source_uri=uri,
                source_type="official_website",
                source_label="Official Source",
                target_type="poi",
                target_id=pid,
                target_revision=1,
                fields_covered=["name", "address", "latitude", "longitude", "category"],
                observed_at=now - timedelta(hours=2),
                valid_from=now - timedelta(hours=2),
                expires_at=now + timedelta(days=90),
                verified_by=admin.id,
                verified_at=now - timedelta(hours=1),
                verification_status="verified",
            )
        )
    db_session.commit()

    # Rebuild spatial snapshots for current version
    assert (
        client.post(
            "/api/admin/boundaries/rebuild",
            json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [8, 9], "activate_version": True},
        ).status_code
        == 200
    )
    return admin


def test_m1_53_quality_score_breakdown_and_incomplete_never_counted_as_verified(client, db_session):
    _seed_c6_fixture(client, db_session)

    q_list = client.get(f"/api/admin/boundaries/quality/pois?version={PILOT_CURRENT_VERSION}&persist=true")
    assert q_list.status_code == 200
    rows = {r["poi_id"]: r for r in q_list.json()}

    valid_1 = rows["poi-c6-v1"]
    assert valid_1["formula_version"] == "poi-q-v1"
    assert valid_1["eligible_for_verified"] is True
    assert valid_1["counted_as_verified"] is True
    assert valid_1["total_score"] >= 85.0
    assert {"completeness", "source", "coordinates", "evidence", "freshness", "status"}.issubset(
        valid_1["components"].keys()
    )

    bad = rows["poi-c6-bad"]
    assert bad["eligible_for_verified"] is False
    assert bad["counted_as_verified"] is False
    assert bad["total_score"] <= 59.0
    assert "missing_address" in bad["missing_requirements"]
    assert "missing_https_source" in bad["missing_requirements"]
    assert "missing_current_verified_evidence" in bad["missing_requirements"]

    # Rejected POI excluded
    assert "poi-c6-rej" not in rows


def test_m1_54_spatial_coverage_denominator_exclusions_and_no_border_double_count(client, db_session):
    _seed_c6_fixture(client, db_session)

    # Pick an uncovered R9 cell in current lookup and exclude it as water_body
    all_lookup_r9 = sorted(
        {
            c
            for c in db_session.scalars(
                select(M1AdminH3Lookup.cell).where(
                    M1AdminH3Lookup.boundary_version == PILOT_CURRENT_VERSION,
                    M1AdminH3Lookup.res == 9,
                )
            ).all()
        }
    )
    occupied = {
        latlng_to_h3(10.7798, 106.6999, 9),
        latlng_to_h3(10.7725, 106.6980, 9),
    }
    excl_cell = next(c for c in all_lookup_r9 if c not in occupied)
    ov = client.post(
        "/api/admin/boundaries/coverage/eligibility",
        json={
            "boundary_version": PILOT_CURRENT_VERSION,
            "cell": excl_cell,
            "is_eligible": False,
            "exclusion_reason": "water_body",
            "note": "Kênh / sông không có POI",
        },
    )
    assert ov.status_code == 200

    cov_res = client.get(f"/api/admin/boundaries/coverage?version={PILOT_CURRENT_VERSION}")
    assert cov_res.status_code == 200
    cov = cov_res.json()
    totals = cov["totals"]

    # Verify denominator math and border dedup across wards
    assert totals["total_lookup_r9_cells"] == len(all_lookup_r9)
    assert totals["excluded_r9_cells"] == 1
    assert totals["excluded_by_reason"] == {"water_body": 1}
    assert totals["eligible_r9_cells"] == len(all_lookup_r9) - 1
    # Because wards share border cells, sum of individual wards' eligible counts > unique citywide total!
    assert totals["naive_ward_eligible_sum"] > totals["eligible_r9_cells"]
    assert totals["shared_border_cells_deduped"] == totals["naive_ward_eligible_sum"] - totals["eligible_r9_cells"]
    # Only the 2 valid verified POIs cover their distinct R9 cells (bad & rejected do not!)
    assert totals["covered_r9_cells"] == 2
    assert totals["coverage_pct"] == round((2 / totals["eligible_r9_cells"]) * 100.0, 2)

    # Version isolation: historical 2016.01 coverage keeps District 1 parent rollup distinct & never mixes 2025.07 exclusions
    assert (
        client.post(
            "/api/admin/boundaries/rebuild",
            json={"boundary_version": PILOT_HISTORICAL_VERSION, "resolutions": [9], "activate_version": False},
        ).status_code
        == 200
    )
    cov_old = client.get(f"/api/admin/boundaries/coverage?version={PILOT_HISTORICAL_VERSION}").json()
    assert cov_old["boundary_version"] == PILOT_HISTORICAL_VERSION
    assert cov_old["totals"]["excluded_r9_cells"] == 0
    dist_1 = next(u for u in cov_old["units"] if u["code"] == "760") if False else next(
        u for u in cov_old["units"] if u["unit_code"] == "760"
    )
    ward_sum_old = sum(u["eligible_r9_cells"] for u in cov_old["units"] if u["level"] == "ward")
    assert dist_1["eligible_r9_cells"] == cov_old["totals"]["eligible_r9_cells"]
    assert dist_1["eligible_r9_cells"] < ward_sum_old  # parent district dedups border hexes cleanly!


def test_m1_55_kpi_leaderboard_anti_double_reward_and_adjustment_audit(client, db_session):
    admin = _seed_c6_fixture(client, db_session)
    now = datetime.now(timezone.utc)
    start_iso = (now - timedelta(days=1)).isoformat()
    end_iso = (now + timedelta(days=1)).isoformat()

    q_v1 = client.get(f"/api/admin/boundaries/quality/pois/poi-c6-v1?version={PILOT_CURRENT_VERSION}").json()
    q_v2 = client.get(f"/api/admin/boundaries/quality/pois/poi-c6-v2?version={PILOT_CURRENT_VERSION}").json()

    # Period 1: compute & close
    p1 = client.post(
        "/api/admin/boundaries/kpi/periods",
        json={
            "period_key": "2026-Q4",
            "boundary_version": PILOT_CURRENT_VERSION,
            "starts_at": start_iso,
            "ends_at": end_iso,
            "new_cell_weight": 2.0,
            "close_period": True,
        },
    )
    assert p1.status_code == 200
    d1 = p1.json()
    assert d1["status"] == "closed"
    entries_1 = {e["actor_key"]: e for e in d1["entries"]}

    # Team saigon has 1 valid POI + 1 new R9 cell (rejected POI skipped!)
    sg_e = entries_1["team-saigon"]
    assert sg_e["valid_poi_count"] == 1
    assert sg_e["new_covered_cell_count"] == 1
    assert sg_e["poi_points"] == round(1.0 * q_v1["normalized_score"], 4)
    assert sg_e["cell_points"] == 2.0
    assert sg_e["total_points"] == round(sg_e["poi_points"] + 2.0, 4)

    # Team benthanh has 1 valid POI + 1 incomplete 'verified' POI that MUST earn 0 points
    bt_e = entries_1["team-benthanh"]
    assert bt_e["valid_poi_count"] == 1
    assert bt_e["total_points"] == round(1.0 * q_v2["normalized_score"] + 2.0, 4)
    assert len(bt_e["explanation"]["skipped_unverified_or_outside"]) == 1

    # Add a new verified POI for team-saigon in a brand-new cell, then evaluate Period 2
    p_valid_3 = POI(
        id="poi-c6-v3",
        stable_key="c6-v3",
        name="Bảo tàng Lịch sử",
        category="heritage",
        address="02 Nguyễn Bỉnh Khiêm",
        latitude=10.7880,
        longitude=106.7048,
        geom=WKTElement("POINT(106.7048 10.7880)", srid=4326),
        h3_r9=latlng_to_h3(10.7880, 106.7048, 9),
        source_url="https://urbannexa.ai/sources/btls",
        details={"owner_team": "team-saigon"},
        verification_status="verified",
        data_revision=1,
    )
    db_session.add(p_valid_3)
    db_session.flush()
    db_session.add(
        Evidence(
            source_uri="https://urbannexa.ai/ev/c6-v3",
            source_type="official_website",
            target_type="poi",
            target_id="poi-c6-v3",
            target_revision=1,
            fields_covered=["name", "address", "latitude", "longitude", "category"],
            observed_at=now - timedelta(minutes=30),
            valid_from=now - timedelta(minutes=30),
            expires_at=now + timedelta(days=90),
            verified_by=admin.id,
            verified_at=now,
            verification_status="verified",
        )
    )
    db_session.commit()
    assert (
        client.post(
            "/api/admin/boundaries/rebuild",
            json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [9], "activate_version": True},
        ).status_code
        == 200
    )

    p2 = client.post(
        "/api/admin/boundaries/kpi/periods",
        json={
            "period_key": "2027-Q1",
            "boundary_version": PILOT_CURRENT_VERSION,
            "starts_at": (now - timedelta(days=1)).isoformat(),
            "ends_at": (now + timedelta(days=2)).isoformat(),
            "new_cell_weight": 2.0,
            "close_period": True,
        },
    )
    assert p2.status_code == 200
    entries_2 = {e["actor_key"]: e for e in p2.json()["entries"]}
    # Already-claimed poi-c6-v1 is NOT rewarded again! Only poi-c6-v3 earns points in Period 2!
    assert entries_2["team-saigon"]["valid_poi_count"] == 1
    assert "poi-c6-v1" in entries_2["team-saigon"]["explanation"]["skipped_already_rewarded_pois"]
    assert entries_2["team-benthanh"]["valid_poi_count"] == 0

    # Manual adjustment logs audit trail cleanly
    adj = client.post(
        f"/api/admin/boundaries/kpi/periods/{d1['id']}/entries/{sg_e['id']}/adjust",
        json={"delta_points": 1.5, "reason": "Thưởng xác minh cổng vào thực địa"},
    )
    assert adj.status_code == 200
    assert adj.json()["entry"]["manual_adjustment"] == 1.5
    detail_1 = client.get(f"/api/admin/boundaries/kpi/periods/{d1['id']}").json()
    assert len(detail_1["adjustment_logs"]) == 1


def test_m1_56_dashboard_matches_catalog_and_csv_export_rbac(client, db_session):
    _seed_c6_fixture(client, db_session)

    dash = client.get(f"/api/admin/boundaries/dashboard?version={PILOT_CURRENT_VERSION}")
    assert dash.status_code == 200
    d = dash.json()
    assert d["catalog_summary"]["verified_published_pois"] == 3  # v1, v2, bad
    assert d["catalog_summary"]["verified_quality_eligible_pois"] == 2  # only v1 & v2 have valid fields + evidence
    assert d["missing_data_summary"]["missing_verified_evidence_pois"] == 1  # poi-c6-bad
    assert len(d["heatmap_cells"]) >= 2

    csv_res = client.get(f"/api/admin/boundaries/reports/export.csv?version={PILOT_CURRENT_VERSION}")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    text = csv_res.text.lstrip("\ufeff")
    rows = list(csv.DictReader(io.StringIO(text)))
    total_row = next(r for r in rows if r["unit_code"] == "TOTAL")
    assert total_row["boundary_version"] == PILOT_CURRENT_VERSION
    assert int(total_row["eligible_r9_cells"]) == d["coverage"]["totals"]["eligible_r9_cells"]
    assert int(total_row["covered_r9_cells"]) == d["coverage"]["totals"]["covered_r9_cells"]

    # Non-admin RBAC enforcement
    traveler = make_user(db_session, "traveler")
    sign_in(client, traveler)
    assert client.get(f"/api/admin/boundaries/quality/pois?version={PILOT_CURRENT_VERSION}").status_code == 403
    assert client.get(f"/api/admin/boundaries/coverage?version={PILOT_CURRENT_VERSION}").status_code == 403
    assert client.get(f"/api/admin/boundaries/dashboard?version={PILOT_CURRENT_VERSION}").status_code == 403
    assert client.get(f"/api/admin/boundaries/reports/export.csv?version={PILOT_CURRENT_VERSION}").status_code == 403


def test_alembic_0037_upgrade_and_downgrade_on_sqlite(tmp_path: Path):
    db_path = tmp_path / "m1_c6_migration.sqlite3"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)")
        conn.execute(
            "CREATE TABLE pois (id VARCHAR(36) PRIMARY KEY, name VARCHAR(180) NOT NULL, verification_status VARCHAR(24) NOT NULL DEFAULT 'draft', h3_r9 VARCHAR(15))"
        )
        conn.commit()

    env = {
        "PATH": f"{Path(sys.executable).parent};{os.environ.get('PATH', '')}",
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "APP_ENV": "test",
        "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
    }
    assert subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "stamp", "0033_m1_source_evidence"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    ).returncode == 0
    up = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "0038_m1_quality_coverage_kpi"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert up.returncode == 0, up.stderr

    with sqlite3.connect(db_path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        head_ver = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert {
        "poi_quality_snapshots",
        "h3_cell_eligibility_overrides",
        "kpi_periods",
        "kpi_leaderboard_entries",
        "kpi_reward_claims",
        "kpi_adjustment_logs",
    }.issubset(tables)
    assert head_ver == ("0038_m1_quality_coverage_kpi",)

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "downgrade", "0037_m1_mapops_tasks_and_staging"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert down.returncode == 0, down.stderr

    with sqlite3.connect(db_path) as conn:
        tables_down = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        ver_down = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert "kpi_periods" not in tables_down
    assert "poi_quality_snapshots" not in tables_down
    assert ver_down == ("0037_m1_mapops_tasks_and_staging",)
