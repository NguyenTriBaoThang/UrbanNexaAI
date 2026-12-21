"""Regressions for public APIs and repeated gateway events, using isolated SQLite fixtures."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.models.entities import Booking, NotificationDelivery, PaymentTransaction
from tests.helpers import sign_in
from tests.test_bookings import (
    _booking_fixture,
    _prepare_momo_booking,
    _prepare_vnpay_booking,
    _signed_ipn,
    _signed_momo_ipn,
)


@pytest.mark.parametrize("gateway", ["momo", "vnpay"])
def test_retry_and_duplicate_payment_failures(client, db_session, monkeypatch, gateway):
    monkeypatch.setattr(settings, "smtp_host", "test.invalid")
    monkeypatch.setattr(settings, "smtp_from_email", "test@example.org")
    if gateway == "momo":
        booking_id, first, _ = _prepare_momo_booking(client, db_session, monkeypatch)
    else:
        _, booking_id, first, _ = _prepare_vnpay_booking(client, db_session, monkeypatch)

    def fail_twice(payment):
        for _ in range(2):
            if gateway == "momo":
                body = _signed_momo_ipn(payment, result_code=1006)
                assert client.post("/api/payments/momo/ipn", json=body).status_code == 204
            else:
                params = _signed_ipn(payment, response_code="24", transaction_status="02")
                assert client.get("/api/payments/vnpay/ipn", params=params).json()["RspCode"] in {"00", "02"}
        db_session.refresh(payment)
        assert payment.status == "failed"

    fail_twice(first)
    assert client.post(f"/api/bookings/{booking_id}/checkout").status_code == 200
    second = db_session.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.booking_id == booking_id,
            PaymentTransaction.id != first.id,
        )
    )
    fail_twice(second)
    keys = db_session.scalars(
        select(NotificationDelivery.idempotency_key).where(
            NotificationDelivery.booking_id == booking_id,
            NotificationDelivery.idempotency_key.like("%:payment_failed"),
        )
    ).all()
    assert len(set(keys)) == len(keys) == 2


def test_hold_without_provider_user_and_effective_availability(client, db_session):
    traveler, provider, itinerary, stop, slot = _booking_fixture(db_session)
    provider.is_active = False
    db_session.commit()
    sign_in(client, traveler)
    response = client.post(
        "/api/bookings",
        json={
            "itinerary_id": itinerary.id,
            "itinerary_stop_id": stop.id,
            "quantity": 2,
        },
    )
    assert response.status_code == 201
    client.cookies.clear()
    url = f"/api/experiences/{slot.experience_id}/slots"
    params = {"slot_id": slot.id, "group_size": 2}
    assert client.get("/api/experiences", params=params).json() == []
    data = client.get(url).json()[0]
    assert data["available_reported"] == 2 and data["available_remaining"] == 0
    booking = db_session.get(Booking, response.json()["id"])
    booking.hold_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    assert client.get(url).json()[0]["available_remaining"] == 2
    assert len(client.get("/api/experiences", params=params).json()) == 1


def test_catalog_rejects_naive_times(client):
    for field in ("start_at", "end_at"):
        response = client.get("/api/experiences", params={field: "2030-10-01T12:00:00"})
        assert response.status_code == 422


def test_module_flags_on_main_application(client, monkeypatch):
    for module, endpoint in enumerate(
        [
            "pois",
            "routing/capabilities",
            "chat/status",
            "models-3d/calibration",
            "payments/status",
        ],
        start=1,
    ):
        monkeypatch.setattr(settings, f"feature_m{module}_enabled", False)
        response = client.get("/api/" + endpoint)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "FEATURE_DISABLED"
    assert client.get("/ready").status_code == 200
    assert client.get("/api/payments/vnpay/ipn").status_code != 503


def test_unmigrated_database_not_ready(client, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    try:
        with Session(engine) as db:
            monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
            assert client.get("/health").status_code == 200
            assert client.get("/ready").status_code == 503
    finally:
        engine.dispose()


def test_admin_operator_and_catalog_pagination(client, db_session):
    import json

    from app.models.entities import OperatorOrg
    from tests.helpers import make_user

    org = OperatorOrg(name="Example Tours", slug="tour-test")
    db_session.add(org)
    db_session.commit()
    operator = make_user(db_session, "operator", operator_org_id=org.id)
    sign_in(client, make_user(db_session, "admin"))
    assert client.get("/api/admin/operator-orgs").json() == [{"id": org.id, "name": org.name}]
    res = client.patch(
        f"/api/admin/users/{operator.id}",
        json={
            "role": "operator",
            "is_active": False,
            "operator_org_id": org.id,
        },
    )
    assert res.status_code == 200 and not res.json()["is_active"]
    for name in ("First", "Second"):
        created = client.post(
            "/api/admin/places",
            json={
                "name": name,
                "category": "cafe",
                "address": "Sample Street",
                "latitude": 10.77,
                "longitude": 106.7,
            },
        )
        assert created.status_code == 201
    url = "/api/admin/places"
    page = client.get(url, params={"limit": 1, "offset": 1})
    assert page.headers["x-total-count"] == "2"
    assert json.loads(page.headers["x-place-counts"]) == {"draft": 2}
    target = page.json()[0]
    assert client.get(url, params={"q": target["name"]}).json()[0]["id"] == target["id"]
    params = {"expected_updated_at": target["updated_at"]}
    draft = {k: target[k] for k in ("name", "category", "address", "latitude", "longitude")}
    draft["name"] = "Renamed"
    saved = client.patch(f"{url}/{target['id']}", json=draft, params=params)
    assert saved.status_code == 200
    draft["name"] = "Stale"
    conflict = client.patch(f"{url}/{target['id']}", json=draft, params=params)
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "PLACE_CHANGED"
    hidden = client.post(f"{url}/{target['id']}/status", json={"action": "hide"})
    assert hidden.json()["name"] == "Renamed"
    page = client.get(url, params={"status": "draft"})
    assert page.headers["x-total-count"] == "1"
    assert json.loads(page.headers["x-place-counts"]) == {"draft": 1, "hidden": 1}


def test_ops_reports_expired_slots_and_missing_provider_accounts(client, db_session):
    from tests.helpers import make_user

    _, provider, _, _, slot = _booking_fixture(db_session)
    sign_in(client, make_user(db_session, "admin"))
    data = client.get("/api/ops/status").json()
    assert data["future_open_slots"] == 1
    assert data["providers_without_active_account"] == 0
    provider.is_active = False
    slot.start_at = datetime.now(timezone.utc) - timedelta(days=1)
    db_session.commit()
    data = client.get("/api/ops/status").json()
    assert data["future_open_slots"] == 0
    assert data["providers_without_active_account"] == 1


def test_pinned_place_cannot_be_truncated_by_candidate_limit(client, db_session, sample_experience, monkeypatch):
    from geoalchemy2.elements import WKTElement

    from app.models.entities import POI, Experience
    from tests.conftest import add_slot
    from tests.test_itinerary_suggestions import payload

    monkeypatch.setattr(settings, "routing_provider", "mock")
    other = POI(
        name="Higher ranked",
        description="Fixture",
        district="District 1",
        latitude=10.775,
        longitude=106.7,
        geom=WKTElement("POINT(106.7 10.775)", srid=4326),
        category="handicraft",
        address="Example",
        verification_status="simulated",
    )
    sample_experience.intent_tags = ["other"]
    add_slot(db_session, sample_experience)
    for i in range(5):
        activity = Experience(
            poi=other,
            provider=sample_experience.provider,
            name=f"Alternative {i}",
            description="Fixture",
            intent_tags=["handicraft"],
            duration_min=60,
            indoor=True,
            price_basis="per_person",
            price_vnd=30000,
            verification_status="simulated",
        )
        db_session.add(activity)
        db_session.flush()
        add_slot(db_session, activity)
    request = {**payload(other), "locked_poi_ids": [sample_experience.poi_id]}
    response = client.post("/api/itineraries/plan", json=request)
    assert response.status_code == 200, response.text
    assert response.json()["stops"][0]["experience_id"] == sample_experience.id


def test_korean_landmark_has_public_calibration(client):
    response = client.get("/api/models-3d/calibration/gyeongbokgung")
    assert response.status_code == 200
    assert response.json()["file_url"].endswith("gyeongbokgung_palace.glb")


def test_morning_itinerary_uses_local_date_and_utc_equivalent_filters(
    client, db_session, sample_experience, monkeypatch
):
    from app.models.entities import Itinerary
    from tests.conftest import add_slot
    from tests.test_itinerary_suggestions import payload

    monkeypatch.setattr(settings, "routing_provider", "mock")
    slot = add_slot(db_session, sample_experience)
    filters = {"start_at": "2030-10-01T08:30:00+07:00", "end_at": "2030-10-01T10:30:00+07:00"}
    local = client.get("/api/experiences", params=filters).json()
    utc = client.get(
        "/api/experiences", params={"start_at": "2030-10-01T01:30:00Z", "end_at": "2030-10-01T03:30:00Z"}
    ).json()
    assert local == utc and local[0]["slots"][0]["id"] == slot.id
    request = {**payload(sample_experience.poi), "start_at": "2030-09-30T23:30:00Z"}
    result = client.post("/api/itineraries/plan", json=request)
    assert result.status_code == 200, result.text
    assert db_session.scalar(select(Itinerary)).planned_date.isoformat() == "2030-10-01"
