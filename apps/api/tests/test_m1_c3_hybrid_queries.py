"""Functional tests for Cụm 3: M1-41, M1-42, M1-43, and M1-48."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import h3
from geoalchemy2.elements import WKTElement
from shapely.geometry import Polygon
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.db.spatial import geodesic_distance_meters
from app.models.admin_geo_entities import M1AdministrativeUnit
from app.models.entities import Evidence, POI
from app.services.catalog.h3_service import latlng_to_h3
from app.services.catalog.hybrid_query_service import (
    build_postgis_dwithin_filter,
    ground_truth_poi_ids_in_unit,
)
from app.services.catalog.pilot_boundaries_fixture import (
    PILOT_CURRENT_VERSION,
    build_current_pilot_boundaries_payload,
    build_current_pilot_units_payload,
)
from app.services.catalog.spatial_join_service import load_valid_boundaries
from tests.helpers import make_user, sign_in


def _seed_pilot_with_pois(client, db_session):
    admin = make_user(db_session, "admin")
    sign_in(client, admin)

    assert client.post("/api/admin/boundaries/units/import", json=build_current_pilot_units_payload().model_dump(mode="json")).status_code == 201
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json=build_current_pilot_boundaries_payload(publish=True).model_dump(mode="json"),
    ).status_code == 201

    # Also compute a point inside 07902 (Sài Gòn) sliver whose H3 cell straddles 07902 & 07903
    straddle_cell = latlng_to_h3(10.779, 106.699, 9)
    cell_poly = Polygon([(lon, lat) for lat, lon in h3.cell_to_boundary(straddle_cell)])
    bounds = load_valid_boundaries(db_session, PILOT_CURRENT_VERSION)
    east_ward = next(b for b in bounds if b.unit.code == "07902")
    sliver_pt = cell_poly.intersection(east_ward.geom).representative_point()

    now = datetime.now(timezone.utc)
    pois = [
        POI(
            id="poi-sg-core",
            stable_key="sg-core",
            name="Bưu điện Trung tâm",
            district="Phường Sài Gòn",
            address="2 Công xã Paris",
            latitude=10.7798,
            longitude=106.6999,
            geom=WKTElement("POINT(106.6999 10.7798)", srid=4326),
            h3_r9=latlng_to_h3(10.7798, 106.6999, 9),
            category="heritage",
            source_url="https://urbannexa.ai/poi/buu-dien",
            source_attribution="UrbanNexa Verified",
            verification_status="verified",
        ),
        POI(
            id="poi-sg-border-sliver",
            stable_key="sg-sliver",
            name="Điểm mép biên Sài Gòn",
            district="Phường Sài Gòn",
            address="Mép Công xã Paris",
            latitude=sliver_pt.y,
            longitude=sliver_pt.x,
            geom=WKTElement(f"POINT({sliver_pt.x} {sliver_pt.y})", srid=4326),
            h3_r9=latlng_to_h3(sliver_pt.y, sliver_pt.x, 9),
            category="culture",
            verification_status="simulated",
        ),
        POI(
            id="poi-bt-market",
            stable_key="bt-market",
            name="Chợ Bến Thành",
            district="Phường Bến Thành",
            address="Lê Lợi",
            latitude=10.7721,
            longitude=106.6983,
            geom=WKTElement("POINT(106.6983 10.7721)", srid=4326),
            h3_r9=latlng_to_h3(10.7721, 106.6983, 9),
            category="food",
            verification_status="simulated",
        ),
        POI(
            id="poi-bt-dinh",
            stable_key="bt-dinh",
            name="Dinh Độc Lập",
            district="Phường Bến Thành",
            address="135 Nam Kỳ Khởi Nghĩa",
            latitude=10.7770,
            longitude=106.6953,
            geom=WKTElement("POINT(106.6953 10.7770)", srid=4326),
            h3_r9=latlng_to_h3(10.7770, 106.6953, 9),
            category="heritage",
            verification_status="simulated",
        ),
        POI(
            id="poi-td-church",
            stable_key="td-church",
            name="Nhà thờ Tân Định",
            district="Phường Tân Định",
            address="289 Hai Bà Trưng",
            latitude=10.7891,
            longitude=106.6908,
            geom=WKTElement("POINT(106.6908 10.7891)", srid=4326),
            h3_r9=latlng_to_h3(10.7891, 106.6908, 9),
            category="heritage",
            verification_status="simulated",
        ),
        POI(
            id="poi-col-museum",
            stable_key="col-museum",
            name="Bảo tàng Mỹ thuật",
            district="Phường Cầu Ông Lãnh",
            address="97A Phó Đức Chính",
            latitude=10.7699,
            longitude=106.6992,
            geom=WKTElement("POINT(106.6992 10.7699)", srid=4326),
            h3_r9=latlng_to_h3(10.7699, 106.6992, 9),
            category="culture",
            verification_status="simulated",
        ),
        POI(
            id="poi-outside-pilot",
            stable_key="outside-pilot",
            name="Điểm ngoài ranh pilot",
            district="Ngoài vùng",
            address="Xa trung tâm",
            latitude=10.7300,
            longitude=106.6400,
            geom=WKTElement("POINT(106.6400 10.7300)", srid=4326),
            h3_r9=latlng_to_h3(10.7300, 106.6400, 9),
            category="nature",
            verification_status="simulated",
        ),
    ]
    db_session.add_all(pois)
    db_session.flush()
    db_session.add(
        Evidence(
            source_uri="https://urbannexa.ai/ev/buu-dien",
            source_type="official_website",
            source_label="Official Heritage Site",
            target_type="poi",
            target_id="poi-sg-core",
            target_revision=1,
            fields_covered=["name", "address", "latitude", "longitude", "category"],
            observed_at=now - timedelta(hours=2),
            valid_from=now - timedelta(hours=2),
            expires_at=now + timedelta(days=90),
            verification_status="verified",
        )
    )
    db_session.commit()

    # Rebuild only R9 first so we can also test R8 fallback behavior!
    assert client.post(
        "/api/admin/boundaries/rebuild",
        json={"boundary_version": PILOT_CURRENT_VERSION, "resolutions": [9], "near_border_meters": 0.5},
    ).status_code == 200

    units = {
        u.code: u
        for u in db_session.scalars(
            select(M1AdministrativeUnit).where(M1AdministrativeUnit.version == PILOT_CURRENT_VERSION)
        ).all()
    }
    return units


def test_m1_41_two_tier_h3_matches_ground_truth_geometry_and_fallback(client, db_session):
    units = _seed_pilot_with_pois(client, db_session)

    # Verify each ward + parent province matches ground-truth full geometry with 100% recall & 100% precision
    for code in ("079", "07901", "07902", "07903", "07904"):
        unit = units[code]
        res = client.get(
            f"/api/pois/hybrid?admin_unit_id={unit.id}&boundary_version={PILOT_CURRENT_VERSION}&res=9"
        )
        assert res.status_code == 200
        body = res.json()
        assert body["query_strategy"] == "two_tier_h3"
        assert body["fallback_used"] is False

        returned_ids = {item["id"] for item in body["items"]}
        expected_ids = ground_truth_poi_ids_in_unit(
            db_session, admin_unit_id=unit.id, boundary_version=PILOT_CURRENT_VERSION
        )
        assert returned_ids == expected_ids
        assert "poi-outside-pilot" not in returned_ids

    # Specifically confirm border sliver POI belongs to Sài Gòn (07902) and NOT Bến Thành (07903)
    sg_ids = {item["id"] for item in client.get(f"/api/pois/hybrid?admin_unit_id={units['07902'].id}").json()["items"]}
    bt_ids = {item["id"] for item in client.get(f"/api/pois/hybrid?admin_unit_id={units['07903'].id}").json()["items"]}
    assert {"poi-sg-core", "poi-sg-border-sliver"}.issubset(sg_ids)
    assert "poi-sg-border-sliver" not in bt_ids

    # Fallback when lookup at res=8 is not built yet -> must fall back seamlessly and still match ground truth
    fb_res = client.get(
        f"/api/pois/hybrid?admin_unit_id={units['07902'].id}&boundary_version={PILOT_CURRENT_VERSION}&res=8"
    )
    assert fb_res.status_code == 200
    fb_body = fb_res.json()
    assert fb_body["query_strategy"] == "spatial_fallback"
    assert fb_body["fallback_used"] is True
    assert {item["id"] for item in fb_body["items"]} == sg_ids

    # Donut polygon with hole: POI inside hole must NOT be returned by two-tier H3 query
    assert client.post(
        "/api/admin/boundaries/units/import",
        json={
            "version": "v-hole",
            "source_name": "Hole Test",
            "units": [
                {"code": "079", "name": "TP.HCM", "level": "province"},
                {"code": "07950", "name": "Phường Có Lỗ", "level": "ward", "parent_code": "079"},
            ],
        },
    ).status_code == 201
    donut = {
        "type": "Polygon",
        "coordinates": [
            [[106.680, 10.765], [106.705, 10.765], [106.705, 10.790], [106.680, 10.790], [106.680, 10.765]],
            [[106.693, 10.775], [106.697, 10.775], [106.697, 10.779], [106.693, 10.779], [106.693, 10.775]],
        ],
    }
    assert client.post(
        "/api/admin/boundaries/datasets/import",
        json={
            "version": "v-hole",
            "source_name": "Hole Test",
            "publish": False,
            "features": [{"unit_code": "07950", "geometry": donut}],
        },
    ).status_code == 201
    assert client.post(
        "/api/admin/boundaries/rebuild",
        json={"boundary_version": "v-hole", "resolutions": [9], "activate_version": False},
    ).status_code == 200
    hole_unit = db_session.scalar(
        select(M1AdministrativeUnit).where(M1AdministrativeUnit.code == "07950", M1AdministrativeUnit.version == "v-hole")
    )
    hole_res = client.get(f"/api/pois/hybrid?admin_unit_id={hole_unit.id}&boundary_version=v-hole&res=9").json()
    hole_ids = {item["id"] for item in hole_res["items"]}
    # `poi-bt-dinh` (10.7770, 106.6953) sits inside the hole [106.693..106.697] x [10.775..10.779] -> must be excluded!
    assert "poi-bt-dinh" not in hole_ids
    assert hole_ids == ground_truth_poi_ids_in_unit(db_session, admin_unit_id=hole_unit.id, boundary_version="v-hole")


def test_m1_42_cross_border_radius_and_postgis_dwithin(client, db_session):
    _seed_pilot_with_pois(client, db_session)

    # Verify PostGIS ST_DWithin SQL compiles cleanly over geography
    pg_sql = str(build_postgis_dwithin_filter(10.7785, 106.6990, 500.0).compile(dialect=postgresql.dialect()))
    assert "ST_DWithin(" in pg_sql

    # Small radius crossing the Sài Gòn / Bến Thành ward border (10.7785, 106.6990, r=500m)
    small_res = client.get(
        "/api/pois/hybrid?center_latitude=10.7785&center_longitude=106.6990&radius_m=500"
    )
    assert small_res.status_code == 200
    small_body = small_res.json()
    assert small_body["query_strategy"] == "h3_radius"
    small_ids = {item["id"] for item in small_body["items"]}
    # Catches POIs across BOTH Sài Gòn (07902) and Bến Thành (07903)!
    assert {"poi-sg-core", "poi-bt-dinh"}.issubset(small_ids)
    # Distances are strictly sorted ascending and <= 500m
    dists = [item["distance_m"] for item in small_body["items"]]
    assert dists == sorted(dists) and all(d <= 500.0 for d in dists)

    # Large radius (2500m) vs exhaustive geodesic ground truth -> 100% recall across all 4 wards
    big_res = client.get(
        "/api/pois/hybrid?center_latitude=10.7785&center_longitude=106.6990&radius_m=2500"
    ).json()
    big_ids = {item["id"] for item in big_res["items"]}
    all_pois = db_session.scalars(select(POI)).all()
    expected_big = {
        p.id
        for p in all_pois
        if geodesic_distance_meters(10.7785, 106.6990, p.latitude, p.longitude) <= 2500.0
    }
    assert big_ids == expected_big
    assert {"poi-sg-core", "poi-bt-dinh", "poi-bt-market", "poi-td-church", "poi-col-museum"}.issubset(big_ids)
    assert "poi-outside-pilot" not in big_ids

    # Empty zone returns 0 items cleanly
    empty_res = client.get("/api/pois/hybrid?center_latitude=10.50&center_longitude=106.50&radius_m=500").json()
    assert empty_res["total"] == 0 and empty_res["items"] == []


def test_m1_43_corridor_polyline_multi_ward_and_mandatory_pois(client, db_session):
    _seed_pilot_with_pois(client, db_session)

    # Add a near-road hard-to-access alley POI (~110m off the corridor) and a far non-mandatory POI
    alley_poi = POI(
        id="poi-alley-offroad",
        name="Hẻm Nghệ Thuật Gần Đường",
        district="Phường Sài Gòn",
        address="Hẻm nhỏ",
        latitude=10.7780,
        longitude=106.6995,  # ~110m off lon=106.6985 line
        geom=WKTElement("POINT(106.6995 10.7780)", srid=4326),
        h3_r9=latlng_to_h3(10.7780, 106.6995, 9),
        category="culture",
        verification_status="simulated",
    )
    far_poi = POI(
        id="poi-far-not-included",
        name="Điểm Xa Hành Lang",
        district="Phường Bến Thành",
        address="Xa",
        latitude=10.7780,
        longitude=106.6860,  # ~1.3km away
        geom=WKTElement("POINT(106.6860 10.7780)", srid=4326),
        h3_r9=latlng_to_h3(10.7780, 106.6860, 9),
        category="food",
        verification_status="simulated",
    )
    db_session.add_all([alley_poi, far_poi])
    db_session.commit()

    # Polyline running South -> North cutting Cầu Ông Lãnh, Bến Thành, Sài Gòn, Tân Định
    corridor_res = client.post(
        "/api/pois/corridor",
        json={
            "polyline": [
                [106.6985, 10.7685],
                [106.6985, 10.7805],
                [106.6910, 10.7900],
            ],
            "buffer_m": 220.0,
            "res": 9,
            "mandatory_poi_ids": ["poi-outside-pilot"],
        },
    )
    assert corridor_res.status_code == 200
    body = corridor_res.json()
    assert body["query_strategy"] == "h3_corridor"
    returned_ids = {item["id"] for item in body["items"]}
    # Includes multi-ward POIs near corridor + hard-to-reach alley POI + mandatory out-of-buffer POI
    assert {"poi-col-museum", "poi-bt-market", "poi-sg-core", "poi-alley-offroad", "poi-td-church", "poi-outside-pilot"}.issubset(returned_ids)
    # Excludes far non-mandatory POI
    assert "poi-far-not-included" not in returned_ids

    mandatory_item = next(item for item in body["items"] if item["id"] == "poi-outside-pilot")
    assert mandatory_item["is_mandatory"] is True
    assert mandatory_item["distance_m"] > 220.0


def test_m1_48_hybrid_api_pagination_source_quality_version_and_compat(client, db_session):
    units = _seed_pilot_with_pois(client, db_session)

    # Pagination + metadata + source/quality payload
    page1 = client.get(f"/api/pois/hybrid?boundary_version={PILOT_CURRENT_VERSION}&limit=2&offset=0").json()
    page2 = client.get(f"/api/pois/hybrid?boundary_version={PILOT_CURRENT_VERSION}&limit=2&offset=2").json()
    assert page1["limit"] == 2 and page1["offset"] == 0
    assert page1["total"] == 7
    assert len(page1["items"]) == 2 and len(page2["items"]) == 2
    assert {i["id"] for i in page1["items"]}.isdisjoint({i["id"] for i in page2["items"]})
    assert page1["catalog_version"].startswith("m1-hybrid-v1:")
    assert page1["boundary_version"] == PILOT_CURRENT_VERSION

    # Verified POI includes verified evidence & high quality score; simulated POI has simulated mode
    sg_verified = client.get("/api/pois/hybrid?verified_only=true").json()
    assert sg_verified["total"] == 1
    item = sg_verified["items"][0]
    assert item["id"] == "poi-sg-core"
    assert item["source"]["verified_evidence_count"] == 1
    assert item["quality"]["data_mode"] == "real"
    assert item["quality"]["has_current_evidence"] is True
    assert item["quality"]["completeness_ratio"] == 1.0

    # Bbox filter works cleanly
    bbox_res = client.get("/api/pois/hybrid?bbox=106.688,10.785,106.695,10.793").json()
    assert {i["id"] for i in bbox_res["items"]} == {"poi-td-church"}

    # Backward compatibility: GET /api/pois still returns list[POIRead] and supports admin_unit_id filter
    legacy_citywide = client.get("/api/pois?scope=citywide")
    assert legacy_citywide.status_code == 200 and isinstance(legacy_citywide.json(), list)
    filtered_legacy = client.get(f"/api/pois?admin_unit_id={units['07902'].id}&boundary_version={PILOT_CURRENT_VERSION}")
    assert filtered_legacy.status_code == 200
    assert {"poi-sg-core", "poi-sg-border-sliver"}.issubset({row["id"] for row in filtered_legacy.json()})
