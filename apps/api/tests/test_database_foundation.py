"""M0-19 Database foundation: SRID 4326, geography meters, Asia/Ho_Chi_Minh, migrations & backup/restore."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Column, MetaData, Table, event
from sqlalchemy.dialects import postgresql

from app.core.config import settings
from app.db.session import attach_postgres_timezone_listener
from app.db.spatial import (
    EARTH_RADIUS_METERS,
    SRID_WGS84,
    PointGeography,
    PointGeometry,
    as_geography,
    distance_meters_expr,
    geodesic_distance_meters,
    make_point_wkt,
)
from app.db.types import APP_TIMEZONE_NAME, UTCDateTime, local_today, to_local_datetime
from app.models.entities import POI

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]


def test_spatial_srid_4326_and_geography_meter_compilation():
    assert SRID_WGS84 == 4326
    assert settings.spatial_srid == 4326
    assert EARTH_RADIUS_METERS == 6_371_008.8

    pg_dialect = postgresql.dialect()
    poi_geom_sql = POI.__table__.c.geom.type.compile(dialect=pg_dialect)
    assert poi_geom_sql.upper() == "GEOMETRY(POINT,4326)"

    geo_type = PointGeography().compile(dialect=pg_dialect)
    assert geo_type.upper() == "GEOGRAPHY(POINT,4326)"

    spatial_table = Table(
        "tmp_spatial",
        MetaData(),
        Column("geom_a", PointGeometry()),
        Column("geom_b", PointGeometry()),
    )
    cast_sql = str(as_geography(spatial_table.c.geom_a).compile(dialect=pg_dialect))
    assert "CAST(" in cast_sql.upper() and "GEOGRAPHY(POINT,4326)" in cast_sql.upper()

    dist_sql = str(distance_meters_expr(spatial_table.c.geom_a, spatial_table.c.geom_b).compile(dialect=pg_dialect))
    assert "ST_Distance(" in dist_sql
    assert dist_sql.upper().count("GEOGRAPHY(POINT,4326)") == 2


def test_wgs84_wkt_validation_and_geodesic_meters():
    assert make_point_wkt(106.6983, 10.7721) == "POINT(106.6983 10.7721)"

    try:
        make_point_wkt(181.0, 10.0)
        raise AssertionError("Expected ValueError for longitude > 180")
    except ValueError:
        pass

    try:
        make_point_wkt(106.7, -95.0)
        raise AssertionError("Expected ValueError for latitude < -90")
    except ValueError:
        pass

    # Ben Thanh Market -> Tan Dinh Church in Ho Chi Minh City (~2.06 km)
    meters = geodesic_distance_meters(10.7721, 106.6983, 10.7891, 106.6908)
    assert 1950.0 <= meters <= 2200.0


def test_canonical_timezone_asia_ho_chi_minh(db_session):
    assert APP_TIMEZONE_NAME == "Asia/Ho_Chi_Minh"
    assert settings.default_timezone == "Asia/Ho_Chi_Minh"

    utc_dt = datetime(2026, 10, 18, 17, 30, tzinfo=timezone.utc)
    vn_dt = to_local_datetime(utc_dt)
    assert vn_dt is not None
    assert vn_dt.utcoffset().total_seconds() == 7 * 3600
    assert vn_dt.year == 2026 and vn_dt.month == 10 and vn_dt.day == 19 and vn_dt.hour == 0
    assert local_today(utc_dt) == date(2026, 10, 19)

    # UTCDateTime stores UTC even on SQLite and restores UTC tzinfo
    dt_type = UTCDateTime()
    bound = dt_type.process_bind_param(vn_dt, db_session.bind.dialect)
    assert bound is not None
    restored = dt_type.process_result_value(bound, db_session.bind.dialect)
    assert restored == utc_dt


def test_postgres_timezone_listener_executes_asia_ho_chi_minh():
    executed: list[tuple[str, tuple[str, ...]]] = []

    class FakeCursor:
        def execute(self, sql, params):
            executed.append((sql, params))

        def close(self):
            pass

    class FakeConnection:
        def __init__(self):
            self.autocommit = False
            self.committed = False

        def cursor(self):
            return FakeCursor()

        def commit(self):
            self.committed = True

    class FakeEngine:
        class dialect:
            name = "postgresql"

    # Verify listener registration helper configures TimeZone cleanly on Postgres dialect
    registered: list = []
    original_listens_for = event.listens_for

    def capture_listener(target, identifier):
        def decorator(fn):
            registered.append((target, identifier, fn))
            return fn

        return decorator

    event.listens_for = capture_listener
    try:
        fake_engine = FakeEngine()
        attach_postgres_timezone_listener(fake_engine, timezone_name="Asia/Ho_Chi_Minh")
        assert len(registered) == 1
        fake_conn = FakeConnection()
        registered[0][2](fake_conn, None)
        assert executed == [("SELECT set_config('TimeZone', %s, false)", ("Asia/Ho_Chi_Minh",))]
        assert fake_conn.committed is True
    finally:
        event.listens_for = original_listens_for


def test_upgrade_empty_sqlite_to_current_schema(tmp_path: Path):
    db_file = tmp_path / "empty.sqlite3"
    command = [sys.executable, "-m", "alembic", "upgrade", "head"]
    env = {**os.environ, "APP_ENV": "test", "DATABASE_URL": f"sqlite:///{db_file.as_posix()}"}
    for _ in range(2):
        result = subprocess.run(command, cwd=API_ROOT, env=env, capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
    script = ScriptDirectory.from_config(Config(str(API_ROOT / "alembic.ini")))
    with sqlite3.connect(db_file) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (script.get_current_head(),)
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"users", "pois", "bookings", "operator_orgs", "itinerary_stops"} <= tables


def test_alembic_single_head_and_migration_on_db_copy(tmp_path: Path):
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0038_m1_quality_coverage_kpi"]

    sqlite_seed = API_ROOT / "local_explorer.sqlite3"
    if not sqlite_seed.exists():
        return

    db_copy = tmp_path / "urbannexa_migration_copy.sqlite3"
    shutil.copy2(sqlite_seed, db_copy)
    env = {
        "PATH": f"{Path(sys.executable).parent};{os.environ.get('PATH', '')}",
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "APP_ENV": "test",
        "DATABASE_URL": f"sqlite:///{db_copy.as_posix()}",
    }
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "head"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgrade.returncode == 0, upgrade.stderr

    current = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "current"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert current.returncode == 0, current.stderr
    assert "0038_m1_quality_coverage_kpi" in current.stdout

    # Verify backup & restore round-trip on the migrated database copy
    backup_file = tmp_path / "urbannexa-copy.sqlite3.bak"
    restored_file = tmp_path / "urbannexa-restored.sqlite3"
    with sqlite3.connect(db_copy) as src_conn, sqlite3.connect(backup_file) as bak_conn:
        src_conn.backup(bak_conn)
    with sqlite3.connect(backup_file) as bak_conn, sqlite3.connect(restored_file) as dst_conn:
        bak_conn.backup(dst_conn)
        tables = {row[0] for row in dst_conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        user_cols = {row[1] for row in dst_conn.execute("PRAGMA table_info(users)")}
        poi_cols = {row[1] for row in dst_conn.execute("PRAGMA table_info(pois)")}
        stop_cols = {row[1] for row in dst_conn.execute("PRAGMA table_info(itinerary_stops)")}
        alembic_ver = dst_conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert {
        "pois",
        "poi_entrances",
        "poi_footprints",
        "poi_footprint_links",
        "poi_aliases",
        "poi_versions",
        "catalog_outbox_events",
        "administrative_units",
        "administrative_boundaries",
        "admin_h3_lookup",
        "mapops_tasks",
        "landmark_assets",
        "landmark_transform_versions",
        "chat_conversations",
        "chat_user_preferences",
        "m1_administrative_units",
        "m1_administrative_boundaries",
        "m1_admin_h3_lookup",
        "map_work_packages",
        "poi_quality_snapshots",
        "kpi_periods",
        "place_source_evidence",
        "operator_orgs",
        "quotes",
        "users",
        "itinerary_legs",
    }.issubset(tables)
    assert "operator_org_id" in user_cols
    assert {
        "stable_key",
        "h3_r9",
        "data_version",
        "admin_unit_id",
        "ward_code",
        "m1_admin_unit_id",
        "m1_boundary_version",
    }.issubset(poi_cols)
    assert {"stop_type", "entrance_id"}.issubset(stop_cols)
    assert alembic_ver == ("0038_m1_quality_coverage_kpi",)


def test_postgres_backup_and_restore_scripts_contract():
    backup_ps1 = (REPO_ROOT / "scripts" / "backup-postgres.ps1").read_text(encoding="utf-8")
    backup_sh = (REPO_ROOT / "scripts" / "backup-postgres.sh").read_text(encoding="utf-8")
    restore_ps1 = (REPO_ROOT / "scripts" / "restore-postgres.ps1").read_text(encoding="utf-8")
    restore_sh = (REPO_ROOT / "scripts" / "restore-postgres.sh").read_text(encoding="utf-8")

    assert "urbannexa-" in backup_ps1 and "--format=custom" in backup_ps1
    assert "urbannexa-" in backup_sh and "--format=custom" in backup_sh
    assert "pg_restore --list" in restore_ps1 and "--exit-on-error" in restore_ps1
    assert "pg_restore --list" in restore_sh and "--exit-on-error" in restore_sh
