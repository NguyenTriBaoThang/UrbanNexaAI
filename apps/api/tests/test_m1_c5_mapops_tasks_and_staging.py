"""Functional tests for Cụm 5: MapOps boundaries UI backend, H3 overlay, work packages & staging (M1-49..52)."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.models.admin_geo_entities import M1AdministrativeUnit, MapWorkPackageScopeLock, POIAdminSnapshot
from app.models.entities import Evidence, POI
from app.services.catalog.h3_service import latlng_to_h3
from app.services.catalog.pilot_boundaries_fixture import (
    PILOT_CURRENT_VERSION,
    PILOT_HISTORICAL_VERSION,
    build_current_pilot_boundaries_payload,
    build_current_pilot_units_payload,
    build_historical_units_payload,
)
from tests.helpers import make_user, sign_in

API_ROOT = Path(__file__).resolve().parents[1]


def _seed_pilot_versions(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    assert (
        client.post(
            "/api/admin/boundaries/units/import",
            json=build_historical_units_payload().model_dump(mode="json"),
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/admin/boundaries/datasets/import",
            json={
                "version": PILOT_HISTORICAL_VERSION,
                "source_name": "Historical 2016 Pilot",
                "crs": "EPSG:4326",
                "publish": True,
                "features": [
                    {
                        "unit_code": "26734",
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[106.684, 10.784], [106.715, 10.784], [106.715, 10.796], [106.684, 10.796], [106.684, 10.784]]],
                        },
                    },
                    {
                        "unit_code": "26740",
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[106.697, 10.774], [106.715, 10.774], [106.715, 10.784], [106.697, 10.784], [106.697, 10.774]]],
                        },
                    },
                    {
                        "unit_code": "26743",
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[106.684, 10.771], [106.697, 10.771], [106.697, 10.784], [106.684, 10.784], [106.684, 10.771]]],
                        },
                    },
                    {
                        "unit_code": "26752",
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[106.684, 10.764], [106.715, 10.764], [106.715, 10.774], [106.697, 10.774], [106.697, 10.771], [106.684, 10.771], [106.684, 10.764]]],
                        },
                    },
                ],
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/admin/boundaries/units/import",
            json=build_current_pilot_units_payload().model_dump(mode="json"),
        ).status_code
        == 201
    )
    # Import current as draft first so we can preview impact before publishing
    assert (
        client.post(
            "/api/admin/boundaries/datasets/import",
            json=build_current_pilot_boundaries_payload(publish=False).model_dump(mode="json"),
        ).status_code
        == 201
    )
    return admin


def test_m1_49_admin_tree_comparison_impact_preview_and_publish_rbac(client, db_session):
    _seed_pilot_versions(client, db_session)

    # Seed POIs inside Saigon & Ben Thanh
    p_sg = POI(
        id="poi-c5-sg",
        stable_key="c5-sg-op",
        name="Nhà hát Thành phố",
        category="heritage",
        address="07 Công trường Lam Sơn",
        latitude=10.7769,
        longitude=106.7032,
        geom=WKTElement("POINT(106.7032 10.7769)", srid=4326),
        h3_r9=latlng_to_h3(10.7769, 106.7032, 9),
        verification_status="verified",
    )
    p_bt = POI(
        id="poi-c5-bt",
        stable_key="c5-bt-mkt",
        name="Chợ Bến Thành",
        category="market",
        address="Lê Lợi",
        latitude=10.7725,
        longitude=106.6980,
        geom=WKTElement("POINT(106.6980 10.7725)", srid=4326),
        h3_r9=latlng_to_h3(10.7725, 106.6980, 9),
        verification_status="verified",
    )
    db_session.add_all([p_sg, p_bt])
    db_session.commit()

    # Build legacy index first
    assert (
        client.post(
            "/api/admin/boundaries/rebuild",
            json={"boundary_version": PILOT_HISTORICAL_VERSION, "resolutions": [8, 9], "activate_version": True},
        ).status_code
        == 200
    )

    # Historical tree preserves 3-tier district hierarchy
    tree_legacy = client.get(f"/api/admin/boundaries/units/tree?version={PILOT_HISTORICAL_VERSION}&q=79")
    assert tree_legacy.status_code == 200
    t_data = tree_legacy.json()
    assert t_data["total_units"] >= 6
    root = t_data["items"][0]
    assert root["code"] == "79"
    assert any(ch["level"] == "district" and ch["is_historical"] is True for ch in root["children"])

    # Search normalized Vietnamese name without diacritics and verify leading zero codes preserved
    tree_search = client.get(f"/api/admin/boundaries/units/tree?version={PILOT_CURRENT_VERSION}&q=ben thanh")
    assert tree_search.status_code == 200
    assert tree_search.json()["items"][0]["code"] == "079"
    wards = [w for prov in tree_search.json()["items"] for w in prov["children"]]
    assert any(w["code"] == "07903" for w in wards)

    # Preview impact of 2025.07 over 2016.01 without mutating POI versions
    preview = client.get(
        f"/api/admin/boundaries/preview-impact?target_version={PILOT_CURRENT_VERSION}&baseline_version={PILOT_HISTORICAL_VERSION}"
    )
    assert preview.status_code == 200
    pv = preview.json()
    assert pv["can_publish"] is True
    assert pv["open_error_issues"] == 0
    assert pv["total_pois_evaluated"] >= 2
    assert pv["affected_poi_count"] >= 2
    db_session.expire_all()
    assert db_session.get(POI, "poi-c5-sg").m1_boundary_version == PILOT_HISTORICAL_VERSION

    # Draft version with open error geometry issue cannot publish
    invalid_ver = "2025.08-bad"
    assert (
        client.post(
            "/api/admin/boundaries/units/import",
            json={
                "version": invalid_ver,
                "source_name": "Bad Draft",
                "units": [
                    {"code": "079", "name": "TP HCM", "level": "province"},
                    {"code": "07902", "name": "Phường Sài Gòn", "level": "ward", "parent_code": "079"},
                ],
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/admin/boundaries/datasets/import",
            json={
                "version": invalid_ver,
                "source_name": "Bad Geo",
                "features": [
                    {
                        "unit_code": "07902",
                        "geometry": {
                            "type": "Polygon",
                            # Bowtie self-intersection
                            "coordinates": [[[106.70, 10.77], [106.71, 10.78], [106.71, 10.77], [106.70, 10.78], [106.70, 10.77]]],
                        },
                    }
                ],
            },
        ).status_code
        == 201
    )
    bad_pub = client.post(f"/api/admin/boundaries/manifests/{invalid_ver}/publish", json={"resolutions": [9]})
    assert bad_pub.status_code == 409
    assert bad_pub.json()["error"]["code"] == "OPEN_BOUNDARY_ISSUES"

    # Valid publish activates 2025.07 and archives historical
    pub = client.post(f"/api/admin/boundaries/manifests/{PILOT_CURRENT_VERSION}/publish", json={"resolutions": [8, 9]})
    assert pub.status_code == 200
    assert pub.json()["status"] == "published"
    assert PILOT_HISTORICAL_VERSION in pub.json()["archived_versions"]
    db_session.expire_all()
    assert db_session.get(POI, "poi-c5-sg").m1_boundary_version == PILOT_CURRENT_VERSION

    # RBAC check: non-admin cannot access tree, preview, or publish
    traveler = make_user(db_session, "traveler")
    sign_in(client, traveler)
    assert client.get(f"/api/admin/boundaries/units/tree?version={PILOT_CURRENT_VERSION}").status_code == 403
    assert client.post(f"/api/admin/boundaries/manifests/{PILOT_CURRENT_VERSION}/publish", json={}).status_code == 403


def test_m1_50_h3_overlay_zoom_res_and_multi_unit_border_cell_inspector(client, db_session):
    _seed_pilot_versions(client, db_session)
    assert (
        client.post(f"/api/admin/boundaries/manifests/{PILOT_CURRENT_VERSION}/publish", json={"resolutions": [8, 9]}).status_code
        == 200
    )

    # Border POI on Ben Thanh side (west of lon=106.699) inside shared Saigon/Ben Thanh border hex
    border_poi_bt = POI(
        id="poi-c5-border-bt",
        name="Cổng Tây Công viên",
        category="park",
        address="Gần 106.699",
        latitude=10.7785,
        longitude=106.6987,
        geom=WKTElement("POINT(106.6987 10.7785)", srid=4326),
        h3_r9=latlng_to_h3(10.7785, 106.6987, 9),
        verification_status="verified",
    )
    db_session.add(border_poi_bt)
    db_session.commit()
    assert (
        client.post(
            "/api/admin/boundaries/rebuild",
            json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [8, 9], "activate_version": True},
        ).status_code
        == 200
    )

    # Zoom-to-res overlay checks (zoom 15 -> R9, zoom 12.5 -> R8)
    ov_r9 = client.get(f"/api/admin/boundaries/h3/overlay?version={PILOT_CURRENT_VERSION}&zoom=15.0")
    assert ov_r9.status_code == 200
    assert ov_r9.json()["res"] == 9
    features = ov_r9.json()["feature_collection"]["features"]
    border_hexes = [f for f in features if f["properties"]["intersection_type"] == "border"]
    core_hexes = [f for f in features if f["properties"]["intersection_type"] == "core"]
    assert border_hexes and core_hexes

    ov_r8 = client.get(f"/api/admin/boundaries/h3/overlay?version={PILOT_CURRENT_VERSION}&zoom=12.5")
    assert ov_r8.status_code == 200
    assert ov_r8.json()["res"] == 8

    ov_r7 = client.get(f"/api/admin/boundaries/h3/overlay?version={PILOT_CURRENT_VERSION}&zoom=10.0")
    assert ov_r7.status_code == 200
    assert ov_r7.json()["res"] == 7
    assert ov_r7.json()["feature_collection"]["features"]

    # Click the border hex containing our border POI and verify multi-unit list + coordinate-true unit
    target_cell = border_poi_bt.h3_r9
    detail = client.get(f"/api/admin/boundaries/h3/cells/{target_cell}?version={PILOT_CURRENT_VERSION}")
    assert detail.status_code == 200
    d = detail.json()
    assert d["intersection_type"] == "border"
    assert len(d["units"]) >= 2  # intersects multiple wards across 106.699
    poi_entry = next(p for p in d["pois"] if p["id"] == "poi-c5-border-bt")
    assert poi_entry["true_admin_unit_code"] == "07903"  # Phường Bến Thành by coordinate, NOT hex center


def test_m1_51_work_package_exclusive_locks_disputes_and_reassignment(client, db_session):
    _seed_pilot_versions(client, db_session)
    assert (
        client.post(f"/api/admin/boundaries/manifests/{PILOT_CURRENT_VERSION}/publish", json={"resolutions": [8, 9]}).status_code
        == 200
    )

    sg_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07902", M1AdministrativeUnit.version == PILOT_CURRENT_VERSION)
    )
    bt_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07903", M1AdministrativeUnit.version == PILOT_CURRENT_VERSION)
    )

    cell_1 = latlng_to_h3(10.7770, 106.7020, 9)
    cell_border = latlng_to_h3(10.7785, 106.6990, 9)

    # Team Alpha claims full cell_cluster on cell_1
    pkg1 = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Khảo sát cụm Lõi Sài Gòn",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_cluster",
            "cell_ids": [cell_1],
            "owner_team": "team-alpha",
            "notes": "Khảo sát đợt 1",
        },
    )
    assert pkg1.status_code == 201
    pkg1_id = pkg1.json()["id"]

    # Team Beta cannot claim overlapping open cell_cluster OR cell_unit_intersection on cell_1
    dup_cluster = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Xung đột cụm",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_cluster",
            "cell_ids": [cell_1],
            "owner_team": "team-beta",
        },
    )
    assert dup_cluster.status_code == 409
    assert dup_cluster.json()["error"]["code"] == "WORK_PACKAGE_SCOPE_CONFLICT"

    dup_inter = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Xung đột giao cắt",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_unit_intersection",
            "unit_id": sg_unit.id,
            "cell_ids": [cell_1],
            "owner_team": "team-beta",
        },
    )
    assert dup_inter.status_code == 409

    # Two teams CAN claim disjoint cell_unit_intersection scopes of the SAME border cell
    pkg_sg = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Biên Sài Gòn",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_unit_intersection",
            "unit_id": sg_unit.id,
            "cell_ids": [cell_border],
            "owner_team": "team-sg",
        },
    )
    assert pkg_sg.status_code == 201

    pkg_bt = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Biên Bến Thành",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_unit_intersection",
            "unit_id": bt_unit.id,
            "cell_ids": [cell_border],
            "owner_team": "team-bt",
        },
    )
    assert pkg_bt.status_code == 201

    # Same cell + same unit_id conflicts!
    pkg_sg_dup = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Trùng phần giao Sài Gòn",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_unit_intersection",
            "unit_id": sg_unit.id,
            "cell_ids": [cell_border],
            "owner_team": "team-gamma",
        },
    )
    assert pkg_sg_dup.status_code == 409

    # Open dispute, reassign, and resolve with audit event history
    disp = client.post(
        f"/api/admin/boundaries/work-packages/{pkg1_id}/dispute",
        json={"action": "open", "note": "Cần rà lại mép đường"},
    )
    assert disp.status_code == 200
    assert disp.json()["status"] == "disputed"

    # Cannot complete while disputed
    assert (
        client.post(
            f"/api/admin/boundaries/work-packages/{pkg1_id}/complete",
            json={"note": "Thử nghiệm thu khi đang tranh chấp"},
        ).status_code
        == 409
    )

    reass = client.post(
        f"/api/admin/boundaries/work-packages/{pkg1_id}/reassign",
        json={"owner_team": "team-delta", "note": "Điều chuyển cho tổ thực địa mới"},
    )
    assert reass.status_code == 200
    assert reass.json()["owner_team"] == "team-delta"

    resolved = client.post(
        f"/api/admin/boundaries/work-packages/{pkg1_id}/dispute",
        json={"action": "resolve", "note": "Đã xác nhận ranh công viên", "resolved_status": "in_review"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "in_review"

    detail = client.get(f"/api/admin/boundaries/work-packages/{pkg1_id}").json()
    event_types = [e["event_type"] for e in detail["events"]]
    assert {"created", "dispute_opened", "reassigned", "dispute_resolved"}.issubset(set(event_types))


def test_m1_52_staging_csv_geojson_dedup_diff_errors_and_package_acceptance(client, db_session):
    _seed_pilot_versions(client, db_session)
    assert (
        client.post(f"/api/admin/boundaries/manifests/{PILOT_CURRENT_VERSION}/publish", json={"resolutions": [8, 9]}).status_code
        == 200
    )

    # Seed existing verified POI to verify no silent overwrite and before/after diff
    existing_poi = POI(
        id="poi-c5-exist",
        stable_key="ext-opera-01",
        name="Nhà hát Thành phố",
        category="heritage",
        address="Số 7 Lam Sơn cũ",
        latitude=10.7769,
        longitude=106.7032,
        geom=WKTElement("POINT(106.7032 10.7769)", srid=4326),
        h3_r9=latlng_to_h3(10.7769, 106.7032, 9),
        verification_status="verified",
    )
    db_session.add(existing_poi)
    db_session.commit()

    target_cell = existing_poi.h3_r9
    pkg = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Bổ sung POI quanh Nhà hát",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_cluster",
            "cell_ids": [target_cell],
            "owner_team": "team-survey-1",
        },
    )
    assert pkg.status_code == 201
    pkg_id = pkg.json()["id"]

    # CSV with: (1) update matching existing_poi, (2) new valid POI, (3) malformed row with invalid latitude
    csv_body = (
        "external_id,name,category,address,latitude,longitude,source_url,custom_surveyor\n"
        "ext-opera-01,Nhà hát Thành phố,heritage,07 Công trường Lam Sơn,10.7769,106.7032,https://urbannexa.ai/opera,Minh\n"
        "ext-cafe-new,Cà phê Cửa Đông,coffee,18 Đồng Khởi,10.7766,106.7034,https://urbannexa.ai/cafe,Lan\n"
        "ext-bad-row,Điểm lỗi tọa độ,food,No Where,999.0,106.7034,http://insecure.example,Minh\n"
    )
    imp = client.post(
        f"/api/admin/boundaries/work-packages/{pkg_id}/staging/import",
        json={"format": "csv", "source_name": "khao_sat_dot_1.csv", "raw_text": csv_body},
    )
    assert imp.status_code == 200
    imp_data = imp.json()
    assert imp_data["imported_count"] == 3
    assert imp_data["invalid_count"] == 1
    assert len(imp_data["row_errors"]) == 1
    assert imp_data["row_errors"][0]["row_number"] == 3

    # Verify live catalog POI was NOT overwritten directly, raw columns & diffs are preserved
    db_session.expire_all()
    assert db_session.get(POI, "poi-c5-exist").address == "Số 7 Lam Sơn cũ"

    rows_by_key = {r["external_key"]: r for r in imp_data["rows"]}
    upd_row = rows_by_key["ext-opera-01"]
    assert upd_row["matched_poi_id"] == "poi-c5-exist"
    assert upd_row["raw_payload"]["custom_surveyor"] == "Minh"
    assert upd_row["diff_summary"]["mode"] == "update_existing"
    assert "address" in upd_row["diff_summary"]["changed_fields"]
    assert upd_row["diff_summary"]["fields"]["address"]["before"] == "Số 7 Lam Sơn cũ"
    assert upd_row["diff_summary"]["fields"]["address"]["after"] == "07 Công trường Lam Sơn"

    new_row = rows_by_key["ext-cafe-new"]
    assert new_row["diff_summary"]["mode"] == "new_poi"
    bad_row = rows_by_key["ext-bad-row"]
    assert bad_row["status"] == "invalid"

    # Repeat import of exact CSV creates ZERO duplicates
    imp_repeat = client.post(
        f"/api/admin/boundaries/work-packages/{pkg_id}/staging/import",
        json={"format": "csv", "source_name": "khao_sat_dot_1.csv", "raw_text": csv_body},
    )
    assert imp_repeat.status_code == 200
    assert imp_repeat.json()["imported_count"] == 0
    assert imp_repeat.json()["skipped_duplicate_count"] == 3

    # Also test GeoJSON import into same package
    geojson_body = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": "ext-geojson-1",
                    "geometry": {"type": "Point", "coordinates": [106.7031, 10.7768]},
                    "properties": {"name": "Điểm GeoJSON", "category": "culture", "address": "12 Đồng Khởi"},
                }
            ],
        }
    )
    imp_gj = client.post(
        f"/api/admin/boundaries/work-packages/{pkg_id}/staging/import",
        json={"format": "geojson", "source_name": "bo_sung.geojson", "raw_text": geojson_body},
    )
    assert imp_gj.status_code == 200
    assert imp_gj.json()["imported_count"] == 1
    gj_row = imp_gj.json()["rows"][0]

    # Invalid row cannot be approved
    assert (
        client.post(
            f"/api/admin/boundaries/work-packages/{pkg_id}/staging/{bad_row['id']}/review",
            json={"decision": "approve_new", "note": "Thử duyệt dòng lỗi"},
        ).status_code
        == 422
    )

    # Reject invalid row, approve valid rows
    assert (
        client.post(
            f"/api/admin/boundaries/work-packages/{pkg_id}/staging/{bad_row['id']}/review",
            json={"decision": "reject", "note": "Sai lat + HTTP"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/admin/boundaries/work-packages/{pkg_id}/staging/{upd_row['id']}/review",
            json={"decision": "approve_update", "note": "Khớp địa chỉ mới"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/admin/boundaries/work-packages/{pkg_id}/staging/{new_row['id']}/review",
            json={"decision": "approve_new", "note": "Quán mới đủ nguồn"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/admin/boundaries/work-packages/{pkg_id}/staging/{gj_row['id']}/review",
            json={"decision": "approve_new", "note": "Từ GeoJSON"},
        ).status_code
        == 200
    )

    # Accept & complete the package: promotes to pending (not force-verified!), records Evidence, frees scope lock
    done = client.post(
        f"/api/admin/boundaries/work-packages/{pkg_id}/complete",
        json={"note": "Nghiệm thu đợt 1"},
    )
    assert done.status_code == 200
    done_data = done.json()
    assert done_data["package"]["status"] == "completed"
    assert len(done_data["created_poi_ids"]) == 2
    assert done_data["updated_poi_ids"] == ["poi-c5-exist"]

    db_session.expire_all()
    updated_exist = db_session.get(POI, "poi-c5-exist")
    assert updated_exist.address == "07 Công trường Lam Sơn"
    assert updated_exist.verification_status == "pending"  # waits moderation, never skips verification!
    assert db_session.scalars(select(Evidence).where(Evidence.target_id == "poi-c5-exist")).first() is not None
    assert db_session.scalars(select(POIAdminSnapshot).where(POIAdminSnapshot.poi_id == done_data["created_poi_ids"][0])).first() is not None

    # Scope lock was released so another team can create a new package on the same cell
    assert db_session.scalars(select(MapWorkPackageScopeLock).where(MapWorkPackageScopeLock.package_id == pkg_id)).first() is None
    pkg_next = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Đợt khảo sát 2",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_cluster",
            "cell_ids": [target_cell],
            "owner_team": "team-survey-2",
        },
    )
    assert pkg_next.status_code == 201


def test_alembic_0036_upgrade_and_downgrade_on_sqlite(tmp_path: Path):
    db_path = tmp_path / "m1_c5_migration.sqlite3"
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
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "0037_m1_mapops_tasks_and_staging"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert up.returncode == 0, up.stderr

    with sqlite3.connect(db_path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        head_ver = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert {
        "map_work_packages",
        "map_work_package_locks",
        "map_work_package_events",
        "map_staging_rows",
    }.issubset(tables)
    assert head_ver == ("0037_m1_mapops_tasks_and_staging",)

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "downgrade", "0036_m1_duplicates_and_indexes"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert down.returncode == 0, down.stderr

    with sqlite3.connect(db_path) as conn:
        tables_down = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        ver_down = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert "map_work_packages" not in tables_down
    assert "map_staging_rows" not in tables_down
    assert ver_down == ("0036_m1_duplicates_and_indexes",)
