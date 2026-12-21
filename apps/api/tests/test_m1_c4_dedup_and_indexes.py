"""Functional tests for Cụm 4: M1-44, M1-45, M1-46, and M1-47."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.models.admin_geo_entities import M1AdministrativeUnit, POIRedirect
from app.models.entities import (
    Booking,
    Evidence,
    Experience,
    ExperienceSlot,
    Itinerary,
    ItineraryStop,
    POI,
    POIEntrance,
    POIFootprint,
    Provider,
)
from app.services.catalog.h3_service import latlng_to_h3
from app.services.catalog.pilot_boundaries_fixture import (
    PILOT_CURRENT_VERSION,
    build_current_pilot_boundaries_payload,
    build_current_pilot_units_payload,
)
from tests.helpers import make_user, sign_in

API_ROOT = Path(__file__).resolve().parents[1]


def _seed_dedup_fixture(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    assert client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json")).status_code == 201
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json=build_current_pilot_boundaries_payload(publish=True).model_dump(mode="json"),
    ).status_code == 201

    sg_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07902", M1AdministrativeUnit.version == PILOT_CURRENT_VERSION)
    )
    bt_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07903", M1AdministrativeUnit.version == PILOT_CURRENT_VERSION)
    )

    # 1. Cross-border true duplicate pair (~38m apart across Sài Gòn / Bến Thành border, alias + shared osm_id)
    p_dup_sg = POI(
        id="poi-nd-sg",
        name="Nhà thờ Đức Bà Sài Gòn",
        category="heritage",
        district="Phường Sài Gòn",
        m1_admin_unit_id=sg_unit.id,
        m1_boundary_version=PILOT_CURRENT_VERSION,
        address="01 Công xã Paris, Bến Nghé",
        latitude=10.77978,
        longitude=106.69918,
        geom=WKTElement("POINT(106.69918 10.77978)", srid=4326),
        h3_r9=latlng_to_h3(10.77978, 106.69918, 9),
        source_url="https://urbannexa.ai/poi/nha-tho-duc-ba",
        source_attribution="UrbanNexa Verified",
        image_urls=["https://urbannexa.ai/img/nd-main.jpg"],
        details={"osm_id": "way/123456", "aliases": ["Notre-Dame Cathedral Basilica of Saigon"]},
        verification_status="verified",
    )
    p_dup_bt = POI(
        id="poi-nd-bt",
        name="Notre-Dame Cathedral Basilica of Saigon",
        category="culture",
        district="Phường Bến Thành",
        m1_admin_unit_id=bt_unit.id,
        m1_boundary_version=PILOT_CURRENT_VERSION,
        address="1 Công xã Paris",
        latitude=10.77976,
        longitude=106.69883,  # ~38m west across ward border lon=106.699
        geom=WKTElement("POINT(106.69883 10.77976)", srid=4326),
        h3_r9=latlng_to_h3(10.77976, 106.69883, 9),
        source_url="https://urbannexa.ai/poi/notre-dame-osm",
        source_attribution="OSM",
        image_urls=["https://urbannexa.ai/img/nd-alt.jpg"],
        details={"osm_id": "way/123456"},
        verification_status="verified",
    )

    # 2. Same-building / Mall multi-tenant hard negative (~10m apart at 65 Lê Lợi)
    p_mall_a = POI(
        id="poi-mall-uniqlo",
        name="Uniqlo Saigon Centre Tầng 1",
        category="shop",
        district="Phường Bến Thành",
        m1_admin_unit_id=bt_unit.id,
        m1_boundary_version=PILOT_CURRENT_VERSION,
        address="65 Lê Lợi",
        latitude=10.77340,
        longitude=106.70090,
        geom=WKTElement("POINT(106.70090 10.77340)", srid=4326),
        h3_r9=latlng_to_h3(10.77340, 106.70090, 9),
        verification_status="simulated",
    )
    p_mall_b = POI(
        id="poi-mall-starbucks",
        name="Starbucks Saigon Centre Tầng B1",
        category="food",
        district="Phường Bến Thành",
        m1_admin_unit_id=bt_unit.id,
        m1_boundary_version=PILOT_CURRENT_VERSION,
        address="65 Lê Lợi",
        latitude=10.77346,
        longitude=106.70094,
        geom=WKTElement("POINT(106.70094 10.77346)", srid=4326),
        h3_r9=latlng_to_h3(10.77346, 106.70094, 9),
        verification_status="simulated",
    )

    # 3. Different branches of same chain (~160m apart, distinct branch markers / streets)
    p_branch_1 = POI(
        id="poi-hl-cn1",
        name="Highlands Coffee Chi nhánh 1",
        category="coffee",
        district="Phường Sài Gòn",
        m1_admin_unit_id=sg_unit.id,
        m1_boundary_version=PILOT_CURRENT_VERSION,
        address="12 Đồng Khởi",
        latitude=10.7760,
        longitude=106.7030,
        geom=WKTElement("POINT(106.7030 10.7760)", srid=4326),
        h3_r9=latlng_to_h3(10.7760, 106.7030, 9),
        verification_status="simulated",
    )
    p_branch_2 = POI(
        id="poi-hl-cn2",
        name="Highlands Coffee Chi nhánh 2",
        category="coffee",
        district="Phường Sài Gòn",
        m1_admin_unit_id=sg_unit.id,
        m1_boundary_version=PILOT_CURRENT_VERSION,
        address="88 Nguyễn Huệ",
        latitude=10.7746,
        longitude=106.7035,
        geom=WKTElement("POINT(106.7035 10.7746)", srid=4326),
        h3_r9=latlng_to_h3(10.7746, 106.7035, 9),
        verification_status="simulated",
    )

    # 4. Distant same-name POI (>500m away) that must NOT appear in 250m scan
    p_far = POI(
        id="poi-nd-far",
        name="Nhà thờ Đức Bà Sài Gòn",
        category="heritage",
        district="Phường Tân Định",
        address="Xa",
        latitude=10.7900,
        longitude=106.6900,
        geom=WKTElement("POINT(106.6900 10.7900)", srid=4326),
        h3_r9=latlng_to_h3(10.7900, 106.6900, 9),
        verification_status="simulated",
    )

    db_session.add_all([p_dup_sg, p_dup_bt, p_mall_a, p_mall_b, p_branch_1, p_branch_2, p_far])
    db_session.flush()

    now = datetime.now(timezone.utc)
    for pid, uri in (
        ("poi-nd-sg", "https://urbannexa.ai/ev/nd-sg"),
        ("poi-nd-bt", "https://urbannexa.ai/ev/nd-bt"),
    ):
        db_session.add(
            Evidence(
                source_uri=uri,
                source_type="official_website",
                source_label="Heritage Source",
                target_type="poi",
                target_id=pid,
                target_revision=1,
                fields_covered=["name", "address", "latitude", "longitude", "category"],
                observed_at=now - timedelta(hours=1),
                valid_from=now - timedelta(hours=1),
                expires_at=now + timedelta(days=90),
                verification_status="verified",
            )
        )
    db_session.commit()
    return admin


def test_m1_44_cross_border_blocking_and_hard_negatives(client, db_session):
    _seed_dedup_fixture(client, db_session)

    scan = client.post(
        "/api/admin/duplicates/pois/scan",
        json={"search_radius_m": 250.0, "persist_to_queue": True, "include_non_duplicates": True},
    )
    assert scan.status_code == 200
    body = scan.json()
    assert body["auto_merged"] == 0  # never auto-merge!

    items_by_pair = {(row["poi_a_id"], row["poi_b_id"]): row for row in body["items"]}
    dup_key = ("poi-nd-bt", "poi-nd-sg")
    assert dup_key in items_by_pair
    dup = items_by_pair[dup_key]
    assert dup["cross_border"] is True
    assert dup["classification"] == "likely_duplicate"
    assert dup["distance_m"] < 60.0
    assert "cross_border_pair" in dup["reasons"]
    assert "shared_source_id" in dup["reasons"]

    # Hard negatives are distinguished properly
    mall_key = ("poi-mall-starbucks", "poi-mall-uniqlo")
    assert items_by_pair[mall_key]["classification"] == "same_building"
    assert "same_building_distinct_entity" in items_by_pair[mall_key]["reasons"]

    branch_key = ("poi-hl-cn1", "poi-hl-cn2")
    assert items_by_pair[branch_key]["classification"] == "different_branch"
    assert "different_branch_conflict" in items_by_pair[branch_key]["reasons"]

    # Far POI (>500m) must not appear in 250m H3 blocking
    assert all("poi-nd-far" not in pair for pair in items_by_pair)

    # Both cross-border POIs remain active until human review
    assert db_session.get(POI, "poi-nd-bt").verification_status == "verified"
    assert db_session.get(POI, "poi-nd-sg").verification_status == "verified"


def test_m1_45_labeled_precision_recall_confusion_matrix(client, db_session):
    _seed_dedup_fixture(client, db_session)

    eval_res = client.post(
        "/api/admin/duplicates/pois/evaluate",
        json={
            "pairs": [
                {"poi_a_id": "poi-nd-sg", "poi_b_id": "poi-nd-bt", "is_duplicate": True},
                {"poi_a_id": "poi-mall-uniqlo", "poi_b_id": "poi-mall-starbucks", "is_duplicate": False},
                {"poi_a_id": "poi-hl-cn1", "poi_b_id": "poi-hl-cn2", "is_duplicate": False},
                {"poi_a_id": "poi-nd-sg", "poi_b_id": "poi-nd-far", "is_duplicate": False},
            ]
        },
    )
    assert eval_res.status_code == 200
    ev = eval_res.json()
    assert ev["confusion_matrix"] == {"tp": 1, "fp": 0, "tn": 3, "fn": 0}
    assert ev["precision"] == 1.0
    assert ev["recall"] == 1.0
    assert ev["f1"] == 1.0


def test_m1_46_review_queue_merge_split_redirects_and_booking_preserved(client, db_session):
    _seed_dedup_fixture(client, db_session)
    traveler = make_user(db_session, "traveler", email="booker@example.test")

    # Attach Experience, Slot, Booking, Entrance, Footprint, ItineraryStop to the duplicate POI ('poi-nd-bt')
    provider = Provider(name="Heritage Tours", status="verified", verification_status="verified")
    db_session.add(provider)
    db_session.flush()

    exp = Experience(
        id="exp-nd-dup",
        poi_id="poi-nd-bt",
        provider_id=provider.id,
        name="Tour Nhà thờ Đức Bà",
        title="Tour Nhà thờ Đức Bà",
        duration_min=60,
        price_vnd=150_000,
        verification_status="verified",
    )
    now = datetime.now(timezone.utc)
    slot = ExperienceSlot(
        id="slot-nd-dup",
        experience_id=exp.id,
        start_at=now + timedelta(days=3),
        end_at=now + timedelta(days=3, hours=1),
        capacity_total=10,
        available_reported=8,
        status="open",
        confirmed_at=now,
        expires_at=now + timedelta(days=2),
    )
    db_session.add_all([exp, slot])
    db_session.flush()
    db_session.add_all(
        [
            Evidence(
                source_uri="https://urbannexa.ai/ev/exp-nd",
                source_type="provider_confirmation",
                target_type="experience",
                target_id=exp.id,
                target_revision=1,
                fields_covered=["title", "description", "primary_intent", "intent_tags", "is_hands_on", "duration_min", "price_vnd", "price_basis"],
                observed_at=now - timedelta(hours=1),
                valid_from=now - timedelta(hours=1),
                expires_at=now + timedelta(days=90),
                verification_status="verified",
            ),
            Evidence(
                source_uri="https://urbannexa.ai/ev/slot-nd",
                source_type="provider_confirmation",
                target_type="slot",
                target_id=slot.id,
                target_revision=1,
                fields_covered=["start_at", "end_at", "capacity_total", "available_reported", "status"],
                observed_at=now - timedelta(hours=1),
                valid_from=now - timedelta(hours=1),
                expires_at=now + timedelta(days=2),
                verification_status="verified",
            ),
        ]
    )

    booking = Booking(
        id="bkg-nd-1",
        user_id=traveler.id,
        provider_id=provider.id,
        experience_id=exp.id,
        slot_id=slot.id,
        quantity=2,
        amount_vnd=300_000,
        status="confirmed",
    )
    ent = POIEntrance(
        id="ent-nd-dup",
        poi_id="poi-nd-bt",
        label="Cổng phụ Tây",
        latitude=10.77976,
        longitude=106.69883,
        geom=WKTElement("POINT(106.69883 10.77976)", srid=4326),
        is_primary=True,
    )
    fp = POIFootprint(
        id="fp-nd-dup",
        poi_id="poi-nd-bt",
        geom=WKTElement("MULTIPOLYGON(((106.6988 10.7797, 106.6990 10.7797, 106.6990 10.7799, 106.6988 10.7799, 106.6988 10.7797)))", srid=4326),
    )
    itin = Itinerary(
        id="itin-nd-1",
        user_id=traveler.id,
        city="Ho Chi Minh City",
        planned_date=date(2030, 10, 1),
        group_size=2,
        budget_vnd=500_000,
        start_at=now,
        end_at=now + timedelta(hours=3),
    )
    db_session.add_all([booking, ent, fp, itin])
    db_session.flush()
    stop = ItineraryStop(
        id="stop-nd-1",
        itinerary_id=itin.id,
        stop_type="poi_visit",
        poi_id="poi-nd-bt",
        stop_order=1,
        arrival_at=now,
        departure_at=now + timedelta(hours=1),
        cost_vnd=0,
        position=1,
        start_at=now,
        end_at=now + timedelta(hours=1),
    )
    db_session.add(stop)
    db_session.commit()

    # Scan into queue
    assert client.post("/api/admin/duplicates/pois/scan", json={"persist_to_queue": True}).status_code == 200
    queue = client.get("/api/admin/duplicates/pois/queue?status=open").json()
    assert len(queue) == 1
    cand_id = queue[0]["id"]

    # Side-by-side detail shows booking_count, evidence, images
    detail = client.get(f"/api/admin/duplicates/pois/queue/{cand_id}").json()
    assert detail["poi_a"]["id"] == "poi-nd-bt"
    assert detail["poi_a"]["booking_count"] == 1
    assert len(detail["poi_a"]["evidence"]) == 1

    # Merge via review endpoint keeping 'poi-nd-sg'
    merged = client.post(
        f"/api/admin/duplicates/pois/queue/{cand_id}/review",
        json={"action": "merge", "keep_poi_id": "poi-nd-sg", "note": "Cross-border duplicate verified by reviewer"},
    )
    assert merged.status_code == 200
    m_data = merged.json()
    assert m_data["status"] == "merged"
    assert m_data["kept_poi_id"] == "poi-nd-sg"
    assert m_data["experiences_relinked"] == 1
    assert m_data["stops_relinked"] == 1
    assert m_data["entrances"] == 1
    assert m_data["footprints"] == 1
    assert m_data["evidence"] == 1

    # Verify booking, sources, images, redirect, and public GET /api/pois/{old_id}
    db_session.expire_all()
    kept = db_session.get(POI, "poi-nd-sg")
    hidden_dup = db_session.get(POI, "poi-nd-bt")
    assert hidden_dup.verification_status == "hidden"
    assert "https://urbannexa.ai/img/nd-alt.jpg" in (kept.image_urls or [])
    assert len(kept.details.get("merged_sources") or []) == 1

    redir = db_session.scalar(select(POIRedirect).where(POIRedirect.source_poi_id == "poi-nd-bt"))
    assert redir is not None and redir.target_poi_id == "poi-nd-sg"

    # Old POI ID resolves cleanly via redirect on public catalog endpoint
    pub_old = client.get("/api/pois/poi-nd-bt?scope=citywide")
    assert pub_old.status_code == 200
    assert pub_old.json()["id"] == "poi-nd-sg"
    assert pub_old.json()["redirected_from_poi_id"] == "poi-nd-bt"
    assert len(pub_old.json()["experiences"]) == 1

    # Traveler's booking remains valid and accessible
    sign_in(client, traveler)
    bookings_res = client.get("/api/bookings")
    assert bookings_res.status_code == 200
    assert any(b["id"] == "bkg-nd-1" for b in bookings_res.json())

    # Admin also tests split_distinct on a queued candidate + re-merge protection
    sign_in(client, make_user(db_session, "admin"))
    remerge = client.post(
        "/api/admin/duplicates/pois/merge",
        json={"keep_id": "poi-nd-sg", "duplicate_id": "poi-nd-bt", "reason": "Retry merge"},
    )
    assert remerge.status_code == 409
    assert remerge.json()["error"]["code"] == "POI_ALREADY_MERGED"

    # Scan with include_non_duplicates=True to verify split_distinct workflow
    scan2 = client.post(
        "/api/admin/duplicates/pois/scan",
        json={"persist_to_queue": True, "include_non_duplicates": True},
    )
    assert scan2.status_code == 200
    open_q = client.get("/api/admin/duplicates/pois/queue?status=open").json()
    assert len(open_q) >= 1
    split_res = client.post(
        f"/api/admin/duplicates/pois/queue/{open_q[0]['id']}/review",
        json={"action": "split_distinct", "note": "Confirmed separate entities"},
    )
    assert split_res.status_code == 200
    assert split_res.json()["status"] == "split_distinct"


def test_m1_47_index_strategy_explain_and_no_premature_partitioning(client, db_session):
    _seed_dedup_fixture(client, db_session)

    res = client.get(f"/api/admin/boundaries/index-strategy?version={PILOT_CURRENT_VERSION}")
    assert res.status_code == 200
    data = res.json()
    assert "ix_pois_m1_h3_r9_ver_status" in data["indexes"]["pois"]
    assert "ix_pois_m1_boundary_unit_status" in data["indexes"]["pois"]
    assert "btree_h3_status" in data["query_plans"]
    assert "composite_boundary_unit_status" in data["query_plans"]
    assert "lookup_h3_join" in data["query_plans"]
    assert "ST_Covers(" in data["postgis_gist_reference_sql"]["postgis_st_covers"]
    assert "ST_DWithin(" in data["postgis_gist_reference_sql"]["postgis_st_dwithin_500m"]
    assert data["h3_cell_skew"]["total_indexed_pois"] >= 7
    assert data["partitioning_decision"]["physical_h3_partitioning_enabled"] is False


def test_rbac_duplicate_and_index_endpoints_forbid_non_admin(client, db_session):
    traveler = make_user(db_session, "traveler")
    sign_in(client, traveler)
    assert client.post("/api/admin/duplicates/pois/scan", json={}).status_code == 403
    assert client.get("/api/admin/duplicates/pois/queue").status_code == 403
    assert client.get("/api/admin/boundaries/index-strategy").status_code == 403


def test_alembic_0035_upgrade_and_downgrade_on_sqlite(tmp_path: Path):
    db_path = tmp_path / "m1_c4_migration.sqlite3"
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
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "upgrade", "0036_m1_duplicates_and_indexes"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert up.returncode == 0, up.stderr

    with sqlite3.connect(db_path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        poi_indexes = {row[1] for row in conn.execute("PRAGMA index_list('pois')")}
        head_ver = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert {"poi_duplicate_candidates", "poi_redirects"}.issubset(tables)
    assert {"ix_pois_m1_h3_r9_ver_status", "ix_pois_m1_boundary_unit_status"}.issubset(poi_indexes)
    assert head_ver == ("0036_m1_duplicates_and_indexes",)

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(API_ROOT / "alembic.ini"), "downgrade", "0035_m1_h3_lookup_and_rebuild"],
        cwd=API_ROOT, env=env, capture_output=True, text=True, check=False,
    )
    assert down.returncode == 0, down.stderr

    with sqlite3.connect(db_path) as conn:
        tables_down = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        poi_indexes_down = {row[1] for row in conn.execute("PRAGMA index_list('pois')")}
        ver_down = conn.execute("SELECT version_num FROM alembic_version").fetchone()

    assert "poi_duplicate_candidates" not in tables_down
    assert "poi_redirects" not in tables_down
    assert "ix_pois_m1_h3_r9_ver_status" not in poi_indexes_down
    assert ver_down == ("0035_m1_h3_lookup_and_rebuild",)
