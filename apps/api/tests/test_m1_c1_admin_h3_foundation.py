"""Functional tests for Cụm 1: M1-33, M1-34, M1-35, and M1-37."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from geoalchemy2.elements import WKTElement
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.models.admin_geo_entities import BoundaryValidationIssue, M1AdministrativeBoundary, M1AdministrativeUnit
from app.models.entities import POI
from app.services.catalog.h3_service import (
    children_cells,
    compute_h3_hierarchy,
    latlng_to_h3,
    parent_cell,
    resolution_for_zoom,
    rollup_counts_from_r9,
    rollup_unique_pois,
    validate_h3_cell,
)
from app.services.catalog.pilot_boundaries_fixture import (
    PILOT_CURRENT_VERSION,
    PILOT_HISTORICAL_VERSION,
    build_current_pilot_boundaries_payload,
    build_current_pilot_units_payload,
    build_historical_units_payload,
    build_pilot_transition_payload,
)
from tests.helpers import make_user, sign_in

API_ROOT = Path(__file__).resolve().parents[1]


def test_m1_33_admin_units_2tier_and_historical_preserve_leading_zeros(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    # 1) Historical 3-tier import (Province -> Historical District -> Wards)
    hist_res = client.post("/api/admin/boundaries/units/import", json=build_historical_units_payload().model_dump(mode="json"))
    assert hist_res.status_code == 201
    assert hist_res.json()["created_count"] == 6

    # 2) Current 2-tier import (Province -> 4 pilot Wards directly, preserving leading zeros)
    cur_res = client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json"))
    assert cur_res.status_code == 201
    assert cur_res.json()["created_count"] == 5

    # Idempotent re-import updates cleanly without duplicating
    re_res = client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json"))
    assert re_res.status_code == 201
    assert re_res.json()["created_count"] == 0
    assert re_res.json()["updated_count"] == 5

    listed = client.get(f"/api/admin/boundaries/units?version={PILOT_CURRENT_VERSION}").json()
    codes = {row["code"]: row for row in listed}
    assert "079" in codes and codes["079"]["level"] == "province"
    assert {"07901", "07902", "07903", "07904"}.issubset(codes.keys())
    assert all(codes[c]["parent_id"] == codes["079"]["id"] for c in ("07901", "07902", "07903", "07904"))

    # 3) Numeric code (missing string type) must be rejected so leading zeros are never lost
    bad_numeric = client.post(
        "/api/admin/boundaries/units/import",
        json={
            "version": "v-bad-code",
            "source_name": "test",
            "units": [{"code": 79, "name": "HCM", "level": "province"}],
        },
    )
    assert bad_numeric.status_code == 422

    # 4) District unit without is_historical=True must be rejected in current catalog
    bad_district = client.post(
        "/api/admin/boundaries/units/import",
        json={
            "version": "v-bad-district",
            "source_name": "test",
            "units": [
                {"code": "079", "name": "HCM", "level": "province"},
                {"code": "760", "name": "Quận 1", "level": "district", "parent_code": "079", "is_historical": False},
            ],
        },
    )
    assert bad_district.status_code == 422
    assert bad_district.json()["error"]["code"] == "DISTRICT_IS_HISTORICAL_ONLY"


def test_m1_34_boundary_validation_and_issue_queue_no_silent_repair(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    # Valid 4-ward pilot dataset publishes cleanly with 0 issues
    assert client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json")).status_code == 201
    ok_res = client.post(
        "/api/admin/boundaries/datasets/import",
        json=build_current_pilot_boundaries_payload(publish=True).model_dump(mode="json"),
    )
    assert ok_res.status_code == 201
    ok_data = ok_res.json()
    assert ok_data["status"] == "published"
    assert ok_data["summary"] == {
        "total_features": 4,
        "valid_count": 4,
        "invalid_count": 0,
        "overlap_count": 0,
        "gap_count": 0,
    }

    # Broken version: self-intersection bowtie + overlapping units + uncovered internal gap
    broken_units = {
        "version": "v-broken",
        "source_name": "Test Broken",
        "units": [
            {"code": "001", "name": "Tỉnh A", "level": "province"},
            {"code": "00101", "name": "Bowtie Ward", "level": "ward", "parent_code": "001"},
            {"code": "00102", "name": "Overlap Left", "level": "ward", "parent_code": "001"},
            {"code": "00103", "name": "Overlap Right", "level": "ward", "parent_code": "001"},
            {"code": "00104", "name": "Gap Frame North", "level": "ward", "parent_code": "001"},
            {"code": "00105", "name": "Gap Frame South", "level": "ward", "parent_code": "001"},
            {"code": "00106", "name": "Gap Frame West", "level": "ward", "parent_code": "001"},
            {"code": "00107", "name": "Gap Frame East", "level": "ward", "parent_code": "001"},
        ],
    }
    assert client.post("/api/admin/boundaries/units/import", json=broken_units).status_code == 201

    def rect(x0, y0, x1, y1):
        return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}

    bowtie = {
        "type": "Polygon",
        "coordinates": [[[106.60, 10.70], [106.62, 10.72], [106.62, 10.70], [106.60, 10.72], [106.60, 10.70]]],
    }
    broken_dataset = {
        "version": "v-broken",
        "source_name": "Broken Source",
        "crs": "EPSG:4326",
        "check_overlaps": True,
        "check_gaps": True,
        "publish": False,
        "features": [
            {"unit_code": "00101", "geometry": bowtie},
            {"unit_code": "00102", "geometry": rect(106.63, 10.70, 106.65, 10.72)},
            {"unit_code": "00103", "geometry": rect(106.64, 10.70, 106.66, 10.72)},  # overlaps 00102
            # 4 tiles framing an unclaimed gap hole [106.71..106.72] x [10.71..10.72]
            {"unit_code": "00104", "geometry": rect(106.70, 10.72, 106.73, 10.73)},
            {"unit_code": "00105", "geometry": rect(106.70, 10.70, 106.73, 10.71)},
            {"unit_code": "00106", "geometry": rect(106.70, 10.71, 106.71, 10.72)},
            {"unit_code": "00107", "geometry": rect(106.72, 10.71, 106.73, 10.72)},
        ],
    }
    broken_res = client.post("/api/admin/boundaries/datasets/import", json=broken_dataset)
    assert broken_res.status_code == 201
    broken_data = broken_res.json()
    assert broken_data["status"] == "draft"
    assert broken_data["summary"]["invalid_count"] == 1
    assert broken_data["summary"]["overlap_count"] == 1
    assert broken_data["summary"]["gap_count"] >= 1

    issue_types = {item["issue_type"] for item in broken_data["issues"]}
    assert "self_intersection" in issue_types
    assert "overlap" in issue_types
    assert "gap" in issue_types

    # Verify bowtie geometry was NOT silently auto-repaired (`geom` must stay None)
    bowtie_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "00101", M1AdministrativeUnit.version == "v-broken")
    )
    bowtie_bnd = db_session.scalar(
        select(M1AdministrativeBoundary).where(M1AdministrativeBoundary.unit_id == bowtie_unit.id)
    )
    assert bowtie_bnd.is_valid_geom is False
    assert bowtie_bnd.geom is None

    # Cannot publish while blocking issues remain
    pub_fail = client.post("/api/admin/boundaries/datasets/import", json={**broken_dataset, "publish": True})
    assert pub_fail.status_code == 409
    assert pub_fail.json()["error"]["code"] == "BOUNDARY_VALIDATION_FAILED"

    # Resolve one queued issue and verify persistence
    open_issue = db_session.scalar(select(BoundaryValidationIssue).where(BoundaryValidationIssue.version == "v-broken"))
    res_issue = client.post(
        f"/api/admin/boundaries/issues/{open_issue.id}/resolve",
        json={"status": "resolved", "note": "Reviewed and queued for source correction"},
    )
    assert res_issue.status_code == 200
    assert res_issue.json()["status"] == "resolved"


def test_m1_35_merge_split_history_preserves_poi_id_and_versioned_reports(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    assert client.post("/api/admin/boundaries/units/import", json=build_historical_units_payload().model_dump(mode="json")).status_code == 201
    assert client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json")).status_code == 201
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json=build_current_pilot_boundaries_payload(publish=True).model_dump(mode="json"),
    ).status_code == 201

    # Add a simulated split scenario: old unit '26743' splits across '07903' and '07904'
    old_ben_nghe = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "26740", M1AdministrativeUnit.version == PILOT_HISTORICAL_VERSION)
    )
    old_ben_thanh = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "26743", M1AdministrativeUnit.version == PILOT_HISTORICAL_VERSION)
    )

    poi_post = POI(
        id="poi-immutable-post-office",
        name="Bưu điện Trung tâm",
        district="Phường Bến Nghé",
        address="2 Công xã Paris",
        latitude=10.7798,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7798)", srid=4326),
        h3_r9=latlng_to_h3(10.7798, 106.6999, 9),
        category="heritage",
        m1_admin_unit_id=old_ben_nghe.id,
        m1_boundary_version=PILOT_HISTORICAL_VERSION,
        admin_assignment_status="assigned",
    )
    poi_market = POI(
        id="poi-immutable-ben-thanh",
        name="Chợ Bến Thành",
        district="Phường Bến Thành",
        address="Lê Lợi",
        latitude=10.7721,
        longitude=106.6983,
        geom=WKTElement("POINT(106.6983 10.7721)", srid=4326),
        h3_r9=latlng_to_h3(10.7721, 106.6983, 9),
        category="food",
        m1_admin_unit_id=old_ben_thanh.id,
        m1_boundary_version=PILOT_HISTORICAL_VERSION,
        admin_assignment_status="assigned",
    )
    poi_border = POI(
        id="poi-immutable-split-border",
        name="Điểm ranh giới Bến Thành - Cầu Ông Lãnh",
        district="Phường Bến Thành",
        address="Đường biên",
        latitude=10.771,
        longitude=106.690,
        geom=WKTElement("POINT(106.690 10.771)", srid=4326),
        h3_r9=latlng_to_h3(10.771, 106.690, 9),
        category="culture",
        m1_admin_unit_id=old_ben_thanh.id,
        m1_boundary_version=PILOT_HISTORICAL_VERSION,
        admin_assignment_status="assigned",
    )
    db_session.add_all([poi_post, poi_market, poi_border])
    db_session.commit()

    # Transition batch: 26740 -> 07902 (merge/rename) AND 26743 -> {07903, 07904} (split N-N)
    trans_payload = build_pilot_transition_payload().model_dump(mode="json")
    trans_payload["transitions"].append(
        {"old_unit_code": "26743", "new_unit_code": "07904", "transition_type": "split", "share_ratio": 0.25}
    )
    trans_res = client.post("/api/admin/boundaries/transitions", json=trans_payload)
    assert trans_res.status_code == 201
    assert trans_res.json()["reassigned_pois"] == 2
    assert trans_res.json()["ambiguous_pois"] == 1  # border point stays ambiguous, not guessed!

    # POI IDs preserved; current version updated; old address/unit preserved by version!
    db_session.expire_all()
    post_after = db_session.get(POI, "poi-immutable-post-office")
    assert post_after is not None and post_after.m1_boundary_version == PILOT_CURRENT_VERSION
    assert post_after.district == "Phường Sài Gòn"

    border_after = db_session.get(POI, "poi-immutable-split-border")
    assert border_after.m1_admin_unit_id is None
    assert border_after.admin_assignment_status == "ambiguous"

    hist_old = client.get(
        f"/api/admin/boundaries/pois/poi-immutable-post-office/history?version={PILOT_HISTORICAL_VERSION}"
    )
    assert hist_old.status_code == 200
    assert hist_old.json()["snapshots"][0]["admin_unit_code"] == "26740"
    assert "Phường Bến Nghé" in hist_old.json()["snapshots"][0]["address_snapshot"]

    # Reports isolated by version
    rep_old = client.get(f"/api/admin/boundaries/reports?version={PILOT_HISTORICAL_VERSION}").json()
    rep_new = client.get(f"/api/admin/boundaries/reports?version={PILOT_CURRENT_VERSION}").json()
    assert rep_old["total_assigned"] == 3
    assert rep_new["total_assigned"] == 2
    assert rep_new["unassigned_or_ambiguous_count"] == 1

    # Lineage graph check
    sai_gon_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07902", M1AdministrativeUnit.version == PILOT_CURRENT_VERSION)
    )
    lineage = client.get(f"/api/admin/boundaries/units/{sai_gon_unit.id}/lineage").json()
    assert [edge["unit"]["code"] for edge in lineage["merged_from"]] == ["26740"]


def test_m1_37_h3_multires_hierarchy_and_rollup_no_double_counting(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    # Coordinate conversion & valid lowercase hex text
    r9 = latlng_to_h3(10.7798, 106.6999, 9)
    assert isinstance(r9, str) and r9 == r9.lower() and len(r9) <= 15
    assert validate_h3_cell(r9, expected_res=9) == r9

    # Parent/child conversion & zoom mapping
    r8_parent = parent_cell(r9, 8)
    r7_parent = parent_cell(r9, 7)
    assert r9 in children_cells(r8_parent, 9)
    assert resolution_for_zoom(10) == 7
    assert resolution_for_zoom(13) == 8
    assert resolution_for_zoom(15) == 9
    assert resolution_for_zoom(16.5) == 10
    assert resolution_for_zoom(18) == 11

    hierarchy = compute_h3_hierarchy(10.7798, 106.6999, zoom=13)
    assert hierarchy["active_res"] == 8
    assert hierarchy["active_cell"] == r8_parent
    assert hierarchy["logical_parents"]["r8"] == r8_parent
    assert hierarchy["logical_parents"]["r7"] == r7_parent

    # Roll-up invariant: sum(R8) == sum(R9 children) and duplicate POI IDs are never double counted
    sample_r9_counts = {
        latlng_to_h3(10.7798, 106.6999, 9): 3,
        latlng_to_h3(10.7770, 106.6953, 9): 2,
        latlng_to_h3(10.7891, 106.6908, 9): 4,
    }
    r8_rollup = rollup_counts_from_r9(sample_r9_counts, target_res=8)
    assert sum(r8_rollup.values()) == sum(sample_r9_counts.values()) == 9

    poi_rows = [
        ("poi-1", latlng_to_h3(10.7798, 106.6999, 9)),
        ("poi-1", latlng_to_h3(10.7798, 106.6999, 9)),  # duplicate row must not count twice
        ("poi-2", latlng_to_h3(10.7770, 106.6953, 9)),
    ]
    assert sum(rollup_unique_pois(poi_rows, target_res=8).values()) == 2

    # Inspect endpoint works for both coordinates and cell IDs across resolutions
    res_coord = client.get("/api/admin/boundaries/h3/inspect?latitude=10.7798&longitude=106.6999&zoom=15")
    assert res_coord.status_code == 200
    assert res_coord.json()["h3_r9"] == r9
    assert res_coord.json()["active_geometry"]["type"] == "Polygon"

    res_r7 = client.get(f"/api/admin/boundaries/h3/inspect?cell={r7_parent}")
    assert res_r7.status_code == 200
    assert res_r7.json()["parent_r8"] is None
    assert len(res_r7.json()["children_r9"]) == 49


def test_rbac_boundary_endpoints_forbid_non_admin(client, db_session):
    traveler = make_user(db_session, "traveler")
    sign_in(client, traveler)
    res = client.get("/api/admin/boundaries/units")
    assert res.status_code == 403


def test_alembic_0033_upgrade_and_downgrade_on_sqlite_and_postgres_ddl(tmp_path: Path):
    assert M1AdministrativeBoundary.__table__.c.geom.type.compile(dialect=postgresql.dialect()).upper() == "GEOMETRY(MULTIPOLYGON,4326)"

    db_path = tmp_path / "m1_c1_migration.sqlite3"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)")
        conn.execute("CREATE TABLE pois (id VARCHAR(36) PRIMARY KEY, name VARCHAR(180) NOT NULL)")
        conn.commit()

    env = {
        "PATH": f"{Path(sys.executable).parent};{os.environ.get('PATH', '')}",
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "APP_ENV": "test",
        "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
    }
    stamp = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "stamp", "0033_m1_source_evidence"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert stamp.returncode == 0, stamp.stderr

    up = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "0034_m1_admin_h3_foundation"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr

    with sqlite3.connect(db_path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        poi_cols = {row[1] for row in conn.execute("PRAGMA table_info(pois)")}
        head_ver = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert {
        "m1_administrative_units",
        "boundary_manifests",
        "m1_administrative_boundaries",
        "boundary_validation_issues",
        "administrative_unit_history",
        "poi_admin_snapshots",
    }.issubset(tables)
    assert {"m1_admin_unit_id", "m1_boundary_version", "admin_assignment_status"}.issubset(poi_cols)
    assert head_ver == ("0034_m1_admin_h3_foundation",)

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "downgrade", "0033_m1_source_evidence"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert down.returncode == 0, down.stderr

    with sqlite3.connect(db_path) as conn:
        tables_after_down = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        poi_cols_after_down = {row[1] for row in conn.execute("PRAGMA table_info(pois)")}
        ver_after_down = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert "m1_administrative_units" not in tables_after_down
    assert "boundary_manifests" not in tables_after_down
    assert "m1_admin_unit_id" not in poi_cols_after_down
    assert ver_after_down == ("0033_m1_source_evidence",)

    reup = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "0034_m1_admin_h3_foundation"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert reup.returncode == 0, reup.stderr
