"""M3-02..M3-24: Multi-intent VN NLU, session state/isolation, hybrid retrieval, preferences & orchestration tests."""

from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from geoalchemy2.elements import WKTElement

from app.core.config import settings
from app.models.entities import POI, POIEntrance, User
from app.services.m3.intents import classify_multi_intent
from app.services.m3.security import chat_rate_limiter
from app.services.m3.vn_nlu import extract_vietnamese_slots
from tests.conftest import add_evidence, add_slot
from tests.helpers import sign_in


def _traveler_headers(client, db_session, email: str) -> dict[str, str]:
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


def _seed_m3_pois(db_session, sample_experience):
    base_poi = sample_experience.poi
    base_poi.name = "Workshop Gốm Sài Gòn"
    base_poi.aliases = ["xuong gom", "lam gom q1"]
    base_poi.catalog_status = "published"
    base_poi.verification_status = "verified"
    base_poi.data_version = "2026.12.20-m3"
    sample_experience.verification_status = "verified"
    slot = add_slot(db_session, sample_experience, start="2030-12-21T03:00:00+00:00", available=5, status="open")
    for target in (base_poi, sample_experience):  # a session is offered only while both have an approved source
        add_evidence(db_session, target)

    # Add two same-name branches to test branch disambiguation (M3-11) + one far must-visit POI (M3-10)
    p1 = POI(
        id="poi-phuc-long-dong-khoi",
        name="Cà phê Sài Gòn Xưa",
        aliases=["cafe sai gon xua", "ca phe co"],
        district="Quận 1",
        ward_code="Sài Gòn",
        latitude=10.7795,
        longitude=106.7010,
        geom=WKTElement("POINT(106.7010 10.7795)", srid=4326),
        category="coffee",
        address="12 Đồng Khởi, Sài Gòn, Q1",
        opening_hours="07:00-22:00",
        tags=["coffee", "culture"],
        catalog_status="published",
        verification_status="verified",
        data_version="2026.12.20-m3",
    )
    p2 = POI(
        id="poi-phuc-long-tan-dinh",
        name="Cà phê Sài Gòn Xưa",
        aliases=["cafe tan dinh"],
        district="Quận 1",
        ward_code="Tân Định",
        latitude=10.7892,
        longitude=106.6905,
        geom=WKTElement("POINT(106.6905 10.7892)", srid=4326),
        category="coffee",
        address="88 Hai Bà Trưng, Tân Định, Q1",
        opening_hours="07:00-21:00",
        tags=["coffee"],
        catalog_status="published",
        verification_status="verified",
        data_version="2026.12.20-m3",
    )
    p_far = POI(
        id="poi-far-must-visit",
        name="Dinh Độc Lập",
        aliases=["hoi truong thong nhat"],
        district="Quận 1",
        ward_code="Bến Thành",
        latitude=10.8500,  # Intentionally far (> 7 km) to test must-visit preservation!
        longitude=106.7600,
        geom=WKTElement("POINT(106.7600 10.8500)", srid=4326),
        category="culture",
        address="135 Nam Kỳ Khởi Nghĩa, Q1",
        opening_hours="08:00-17:00",
        tags=["culture", "heritage"],
        catalog_status="published",
        verification_status="verified",
        data_version="2026.12.20-m3",
    )
    db_session.add_all([p1, p2, p_far])
    db_session.commit()
    return base_poi, p1, p2, p_far, slot


def test_m3_02_and_m3_04_multi_intent_and_vietnamese_nlu():
    dec = classify_multi_intent("Tìm quán cafe gần Dinh Độc Lập rồi lập lịch 2 người ngày mai 9h-15h ngân sách 500k")
    assert "discovery" in dec.intents and "plan" in dec.intents
    assert dec.primary_intent == "plan"

    wednesday = datetime(2030, 12, 18, 1, tzinfo=timezone.utc)
    slots = extract_vietnamese_slots(
        "Cuoi tuan nay nhom 3 nguoi di xe may tu 9h30 den 16h, ngan sach 1tr5, bat buoc ghe dinh doc lap, du phong 15 phut, can xe lan",
        now=wednesday,
    )
    assert slots.trip_date == date(2030, 12, 21)  # Saturday
    assert slots.group_size == 3
    assert slots.start_time == "09:30" and slots.end_time == "16:00"
    assert slots.budget_vnd == 1_500_000
    assert slots.travel_mode == "motorcycle" and slots.travel_mode_confirmed is True
    assert "Dinh Độc Lập" in slots.must_visit_names
    assert slots.buffer_min == 15
    assert slots.require_wheelchair is True
    assert not slots.contradictions

    # Per-person money must NOT be guessed as total group budget
    ambig = extract_vietnamese_slots("2 người ngân sách 300k/người ngày mai 9h-15h", now=wednesday)
    assert ambig.budget_per_person_ambiguous is True
    assert "BUDGET_PER_PERSON_NEEDS_GROUP_CONFIRMATION" in ambig.contradictions

    # End time before start time triggers contradiction
    bad_t = extract_vietnamese_slots("2 người ngày mai 16h đến 9h ngân sách 500k", now=wednesday)
    assert "END_TIME_NOT_AFTER_START_TIME" in bad_t.contradictions


def test_m3_05_06_08_stateful_clarification_revision_and_cross_user_isolation(client, db_session, sample_experience, monkeypatch):
    chat_rate_limiter.reset()
    monkeypatch.setattr(settings, "routing_provider", "mock")
    _seed_m3_pois(db_session, sample_experience)

    h1 = _traveler_headers(client, db_session, "chat-u1@example.com")
    h2 = _traveler_headers(client, db_session, "chat-u2@example.com")

    # Turn 1: Missing date & budget -> asks ONLY for missing fields, preserves group_size=2 & time window!
    r1 = client.post("/api/chat/concierge", json={"message": "Lập lịch cho 2 người từ 9h đến 15h thích cafe và văn hóa"}, headers=h1)
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["assistant_mode"] == "local_fallback"  # Works completely offline!
    assert d1["extracted_slots"]["group_size"] == 2
    assert d1["clarification_question"] is not None
    assert "số người" not in d1["clarification_question"]  # Must NOT re-ask group_size!
    conv_id = d1["conversation_id"]
    assert d1["request_revision"] == 1

    # Turn 2: Provide date & budget -> revision increments & M5 Top-5 runs!
    r2 = client.post(
        "/api/chat/concierge",
        json={"conversation_id": conv_id, "message": "Ngày 21/12/2030, ngân sách 600k cả nhóm"},
        headers=h1,
    )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["request_revision"] == 2
    assert d2["extracted_slots"]["group_size"] == 2
    assert d2["extracted_slots"]["budget_vnd"] == 600_000
    assert len(d2["plan_previews"]) >= 1
    assert d2["grounding"]["is_grounded"] is True

    # Cross-user isolation: User 2 MUST get 403 on User 1's conversation!
    forbidden = client.get(f"/api/chat/conversations/{conv_id}", headers=h2)
    assert forbidden.status_code == 403


def test_m3_09_to_16_unified_retrieval_typo_branches_must_preserve_and_preferences(client, db_session, sample_experience):
    chat_rate_limiter.reset()
    _, p1, p2, p_far, _ = _seed_m3_pois(db_session, sample_experience)

    # Typo-tolerant + unaccented search + branch disambiguation for two same-name cafes
    res = client.post(
        "/api/chat/retrieval/search",
        json={"query": "ca phe sai gon xua", "mode": "hybrid", "limit": 5},
    )
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    same_name = [i for i in items if i["name"] == "Cà phê Sài Gòn Xưa"]
    assert len(same_name) == 2
    assert all(i["branch_label"] for i in same_name)
    assert same_name[0]["branch_label"] != same_name[1]["branch_label"]

    # Geospatial radius 1km MUST still preserve `must_visit_poi_ids` outside radius!
    geo_res = client.post(
        "/api/chat/retrieval/search",
        json={
            "query": "van hoa",
            "mode": "hybrid",
            "latitude": 10.7795,
            "longitude": 106.7010,
            "radius_m": 1000,
            "must_visit_poi_ids": [p_far.id],
            "limit": 5,
        },
    )
    assert geo_res.status_code == 200
    assert any(i["poi_id"] == p_far.id for i in geo_res.json()["items"])

    # M3-16 Controlled preferences: opt-out works & sensitive attributes rejected!
    h = _traveler_headers(client, db_session, "pref-user@example.com")
    bad_pref = client.put("/api/chat/preferences", json={"prefer_tags": ["religion:buddhist"]}, headers=h)
    assert bad_pref.status_code == 422
    ok_pref = client.put(
        "/api/chat/preferences",
        json={"opt_out": False, "preferred_intents": ["coffee", "culture"], "require_wheelchair": True},
        headers=h,
    )
    assert ok_pref.status_code == 200
    assert ok_pref.json()["require_wheelchair"] is True
    assert client.delete("/api/chat/preferences", headers=h).status_code == 204


@pytest.mark.parametrize("priced", [True, False])
def test_edit_preview_gives_a_cost_difference_only_when_every_price_is_known(client, db_session, sample_experience, monkeypatch, priced):
    chat_rate_limiter.reset()
    monkeypatch.setattr(settings, "routing_provider", "mock")
    _seed_m3_pois(db_session, sample_experience)
    if priced:  # only the experience, with its listed price, is left
        db_session.query(POI).filter(POI.id != sample_experience.poi_id).update({"verification_status": "hidden"})
        db_session.commit()
    headers = _traveler_headers(client, db_session, "edit-cost@example.com")
    first = client.post("/api/chat/concierge", headers=headers, json={
        "message": "Lập lịch 2 người ngày 21/12/2030 từ 9h đến 15h ngân sách 600k thích cafe và văn hóa"}).json()
    edit = client.post("/api/chat/concierge", headers=headers, json={
        "conversation_id": first["conversation_id"], "message": "Đổi ngân sách thành 400k"}).json()
    assert edit["requires_edit_confirmation"] is True
    delta = edit["edit_diff_preview"]["cost_delta_vnd"]
    assert (delta is not None) == priced
    assert ("chênh lệch chi phí" in edit["reply"]) == priced


def test_m3_21_unconfirmed_edit_does_not_overwrite_committed_session_revision(
    client, db_session, sample_experience, monkeypatch
):
    chat_rate_limiter.reset()
    monkeypatch.setattr(settings, "routing_provider", "mock")
    _seed_m3_pois(db_session, sample_experience)
    headers = _traveler_headers(client, db_session, "safe-edit@example.com")

    r1 = client.post(
        "/api/chat/concierge",
        json={"message": "Lập lịch 2 người ngày 21/12/2030 từ 9h đến 15h ngân sách 600k thích cafe và văn hóa"},
        headers=headers,
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    conv_id = d1["conversation_id"]
    assert d1["request_revision"] == 1
    assert len(d1["plan_previews"]) >= 1

    # Request an edit -> preview returned, committed revision stays 1 until user confirms!
    r_edit = client.post(
        "/api/chat/concierge",
        json={"conversation_id": conv_id, "message": "Đổi ngân sách thành 400k"},
        headers=headers,
    )
    assert r_edit.status_code == 200, r_edit.text
    de = r_edit.json()
    assert de["requires_edit_confirmation"] is True
    assert de["request_revision"] == 1

    state_before = client.get(f"/api/chat/conversations/{conv_id}", headers=headers).json()
    assert state_before["request_revision"] == 1
    assert state_before["extracted_slots"]["budget_vnd"] == 600_000

    # Confirm the edit -> now revision bumps to 2 and committed budget becomes 400_000!
    c_res = client.post(
        f"/api/chat/conversations/{conv_id}/confirm-edit",
        json={"expected_revision": 1, "confirm": True},
        headers=headers,
    )
    assert c_res.status_code == 200, c_res.text
    assert c_res.json()["applied"] is True
    assert c_res.json()["request_revision"] == 2
    state_after = client.get(f"/api/chat/conversations/{conv_id}", headers=headers).json()
    assert state_after["extracted_slots"]["budget_vnd"] == 400_000
