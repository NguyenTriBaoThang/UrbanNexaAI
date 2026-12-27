"""Idempotently seed 2 new POIs with 3D Interior Walkthrough models + tag Notre-Dame Cathedral."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from sqlalchemy import select

from app.core.enums import VerificationStatus
from app.db.session import SessionLocal
from app.db.spatial import make_point_wkt
from app.models.entities import Evidence, POI
from app.services.catalog_h3_geometry import cell_to_parent, lat_lon_to_cell
from app.services.pilot_area import is_pilot_location


INTERIOR_POIS: list[dict] = [
    {
        "id": "poi-maris-hillside-phu-quoc",
        "stable_key": "maris-apartment-hillside-phu-quoc-sunset-town",
        "name": "The Maris Apartment Hillside Phu Quoc - Sunset Town",
        "aliases": [
            "The Maris Hillside Phu Quoc",
            "Hillside Apartment Sunset Town Phu Quoc",
            "Thị trấn Hoàng Hôn Phú Quốc",
        ],
        "description": (
            "Căn hộ nghỉ dưỡng hướng biển phong cách nhiệt đới tại khu Hillside – Thị trấn Hoàng Hôn "
            "(Sunset Town), Đặc khu Phú Quốc, Tỉnh An Giang (sau sáp nhập 2025). Nội thất nổi bật với "
            "giường king đầu giường nỉ xanh ô liu viền mây, tranh lá nhiệt đới, phòng tắm vách kính và "
            "ban công rộng ngắm hoàng hôn biển Tây Nam. Hỗ trợ tham quan không gian 3D bên trong phòng."
        ),
        "district": "Đặc khu Phú Quốc, Tỉnh An Giang",
        "latitude": 10.0290957,
        "longitude": 104.0095664,
        "category": "accommodation",
        "address": "Thị trấn Hoàng Hôn - Sunset Town, Đặc khu Phú Quốc, Tỉnh An Giang",
        "opening_hours": "Nhận phòng 14:00 · Trả phòng 12:00 (24/7)",
        "ticket_info": "Từ 1.450.000đ / đêm (tham khảo)",
        "image_urls": [
            "/images/places/phu-quoc/maris-hillside-ocean-suite.jpg",
            "/models_3d/interiors/hotel_poster.png",
        ],
        "tags": ["accommodation", "phu-quoc", "sunset-town", "ocean-view", "interior-3d"],
        "is_landmark": True,
        "source_url": "https://maps.goong.io/?pid=UIQi6LFvTE5ixnc9t0y5_2Wxf4S1KoRCVrxLdLGYSd5QsTFFvpCQs1HlUTmzc4OZV6NVL7JJkNBhxUVGsGCGY-1fELgY",
        "source_attribution": "Goong Maps V2 & UrbanNexaAI 3D Interior Showcase",
        "details": {
            "province_code": "91",
            "province_name": "Tỉnh An Giang",
            "goong_place_id": "UIQi6LFvTE5ixnc9t0y5_2Wxf4S1KoRCVrxLdLGYSd5QsTFFvpCQs1HlUTmzc4OZV6NVL7JJkNBhxUVGsGCGY-1fELgY",
            "wheelchair": "Có thang máy",
            "interior_3d": {
                "scene_key": "hotel-sunset-town",
                "model_url": "/models_3d/interiors/hotel_room_web.glb",
                "poster_url": "/models_3d/interiors/hotel_poster.png",
                "title_vi": "Bên trong Phòng Khách Sạn Biển — The Maris Sunset Town",
                "title_en": "Inside Oceanfront Suite — The Maris Sunset Town",
                "subtitle_vi": "Khám phá trực tiếp giường king, phòng tắm kính, ban công hướng biển và chế độ mở trần 3D.",
                "subtitle_en": "Walk through the king bedroom, glass bathroom, ocean balcony, and cutaway floorplan in 3D.",
                "viewpoint_count": 4,
                "interactive_features": ["cutaway", "wind_curtains", "lighting_presets", "wasd_walk"],
            },
        },
        "evidence_uri": "https://maps.goong.io/?pid=UIQi6LFvTE5ixnc9t0y5_2Wxf4S1KoRCVrxLdLGYSd5QsTFFvpCQs1HlUTmzc4OZV6NVL7JJkNBhxUVGsGCGY-1fELgY",
        "evidence_label": "Goong Maps V2 Place Detail + UrbanNexaAI 3D Interior Scan",
    },
    {
        "id": "poi-japandi-cat-cafe-saigon",
        "stable_key": "japandi-cat-cafe-saigon-q1",
        "name": "Japandi Cat Cafe Saigon",
        "aliases": [
            "Quán Cà Phê Mèo Japandi Sài Gòn",
            "Cat Cafe Quận 1",
        ],
        "description": (
            "Không gian cà phê mèo phong cách Japandi tối giản ấm cúng ngay trung tâm Quận 1, TP. Hồ Chí Minh, "
            "kết hợp sàn gỗ sồi, hệ tường leo trèo cho mèo, cây mèo dây thừng sisal, góc lounge thư giãn và "
            "cây xanh treo rủ tự nhiên. Hỗ trợ tham quan không gian 3D bên trong và tương tác trực tiếp với chú mèo 3D."
        ),
        "district": "Quận 1, TP. Hồ Chí Minh",
        "latitude": 10.77582,
        "longitude": 106.70194,
        "category": "cafe",
        "address": "42 Đồng Khởi, Phường Sài Gòn, Thành phố Hồ Chí Minh",
        "opening_hours": "Hàng ngày, 08:30–22:00",
        "ticket_info": "Đồ uống từ 65.000đ – 115.000đ",
        "image_urls": ["/models_3d/interiors/catcafe_poster.png"],
        "tags": ["cafe", "cat-cafe", "japandi", "district-1", "interior-3d"],
        "is_landmark": True,
        "source_url": "https://urbannexa.local/places/poi-japandi-cat-cafe-saigon",
        "source_attribution": "UrbanNexaAI 3D Interior Showcase",
        "details": {
            "province_code": "79",
            "province_name": "Thành phố Hồ Chí Minh",
            "wheelchair": "Tầng trệt thuận tiện di chuyển",
            "interior_3d": {
                "scene_key": "japandi-cat-cafe",
                "model_url": "/models_3d/interiors/cat_cafe_room_web.glb",
                "companion_model_url": "/models_3d/interiors/ginger_cat_rigged_web.glb",
                "poster_url": "/models_3d/interiors/catcafe_poster.png",
                "title_vi": "Bên trong Quán Cà Phê Mèo Japandi",
                "title_en": "Inside Japandi Cat Cafe Saigon",
                "subtitle_vi": "Đi dạo quanh quán, mở trần xem bố cục, click sàn gọi chú mèo 44 khớp chạy tới hoặc click vuốt ve.",
                "subtitle_en": "Walk around the Japandi lounge, toggle cutaway view, call the 44-bone rigged cat, or pet it.",
                "viewpoint_count": 5,
                "interactive_features": [
                    "cutaway",
                    "rigged_cat_44_bones",
                    "click_to_pet",
                    "wind_vines",
                    "lighting_presets",
                    "wasd_walk",
                ],
            },
        },
        "evidence_uri": "https://urbannexa.local/showcase/japandi-cat-cafe-3d",
        "evidence_label": "UrbanNexaAI 3D Interior Showcase (WebGL Verified)",
    },
]

NOTRE_DAME_INTERIOR_META = {
    "scene_key": "nha-tho-duc-ba",
    "model_url": "/models_3d/NhaThoDucBa_interior.glb",
    "poster_url": None,
    "title_vi": "Bên trong Nhà thờ Đức Bà Sài Gòn",
    "title_en": "Inside Notre-Dame Cathedral of Saigon",
    "subtitle_vi": "Khám phá gian giữa, cung thánh, tượng Đức Mẹ và vòm cung gạch đỏ kiến trúc Romanesque–Gothic.",
    "subtitle_en": "Explore the main nave, sanctuary, statue of Our Lady, and vaulted Romanesque–Gothic ceiling.",
    "viewpoint_count": 4,
    "interactive_features": ["lighting_presets", "wasd_walk"],
}


def ensure_verified_evidence(db, poi: POI, uri: str, label: str) -> None:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=3650)
    required = ["name", "address", "latitude", "longitude", "category", "description", "interior_3d"]
    existing = db.scalars(
        select(Evidence).where(
            Evidence.target_type == "poi",
            Evidence.target_id == poi.id,
            Evidence.verification_status == VerificationStatus.VERIFIED.value,
        )
    ).first()
    if existing is not None:
        existing.fields_covered = required
        existing.observed_at = now
        existing.valid_from = now
        existing.expires_at = expires
        existing.target_revision = poi.data_revision or 1
        return
    db.add(
        Evidence(
            id=str(uuid4()),
            source_uri=uri,
            source_type="official_partner",
            source_label=label,
            license="CC-BY-4.0 / UrbanNexaAI",
            notes="Verified POI with interactive WebGL 3D interior walkthrough.",
            target_type="poi",
            target_id=poi.id,
            target_revision=poi.data_revision or 1,
            fields_covered=required,
            observed_at=now,
            verified_by="urbannexa_seed",
            verified_at=now,
            valid_from=now,
            expires_at=expires,
            verification_status=VerificationStatus.VERIFIED.value,
        )
    )


def main() -> None:
    db = SessionLocal()
    try:
        created = 0
        updated = 0
        for spec in INTERIOR_POIS:
            poi = db.get(POI, spec["id"])
            if poi is None:
                poi = db.scalars(select(POI).where(POI.stable_key == spec["stable_key"])).first()
            r9 = lat_lon_to_cell(spec["latitude"], spec["longitude"], 9)
            r8 = cell_to_parent(r9, 8)
            in_pilot = is_pilot_location(spec["latitude"], spec["longitude"])
            wkt = make_point_wkt(spec["longitude"], spec["latitude"])

            if poi is None:
                poi = POI(
                    id=spec["id"],
                    stable_key=spec["stable_key"],
                    name=spec["name"],
                    aliases=spec["aliases"],
                    description=spec["description"],
                    district=spec["district"],
                    latitude=spec["latitude"],
                    longitude=spec["longitude"],
                    geom=wkt,
                    h3_r9=r9,
                    h3_r8=r8,
                    category=spec["category"],
                    address=spec["address"],
                    source_attribution=spec["source_attribution"],
                    is_in_pilot_polygon=in_pilot,
                    image_urls=spec["image_urls"],
                    opening_hours=spec["opening_hours"],
                    ticket_info=spec["ticket_info"],
                    tags=spec["tags"],
                    is_landmark=spec["is_landmark"],
                    source_url=spec["source_url"],
                    details=spec["details"],
                    catalog_status="published",
                    verification_status=VerificationStatus.VERIFIED.value,
                    data_revision=1,
                )
                db.add(poi)
                db.flush()
                created += 1
            else:
                poi.name = spec["name"]
                poi.aliases = spec["aliases"]
                poi.description = spec["description"]
                poi.district = spec["district"]
                poi.latitude = spec["latitude"]
                poi.longitude = spec["longitude"]
                poi.geom = wkt
                poi.h3_r9 = r9
                poi.h3_r8 = r8
                poi.category = spec["category"]
                poi.address = spec["address"]
                poi.source_attribution = spec["source_attribution"]
                poi.is_in_pilot_polygon = in_pilot
                poi.image_urls = spec["image_urls"]
                poi.opening_hours = spec["opening_hours"]
                poi.ticket_info = spec["ticket_info"]
                poi.tags = spec["tags"]
                poi.is_landmark = spec["is_landmark"]
                poi.source_url = spec["source_url"]
                merged_details = dict(poi.details or {})
                merged_details.update(spec["details"])
                poi.details = merged_details
                poi.catalog_status = "published"
                poi.verification_status = VerificationStatus.VERIFIED.value
                updated += 1

            ensure_verified_evidence(db, poi, spec["evidence_uri"], spec["evidence_label"])

        # Tag only actual Notre-Dame Cathedral POI(s) (never coffee shops named after the cathedral)
        nd_tagged = 0
        for p in db.scalars(select(POI).where(POI.catalog_status == "published")).all():
            low = (p.name or "").lower()
            is_cathedral = (
                ("nhà thờ đức bà" in low or "nha tho duc ba" in low or "notre dame" in low or "notre-dame" in low)
                and not any(bad in low for bad in ("coffee", "highlands", "cà phê", "ca phe", "quán", "quan", "trà", "cafe"))
            )
            d = dict(p.details or {})
            if is_cathedral:
                d["interior_3d"] = NOTRE_DAME_INTERIOR_META
                p.details = d
                nd_tagged += 1
            elif isinstance(d.get("interior_3d"), dict) and d["interior_3d"].get("scene_key") == "nha-tho-duc-ba":
                d.pop("interior_3d", None)
                p.details = d

        db.commit()
        print(f"SEED_INTERIOR_POIS_OK created={created} updated={updated} notre_dame_tagged={nd_tagged}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
