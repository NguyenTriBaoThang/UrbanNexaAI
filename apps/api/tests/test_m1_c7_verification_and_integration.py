"""Comprehensive verification, adversarial QA, benchmark smoke, and M2-M5 E2E integration tests (M1-57..63)."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from geoalchemy2.elements import WKTElement
from shapely.geometry import Point, Polygon
from sqlalchemy import select

from app.adapters.routing.provider import MockRoutingProvider
from app.core.enums import ItineraryStatus
from app.models.admin_geo_entities import BoundaryManifest, M1AdministrativeUnit, POIAdminSnapshot
from app.models.entities import Booking, Evidence, Experience, ExperienceSlot, Itinerary, ItineraryStop, POI, Provider
from app.schemas.planner import PlanRequest
from app.services.catalog.admin_boundary_service import import_administrative_units, import_boundary_dataset
from app.services.catalog.dedup_service import evaluate_labeled_pairs, scan_duplicate_candidates
from app.services.catalog.h3_service import latlng_to_h3
from app.services.catalog.hybrid_query_service import query_hybrid_pois, query_pois_along_corridor
from app.services.catalog.index_rebuild_service import rebuild_version_index
from app.services.catalog.pilot_boundaries_fixture import PILOT_CURRENT_VERSION, PILOT_HISTORICAL_VERSION
from app.services.catalog.quality_kpi_service import compute_spatial_coverage, create_or_evaluate_kpi_period
from app.services.planner_service import PlannerService
from tests.helpers import make_user, sign_in

API_ROOT = Path(__file__).resolve().parents[1]


def _make_verified_poi_with_booking_chain(
    db_session,
    *,
    admin,
    traveler,
    poi_id: str = "poi-c7-border",
    lat: float = 10.7798,
    lon: float = 106.6992,
):
    now = datetime.now(timezone.utc)
    provider = Provider(name="C7 Tours", slug=f"c7-tours-{poi_id}", status="verified", verification_status="verified")
    db_session.add(provider)
    db_session.flush()

    poi = POI(
        id=poi_id,
        stable_key=f"sk-{poi_id}",
        name="Điểm Biên Sài Gòn",
        category="heritage",
        district="Quận 1",
        address="01 Công xã Paris",
        description="Di sản trung tâm",
        latitude=lat,
        longitude=lon,
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
        h3_r9=latlng_to_h3(lat, lon, 9),
        source_url="https://urbannexa.ai/sources/c7-border",
        source_attribution="UrbanNexa QA",
        verification_status="verified",
        data_revision=1,
    )
    db_session.add(poi)
    db_session.flush()

    exp = Experience(
        id=f"exp-{poi_id}",
        poi_id=poi.id,
        provider_id=provider.id,
        name="Tour Di sản 45 phút",
        title="Tour Di sản 45 phút",
        description="Khám phá kiến trúc",
        primary_intent="culture",
        intent_tags=["culture"],
        is_hands_on=False,
        duration_min=45,
        price_vnd=120_000,
        price_basis="per_person",
        verification_status="verified",
        data_revision=1,
    )
    slot = ExperienceSlot(
        id=f"slot-{poi_id}",
        experience_id=exp.id,
        start_at=now + timedelta(days=5, hours=2),
        end_at=now + timedelta(days=5, hours=3),
        capacity_total=20,
        available_reported=12,
        status="open",
        confirmed_at=now - timedelta(hours=1),
        expires_at=now + timedelta(days=7),
    )
    db_session.add_all([exp, slot])
    db_session.flush()

    db_session.add_all(
        [
            Evidence(
                source_uri="https://urbannexa.ai/ev/poi-c7",
                source_type="official_website",
                target_type="poi",
                target_id=poi.id,
                target_revision=1,
                fields_covered=["name", "address", "latitude", "longitude", "category"],
                observed_at=now - timedelta(hours=2),
                valid_from=now - timedelta(hours=2),
                expires_at=now + timedelta(days=90),
                verified_by=admin.id,
                verified_at=now - timedelta(hours=1),
                verification_status="verified",
            ),
            Evidence(
                source_uri="https://urbannexa.ai/ev/exp-c7",
                source_type="provider_confirmation",
                target_type="experience",
                target_id=exp.id,
                target_revision=1,
                fields_covered=[
                    "title",
                    "description",
                    "primary_intent",
                    "intent_tags",
                    "is_hands_on",
                    "duration_min",
                    "price_vnd",
                    "price_basis",
                ],
                observed_at=now - timedelta(hours=2),
                valid_from=now - timedelta(hours=2),
                expires_at=now + timedelta(days=90),
                verified_by=admin.id,
                verified_at=now - timedelta(hours=1),
                verification_status="verified",
            ),
            Evidence(
                source_uri="https://urbannexa.ai/ev/slot-c7",
                source_type="provider_confirmation",
                target_type="slot",
                target_id=slot.id,
                target_revision=1,
                fields_covered=["start_at", "end_at", "capacity_total", "available_reported", "status"],
                observed_at=now - timedelta(hours=2),
                valid_from=now - timedelta(hours=2),
                expires_at=now + timedelta(days=7),
                verified_by=admin.id,
                verified_at=now - timedelta(hours=1),
                verification_status="verified",
            ),
        ]
    )
    booking = Booking(
        id=f"bkg-{poi_id}",
        user_id=traveler.id,
        provider_id=provider.id,
        experience_id=exp.id,
        slot_id=slot.id,
        quantity=2,
        amount_vnd=240_000,
        status="confirmed",
    )
    db_session.add(booking)
    db_session.commit()
    return poi, exp, slot, booking


def test_m1_57_boundary_update_shift_and_rollback_drill_preserves_bookings(client, db_session):
    admin = make_user(db_session, "admin")
    traveler = make_user(db_session, "traveler")
    sign_in(client, admin)

    assert client.post("/api/admin/boundaries/pilot/load?include_legacy=true").status_code == 201
    poi, exp, _, booking = _make_verified_poi_with_booking_chain(db_session, admin=admin, traveler=traveler, lon=106.6992)

    assert (
        client.post(
            "/api/admin/boundaries/rebuild",
            json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [8, 9], "activate_version": True},
        ).status_code
        == 200
    )
    db_session.expire_all()
    assert db_session.get(POI, poi.id).m1_boundary_version == PILOT_CURRENT_VERSION
    sg_before = db_session.get(POI, poi.id).m1_admin_unit_id

    # Publish shifted boundary 2025.08-shift moving ward seam to lon=106.6995 (moves poi to 07903 Ben Thanh!)
    v_shift = "2025.08-shift"
    assert (
        client.post(
            "/api/admin/boundaries/units/import",
            json={
                "version": v_shift,
                "source_name": "Shift 2025.08",
                "units": [
                    {"code": "079", "name": "TP HCM", "level": "province"},
                    {"code": "07902", "name": "Phường Sài Gòn", "level": "ward", "parent_code": "079"},
                    {"code": "07903", "name": "Phường Bến Thành", "level": "ward", "parent_code": "079"},
                ],
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/admin/boundaries/datasets/import",
            json={
                "version": v_shift,
                "source_name": "Shift Geo",
                "crs": "EPSG:4326",
                "publish": False,
                "features": [
                    {
                        "unit_code": "07902",
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[106.6995, 10.774], [106.715, 10.774], [106.715, 10.784], [106.6995, 10.784], [106.6995, 10.774]]],
                        },
                    },
                    {
                        "unit_code": "07903",
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[106.684, 10.771], [106.6995, 10.771], [106.6995, 10.784], [106.684, 10.784], [106.684, 10.771]]],
                        },
                    },
                ],
            },
        ).status_code
        == 201
    )

    preview = client.get(f"/api/admin/boundaries/preview-impact?target_version={v_shift}&baseline_version={PILOT_CURRENT_VERSION}").json()
    assert preview["affected_poi_count"] >= 1

    pub = client.post(f"/api/admin/boundaries/manifests/{v_shift}/publish", json={"resolutions": [8, 9]})
    assert pub.status_code == 200
    db_session.expire_all()
    shifted_poi = db_session.get(POI, poi.id)
    assert shifted_poi.m1_boundary_version == v_shift
    assert shifted_poi.m1_admin_unit_id != sg_before  # shifted to 07903

    # Rollback cleanly back to 2025.07 without losing POI.id, Evidence, or Booking
    rb = client.post("/api/admin/boundaries/rollback", json={"target_version": PILOT_CURRENT_VERSION})
    assert rb.status_code == 200
    db_session.expire_all()
    restored = db_session.get(POI, poi.id)
    assert restored.id == poi.id
    assert restored.m1_boundary_version == PILOT_CURRENT_VERSION
    assert restored.m1_admin_unit_id == sg_before
    assert db_session.get(Booking, booking.id).status == "confirmed"
    assert db_session.scalars(select(Evidence).where(Evidence.target_id == poi.id)).first() is not None


def test_m1_58_hole_border_corridor_100pct_recall_precision_vs_geometry(db_session):
    ver = "2025.hole"
    import_administrative_units(
        db_session,
        type(
            "U",
            (),
            {
                "version": ver,
                "source_name": "Hole Fixture",
                "source_uri": None,
                "units": [
                    type("Item", (), {"code": "079", "name": "HCM", "level": "province", "parent_code": None, "version": ver, "is_historical": False, "status": "active", "valid_from": None, "valid_to": None, "source_name": "Hole", "source_uri": None, "metadata_json": {}})(),
                    type("Item", (), {"code": "07990", "name": "Phường Có Lỗ", "level": "ward", "parent_code": "079", "version": ver, "is_historical": False, "status": "active", "valid_from": None, "valid_to": None, "source_name": "Hole", "source_uri": None, "metadata_json": {}})(),
                ],
            },
        )(),
    )
    outer = [[106.690, 10.770], [106.710, 10.770], [106.710, 10.790], [106.690, 10.790], [106.690, 10.770]]
    hole = [[106.696, 10.776], [106.704, 10.776], [106.704, 10.784], [106.696, 10.784], [106.696, 10.776]]
    poly = Polygon(outer, [hole])
    import_boundary_dataset(
        db_session,
        type(
            "D",
            (),
            {
                "version": ver,
                "source_name": "Hole Geo",
                "source_uri": None,
                "license": "ODbL",
                "crs": "EPSG:4326",
                "valid_from": None,
                "valid_to": None,
                "check_overlaps": False,
                "check_gaps": False,
                "publish": True,
                "features": [
                    type(
                        "F",
                        (),
                        {
                            "unit_code": "07990",
                            "geometry": {"type": "Polygon", "coordinates": [outer, hole]},
                            "source_name": None,
                            "source_uri": None,
                            "valid_from": None,
                            "valid_to": None,
                        },
                    )()
                ],
            },
        )(),
    )

    pts = [
        ("poi-h-in-1", 10.773, 106.695),   # inside ring (south of hole)
        ("poi-h-in-2", 10.787, 106.705),   # inside ring (north of hole)
        ("poi-h-hole", 10.780, 106.700),   # strictly inside the hole (MUST be excluded!)
        ("poi-h-edge", 10.770, 106.700),   # exact outer edge (covers=True)
        ("poi-h-out", 10.795, 106.700),    # outside
    ]
    for pid, lat, lon in pts:
        db_session.add(
            POI(
                id=pid,
                name=pid,
                category="heritage",
                address="HCM",
                latitude=lat,
                longitude=lon,
                geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
                h3_r9=latlng_to_h3(lat, lon, 9),
                verification_status="verified",
            )
        )
    db_session.commit()
    rebuild_version_index(db_session, boundary_version=ver, resolutions=[8, 9], activate_version=True)
    db_session.commit()

    unit = db_session.scalar(select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07990", M1AdministrativeUnit.version == ver))
    hybrid = query_hybrid_pois(db_session, admin_unit_id=unit.id, boundary_version=ver, res=9, limit=100)
    hybrid_ids = {item["id"] for item in hybrid["items"]}
    truth_ids = {pid for pid, lat, lon in pts if poly.covers(Point(lon, lat))}

    assert hybrid_ids == truth_ids
    assert "poi-h-hole" not in hybrid_ids
    assert "poi-h-edge" in hybrid_ids


def test_m1_59_adversarial_import_xss_formula_malformed_and_rbac(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)
    assert client.post("/api/admin/boundaries/pilot/load?include_legacy=false").status_code == 201

    cell = latlng_to_h3(10.777, 106.702, 9)
    pkg = client.post(
        "/api/admin/boundaries/work-packages",
        json={
            "title": "Kiểm tra file độc hại",
            "boundary_version": PILOT_CURRENT_VERSION,
            "scope_type": "cell_cluster",
            "cell_ids": [cell],
            "owner_team": "sec-team",
        },
    )
    assert pkg.status_code == 201
    pkg_id = pkg.json()["id"]

    malicious_csv = (
        "external_id,name,category,address,latitude,longitude,source_url\n"
        "adv-1,=CMD|' /C calc'!A0,food,12 Lê Lợi,not_a_float,106.702,javascript:alert(1)\n"
        "adv-2,<script>alert(1)</script>,food,14 Lê Lợi,10.777,106.702,ftp://bad.host\n"
        "adv-3,Điểm Hợp Lệ,coffee,16 Lê Lợi,10.777,106.702,https://urbannexa.ai/ok\n"
    )
    res = client.post(
        f"/api/admin/boundaries/work-packages/{pkg_id}/staging/import",
        json={"format": "csv", "source_name": "malicious.csv", "raw_text": malicious_csv},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["invalid_count"] == 2
    assert len(body["row_errors"]) == 2
    rows_by_key = {r["external_key"]: r for r in body["rows"]}
    assert rows_by_key["adv-1"]["status"] == "invalid"
    assert rows_by_key["adv-2"]["status"] == "invalid"
    assert rows_by_key["adv-3"]["status"] == "pending_review"
    # Live POIs were never mutated by adversarial CSV
    assert db_session.scalar(select(POI).where(POI.stable_key == "adv-3")) is None

    # Non-admin provider/traveler forbidden on all MapOps write/report endpoints
    provider_user = make_user(db_session, "provider")
    sign_in(client, provider_user)
    assert client.post("/api/admin/boundaries/work-packages", json={}).status_code == 403
    assert client.post(f"/api/admin/boundaries/work-packages/{pkg_id}/staging/import", json={"format": "csv", "source_name": "x.csv", "raw_text": "name\nx"}).status_code == 403
    assert client.get(f"/api/admin/boundaries/reports/export.csv?version={PILOT_CURRENT_VERSION}").status_code == 403


def test_m1_61_62_benchmark_smoke_and_recall_guarantee():
    if str(API_ROOT) not in sys.path:
        sys.path.insert(0, str(API_ROOT))
    from scripts.benchmark_m1_hybrid import run_benchmark

    report = run_benchmark(scales=(30, 60))
    for row in report["scaling_benchmarks"]:
        hy = row["strategies"]["hybrid_two_tier"]
        assert hy["recall"] == 1.0
        assert hy["precision"] == 1.0
        assert hy["p50_ms"] >= 0.0
    ab = report["ablations"]
    assert ab["multires_grid_disk_1500m"]["r8_cell_count"] < ab["multires_grid_disk_1500m"]["r9_cell_count"]
    assert ab["dedup_blocking_vs_naive"]["h3_blocked_pairs"] < ab["dedup_blocking_vs_naive"]["naive_all_pairs"]
    assert ab["dedup_blocking_vs_naive"]["heldout_test_split"]["f1"] == 1.0


def test_m1_63_cross_module_m2_m5_version_sync_stale_plan_and_booking_safe(client, db_session):
    admin = make_user(db_session, "admin")
    traveler = make_user(db_session, "traveler", email="e2e-c7@example.test")
    sign_in(client, admin)

    assert client.post("/api/admin/boundaries/pilot/load?include_legacy=false").status_code == 201
    poi, exp, slot, _ = _make_verified_poi_with_booking_chain(
        db_session,
        admin=admin,
        traveler=traveler,
        poi_id="poi-m1-63-sync",
        lat=10.7798,
        lon=106.6992,
    )
    assert (
        client.post(
            "/api/admin/boundaries/rebuild",
            json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [8, 9], "activate_version": True},
        ).status_code
        == 200
    )

    # Read initial sync version across M2, M3, M4
    m2_v1 = client.get("/api/routing/capabilities").json()["catalog_version"]
    m3_v1 = client.get("/api/chat/status").json()["catalog_version"]
    m4_v1 = client.get("/api/journey/pilot").json()["catalog_version"]
    assert m2_v1 == m3_v1 == m4_v1

    # Traveler creates a persisted itinerary (M5 + M2 mock routing) & attaches a confirmed booking
    now = datetime.now(timezone.utc)
    start_at = (now + timedelta(days=5)).replace(minute=0, second=0, microsecond=0)
    end_at = start_at + timedelta(hours=6)
    req = PlanRequest(
        start_at=start_at,
        end_at=end_at,
        group_size=2,
        budget_vnd=500_000,
        transport_mode="driving",
        routing_mode="configured",
        origin_latitude=10.775,
        origin_longitude=106.700,
        destination_latitude=10.775,
        destination_longitude=106.700,
    )
    plan_res = PlannerService(db_session, routing=MockRoutingProvider()).plan(req, traveler.id, persist=True)
    itin_id = plan_res["itinerary_id"]
    assert plan_res["data_version"] == m2_v1
    assert plan_res["route_stale"] is False

    # Link booking to the itinerary and confirm itinerary
    itin_row = db_session.get(Itinerary, itin_id)
    itin_row.status = ItineraryStatus.CONFIRMED.value
    bkg = Booking(
        id="bkg-m1-63-confirmed",
        user_id=traveler.id,
        provider_id=exp.provider_id,
        itinerary_id=itin_id,
        experience_id=exp.id,
        slot_id=slot.id,
        quantity=2,
        amount_vnd=240_000,
        status="confirmed",
    )
    db_session.add(bkg)
    db_session.commit()

    # M1 updates POI coordinates across the Saigon/Ben Thanh border via admin API
    sign_in(client, admin)
    upd = client.patch(
        f"/api/admin/places/{poi.id}",
        json={
            "name": "Điểm Biên Sài Gòn (Dời cổng)",
            "category": "heritage",
            "district": "Quận 1",
            "address": "02 Lê Duẩn",
            "latitude": 10.7798,
            "longitude": 106.6986,  # shifted across 106.699 seam into 07903
            "description": "Đã cập nhật tọa độ cổng mới",
            "image_urls": [],
            "tags": ["heritage"],
            "is_landmark": True,
            "source_url": "https://urbannexa.ai/sources/c7-moved",
        },
    )
    assert upd.status_code == 200

    # Verify M2, M3, M4 immediately see bumped catalog_version
    m2_v2 = client.get("/api/routing/capabilities").json()["catalog_version"]
    m3_v2 = client.get("/api/chat/status").json()["catalog_version"]
    m4_v2 = client.get("/api/journey/pilot").json()["catalog_version"]
    assert m2_v2 != m2_v1 and m2_v2 == m3_v2 == m4_v2

    # Verify M5 itinerary is marked `affected` & `route_stale=True` with route_snapshot invalidated, YET Booking stays confirmed!
    db_session.expire_all()
    itin_after = db_session.get(Itinerary, itin_id)
    assert itin_after.status == ItineraryStatus.AFFECTED.value
    assert itin_after.constraints.get("route_stale") is True
    assert itin_after.constraints.get("route_snapshot") is None
    assert db_session.get(Booking, "bkg-m1-63-confirmed").status == "confirmed"

    # Traveler opens itinerary via M5 API -> sees updated route_stale flag & still can list confirmed bookings
    sign_in(client, traveler)
    get_itin = client.get(f"/api/itineraries/{itin_id}")
    assert get_itin.status_code == 200
    assert get_itin.json()["feasibility_status"] == ItineraryStatus.AFFECTED.value
    assert get_itin.json()["route_stale"] is True
    assert any(b["id"] == "bkg-m1-63-confirmed" and b["status"] == "confirmed" for b in client.get("/api/bookings").json())
