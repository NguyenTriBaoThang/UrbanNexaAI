"""Idempotent shared staging/dev seed for all M1-M5 teams (M0-30).

Loads frozen canonical pilot fixtures from docs/contracts/fixtures/m0_contracts.json
so M1-M5 modules run against one consistent 4-ward HCMC scenario without duplication.
Strictly refuses execution when APP_ENV=production.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from geoalchemy2.elements import WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import (
    POI,
    Evidence,
    Experience,
    ExperienceSlot,
    LandmarkStory,
    OperatorOrg,
    POIEntrance,
    Provider,
    User,
)
from app.services.evidence_service import REQUIRED_FIELDS

def _fixture_path() -> Path:
    if configured := os.environ.get("STAGING_FIXTURES_PATH"):
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "docs" / "contracts" / "fixtures" / "m0_contracts.json"


FIXTURES_PATH = _fixture_path()


def seed_shared_staging(db: Session, *, demo_password: str | None = None) -> dict[str, int]:
    """Idempotently populate shared Pilot HCMC POIs, entrances, slots, evidence, and B2B/3D stubs."""
    if settings.normalized_app_env == "production":
        raise RuntimeError("seed_staging_shared must never run in production.")

    fixtures = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    counts = {"pois": 0, "entrances": 0, "providers": 0, "experiences": 0, "slots": 0, "evidence": 0, "users": 0}

    provider_slug = "urbannexa-pilot-craft"
    provider = db.scalar(select(Provider).where(Provider.slug == provider_slug))
    if provider is None:
        provider = Provider(
            id="prov-pilot-craft-01",
            name="UrbanNexa Pilot Craft & Heritage Provider",
            slug=provider_slug,
            description="Shared staging partner serving District 1 pilot wards.",
            address="2 Công xã Paris, Sài Gòn, TP.HCM",
            is_active=True,
            verification_status="verified",
            status="active",
        )
        db.add(provider)
        db.flush()
        counts["providers"] += 1

    operator_slug = "urbannexa-pilot-ops"
    org = db.scalar(select(OperatorOrg).where(OperatorOrg.slug == operator_slug))
    if org is None:
        org = OperatorOrg(name="UrbanNexa Pilot Tour Operator", slug=operator_slug)
        db.add(org)
        db.flush()

    m1_slot = fixtures["m1_poi_slot"]
    pois_by_id: dict[str, POI] = {}
    for row in fixtures["pilot_catalog_pois"]:
        poi = db.get(POI, row["id"])
        if poi is None:
            poi = POI(
                id=row["id"],
                stable_key=row["id"],
                name=row["name"],
                description=f"Shared M0-30 pilot landmark in {row['ward']}, {row['district']}.",
                district=row["ward"],
                latitude=row["latitude"],
                longitude=row["longitude"],
                geom=WKTElement(f"POINT({row['longitude']} {row['latitude']})", srid=4326),
                h3_r9=row["h3_r9"],
                category=row["category"],
                address=f"{row['name']}, {row['ward']}, {row['district']}",
                is_in_pilot_polygon=True,
                is_landmark=True,
                source_url="https://urbannexa.ai/pilot/district1",
                image_urls=["/banner.jpg"],
                verification_status=row["verification_status"],
                data_revision=row.get("data_revision", 1),
                data_version=m1_slot["data_version"],
            )
            db.add(poi)
            db.flush()
            counts["pois"] += 1
        pois_by_id[poi.id] = poi

        existing_ev = db.scalar(select(Evidence.id).where(Evidence.target_type == "poi", Evidence.target_id == poi.id))
        if existing_ev is None:
            db.add(
                Evidence(
                    source_uri=f"https://urbannexa.ai/evidence/poi/{poi.id}",
                    source_type="official_website",
                    target_type="poi",
                    target_id=poi.id,
                    target_revision=poi.data_revision,
                    fields_covered=list(REQUIRED_FIELDS["poi"]),
                    verification_status="verified",
                    observed_at=now - timedelta(hours=2),
                    expires_at=now + timedelta(days=365),
                    verified_at=now - timedelta(hours=1),
                )
            )
            counts["evidence"] += 1

    for ent in fixtures["pilot_entrances"]:
        if db.get(POIEntrance, ent["entrance_id"]) is None and ent["poi_id"] in pois_by_id:
            db.add(
                POIEntrance(
                    id=ent["entrance_id"],
                    poi_id=ent["poi_id"],
                    label=ent["label"],
                    access_type=ent["access_type"],
                    latitude=ent["latitude"],
                    longitude=ent["longitude"],
                    geom=WKTElement(f"POINT({ent['longitude']} {ent['latitude']})", srid=4326),
                    is_primary=ent["is_primary"],
                    active=True,
                )
            )
            counts["entrances"] += 1

    primary_poi = pois_by_id[m1_slot["poi_id"]]
    exp = db.get(Experience, m1_slot["experience_id"])
    if exp is None:
        exp = Experience(
            id=m1_slot["experience_id"],
            poi_id=primary_poi.id,
            provider_id=provider.id,
            name="Workshop Di sản & Thủ công Bưu điện Sài Gòn",
            title="Workshop Di sản & Thủ công Bưu điện Sài Gòn",
            description="Shared staging hands-on workshop verified for M1-M5 integration.",
            intent_tags=["heritage", "handicraft", "culture"],
            is_hands_on=True,
            duration_min=90,
            indoor=True,
            is_indoor=True,
            price_basis="per_person",
            price_vnd=150_000,
            verification_status="verified",
            data_revision=1,
        )
        db.add(exp)
        db.flush()
        counts["experiences"] += 1

    if db.scalar(select(Evidence.id).where(Evidence.target_type == "experience", Evidence.target_id == exp.id)) is None:
        db.add(
            Evidence(
                source_uri=f"https://urbannexa.ai/evidence/exp/{exp.id}",
                source_type="official_website",
                target_type="experience",
                target_id=exp.id,
                target_revision=exp.data_revision,
                fields_covered=list(REQUIRED_FIELDS["experience"]),
                verification_status="verified",
                observed_at=now - timedelta(hours=2),
                expires_at=now + timedelta(days=365),
                verified_at=now - timedelta(hours=1),
            )
        )
        counts["evidence"] += 1

    slot_dates = (
        (m1_slot["slot_id"], datetime.fromisoformat("2030-10-01T02:00:00+00:00")),
        ("slot-20301002-0900", datetime.fromisoformat("2030-10-02T02:00:00+00:00")),
    )
    for slot_id, slot_start in slot_dates:
        slot = db.get(ExperienceSlot, slot_id)
        if slot is None:
            slot = ExperienceSlot(
                id=slot_id,
                experience_id=exp.id,
                start_at=slot_start,
                end_at=slot_start + timedelta(minutes=exp.duration_min),
                capacity_total=m1_slot["capacity_total"],
                available_reported=m1_slot["available_reported"],
                confirmed_at=now - timedelta(hours=1),
                expires_at=slot_start,
                status="open",
                version=1,
            )
            db.add(slot)
            db.flush()
            counts["slots"] += 1

        if db.scalar(select(Evidence.id).where(Evidence.target_type == "slot", Evidence.target_id == slot.id)) is None:
            db.add(
                Evidence(
                    source_uri=f"https://urbannexa.ai/evidence/slot/{slot.id}",
                    source_type="provider_confirmation",
                    target_type="slot",
                    target_id=slot.id,
                    target_revision=1,
                    fields_covered=list(REQUIRED_FIELDS["slot"]),
                    verification_status="verified",
                    observed_at=now - timedelta(hours=1),
                    expires_at=slot_start,
                    verified_at=now - timedelta(minutes=30),
                )
            )
            counts["evidence"] += 1

    m4 = fixtures["m4_geoviz_registry"]
    if db.get(LandmarkStory, m4["model_id"]) is None:
        story_payload = {
            "title": "Nhà thờ Đức Bà & Bưu điện Trung tâm Sài Gòn",
            "poi_id": primary_poi.id,
            "summary": "Shared M4 3D GeoViz pilot calibration story.",
            "file_url": m4["file_url"],
        }
        db.add(
            LandmarkStory(
                model_id=m4["model_id"],
                draft=story_payload,
                published=story_payload,
                revision=1,
                workflow="published",
                published_at=now,
            )
        )

    effective_pw = demo_password or os.environ.get("STAGING_SEED_PASSWORD")
    role_specs = (
        ("staging-traveler@urbannexa.test", "Staging Traveler", "traveler", None, None),
        ("staging-provider@urbannexa.test", "Staging Provider", "provider", provider.id, None),
        ("staging-operator@urbannexa.test", "Staging Operator", "operator", None, org.id),
        ("staging-admin@urbannexa.test", "Staging Admin", "admin", None, None),
    )
    for email, display_name, role, prov_id, op_org_id in role_specs:
        if db.scalar(select(User.id).where(User.email == email)) is None:
            db.add(
                User(
                    email=email,
                    display_name=display_name,
                    role=role,
                    provider_id=prov_id,
                    operator_org_id=op_org_id,
                    password_hash=hash_password(effective_pw) if effective_pw else None,
                    email_verified_at=now,
                    is_active=True,
                )
            )
            counts["users"] += 1

    db.commit()
    return counts


def main() -> int:
    with SessionLocal() as db:
        inserted = seed_shared_staging(db)
    print(json.dumps({"status": "ok", "inserted": inserted}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
