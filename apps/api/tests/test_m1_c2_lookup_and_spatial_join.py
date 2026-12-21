"""Functional tests for Cụm 2: M1-36, M1-38, M1-39, and M1-40."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import h3
from geoalchemy2.elements import WKTElement
from shapely.geometry import Polygon, shape
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql

from app.models.admin_geo_entities import (
    BoundaryManifest,
    M1AdministrativeUnit,
    M1AdminH3Lookup,
    POIAdminSnapshot,
)
from app.models.entities import POI
from app.services.catalog.h3_lookup_service import classify_cell_against_geometry, cover_polygon_with_h3
from app.services.catalog.h3_service import latlng_to_h3
from app.services.catalog.pilot_boundaries_fixture import (
    PILOT_CURRENT_VERSION,
    build_current_pilot_boundaries_payload,
    build_current_pilot_units_payload,
)
from app.services.catalog.spatial_join_service import (
    build_postgis_covers_query,
    evaluate_point_assignment,
    load_valid_boundaries,
)
from tests.helpers import make_user, sign_in

API_ROOT = Path(__file__).resolve().parents[1]


def test_m1_36_spatial_join_inside_outside_border_hole_overlap_and_review(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    # 0) Verify real PostGIS SQL generation uses ST_Covers
    pg_sql = str(build_postgis_covers_query("2025.07").compile(dialect=postgresql.dialect()))
    assert "ST_Covers(" in pg_sql

    # 1) Create two adjacent wards (W1 has an interior hole) sharing border lon=106.700
    assert client.post(
        "/api/admin/boundaries/units/import",
        json={
            "version": "v-join",
            "source_name": "Test Join",
            "units": [
                {"code": "079", "name": "TP.HCM", "level": "province"},
                {"code": "07910", "name": "Phường Tây (có lỗ)", "level": "ward", "parent_code": "079"},
                {"code": "07911", "name": "Phường Đông", "level": "ward", "parent_code": "079"},
            ],
        },
    ).status_code == 201

    w1_with_hole = {
        "type": "Polygon",
        "coordinates": [
            [[106.680, 10.765], [106.700, 10.765], [106.700, 10.785], [106.680, 10.785], [106.680, 10.765]],
            [[106.687, 10.772], [106.693, 10.772], [106.693, 10.778], [106.687, 10.778], [106.687, 10.772]],
        ],
    }
    w2_east = {
        "type": "Polygon",
        "coordinates": [
            [[106.700, 10.765], [106.720, 10.765], [106.720, 10.785], [106.700, 10.785], [106.700, 10.765]],
        ],
    }
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json={
            "version": "v-join",
            "source_name": "Test Join",
            "check_overlaps": True,
            "check_gaps": False,
            "publish": True,
            "features": [
                {"unit_code": "07910", "geometry": w1_with_hole},
                {"unit_code": "07911", "geometry": w2_east},
            ],
        },
    ).status_code == 201

    # Add POIs for every spatial case
    pois = [
        POI(id="poi-inside", name="Trong W1", latitude=10.768, longitude=106.684, geom=WKTElement("POINT(106.684 10.768)", srid=4326), category="culture", address="A"),
        POI(id="poi-outside", name="Ngoài vùng", latitude=10.750, longitude=106.650, geom=WKTElement("POINT(106.650 10.750)", srid=4326), category="culture", address="B"),
        POI(id="poi-in-hole", name="Trong lỗ W1", latitude=10.775, longitude=106.690, geom=WKTElement("POINT(106.690 10.775)", srid=4326), category="culture", address="C"),
        POI(id="poi-on-edge", name="Đúng ranh giới", latitude=10.775, longitude=106.700, geom=WKTElement("POINT(106.700 10.775)", srid=4326), category="culture", address="D"),
        POI(id="poi-near-edge", name="Sát biên 0.5m", latitude=10.775, longitude=106.6999955, geom=WKTElement("POINT(106.6999955 10.775)", srid=4326), category="culture", address="E"),
    ]
    db_session.add_all(pois)
    db_session.commit()

    reb = client.post(
        "/api/admin/boundaries/rebuild",
        json={"boundary_version": "v-join", "scope": "full", "activate_version": True, "near_border_meters": 2.0},
    )
    assert reb.status_code == 200
    assert reb.json()["pois"] == {"processed": 5, "assigned": 1, "ambiguous": 2, "outside": 2}

    db_session.expire_all()
    assert db_session.get(POI, "poi-inside").admin_assignment_status == "assigned"
    assert db_session.get(POI, "poi-outside").admin_assignment_status == "outside"
    assert db_session.get(POI, "poi-in-hole").admin_assignment_status == "outside"
    assert db_session.get(POI, "poi-on-edge").admin_assignment_status == "ambiguous"
    assert db_session.get(POI, "poi-on-edge").m1_admin_unit_id is None
    assert db_session.get(POI, "poi-near-edge").admin_assignment_status == "ambiguous"

    # Overlapping polygons case (non-published draft) must also mark intersection points ambiguous
    assert client.post(
        "/api/admin/boundaries/units/import",
        json={
            "version": "v-ov",
            "source_name": "Overlap",
            "units": [
                {"code": "079", "name": "TP.HCM", "level": "province"},
                {"code": "07920", "name": "OV A", "level": "ward", "parent_code": "079"},
                {"code": "07921", "name": "OV B", "level": "ward", "parent_code": "079"},
            ],
        },
    ).status_code == 201
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json={
            "version": "v-ov",
            "source_name": "Overlap",
            "check_overlaps": True,
            "check_gaps": False,
            "publish": False,
            "features": [
                {"unit_code": "07920", "geometry": {"type": "Polygon", "coordinates": [[[106.68, 10.76], [106.70, 10.76], [106.70, 10.78], [106.68, 10.78], [106.68, 10.76]]]}},
                {"unit_code": "07921", "geometry": {"type": "Polygon", "coordinates": [[[106.69, 10.76], [106.71, 10.76], [106.71, 10.78], [106.69, 10.78], [106.69, 10.76]]]}},
            ],
        },
    ).status_code == 201
    ov_bounds = load_valid_boundaries(db_session, "v-ov")
    ov_outcome = evaluate_point_assignment(10.77, 106.695, ov_bounds)
    assert ov_outcome.assignment_status == "ambiguous"
    assert ov_outcome.assignment_reason == "multiple_covering_units"
    assert len(ov_outcome.candidate_units) == 2

    # Admin reviews ambiguous border point -> approves Ward East ('07911')
    w2_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07911", M1AdministrativeUnit.version == "v-join")
    )
    ambiguous_list = client.get("/api/admin/boundaries/assignments?version=v-join&status=ambiguous").json()
    assert {row["poi_id"] for row in ambiguous_list} == {"poi-on-edge", "poi-near-edge"}

    review_res = client.post(
        "/api/admin/boundaries/assignments/poi-on-edge/review",
        json={
            "boundary_version": "v-join",
            "action": "approve_unit",
            "unit_id": w2_unit.id,
            "note": "Verified entrance faces east ward",
        },
    )
    assert review_res.status_code == 200
    assert review_res.json()["assignment_status"] == "assigned"
    assert review_res.json()["admin_unit_code"] == "07911"
    db_session.expire_all()
    assert db_session.get(POI, "poi-on-edge").m1_admin_unit_id == w2_unit.id


def test_m1_38_admin_h3_lookup_multi_unit_cell_not_center_based(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    assert client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json")).status_code == 201
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json=build_current_pilot_boundaries_payload(publish=True).model_dump(mode="json"),
    ).status_code == 201

    reb = client.post(
        "/api/admin/boundaries/rebuild",
        json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [8, 9], "scope": "lookup_only"},
    )
    assert reb.status_code == 200
    assert reb.json()["lookup"]["shared_border_cells"] > 0

    # Find an R9 cell that straddles BOTH 07902 (Sài Gòn) and 07903 (Bến Thành) along lon=106.699
    straddle_cell = latlng_to_h3(10.779, 106.699, 9)
    rows = client.get(
        f"/api/admin/boundaries/lookup?version={PILOT_CURRENT_VERSION}&res=9&cell={straddle_cell}"
    ).json()
    assert len(rows) >= 2
    assert {"07902", "07903"}.issubset({r["unit_code"] for r in rows})
    assert all(r["intersection_type"] == "border" for r in rows)
    assert all(0.0 < r["overlap_ratio"] < 1.0 for r in rows)

    # Verify POI ward assignment never relies on H3 cell center:
    # Check where `straddle_cell`'s center sits vs a point in the opposite ward inside the same cell.
    c_lat, c_lon = h3.cell_to_latlng(straddle_cell)
    bounds = load_valid_boundaries(db_session, PILOT_CURRENT_VERSION)
    # Find a point inside `straddle_cell` on the west side (07903) and east side (07902)
    cell_ring = [(lon, lat) for lat, lon in h3.cell_to_boundary(straddle_cell)]
    cell_poly = Polygon(cell_ring)
    west_ward = next(b for b in bounds if b.unit.code == "07903")
    east_ward = next(b for b in bounds if b.unit.code == "07902")
    pt_in_west_sliver = cell_poly.intersection(west_ward.geom).representative_point()
    pt_in_east_sliver = cell_poly.intersection(east_ward.geom).representative_point()

    out_west = evaluate_point_assignment(pt_in_west_sliver.y, pt_in_west_sliver.x, bounds, near_border_meters=0.5)
    out_east = evaluate_point_assignment(pt_in_east_sliver.y, pt_in_east_sliver.x, bounds, near_border_meters=0.5)
    assert out_west.unit is not None and out_west.unit.code == "07903"
    assert out_east.unit is not None and out_east.unit.code == "07902"
    # Both points share the exact same R9 cell `straddle_cell`, even though the center (c_lat, c_lon) only sits on one side!
    assert latlng_to_h3(pt_in_west_sliver.y, pt_in_west_sliver.x, 9) == straddle_cell
    assert latlng_to_h3(pt_in_east_sliver.y, pt_in_east_sliver.x, 9) == straddle_cell
    assert isinstance(c_lat, float) and isinstance(c_lon, float)


def test_m1_39_core_border_outside_and_polygon_hole_coverage():
    # Large ~2km x 2km polygon with an interior hole ~700m x 700m so core, hole-border, outer-border, and outside all exist at R9
    donut_geojson = {
        "type": "Polygon",
        "coordinates": [
            [[106.680, 10.765], [106.705, 10.765], [106.705, 10.790], [106.680, 10.790], [106.680, 10.765]],
            [[106.689, 10.774], [106.696, 10.774], [106.696, 10.781], [106.689, 10.781], [106.689, 10.774]],
        ],
    }
    donut = shape(donut_geojson)
    covered = cover_polygon_with_h3(donut, res=9)

    cores = [c for c, (kind, _) in covered.items() if kind == "core"]
    borders = [c for c, (kind, _) in covered.items() if kind == "border"]
    assert len(cores) > 0
    assert len(borders) > 0

    # A cell right inside the hole must be classified outside and NOT present in `covered`
    hole_center_cell = latlng_to_h3(10.7775, 106.6925, 9)
    assert hole_center_cell not in covered
    assert classify_cell_against_geometry(hole_center_cell, donut)["classification"] == "outside"

    # A cell straddling the hole boundary must be classified border (not core)
    hole_edge_cell = latlng_to_h3(10.774, 106.6925, 9)
    assert covered[hole_edge_cell][0] == "border"

    # Every interior point in a thin border sliver (where hex centroid is outside polygon) MUST still be covered!
    sliver_points = [
        (10.76502, 106.6925),  # just inside south outer edge
        (10.78998, 106.6925),  # just inside north outer edge
        (10.77398, 106.6925),  # just outside south hole edge (inside donut)
    ]
    for lat, lon in sliver_points:
        c = latlng_to_h3(lat, lon, 9)
        assert c in covered, f"Sliver point ({lat}, {lon}) cell {c} missed in H3 cover!"


def test_m1_40_idempotent_rebuild_version_isolation_rollback_and_poi_hook(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    # Setup v1 (2025.07)
    assert client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json")).status_code == 201
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json=build_current_pilot_boundaries_payload(publish=True).model_dump(mode="json"),
    ).status_code == 201

    # Create a POI through /api/admin/places and verify automatic h3_r9 + boundary assignment hook
    created = client.post(
        "/api/admin/places",
        json={
            "name": "Quán Cà Phê Sài Gòn",
            "category": "food",
            "address": "10 Đồng Khởi",
            "latitude": 10.7798,
            "longitude": 106.6999,
        },
    )
    assert created.status_code == 201
    poi_id = created.json()["id"]
    poi = db_session.get(POI, poi_id)
    assert poi.h3_r9 == latlng_to_h3(10.7798, 106.6999, 9)
    assert poi.m1_boundary_version == PILOT_CURRENT_VERSION
    assert poi.admin_assignment_status == "assigned"

    # Rebuild twice -> idempotent count, zero duplicate rows
    r1 = client.post("/api/admin/boundaries/rebuild", json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [8, 9]}).json()
    r2 = client.post("/api/admin/boundaries/rebuild", json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [8, 9]}).json()
    assert r1["lookup"]["rows_written"] == r2["lookup"]["rows_written"]
    db_rows_v1 = db_session.scalar(
        select(func.count(M1AdminH3Lookup.id)).where(M1AdminH3Lookup.boundary_version == PILOT_CURRENT_VERSION)
    )
    assert db_rows_v1 == r1["lookup"]["rows_written"]

    # Build v2 (2026.01) shifting boundary slightly, initially WITHOUT activating (`activate_version=False`)
    assert client.post(
        "/api/admin/boundaries/units/import",
        json={
            "version": "2026.01",
            "source_name": "V2 Test",
            "units": [
                {"code": "079", "name": "TP.HCM", "level": "province"},
                {"code": "07999", "name": "Phường Mới 2026", "level": "ward", "parent_code": "079"},
            ],
        },
    ).status_code == 201
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json={
            "version": "2026.01",
            "source_name": "V2 Test",
            "publish": True,
            "features": [
                {
                    "unit_code": "07999",
                    "geometry": {"type": "Polygon", "coordinates": [[[106.684, 10.764], [106.715, 10.764], [106.715, 10.796], [106.684, 10.796], [106.684, 10.764]]]},
                }
            ],
        },
    ).status_code == 201

    r_v2_inactive = client.post(
        "/api/admin/boundaries/rebuild",
        json={"boundary_version": "2026.01", "resolutions": [9], "activate_version": False},
    )
    assert r_v2_inactive.status_code == 200

    # Active POI still points to v1 (2025.07), and v1 lookup count is untouched!
    db_session.expire_all()
    assert db_session.get(POI, poi_id).m1_boundary_version == PILOT_CURRENT_VERSION
    assert db_session.scalar(
        select(func.count(M1AdminH3Lookup.id)).where(M1AdminH3Lookup.boundary_version == PILOT_CURRENT_VERSION)
    ) == db_rows_v1

    # Activate v2, then rollback to v1
    assert client.post(
        "/api/admin/boundaries/rebuild",
        json={"boundary_version": "2026.01", "resolutions": [9], "activate_version": True},
    ).status_code == 200
    db_session.expire_all()
    assert db_session.get(POI, poi_id).m1_boundary_version == "2026.01"
    assert db_session.get(POI, poi_id).district == "Phường Mới 2026"

    rb = client.post("/api/admin/boundaries/rollback", json={"target_version": PILOT_CURRENT_VERSION})
    assert rb.status_code == 200
    assert rb.json()["active_boundary_version"] == PILOT_CURRENT_VERSION

    db_session.expire_all()
    restored_poi = db_session.get(POI, poi_id)
    assert restored_poi.m1_boundary_version == PILOT_CURRENT_VERSION
    assert restored_poi.district == "Phường Sài Gòn"
    assert db_session.scalar(select(BoundaryManifest.status).where(BoundaryManifest.version == "2026.01")) == "rolled_back"
    assert db_session.scalar(select(BoundaryManifest.status).where(BoundaryManifest.version == PILOT_CURRENT_VERSION)) == "published"
    assert db_session.scalar(
        select(POIAdminSnapshot.is_current).where(
            POIAdminSnapshot.poi_id == poi_id,
            POIAdminSnapshot.boundary_version == PILOT_CURRENT_VERSION,
        )
    ) is True

    # Moving POI coordinates via PATCH updates h3_r9 and district automatically
    moved = client.patch(
        f"/api/admin/places/{poi_id}",
        json={
            "name": "Quán Cà Phê Sài Gòn",
            "category": "food",
            "address": "10 Hai Bà Trưng",
            "latitude": 10.7891,
            "longitude": 106.6908,
        },
    )
    assert moved.status_code == 200
    db_session.expire_all()
    moved_poi = db_session.get(POI, poi_id)
    assert moved_poi.h3_r9 == latlng_to_h3(10.7891, 106.6908, 9)
    assert moved_poi.district == "Phường Tân Định"


def test_alembic_0034_upgrade_and_downgrade_and_postgres_ddl(tmp_path: Path):
    assert M1AdminH3Lookup.__table__.c.cell_geom.type.compile(dialect=postgresql.dialect()).upper() == "GEOMETRY(MULTIPOLYGON,4326)"

    db_path = tmp_path / "m1_c2_migration.sqlite3"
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
    assert subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "stamp", "0033_m1_source_evidence"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    ).returncode == 0
    assert subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "0035_m1_h3_lookup_and_rebuild"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    ).returncode == 0

    with sqlite3.connect(db_path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        snap_cols = {row[1] for row in conn.execute("PRAGMA table_info(poi_admin_snapshots)")}
        head_ver = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert {"m1_admin_h3_lookup", "index_rebuild_jobs"}.issubset(tables)
    assert {"assignment_reason", "candidate_units", "reviewed_by", "reviewed_at", "review_note"}.issubset(snap_cols)
    assert head_ver == ("0035_m1_h3_lookup_and_rebuild",)

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "downgrade", "0034_m1_admin_h3_foundation"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert down.returncode == 0, down.stderr

    with sqlite3.connect(db_path) as conn:
        tables_down = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        snap_cols_down = {row[1] for row in conn.execute("PRAGMA table_info(poi_admin_snapshots)")}
        ver_down = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert "m1_admin_h3_lookup" not in tables_down
    assert "index_rebuild_jobs" not in tables_down
    assert "candidate_units" not in snap_cols_down
    assert ver_down == ("0034_m1_admin_h3_foundation",)
