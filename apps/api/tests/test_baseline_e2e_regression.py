"""M0-26 Baseline end-to-end regression suite: chat->planner->booking, admin QA, map/3D, and dataset preservation."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from geoalchemy2.elements import WKTElement

from app.adapters.llm.provider import NotConfiguredLLMProvider
from app.adapters.routing.provider import RouteEstimate
from app.api.dependencies import get_llm_provider
from app.api.routes import models_3d
from app.api.routes import routing as routing_routes
from app.core.config import settings
from app.models.entities import POI, Evidence, Experience, ExperienceSlot, Provider, User
from app.services.evidence_service import REQUIRED_FIELDS
from tests.helpers import bearer_for, make_user

REPO_ROOT = Path(__file__).resolve().parents[3]
BASELINE_SCENARIOS = REPO_ROOT / "docs" / "baselines" / "legacy_baseline_scenarios.json"


def _seed_verified_slot(db_session):
    now = datetime.now(timezone.utc)
    slot_start = datetime.fromisoformat("2030-10-01T02:00:00+00:00")
    provider = Provider(
        id=str(uuid4()),
        name="E2E Craft Studio",
        slug=f"e2e-craft-{uuid4().hex[:8]}",
        is_active=True,
        verification_status="verified",
    )
    provider_user = User(
        id=str(uuid4()),
        email=f"provider-{uuid4().hex[:8]}@example.test",
        display_name="E2E Provider",
        role="provider",
        provider_id=provider.id,
        email_verified_at=now,
    )
    poi = POI(
        name="Xưởng Gốm Thử Nghiệm Pilot",
        description="Verified craft workshop inside District 1 pilot area.",
        district="Bến Thành",
        latitude=10.7725,
        longitude=106.698,
        geom=WKTElement("POINT(106.698 10.7725)", srid=4326),
        category="handicraft",
        address="Lê Lợi, Bến Thành, Quận 1",
        is_in_pilot_polygon=True,
        verification_status="verified",
        data_revision=1,
    )
    exp = Experience(
        poi=poi,
        provider=provider,
        name="Workshop Gốm Thủ Công",
        title="Workshop Gốm Thủ Công",
        description="Hands-on pottery baseline test.",
        intent_tags=["handicraft"],
        is_hands_on=True,
        duration_min=60,
        indoor=True,
        is_indoor=True,
        price_basis="per_person",
        price_vnd=100_000,
        verification_status="verified",
        data_revision=1,
    )
    slot = ExperienceSlot(
        experience=exp,
        start_at=slot_start,
        end_at=slot_start + timedelta(hours=1),
        capacity_total=6,
        available_reported=6,
        confirmed_at=now - timedelta(hours=1),
        expires_at=slot_start,
        status="open",
        version=1,
    )
    db_session.add_all([provider, provider_user, poi, exp, slot])
    db_session.flush()
    for kind, target_id, rev in (("poi", poi.id, 1), ("experience", exp.id, 1), ("slot", slot.id, 1)):
        db_session.add(
            Evidence(
                source_uri=f"https://example.org/e2e/{kind}",
                source_type="official_website",
                target_type=kind,
                target_id=target_id,
                target_revision=rev,
                fields_covered=list(REQUIRED_FIELDS[kind]),
                verification_status="verified",
                observed_at=now - timedelta(hours=1),
                expires_at=slot_start + timedelta(days=5),
                verified_at=now - timedelta(minutes=10),
            )
        )
    db_session.commit()
    return poi, exp, slot


def test_e2e_chat_to_planner_to_booking_flow(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    monkeypatch.setattr(settings, "app_signing_secret", "m0-baseline-signing-secret")
    client.app.dependency_overrides[get_llm_provider] = lambda: NotConfiguredLLMProvider()

    poi, exp, _slot = _seed_verified_slot(db_session)
    traveler = make_user(db_session, "traveler", email="e2e-traveler@example.test")
    headers = bearer_for(traveler)

    # 1. Chat step: extract structured constraints
    chat_res = client.post(
        "/api/chat/message",
        headers=headers,
        json={"message": "2 người, từ 09:00 đến 16:00, đi bộ, ngân sách 500.000 đồng, thích thủ công"},
    )
    assert chat_res.status_code == 200, chat_res.text
    constraints = chat_res.json()["structured_constraints"]
    assert constraints["group_size"] == 2
    assert constraints["travel_mode"] == "walking"
    assert constraints["budget_vnd"] == 500_000

    # 2. Planner preview -> confirm persisted itinerary
    plan_payload = {
        "require_verified": True,
        "start_at": "2030-10-01T01:00:00Z",
        "end_at": "2030-10-01T09:00:00Z",
        "group_size": constraints["group_size"],
        "budget_vnd": constraints["budget_vnd"],
        "transport_mode": constraints["travel_mode"],
        "locked_experience_ids": [exp.id],
        "intent_weights": {"handicraft": 1.0},
        "origin_latitude": poi.latitude,
        "origin_longitude": poi.longitude,
        "destination_latitude": poi.latitude,
        "destination_longitude": poi.longitude,
    }
    preview = client.post("/api/itineraries/preview", headers=headers, json=plan_payload)
    assert preview.status_code == 200, preview.text
    token = preview.json()["confirmation_token"]

    confirmed = client.post(
        "/api/itineraries/confirm",
        headers=headers,
        json={"confirmation_token": token, "plan": plan_payload},
    )
    assert confirmed.status_code == 200, confirmed.text
    plan_data = confirmed.json()
    assert plan_data["feasibility_status"] == "feasible"
    assert len(plan_data["stops"]) == 1
    itinerary_id = plan_data["itinerary_id"]
    stop_id = plan_data["stops"][0]["id"]

    # 3. Booking hold -> read -> history -> cancel
    booking_res = client.post(
        "/api/bookings",
        headers=headers,
        json={"itinerary_id": itinerary_id, "itinerary_stop_id": stop_id, "quantity": 2},
    )
    assert booking_res.status_code == 201, booking_res.text
    booking_id = booking_res.json()["id"]
    assert booking_res.json()["status"] == "pending_provider"
    assert booking_res.json()["amount_vnd"] == 200_000

    my_list = client.get("/api/bookings", headers=headers)
    assert my_list.status_code == 200 and any(row["id"] == booking_id for row in my_list.json())

    history = client.get(f"/api/bookings/{booking_id}/history", headers=headers)
    assert history.status_code == 200 and len(history.json()) >= 1

    cancelled = client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=headers,
        json={"reason": "E2E baseline cleanup"},
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"


def test_e2e_admin_qa_and_governance_flow(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    admin = make_user(db_session, "admin", email="e2e-admin@example.test")
    headers = bearer_for(admin, amr=("pwd", "otp"))

    dash = client.get("/api/admin/dashboard", headers=headers)
    assert dash.status_code == 200 and "users" in dash.json()

    created = client.post(
        "/api/admin/places",
        headers=headers,
        json={
            "name": "Bảo tàng E2E Sài Gòn",
            "category": "culture",
            "district": "Sài Gòn",
            "address": "2 Công xã Paris, Sài Gòn",
            "latitude": 10.7798,
            "longitude": 106.6999,
            "description": "E2E admin verification flow.",
            "image_urls": ["/banner.jpg"],
            "opening_hours": "08:00 - 17:00",
            "ticket_info": "Miễn phí",
            "tags": ["văn hóa"],
            "is_landmark": True,
            "source_url": "https://example.org/saigon-post-office",
        },
    )
    assert created.status_code == 201, created.text
    place_id = created.json()["id"]

    published = client.post(
        f"/api/admin/places/{place_id}/status",
        headers=headers,
        json={"action": "publish"},
    )
    assert published.status_code == 200 and published.json()["status"] == "verified"
    assert client.get(f"/api/pois/{place_id}").status_code == 200
    assert client.get("/api/admin/rbac", headers=headers).status_code == 200
    assert client.get("/api/admin/audit", headers=headers).status_code == 200


def test_e2e_map_catalog_routing_and_3d_flow(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    poi, _exp, _slot = _seed_verified_slot(db_session)
    traveler = make_user(db_session, "traveler", email="e2e-map@example.test")
    headers = bearer_for(traveler)
    monkeypatch.setattr(
        models_3d,
        "_read_calibrations",
        lambda db=None: {
            "ben-thanh-test": {
                "display_name": poi.name,
                "latitude": poi.latitude,
                "longitude": poi.longitude,
                "file_url": "/models_3d/sample.glb",
            }
        },
    )

    pois = client.get("/api/pois")
    assert pois.status_code == 200 and any(p["id"] == poi.id for p in pois.json())

    pilot = client.get("/api/journey/pilot")
    assert pilot.status_code == 200 and pilot.json()["ready_experiences"] >= 1

    cal = client.get("/api/models-3d/calibration")
    assert cal.status_code == 200 and "ben-thanh-test" in cal.json()

    caps = client.get("/api/routing/capabilities")
    assert caps.status_code == 200

    road_payload = {
        "origin": {"lat": 10.7725, "lon": 106.698},
        "destination": {"lat": 10.7798, "lon": 106.6999},
        "mode": "car",
    }
    # Anonymous call must require sign-in, and mock mode refuses straight-line substitution on /routing/road
    assert client.post("/api/routing/road", json=road_payload).status_code == 401
    assert client.post("/api/routing/road", headers=headers, json=road_payload).status_code == 503

    class _FakeGoongRoadProvider:
        def get_route(self, origin, destination, mode):
            now = datetime.now(timezone.utc)
            return RouteEstimate(
                distance_m=1450,
                duration_min=6,
                provider="goong_directions_v2",
                is_realtime=False,
                eta_source="Goong Directions baseline fixture",
                calculated_at=now,
                valid_until=now + timedelta(minutes=5),
                source_uri="https://help.goong.io/directions",
                geometry=[origin, destination],
            )

    monkeypatch.setattr(routing_routes, "make_routing_provider", lambda _db: _FakeGoongRoadProvider())
    road = client.post("/api/routing/road", headers=headers, json=road_payload)
    assert road.status_code == 200, road.text
    assert road.json()["distance_m"] == 1450
    assert len(road.json()["coordinates"]) == 2


def test_legacy_datasets_preserved_and_baseline_manifest_valid():
    manifest = json.loads(BASELINE_SCENARIOS.read_text(encoding="utf-8"))
    assert manifest["baseline_tag"] == "legacy"
    assert manifest["baseline_commit_sha"] == "70c54097a60722c09ff9ed0c269be58114336712"
    for item in manifest["datasets"]:
        target = REPO_ROOT / item["path"]
        assert target.is_file(), f"Legacy dataset missing: {item['path']}"
        raw = target.read_bytes().replace(b"\r\n", b"\n")
        assert len(raw) == item["bytes"]
        assert hashlib.sha256(raw).hexdigest()[:16] == item["sha256_prefix16"]
