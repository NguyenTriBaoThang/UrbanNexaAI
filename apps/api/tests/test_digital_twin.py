"""Comprehensive tests for Interactive 2D/3D Digital Twin, Asset Registry, Transform History, QC & Security."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest
from geoalchemy2.elements import WKTElement

from app.models.entities import POI, LandmarkAsset, POIFootprint
from app.schemas.digital_twin import (
    AssetRegisterOrUpdateRequest,
    TransformRollbackRequest,
    TransformUpdateRequest,
)
from app.schemas.geo_catalog import EntranceInput, POIDraftCreateOrEditRequest
from app.services.catalog_mapops import create_poi_entrance, save_poi_draft
from app.services.models_3d_registry import (
    _box_footprint_geojson,
    classify_iou_tier,
    compute_polygon_iou_meters,
    ensure_digital_twin_assets_seeded,
    evaluate_all_footprints_qc,
    inspect_glb_binary,
    register_or_update_landmark_asset,
    rollback_landmark_transform,
    update_landmark_transform,
    validate_glb_uri,
)
from tests.helpers import bearer_for, make_user


def _make_poi(db, name: str, lat: float, lon: float, **kw) -> POI:
    poi = POI(
        name=name,
        latitude=lat,
        longitude=lon,
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
        category=kw.pop("category", "heritage"),
        address=kw.pop("address", "1 Công xã Paris"),
        catalog_status=kw.pop("catalog_status", "published"),
        verification_status=kw.pop("verification_status", "simulated"),
        **kw,
    )
    db.add(poi)
    db.commit()
    return poi


def test_glb_uri_allowlist_blocks_xss_traversal_and_external_origins():
    assert validate_glb_uri("/models_3d/Ben_Thanh_Market.glb?v=2") == "/models_3d/Ben_Thanh_Market.glb"
    for malicious in (
        "javascript:alert(1)",
        "https://evil.example/hack.glb",
        "/models_3d/../../etc/passwd.glb",
        "/models_3d/<script>.glb",
        "data:application/octet-stream;base64,AAAA",
        "/other_dir/model.glb",
    ):
        with pytest.raises(ValueError):
            validate_glb_uri(malicious)


def test_binary_glb_validator_detects_real_valid_missing_and_corrupt_headers(tmp_path: Path, monkeypatch):
    # 1. Real project GLB asset on disk
    real_check = inspect_glb_binary("/models_3d/Landmark_81.glb")
    if real_check["exists"]:
        assert real_check["valid"] is True
        assert real_check["gltf_version"] == 2
        assert real_check["meshes_count"] >= 1

    # 2. Missing asset -> safe extrusion fallback hint, never crashes
    missing_check = inspect_glb_binary("/models_3d/non_existent_test_asset.glb")
    assert missing_check["exists"] is False and missing_check["valid"] is False
    assert missing_check["status_hint"] == "missing"

    # 3. Corrupt binary header -> rejected cleanly
    fake_public = tmp_path / "public"
    (fake_public / "models_3d").mkdir(parents=True)
    bad_glb = fake_public / "models_3d" / "corrupt.glb"
    bad_glb.write_bytes(b"NOT_GLTF_HEADER_DATA_1234567890")

    good_json = b'{"asset":{"version":"2.0"},"meshes":[{}],"nodes":[{}]}  '
    total_len = 12 + 8 + len(good_json)
    good_glb = fake_public / "models_3d" / "valid_sample.glb"
    good_glb.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total_len) + struct.pack("<II", len(good_json), 0x4E4F534A) + good_json
    )

    import app.services.models_3d_registry as reg

    monkeypatch.setattr(reg, "WEB_PUBLIC_DIR", fake_public)
    corrupt_res = inspect_glb_binary("/models_3d/corrupt.glb")
    assert corrupt_res["valid"] is False and corrupt_res["reason"] == "invalid_gltf_magic"

    valid_res = inspect_glb_binary("/models_3d/valid_sample.glb")
    assert valid_res["valid"] is True and valid_res["meshes_count"] == 1


def test_transform_version_history_and_rollback_never_mutate_poi_geometry(db_session):
    poi = _make_poi(db_session, "Chợ Bến Thành", 10.772527, 106.698018)
    ensure_digital_twin_assets_seeded(db_session)

    orig_lat, orig_lon = poi.latitude, poi.longitude
    upd = update_landmark_transform(
        db_session,
        "chobenthanh",
        TransformUpdateRequest(
            anchor_lat=10.772600,
            anchor_lon=106.698100,
            altitude_m=1.5,
            heading_deg=330.0,
            scale_m=38.0,
            reason="Căn lại trục mái tháp đồng hồ",
        ),
    )
    assert upd["version_number"] >= 2
    db_session.refresh(poi)
    # Transform calibration MUST NOT alter canonical POI coordinates!
    assert poi.latitude == orig_lat and poi.longitude == orig_lon

    rb = rollback_landmark_transform(
        db_session,
        "chobenthanh",
        TransformRollbackRequest(target_version_number=1, reason="Khôi phục mốc chuẩn ban đầu"),
    )
    assert rb["rolled_back_to"] == 1
    assert rb["version_number"] == upd["version_number"] + 1
    asset = db_session.get(LandmarkAsset, "chobenthanh")
    assert asset is not None and abs(asset.scale_m - 36.5) < 1e-4


def test_footprint_iou_tiers_and_unknown_when_no_independent_reference(db_session):
    poly_a = _box_footprint_geojson(10.7725, 106.6980, 40.0, 40.0)
    poly_same = _box_footprint_geojson(10.7725, 106.6980, 40.0, 40.0)
    poly_shifted = _box_footprint_geojson(10.7725, 106.6982, 40.0, 40.0)

    exact = compute_polygon_iou_meters(poly_a, poly_same)
    assert exact["iou"] == 1.0 and exact["tier"] == "excellent"

    partial = compute_polygon_iou_meters(poly_a, poly_shifted)
    assert 0.35 < partial["iou"] < 0.85
    assert classify_iou_tier(None) == "unknown"

    # POI with a footprint that has NO independent reference polygon must report 'unknown', never fake IoU!
    unreferenced_poi = _make_poi(db_session, "Tòa nhà chưa khảo sát độc lập", 10.7740, 106.7010)
    db_session.add(
        POIFootprint(
            poi_id=unreferenced_poi.id,
            geom="MULTIPOLYGON(((106.7009 10.7739, 106.7011 10.7739, 106.7011 10.7741, 106.7009 10.7741, 106.7009 10.7739)))",
            height_m=None,
            levels=4,
            glb_model_id=None,
            source_ref="unreferenced_building",
        )
    )
    db_session.commit()

    qc_rows = evaluate_all_footprints_qc(db_session)
    target_row = next(r for r in qc_rows if r["poi_id"] == unreferenced_poi.id)
    assert target_row["iou"] is None
    assert target_row["tier"] == "unknown"
    assert target_row["reference_source"] == "unknown"
    assert target_row["height_estimated"] is True


def test_public_scene_filters_draft_assets_flags_estimated_heights_and_enforces_rbac(client, db_session):
    poi = _make_poi(db_session, "Dinh Độc Lập", 10.77695, 106.69532)
    create_poi_entrance(
        db_session,
        poi.id,
        EntranceInput(
            label="Cổng Nam Kỳ Khởi Nghĩa", access_type="ticket_gate", latitude=10.77785, longitude=106.69632
        ),
    )
    db_session.add(
        POIFootprint(
            poi_id=poi.id,
            geom="MULTIPOLYGON(((106.6950 10.7767, 106.6956 10.7767, 106.6956 10.7772, 106.6950 10.7772, 106.6950 10.7767)))",
            height_m=None,  # Missing measured height -> must emit height_estimated=True!
            levels=4,
        )
    )
    db_session.commit()

    # Register a private draft 3D asset inside the exact same viewport
    register_or_update_landmark_asset(
        db_session,
        AssetRegisterOrUpdateRequest(
            glb_id="secret-draft-model",
            display_name="Mô hình nháp nội bộ",
            poi_id=poi.id,
            uri="/models_3d/Independence_Palace.glb",
            anchor_lat=10.77695,
            anchor_lon=106.69532,
            scale_m=30.0,
            review_status="draft",
        ),
    )

    scene_res = client.get(
        "/api/digital-twin/scene",
        params={"bbox": "10.7700,106.6900,10.7850,106.7060", "zoom": 16.0, "include_h3": True},
    )
    assert scene_res.status_code == 200
    scene = scene_res.json()
    public_glb_ids = {a["glb_id"] for a in scene["assets"]}
    assert "secret-draft-model" not in public_glb_ids

    fp_props = [f["properties"] for f in scene["footprints"]["features"] if f["properties"]["poi_id"] == poi.id]
    assert fp_props and fp_props[0]["height_estimated"] is True
    assert fp_props[0]["render_height_m"] == 15.2

    # RBAC checks on Admin Digital Twin endpoints
    assert client.get("/api/admin/digital-twin/assets").status_code == 401
    traveler = make_user(db_session, "traveler")
    assert client.get("/api/admin/digital-twin/assets", headers=bearer_for(traveler)).status_code == 403

    admin = make_user(db_session, "admin")
    admin_assets = client.get("/api/admin/digital-twin/assets", headers=bearer_for(admin))
    assert admin_assets.status_code == 200
    assert "secret-draft-model" in {a["glb_id"] for a in admin_assets.json()}

    # Admin before/after preview overlay + entrance QC
    save_poi_draft(
        db_session,
        POIDraftCreateOrEditRequest(
            poi_id=poi.id,
            expected_revision=poi.data_revision,
            name="Dinh Độc Lập",
            category="heritage",
            latitude=10.77710,
            longitude=106.69550,
            address="135 Nam Kỳ Khởi Nghĩa",
        ),
        actor_id=admin.id,
    )
    ba_res = client.get(f"/api/admin/digital-twin/pois/{poi.id}/before-after", headers=bearer_for(admin))
    assert ba_res.status_code == 200
    ba = ba_res.json()
    assert ba["publish_authority"] == "catalog"
    assert ba["before_target"]["entrance_id"] is not None
    assert len(ba["affected_cells"]) >= 1

    ent_qc = client.get("/api/admin/digital-twin/qc/entrances", headers=bearer_for(admin))
    assert ent_qc.status_code == 200
    assert ent_qc.json()["total_entrances"] >= 1

    csv_qc = client.get("/api/admin/digital-twin/qc/footprints.csv", headers=bearer_for(admin))
    assert csv_qc.status_code == 200 and "footprint_id,poi_id" in csv_qc.text
