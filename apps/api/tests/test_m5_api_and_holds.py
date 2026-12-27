"""M5-17..M5-24: API contract, concurrent last-seat hold, idempotency, replanning, grid & P1/P2 tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from geoalchemy2.elements import WKTElement

from app.core.config import settings
from app.models.entities import Booking, Evidence, Itinerary, ItineraryLeg, ItineraryVersion, POI, POIEntrance, User
from app.services.m5 import verifier
from tests.conftest import add_evidence, add_slot
from tests.helpers import sign_in


TOP5 = "/api/itineraries/top5"


def _make_traveler(client, db_session, email: str) -> dict[str, str]:
    user = User(
        id=str(uuid4()),
        email=email,
        display_name=email.split("@")[0],
        role="traveler",
        email_verified_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    token = sign_in(client, user)
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def _seed_m5_catalog(db_session, sample_experience):
    base_poi = sample_experience.poi
    base_poi.catalog_status = "published"
    base_poi.verification_status = "verified"
    base_poi.data_version = "2026.12.20-m5"
    sample_experience.verification_status = "verified"
    db_session.add(
        POIEntrance(
            poi_id=base_poi.id,
            label="Cổng chính",
            access_type="main",
            latitude=base_poi.latitude,
            longitude=base_poi.longitude,
            geom=WKTElement(f"POINT({base_poi.longitude} {base_poi.latitude})", srid=4326),
            allowed_modes=["walking", "motorcycle", "car", "driving"],
            wheelchair_accessible=True,
            is_primary=True,
            active=True,
        )
    )
    slot = add_slot(
        db_session,
        sample_experience,
        start="2030-10-01T02:00:00+00:00",  # 09:00 VN
        available=2,
        status="open",
    )
    now = datetime.now(timezone.utc)
    slot.confirmed_at, slot.expires_at = now - timedelta(days=1), now + timedelta(days=1)
    for target in (base_poi, sample_experience, slot):  # a hold needs a source for each
        add_evidence(db_session, target)
    free_poi = POI(
        id="poi-free-buu-dien",
        name="Bưu điện Trung tâm Sài Gòn",
        district="Quận 1",
        latitude=10.7798,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7798)", srid=4326),
        category="culture",
        address="02 Công xã Paris, Q1",
        opening_hours="07:30-18:00",
        tags=["culture", "heritage"],
        catalog_status="published",
        verification_status="verified",
        data_version="2026.12.20-m5",
    )
    db_session.add(free_poi)
    db_session.commit()
    return base_poi, free_poi, slot


def _m5_request(lat: float, lon: float, **overrides) -> dict:
    body = {
        "origin": {"latitude": lat, "longitude": lon, "label": "Trung tâm Q1"},
        "destination": {"latitude": lat, "longitude": lon, "label": "Trung tâm Q1"},
        "start_at": "2030-10-01T08:00:00+07:00",
        "end_at": "2030-10-01T15:00:00+07:00",
        "group_size": 2,
        "budget_vnd": 600000,
        "travel_mode": "motorcycle",
        "intent_weights": {"handicraft": 0.5, "culture": 0.5},
        "verify_final_routes": False,
        "max_stops": 3,
    }
    body.update(overrides)
    return body


def test_m5_17_top5_mixes_booked_slot_and_free_visit_with_utility_breakdown(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, _ = _seed_m5_catalog(db_session, sample_experience)

    res = client.post("/api/itineraries/top5", json=_m5_request(base_poi.latitude, base_poi.longitude))
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["returned_count"] >= 1
    assert data["data_version"] == "2026.12.20-m5"
    all_kinds = {s["stop_kind"] for p in data["plans"] for s in p["stops"]}
    assert "BOOKED_SLOT" in all_kinds
    assert "FREE_VISIT" in all_kinds
    top = data["plans"][0]
    assert 0.0 <= top["utility"]["total_utility"] <= 1.0
    assert top["utility"]["formula_version"] == "m5-utility-v1"
    assert top["is_booking_confirmed"] is False


def test_m5_19_select_and_hold_prevents_overbooking_and_enforces_idempotency_and_stale_version(
    client, db_session, sample_experience, monkeypatch
):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, slot = _seed_m5_catalog(db_session, sample_experience)
    req_body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])

    top_res = client.post("/api/itineraries/top5", json=req_body)
    assert top_res.status_code == 200, top_res.text
    chosen_plan = top_res.json()["plans"][0]

    h1 = _make_traveler(client, db_session, "race1@example.com")
    h2 = _make_traveler(client, db_session, "race2@example.com")

    hold_payload_1 = {
        "plan": chosen_plan,
        "trip_request": req_body,
        "idempotency_key": "idem-m5-race-user-1",
        "expected_data_version": "2026.12.20-m5",
        "expected_slot_versions": {slot.id: 1},
    }
    first = client.post("/api/itineraries/top5/select-and-hold", json=hold_payload_1, headers=h1)
    assert first.status_code == 201, first.text
    first_data = first.json()
    assert first_data["reused_existing"] is False
    assert len(first_data["holds"]) == 1
    assert first_data["holds"][0]["slot_id"] == slot.id
    assert first_data["holds"][0]["slot_version"] == 1  # a hold does not change the slot, only its free seats

    # Replay with same idempotency_key returns existing hold without double-booking
    replay = client.post("/api/itineraries/top5/select-and-hold", json=hold_payload_1, headers=h1)
    assert replay.status_code == 201, replay.text
    assert replay.json()["reused_existing"] is True
    assert replay.json()["itinerary_id"] == first_data["itinerary_id"]

    # The provider updates the slot, so its next version has a source of its own
    slot.version = 2
    add_evidence(db_session, slot)

    # Second traveler with stale slot version gets 409 SLOT_VERSION_CONFLICT
    hold_payload_2_stale = {
        "plan": chosen_plan,
        "trip_request": req_body,
        "idempotency_key": "idem-m5-race-user-2-stale",
        "expected_slot_versions": {slot.id: 1},
    }
    stale = client.post("/api/itineraries/top5/select-and-hold", json=hold_payload_2_stale, headers=h2)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "SLOT_VERSION_CONFLICT"

    # Second traveler with fresh slot version=2 still gets 409 SLOT_CAPACITY_CONFLICT (0 seats left -> NO OVERBOOK!)
    hold_payload_2_fresh = {
        "plan": chosen_plan,
        "trip_request": req_body,
        "idempotency_key": "idem-m5-race-user-2-fresh",
        "expected_slot_versions": {slot.id: 2},
    }
    conflict = client.post("/api/itineraries/top5/select-and-hold", json=hold_payload_2_fresh, headers=h2)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "SLOT_CAPACITY_CONFLICT"
    assert db_session.query(Booking).filter(Booking.slot_id == slot.id).count() == 1


@pytest.mark.parametrize("target, change, code", [
    ("experience", None, "CATALOG_NOT_VERIFIED"),
    ("experience", {"expires_at": datetime(2026, 1, 1, tzinfo=timezone.utc)}, "CATALOG_NOT_VERIFIED"),
    ("poi", None, "CATALOG_NOT_VERIFIED"),
    ("slot", None, "CAPACITY_NOT_CONFIRMED"),
    ("slot", {"expires_at": datetime(2026, 1, 1, tzinfo=timezone.utc)}, "CAPACITY_NOT_CONFIRMED"),
    ("slot", {"verification_status": "pending"}, "CAPACITY_NOT_CONFIRMED"),
])
def test_top5_hold_and_booking_refuse_the_same_slot(client, db_session, sample_experience, monkeypatch, target, change, code):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, _ = _seed_m5_catalog(db_session, sample_experience)
    body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])
    plan = client.post("/api/itineraries/top5", json=body).json()["plans"][0]
    headers = _make_traveler(client, db_session, "same-rule@example.com")
    payload = {"plan": plan, "trip_request": body, "idempotency_key": "idem-same-rule"}
    path = "/api/itineraries/top5/select-and-hold"
    earlier = client.post(path, json=payload | {"idempotency_key": "idem-earlier", "confirm_hold": False}, headers=headers).json()
    evidence = db_session.query(Evidence).filter(Evidence.target_type == target).one()
    if change is None:
        db_session.delete(evidence)
    for column, value in (change or {}).items():
        setattr(evidence, column, value)
    db_session.commit()

    held = client.post(path, json=payload, headers=headers)
    assert (held.status_code, held.json()["error"]["code"]) == (409, code)
    assert (db_session.query(Itinerary).count(), db_session.query(Booking).count()) == (1, 0)

    # Without a hold, a session that is still public can be saved; one without an approved source cannot, at any price.
    saved = client.post(path, json=payload | {"confirm_hold": False}, headers=headers)
    if target == "slot":
        assert (saved.status_code, saved.json()["holds"]) == (201, [])
    else:
        assert (saved.status_code, saved.json()["error"]["code"]) == (409, "EXPERIENCE_NOT_BOOKABLE")
    # The booking route says the same as the hold for a trip saved before the source went.
    stop = next(s for s in db_session.get(Itinerary, earlier["itinerary_id"]).stops if s.slot_id)
    booked = client.post("/api/bookings", json={"itinerary_id": stop.itinerary_id, "itinerary_stop_id": stop.id, "quantity": 2}, headers=headers)
    assert (booked.status_code, booked.json()["error"]["code"]) == (409, code)
    assert booked.json()["error"]["message"] == held.json()["error"]["message"]


def _booked_plan(client, base_poi, experience) -> dict:
    body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[experience.id])
    return {"plan": client.post(TOP5, json=body).json()["plans"][0], "trip_request": body, "idempotency_key": "idem-booked-plan"}


@pytest.mark.parametrize("missing, status, code", [
    ("email", 403, "EMAIL_NOT_VERIFIED"),
    ("provider", 409, "PROVIDER_UNAVAILABLE"),
])
def test_top5_hold_and_booking_need_a_verified_email_and_an_active_provider(
    client, db_session, sample_experience, monkeypatch, missing, status, code
):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, _ = _seed_m5_catalog(db_session, sample_experience)
    payload = _booked_plan(client, base_poi, sample_experience)
    headers = _make_traveler(client, db_session, "who-may-hold@example.com")
    if missing == "email":
        db_session.query(User).filter_by(email="who-may-hold@example.com").one().email_verified_at = None
    else:
        sample_experience.provider.is_active = False
    db_session.commit()

    held = client.post(f"{TOP5}/select-and-hold", json=payload, headers=headers)
    assert (held.status_code, held.json().get("error", {}).get("code")) == (status, code)
    assert db_session.query(Itinerary).count() == db_session.query(Booking).count() == 0

    saved = client.post(f"{TOP5}/select-and-hold", json=payload | {"confirm_hold": False}, headers=headers)
    assert (saved.status_code, saved.json()["holds"]) == (201, [])
    stop = next(s for s in db_session.get(Itinerary, saved.json()["itinerary_id"]).stops if s.slot_id)
    booked = client.post("/api/bookings", json={"itinerary_id": stop.itinerary_id, "itinerary_stop_id": stop.id, "quantity": 2}, headers=headers)
    assert (booked.status_code, booked.json()["error"]["code"]) == (status, code)
    assert booked.json()["error"]["message"] == held.json()["error"]["message"]


@pytest.mark.parametrize("kind", ["simulated", "no slot source"])
def test_a_plan_whose_seats_cannot_be_held_can_still_be_saved(client, db_session, sample_experience, monkeypatch, kind):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, _ = _seed_m5_catalog(db_session, sample_experience)
    db_session.query(Evidence).filter(Evidence.target_type == "slot").delete()
    if kind == "simulated":
        base_poi.verification_status = sample_experience.verification_status = "simulated"
    db_session.commit()
    payload = _booked_plan(client, base_poi, sample_experience)
    headers = _make_traveler(client, db_session, "save-only@example.com")

    assert client.post(f"{TOP5}/select-and-hold", json=payload, headers=headers).status_code == 409
    saved = client.post(f"{TOP5}/select-and-hold", json=payload | {"confirm_hold": False}, headers=headers)
    assert (saved.status_code, saved.json()["holds"]) == (201, []), saved.text
    assert db_session.query(Booking).count() == 0
    trip = client.get(f"/api/itineraries/{saved.json()['itinerary_id']}", headers=headers).json()
    assert [s["bookable"] for s in trip["stops"] if s["slot_id"]] == [False]


def test_a_top5_hold_leaves_the_other_seats_bookable(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, slot = _seed_m5_catalog(db_session, sample_experience)
    slot.available_reported = 4
    db_session.commit()
    body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])
    plan = client.post("/api/itineraries/top5", json=body).json()["plans"][0]
    for name in ("first", "second"):
        headers = _make_traveler(client, db_session, f"{name}-seats@example.com")
        held = client.post("/api/itineraries/top5/select-and-hold", headers=headers, json={
            "plan": plan, "trip_request": body, "idempotency_key": f"idem-{name}-seats",
        })
        assert held.status_code == 201, held.text
        trip = client.get(f"/api/itineraries/{held.json()['itinerary_id']}", headers=headers).json()
        stop = next(s for s in trip["stops"] if s["slot_id"])
        assert (stop["bookable"], stop["trust"], stop["data_status"], stop["stop_kind"]) == (True, "verified", "verified", "BOOKED_SLOT")
        assert (stop["cost_vnd"], stop["cost_basis"]) == (200_000, "listed")  # two people, 100k each


def test_a_reopened_booked_stop_gives_the_reasons_of_the_plan(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, slot = _seed_m5_catalog(db_session, sample_experience)
    slot.available_reported = 10
    sample_experience.intent_tags = ["nature"]  # only the experience says so, not its place
    db_session.commit()
    body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id],
                       taste={"likes": ["thien_nhien"]})
    plan = client.post(TOP5, json=body).json()["plans"][0]
    headers = _make_traveler(client, db_session, "same-reasons@example.com")
    saved = client.post(f"{TOP5}/select-and-hold", json={"plan": plan, "trip_request": body, "idempotency_key": "idem-same-reasons"}, headers=headers)

    def reasons() -> list:
        trip = client.get(f"/api/itineraries/{saved.json()['itinerary_id']}", headers=headers).json()
        return [s["taste_reasons"] for s in trip["stops"] if s["poi"]["id"] == base_poi.id]

    planned = [s["taste_reasons"] for s in plan["stops"] if s["poi_id"] == base_poi.id]
    assert reasons() == planned and planned[0][0]["code"] == "nature"
    replanned = client.post(f"/api/itineraries/{saved.json()['itinerary_id']}/replan-remaining", headers=headers,
                            json={"delay_min": 5, "apply_changes": True})
    assert replanned.json()["feasible"] is True, replanned.text
    assert reasons() == planned
    assert not any("taste_reasons" in s for v in db_session.query(ItineraryVersion) for s in v.stops_snapshot)


def test_browser_stop_ids_cannot_move_one_price_onto_another_stop(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, free_poi, _ = _seed_m5_catalog(db_session, sample_experience)
    free_poi.ticket_info = "Miễn phí"
    db_session.commit()
    body = _m5_request(
        base_poi.latitude, base_poi.longitude,
        must_visit_experience_ids=[sample_experience.id], must_visit_poi_ids=[free_poi.id],
    )
    plan = client.post("/api/itineraries/top5", json=body).json()["plans"][0]
    for stop in plan["stops"]:
        stop["stop_id"] = "same"
    held = client.post("/api/itineraries/top5/select-and-hold", headers=_make_traveler(client, db_session, "same-id@example.com"), json={
        "plan": plan, "trip_request": body, "idempotency_key": "idem-same-stop-id",
    }).json()
    assert [hold["amount_vnd"] for hold in held["holds"]] == [200_000]


def test_save_plan_rejects_a_place_hidden_after_the_preview(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, _ = _seed_m5_catalog(db_session, sample_experience)
    body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])
    plan = client.post("/api/itineraries/top5", json=body).json()["plans"][0]
    headers = _make_traveler(client, db_session, "hidden-m5@example.com")
    payload = {"plan": plan, "trip_request": body, "idempotency_key": "idem-m5-hidden"}
    path = "/api/itineraries/top5/select-and-hold"
    for column, value in (("verification_status", "hidden"), ("catalog_status", "archived")):
        old = getattr(base_poi, column)
        setattr(base_poi, column, value)
        db_session.commit()
        refused = client.post(path, json=payload, headers=headers)
        assert (refused.status_code, refused.json()["error"]["code"]) == (409, "CATALOG_POI_MISSING"), value
        setattr(base_poi, column, old)
        db_session.commit()
    monkeypatch.setattr(settings, "real_data_only", True)
    for place_status in ("verified", "community"):
        base_poi.verification_status = place_status
        for status in ("pending", "rejected", "hidden", "simulated"):
            sample_experience.verification_status = status
            db_session.commit()
            refused = client.post(path, json=payload, headers=headers)
            assert refused.status_code == 409, (place_status, status)
            assert refused.json()["error"]["code"] == "EXPERIENCE_NOT_BOOKABLE"
    assert db_session.query(Itinerary).count() == db_session.query(Booking).count() == 0
    sample_experience.verification_status = "verified"
    db_session.commit()
    assert client.post(path, json=payload, headers=headers).status_code == 201


@pytest.mark.parametrize("priced", [True, False])
def test_replan_gives_a_cost_difference_only_when_every_price_is_known(client, db_session, sample_experience, monkeypatch, priced):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, free_poi, slot = _seed_m5_catalog(db_session, sample_experience)
    slot.available_reported = 10
    if priced:
        free_poi.verification_status = "hidden"  # only the experience, with its listed price, is left
    db_session.commit()
    body = _m5_request(
        base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id],
        must_visit_poi_ids=[] if priced else [free_poi.id],
    )
    plan = client.post("/api/itineraries/top5", json=body).json()["plans"][0]
    assert plan["unknown_price_count"] == (0 if priced else 1)
    headers = _make_traveler(client, db_session, "replan-cost@example.com")
    held = client.post(
        "/api/itineraries/top5/select-and-hold", headers=headers,
        json={"plan": plan, "trip_request": body, "idempotency_key": "idem-replan-cost"},
    ).json()
    path = f"/api/itineraries/{held['itinerary_id']}/replan-remaining"
    kept = client.post(path, json={"delay_min": 5}, headers=headers).json()
    assert kept["feasible"] is True, kept
    assert kept["diff"]["cost_delta_vnd"] == (0 if priced else None)
    if not priced:  # the new plan drops the place without a price; the old one still had it
        dropped = client.post(path, json={"delay_min": 5, "remove_poi_ids": [free_poi.id]}, headers=headers).json()
        assert (dropped["feasible"], dropped["preview_plan"]["unknown_price_count"]) == (True, 0), dropped
        assert dropped["diff"]["cost_delta_vnd"] is None


def test_a_version_keeps_the_price_of_a_booked_stop(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, slot = _seed_m5_catalog(db_session, sample_experience)
    slot.available_reported = 10
    db_session.commit()
    body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])
    plan = client.post("/api/itineraries/top5", json=body).json()["plans"][0]
    headers = _make_traveler(client, db_session, "price-after-booking@example.com")
    held = client.post(
        "/api/itineraries/top5/select-and-hold", headers=headers,
        json={"plan": plan, "trip_request": body, "idempotency_key": "idem-price-after-booking"},
    ).json()
    path = f"/api/itineraries/{held['itinerary_id']}"

    def booked(stops: list[dict]) -> tuple:
        [stop] = [s for s in stops if s["slot_id"] == slot.id]
        return stop["cost_vnd"], stop["cost_basis"], stop["price_level"]

    paid = booked(client.get(path, headers=headers).json()["stops"])
    sample_experience.price_vnd += 1_000_000
    db_session.commit()
    changes = {"delay_min": 5, "new_budget_vnd": 650_000}
    preview = client.post(f"{path}/replan-remaining", json=changes, headers=headers).json()
    assert preview["feasible"] and booked(preview["preview_plan"]["stops"]) == paid
    assert db_session.get(Itinerary, held["itinerary_id"]).budget_vnd == body["budget_vnd"]
    replanned = client.post(f"{path}/replan-remaining", json={**changes, "apply_changes": True}, headers=headers).json()
    assert db_session.get(Itinerary, held["itinerary_id"]).budget_vnd == 650_000
    assert replanned["applied"] is True, replanned
    trip = client.get(path, headers=headers).json()
    version = client.get(f"{path}/versions", headers=headers).json()[-1]
    assert booked(trip["stops"]) == booked(version["stops"]) == paid
    assert version["total_cost_vnd"] == trip["estimated_cost_vnd"]
    paid_row = next(s for s in db_session.get(Itinerary, held["itinerary_id"]).stops if s.slot_id == slot.id)
    limit = client.post(f"{path}/replan-remaining", headers=headers, json={
        "completed_stop_ids": [paid_row.id], "new_budget_vnd": paid[0], "apply_changes": True,
    }).json()
    assert not limit["applied"] and limit["infeasibility_reasons"] == ["BUDGET_EXCEEDED"]
    assert db_session.get(Itinerary, held["itinerary_id"]).budget_vnd == 650_000


def test_m5_20_replan_remaining_preserves_completed_stops_and_confirmed_bookings(
    client, db_session, sample_experience, monkeypatch
):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, slot = _seed_m5_catalog(db_session, sample_experience)
    slot.available_reported = 10
    db_session.commit()

    req_body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])
    top_res = client.post("/api/itineraries/top5", json=req_body)
    chosen_plan = top_res.json()["plans"][0]
    headers = _make_traveler(client, db_session, "replan-m5@example.com")

    held = client.post(
        "/api/itineraries/top5/select-and-hold",
        json={"plan": chosen_plan, "trip_request": req_body, "idempotency_key": "idem-replan-base"},
        headers=headers,
    )
    assert held.status_code == 201, held.text
    itin_id = held.json()["itinerary_id"]
    booking_id = held.json()["holds"][0]["booking_id"]

    booking = db_session.get(Booking, booking_id)
    booking.status = "confirmed"
    db_session.commit()

    asked = []
    resolve = verifier.resolve_detailed_route
    monkeypatch.setattr(verifier, "resolve_detailed_route", lambda *args: asked.append(args) or resolve(*args))
    replan_res = client.post(
        f"/api/itineraries/{itin_id}/replan-remaining",
        json={"delay_min": 15, "remove_poi_ids": [base_poi.id], "apply_changes": False},
        headers=headers,
    )
    assert replan_res.status_code == 200, replan_res.text
    rdata = replan_res.json()
    assert slot.id in rdata["diff"]["preserved_booked_slot_ids"]
    assert asked  # the plan it would save has its times checked by the routing service
    db_session.refresh(booking)
    assert booking.status == "confirmed"


@pytest.mark.parametrize("target,column,value", [
    ("experience", "verification_status", "pending"),
    ("poi", "verification_status", "hidden"),
    ("poi", "catalog_status", "archived"),
    ("experience", "data_revision", 9),  # its source speaks of an older version, as good as lapsed
])
def test_replan_keeps_a_booked_stop_that_left_the_public_catalog(
    client, db_session, sample_experience, monkeypatch, target, column, value
):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, slot = _seed_m5_catalog(db_session, sample_experience)
    slot.available_reported = 10
    db_session.commit()
    req_body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])
    plan = client.post("/api/itineraries/top5", json=req_body).json()["plans"][0]
    headers = _make_traveler(client, db_session, "replan-hidden@example.com")
    held = client.post(
        "/api/itineraries/top5/select-and-hold",
        json={"plan": plan, "trip_request": req_body, "idempotency_key": "idem-replan-hidden"},
        headers=headers,
    ).json()
    booking = db_session.get(Booking, held["holds"][0]["booking_id"])
    booking.status = "confirmed"
    setattr(sample_experience if target == "experience" else base_poi, column, value)
    db_session.commit()

    path = f"/api/itineraries/{held['itinerary_id']}/replan-remaining"
    data = client.post(path, json={"delay_min": 5}, headers=headers).json()
    assert data["feasible"] is True, data
    assert [s["slot_id"] for s in data["preview_plan"]["stops"] if s["poi_id"] == base_poi.id] == [slot.id]

    # A slot the traveler only names, without a live booking, does not open a hidden place.
    booking.status = "cancelled"
    db_session.commit()
    data = client.post(path, json={"delay_min": 5, "locked_slot_ids": [slot.id]}, headers=headers).json()
    assert data["feasible"] is False


def test_m5_21_to_m5_24_departure_grid_eta_uncertainty_road_trip_and_ev(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, _, _ = _seed_m5_catalog(db_session, sample_experience)
    req_body = _m5_request(base_poi.latitude, base_poi.longitude)

    grid = client.post(
        "/api/itineraries/departure-grid",
        json={
            "trip_request": req_body,
            "earliest_departure": "2030-10-01T08:00:00+07:00",
            "latest_departure": "2030-10-01T08:45:00+07:00",
            "step_min": 15,
        },
    )
    assert grid.status_code == 200, grid.text
    gdata = grid.json()
    assert gdata["is_grid_search_only"] is True
    assert len(gdata["entries"]) == 4
    assert gdata["best_grid_departure"] is not None

    top_plan = client.post("/api/itineraries/top5", json=req_body).json()["plans"][0]
    unc_uncal = client.post(
        "/api/itineraries/eta-uncertainty",
        json={"plan": top_plan, "trip_request": req_body, "calibration_passed": False, "calibration_sample_count": 10},
    )
    assert unc_uncal.status_code == 200
    assert unc_uncal.json()["display_probability"] is False
    assert unc_uncal.json()["probability_on_time"] is None

    unc_cal = client.post(
        "/api/itineraries/eta-uncertainty",
        json={"plan": top_plan, "trip_request": req_body, "calibration_passed": True, "calibration_sample_count": 120},
    )
    assert unc_cal.status_code == 200
    assert unc_cal.json()["display_probability"] is True
    assert 0.0 <= unc_cal.json()["probability_on_time"] <= 1.0

    rt = client.post(
        "/api/itineraries/extensions/road-trip",
        json={
            "corridor_id": "hcmc-dalat-ql20",
            "total_days": 2,
            "shared_budget_vnd": 3000000,
            "candidates": [
                {"poi_id": "rt-1", "name": "Dầu Giây Stop", "chainage_km": 65, "day_index": 1, "duration_min": 45, "cost_vnd": 200000, "utility_score": 0.7},
                {"poi_id": "rt-2", "name": "Bảo Lộc Tea", "chainage_km": 180, "day_index": 1, "duration_min": 60, "cost_vnd": 300000, "utility_score": 0.9},
                {"poi_id": "rt-hotel", "name": "Homestay Bảo Lộc", "chainage_km": 185, "day_index": 1, "duration_min": 60, "cost_vnd": 900000, "utility_score": 0.85, "is_lodging": True},
                {"poi_id": "rt-3", "name": "Đà Lạt Center", "chainage_km": 295, "day_index": 2, "duration_min": 90, "cost_vnd": 400000, "utility_score": 0.95},
            ],
        },
    )
    assert rt.status_code == 200
    assert rt.json()["algorithm"] == "S-CDP"
    assert rt.json()["lodging_nights_covered"] == 1
    assert rt.json()["total_cost_vnd"] <= 3000000

    ev = client.post(
        "/api/itineraries/extensions/ev-plan",
        json={
            "battery_capacity_kwh": 60.0,
            "initial_soc_pct": 80.0,
            "min_soc_pct": 15.0,
            "consumption_kwh_per_km": 0.2,
            "vehicle_plug": "CCS2",
            "legs": [
                {
                    "from_label": "TP.HCM",
                    "to_label": "Bảo Lộc",
                    "distance_km": 180.0,
                    "charger_available_kwh": 35.0,
                    "charger_power_kw": 60.0,
                    "charger_plug": "CCS2",
                    "charger_verified": True,
                    "meal_available_during_charge": True,
                },
                {"from_label": "Bảo Lộc", "to_label": "Đà Lạt", "distance_km": 110.0},
            ],
        },
    )
    assert ev.status_code == 200
    ev_data = ev.json()
    assert ev_data["feasible"] is True
    assert ev_data["live_charger_status_supported"] is False
    assert ev_data["legs"][0]["meal_during_charge_verified"] is True


def test_m5_security_server_side_pricing_legs_persistence_and_apply_replan(
    client, db_session, sample_experience, monkeypatch
):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    base_poi, free_poi, slot = _seed_m5_catalog(db_session, sample_experience)
    slot.available_reported = 10
    db_session.commit()

    req_body = _m5_request(base_poi.latitude, base_poi.longitude, must_visit_experience_ids=[sample_experience.id])
    top_res = client.post("/api/itineraries/top5", json=req_body)
    assert top_res.status_code == 200, top_res.text
    chosen_plan = top_res.json()["plans"][0]

    # Tamper with client-supplied stop cost_vnd=0 on BOOKED_SLOT -> server MUST compute canonical price!
    tampered_plan = dict(chosen_plan)
    tampered_stops = []
    for s in chosen_plan["stops"]:
        s_copy = dict(s)
        if s_copy["stop_kind"] == "BOOKED_SLOT":
            s_copy["cost_vnd"] = 0
        tampered_stops.append(s_copy)
    tampered_plan["stops"] = tampered_stops

    headers = _make_traveler(client, db_session, "price-guard@example.com")
    held = client.post(
        "/api/itineraries/top5/select-and-hold",
        json={"plan": tampered_plan, "trip_request": req_body, "idempotency_key": "idem-price-guard-1"},
        headers=headers,
    )
    assert held.status_code == 201, held.text
    hdata = held.json()
    expected_amount = int(sample_experience.price_vnd or 0) * int(req_body["group_size"])
    assert hdata["holds"][0]["amount_vnd"] == expected_amount
    booking = db_session.get(Booking, hdata["holds"][0]["booking_id"])
    assert booking is not None and booking.amount_vnd == expected_amount

    # Verify ItineraryLeg rows are persisted when multi-stop plan exists
    itin_id = hdata["itinerary_id"]
    if len(chosen_plan["stops"]) >= 2:
        legs = db_session.query(ItineraryLeg).filter(ItineraryLeg.itinerary_id == itin_id).all()
        assert len(legs) >= 1

    # Verify apply_changes=True on replan-remaining succeeds with two-phase stop_order update (no unique violation)
    apply_res = client.post(
        f"/api/itineraries/{itin_id}/replan-remaining",
        json={"delay_min": 10, "apply_changes": True},
        headers=headers,
    )
    assert apply_res.status_code == 200, apply_res.text
    adata = apply_res.json()
    assert adata["applied"] is True
    assert adata["new_version"] == 2
    itin = db_session.get(Itinerary, itin_id)
    assert itin is not None and itin.version == 2


@pytest.mark.parametrize("confirm_hold", [False, True])
def test_reprice_before_save_rejects_group_limit_without_writes(
    client, db_session, sample_experience, monkeypatch, confirm_hold
):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    poi, _, slot = _seed_m5_catalog(db_session, sample_experience)
    req = _m5_request(poi.latitude, poi.longitude, must_visit_experience_ids=[sample_experience.id])
    plan = client.post(TOP5, json=req).json()["plans"][0]
    headers = _make_traveler(client, db_session, "reprice@example.com")
    sample_experience.price_vnd = req["budget_vnd"]
    db_session.commit()
    plan["total_cost_vnd"] = 1
    res = client.post(f"{TOP5}/select-and-hold", headers=headers, json={
        "plan": plan, "trip_request": req, "idempotency_key": "hold-budget-recheck", "confirm_hold": confirm_hold,
    })
    assert res.status_code == 409 and res.json()["error"]["code"] == "BUDGET_EXCEEDED"
    assert db_session.query(Itinerary).count() == db_session.query(Booking).count() == 0


def test_solver_does_not_offer_a_plan_at_the_exact_group_limit(client, db_session, sample_experience, monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")
    poi, _, _ = _seed_m5_catalog(db_session, sample_experience)
    req = _m5_request(poi.latitude, poi.longitude, must_visit_experience_ids=[sample_experience.id])
    plans = client.post(TOP5, json=req).json()["plans"]
    limit = min(plan["total_cost_vnd"] for plan in plans)
    assert limit > 0
    result = client.post(TOP5, json={**req, "budget_vnd": limit}).json()
    assert all(plan["total_cost_vnd"] < limit for plan in result["plans"])
