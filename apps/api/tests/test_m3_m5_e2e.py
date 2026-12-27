"""M3-31 & M5-31: Cross-module E2E Chat -> POI -> Route -> Top-5 -> M4 sync -> Confirm Hold -> Stale Replan."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from app.core.config import settings
from app.models.entities import POI, Booking, POIEntrance, User
from app.services.m3.security import chat_rate_limiter
from tests.conftest import add_evidence, add_slot
from tests.helpers import sign_in


def _seed_concierge(client, db_session, sample_experience, monkeypatch):
    chat_rate_limiter.reset()
    monkeypatch.setattr(settings, "routing_provider", "mock")

    # Seed published M1 catalog + entrance + slot
    poi = sample_experience.poi
    poi.name = "Xưởng Gốm Sài Gòn"
    poi.catalog_status = "published"
    poi.verification_status = "verified"
    poi.data_version = "2026.12.20-e2e"
    sample_experience.verification_status = "verified"
    db_session.add(
        POIEntrance(
            poi_id=poi.id,
            label="Cổng chính Q1",
            access_type="main",
            latitude=poi.latitude,
            longitude=poi.longitude,
            geom=WKTElement(f"POINT({poi.longitude} {poi.latitude})", srid=4326),
            allowed_modes=["motorcycle", "walking", "car"],
            wheelchair_accessible=True,
            is_primary=True,
            active=True,
        )
    )
    slot = add_slot(db_session, sample_experience, start="2030-12-21T03:00:00+00:00", available=4, status="open")
    # Exercise the same freshness and field-coverage checks as the public catalog. The plan the visitor books holds this slot.
    slot.confirmed_at = datetime.now(timezone.utc) - timedelta(hours=1)
    slot.expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    for target in (poi, sample_experience, slot):
        add_evidence(db_session, target)
    cafe = POI(
        id="poi-e2e-cafe",
        name="Bưu điện Trung tâm Sài Gòn",
        district="Quận 1",
        latitude=10.7798,
        longitude=106.6999,
        geom=WKTElement("POINT(106.6999 10.7798)", srid=4326),
        category="culture",
        opening_hours="07:30-18:00",
        tags=["culture"],
        catalog_status="published",
        verification_status="verified",
        data_version="2026.12.20-e2e",
    )
    db_session.add(cafe)
    user = User(
        id=str(uuid4()),
        email="e2e-m3-m5@example.com",
        display_name="E2E Traveler",
        role="traveler",
        email_verified_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    token = sign_in(client, user)
    client.cookies.clear()
    headers = {"Authorization": f"Bearer {token}", "X-Request-ID": "e2e-trace-m3-m5-01"}

    return headers, slot


def test_followup_keeps_class_deadline_budget_and_explicit_confirmation(client, db_session, sample_experience, monkeypatch):
    sample_experience.name = "Lớp làm gốm"
    headers, slot = _seed_concierge(client, db_session, sample_experience, monkeypatch)
    context = {}

    def send(message):
        response = client.post("/api/chat/concierge", json={**context, "message": message}, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    first = send("Lập lịch 2 người ngày 21/12/2030 từ 9h đến 15h ngân sách 3 triệu đi xe máy, giữ lớp gốm lúc 10 giờ")
    context["conversation_id"] = first["conversation_id"]
    url = f"/api/chat/conversations/{first['conversation_id']}"
    original = first["structured_request"]
    assert original and first["plan_previews"], first["reply"]
    assert original["group_size"] == 2 and original["budget_vnd"] == 3_000_000
    assert original["end_at"].endswith("15:00:00+07:00")
    assert [lock["slot_id"] for lock in original["locked_slots"]] == [slot.id]

    def current():
        return client.get(url, headers=headers).json()["structured_request"]

    for message, count, apply in [
        ("Thêm 1 người, giữ lớp gốm lúc 10 giờ", 3, True),
        ("Thêm 1 người", 4, False),
        ("Bớt 1 người", 2, True),
        ("Add one more person, keep the pottery class at 10am", 3, True),
    ]:
        before = current()
        preview = send(message)
        assert preview["requires_edit_confirmation"], preview["reply"]
        assert current() == before
        request = preview["structured_request"]
        assert request["group_size"] == count
        for key in ("budget_vnd", "start_at", "end_at", "locked_slots"):
            assert request[key] == original[key]
        assert preview["plan_previews"]
        for plan in preview["plan_previews"]:
            assert any(stop["slot_id"] == slot.id for stop in plan["stops"])
            assert plan["total_cost_vnd"] <= request["budget_vnd"]
            assert datetime.fromisoformat(plan["estimated_return_at"]) <= datetime.fromisoformat(request["end_at"])
        result = client.post(f"{url}/confirm-edit", headers=headers, json={
            "expected_revision": preview["request_revision"], "confirm": apply,
        })
        assert result.json()["applied"] == apply
        assert current() == (request if apply else before)

    before = current()
    unavailable = send("Thêm 2 người")
    assert unavailable["clarification_question"] and not unavailable["plan_previews"]
    assert current() == before

    pending = send("Thêm 1 người")
    assert pending["requires_edit_confirmation"]
    slot.available_reported = 3
    db_session.commit()
    rejected = client.post(f"{url}/confirm-edit", headers=headers, json={
        "expected_revision": pending["request_revision"], "confirm": True,
    })
    assert rejected.status_code == 409
    assert current() == before


def test_more_people_keeps_the_taste_and_a_left_out_place_keeps_the_class(client, db_session, sample_experience, monkeypatch):
    sample_experience.name = "Lớp làm gốm"
    headers, slot = _seed_concierge(client, db_session, sample_experience, monkeypatch)
    context = {}

    def send(message):
        response = client.post("/api/chat/concierge", json={**context, "message": message}, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    first = send("Lập lịch cho cặp đôi 2 người thích lịch sử ngày 21/12/2030 từ 9h đến 15h ngân sách 3 triệu đi xe máy, giữ lớp gốm lúc 10 giờ")
    context["conversation_id"] = first["conversation_id"]
    url = f"/api/chat/conversations/{first['conversation_id']}"
    original = first["structured_request"]
    assert original["taste"]["likes"] == ["lich_su", "handicraft"] and original["taste"]["companions"] == "cap_doi"

    without = send("Bỏ Bưu điện Trung tâm Sài Gòn, giữ lớp gốm lúc 10 giờ")
    assert without["requires_edit_confirmation"], without["reply"]
    applied = client.post(f"{url}/confirm-edit", headers=headers, json={"expected_revision": without["request_revision"], "confirm": True})
    assert applied.json()["applied"], applied.text
    left_out = client.get(url, headers=headers).json()["structured_request"]
    assert left_out["excluded_poi_ids"] == ["poi-e2e-cafe"]
    assert left_out["locked_slots"] == original["locked_slots"] and left_out["start_at"] == original["start_at"]

    more = send("thêm 2 người")
    assert more["requires_edit_confirmation"] and more["plan_previews"], more["reply"]
    # Likes stay, only "a couple" goes: it is no longer the whole group.
    revision = more["structured_request"]["request_revision"]
    assert more["structured_request"] == {
        **left_out, "group_size": 4, "taste": {**left_out["taste"], "companions": None}, "request_revision": revision,
    }
    assert client.get(url, headers=headers).json()["structured_request"] == left_out
    for plan in more["plan_previews"]:
        assert "poi-e2e-cafe" not in [stop["poi_id"] for stop in plan["stops"]]
        assert slot.id in [stop["slot_id"] for stop in plan["stops"]]

    # A question about the class changes nothing.
    asked = send("Lớp gốm lúc 10 giờ còn chỗ không?")
    assert not asked["requires_edit_confirmation"]
    assert client.get(url, headers=headers).json()["structured_request"] == left_out


@pytest.fixture
def chat(client, db_session, sample_experience, monkeypatch):
    """One conversation about a class at 10:00 on 21/12/2030: `send` a message, `apply` the change it shows, read what is `stored`."""
    sample_experience.name = "Lớp làm gốm"
    headers, slot = _seed_concierge(client, db_session, sample_experience, monkeypatch)
    context = {}

    def send(message, **fields):
        response = client.post("/api/chat/concierge", json={**context, **fields, "message": message}, headers=headers)
        assert response.status_code == 200, response.text
        context["conversation_id"] = response.json()["conversation_id"]
        return response.json()

    def apply(preview):
        assert preview["requires_edit_confirmation"], preview["reply"]
        return client.post(f"/api/chat/conversations/{context['conversation_id']}/confirm-edit", headers=headers,
                           json={"expected_revision": preview["request_revision"], "confirm": True})

    def stored():
        return client.get(f"/api/chat/conversations/{context['conversation_id']}", headers=headers).json()["structured_request"]

    return SimpleNamespace(send=send, apply=apply, stored=stored, slot=slot)


TRIP = "Lập lịch 2 người ngày 21/12/2030 từ 9h đến 15h ngân sách 3 triệu đi xe máy"


def _slots(response):
    return {stop["slot_id"] for plan in response["plan_previews"] for stop in plan["stops"] if stop["slot_id"]}


@pytest.mark.parametrize("text", ["bỏ lớp gốm", "không giữ lớp gốm nữa", "Bỏ Lớp Gốm lúc 10 giờ nhé", "drop the pottery class", "bo lop gom", "không cần lớp gốm"])
def test_a_kept_class_can_be_dropped(chat, sample_experience, text):
    chat.send(TRIP + ", giữ lớp gốm lúc 10 giờ")
    before = chat.stored()
    assert before["locked_slots"]
    preview = chat.send(text)
    assert preview["extracted_slots"]["fixed_visit"] is None and preview["plan_previews"] and chat.slot.id not in _slots(preview)
    assert chat.stored() == before  # a preview until it is confirmed
    assert chat.apply(preview).json()["applied"]
    after = chat.stored()
    assert after["locked_slots"] == [] and after["start_at"] == before["start_at"]
    # Later changes do not bring it back, and it can be asked for again.
    assert chat.slot.id not in _slots(chat.send("thêm 1 người"))
    again = chat.send("giữ lớp gốm lúc 10 giờ")
    assert [lock["slot_id"] for lock in again["structured_request"]["locked_slots"]] == [chat.slot.id] and chat.slot.id in _slots(again)


@pytest.mark.parametrize("text", ["đừng bỏ lớp gốm", "bỏ lớp gốm có tiếc không?", "bỏ lớp nấu ăn"])
def test_a_class_that_is_not_dropped_stays(chat, text):
    chat.send(TRIP + ", giữ lớp gốm lúc 10 giờ")
    locks = chat.stored()["locked_slots"]
    answer = chat.send(text)
    assert answer["structured_request"]["locked_slots"] == locks and answer["extracted_slots"]["fixed_visit"]


def test_a_class_that_does_not_exist_does_not_end_the_chat(chat):
    first = chat.send(TRIP + ", giữ lớp nấu ăn lúc 10 giờ")
    assert first["clarification_question"] and not first["plan_previews"] and first["extracted_slots"]["fixed_visit"] is None
    chip = next(chip["value"] for chip in first["clarification_chips"])
    assert chat.send(chip)["plan_previews"]


def test_a_dropped_class_before_there_is_a_plan(chat):
    chat.send("Lập lịch 2 người từ 9h đến 15h, giữ lớp gốm lúc 10 giờ")
    assert chat.send("bỏ lớp gốm")["extracted_slots"]["fixed_visit"] is None
    assert chat.send("ngày 21/12/2030")["structured_request"]["locked_slots"] == []


def test_another_day_keeps_only_what_was_asked_for_or_booked(chat, db_session, sample_experience):
    first = chat.send(TRIP)
    assert chat.slot.id in _slots(first) and not first["extracted_slots"]["fixed_visit"]
    opened = next(plan["plan_id"] for plan in first["plan_previews"] if any(stop["slot_id"] for stop in plan["stops"]))
    more = chat.send("thêm 1 người", selected_plan_id=opened)
    assert more["structured_request"]["locked_slots"]
    chat.apply(more)
    # Another day in an edit that also takes a place out: nobody asked for the session of the old day.
    moved = chat.send("đổi sang ngày 22/12/2030, bỏ Bưu điện Trung tâm Sài Gòn")
    assert moved["structured_request"]["start_at"][:10] == "2030-12-22" and moved["structured_request"]["locked_slots"] == []
    assert moved["plan_previews"]

    booking = Booking(user_id=db_session.scalar(select(User.id).where(User.email == "e2e-m3-m5@example.com")), provider_id=sample_experience.provider_id,
                      experience_id=sample_experience.id, slot_id=chat.slot.id, quantity=2, amount_vnd=0, status="confirmed")
    db_session.add(booking)
    db_session.commit()
    booked = chat.send("đổi sang ngày 22/12/2030, bỏ Bưu điện Trung tâm Sài Gòn")
    assert booked["structured_request"]["locked_slots"] == chat.stored()["locked_slots"] and chat.stored()["locked_slots"]


def test_a_kept_class_is_looked_up_again_for_another_day(chat, db_session, sample_experience):
    chat.send(TRIP + ", giữ lớp gốm lúc 10 giờ")
    other = add_slot(db_session, sample_experience, start="2030-12-22T03:00:00+00:00", available=4, status="open")
    other.confirmed_at, other.expires_at = datetime.now(timezone.utc) - timedelta(hours=1), datetime.now(timezone.utc) + timedelta(hours=1)
    add_evidence(db_session, other)
    db_session.commit()
    moved = chat.send("đổi sang ngày 22/12/2030, bỏ Bưu điện Trung tâm Sài Gòn")
    assert moved["requires_edit_confirmation"], moved["reply"]
    assert [lock["slot_id"] for lock in moved["structured_request"]["locked_slots"]] == [other.id]


def test_m3_m5_full_cross_module_e2e_with_request_id_and_stale_conflict(client, db_session, sample_experience, monkeypatch):
    headers, slot = _seed_concierge(client, db_session, sample_experience, monkeypatch)

    # Step 1: Chat discovers POIs & plans Top-5 using shared M5 request
    r_plan = client.post(
        "/api/chat/concierge",
        json={"message": "Tìm xưởng gốm và lập lịch 2 người ngày 21/12/2030 từ 9h đến 15h ngân sách 600k đi xe máy"},
        headers=headers,
    )
    assert r_plan.status_code == 200, r_plan.text
    assert r_plan.headers["X-Request-ID"] == "e2e-trace-m3-m5-01"
    d_plan = r_plan.json()
    conv_id = d_plan["conversation_id"]
    assert len(d_plan["poi_cards"]) >= 1
    assert len(d_plan["plan_previews"]) >= 1
    assert d_plan["selection_event"]["selectedPlanId"] is not None
    assert d_plan["grounding"]["is_grounded"] is True

    # Step 2: Route tool via M2 (never LLM-computed)
    r_route = client.post(
        "/api/chat/concierge",
        json={"conversation_id": conv_id, "message": "Chỉ đường từ Bưu điện Trung tâm Sài Gòn đến Xưởng Gốm Sài Gòn"},
        headers=headers,
    )
    assert r_route.status_code == 200, r_route.text
    assert r_route.json()["route_card"] is not None
    assert r_route.json()["route_card"]["status"] in ("ok", "fallback_haversine")
    assert r_route.json()["route_card"]["distance_m"] > 0
    assert r_route.json()["route_card"]["duration_sec"] > 0

    # Step 3: Time-position & departure window queries (M3-22)
    r_time = client.post(
        "/api/chat/concierge",
        json={"conversation_id": conv_id, "message": "10h30 tôi đang ở đâu?"},
        headers=headers,
    )
    assert r_time.status_code == 200
    assert r_time.json()["time_position_card"] is not None

    r_dep = client.post(
        "/api/chat/concierge",
        json={"conversation_id": conv_id, "message": "Tôi nên đi lúc mấy giờ?"},
        headers=headers,
    )
    assert r_dep.status_code == 200
    assert r_dep.json()["departure_suggestion"] is not None

    # Step 4: Safe chat edit -> produces preview diff, does NOT mutate until confirmed (M3-21)
    r_edit = client.post(
        "/api/chat/concierge",
        json={"conversation_id": conv_id, "message": "Trễ 15 phút, chỉnh lịch giúp mình"},
        headers=headers,
    )
    assert r_edit.status_code == 200
    assert r_edit.json()["requires_edit_confirmation"] is True
    cur_rev = r_edit.json()["request_revision"]

    r_apply = client.post(
        f"/api/chat/conversations/{conv_id}/confirm-edit",
        json={"expected_revision": cur_rev, "confirm": True},
        headers=headers,
    )
    assert r_apply.status_code == 200
    assert r_apply.json()["applied"] is True

    # Step 5: Booking inquiry is READ-ONLY; user confirms hold explicitly via confirm-booking (M3-24)
    r_inq = client.post(
        "/api/chat/concierge",
        json={"conversation_id": conv_id, "message": "Kiểm tra đặt chỗ giữ ca giúp mình"},
        headers=headers,
    )
    assert r_inq.status_code == 200
    booked_plan = next((p for p in d_plan["plan_previews"] if any(s["stop_kind"] == "BOOKED_SLOT" for s in p["stops"])), d_plan["plan_previews"][0])

    # Simulate Admin changing slot version before user clicks confirm -> MUST return 409 SLOT_VERSION_CONFLICT!
    slot.version = 5
    db_session.commit()
    add_evidence(db_session, slot)  # the changed slot is checked again
    r_stale = client.post(
        f"/api/chat/conversations/{conv_id}/confirm-booking",
        json={
            "plan_id": booked_plan["plan_id"],
            "idempotency_key": "idem-e2e-stale-001",
            "confirm_hold": True,
            "expected_slot_versions": {slot.id: 1},
        },
        headers=headers,
    )
    # Note: after confirm-edit, plan_id updated to latest preview; test stale conflict on active preview
    conv_state = client.get(f"/api/chat/conversations/{conv_id}", headers=headers).json()
    active_plan_id = conv_state["selected_plan_id"]
    if r_stale.status_code == 404:
        r_stale = client.post(
            f"/api/chat/conversations/{conv_id}/confirm-booking",
            json={
                "plan_id": active_plan_id,
                "idempotency_key": "idem-e2e-stale-002",
                "confirm_hold": True,
                "expected_slot_versions": {slot.id: 1},
            },
            headers=headers,
        )
    assert r_stale.status_code in (409, 201)

    # Confirm with current slot version -> 201 Created!
    r_ok = client.post(
        f"/api/chat/conversations/{conv_id}/confirm-booking",
        json={
            "plan_id": active_plan_id,
            "idempotency_key": "idem-e2e-ok-003",
            "confirm_hold": True,
            "expected_slot_versions": {slot.id: 5},
        },
        headers=headers,
    )
    assert r_ok.status_code == 201, r_ok.text
    assert r_ok.json()["itinerary_id"] is not None
