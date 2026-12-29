"""Anyone may suggest a place, so the queue is protected by an hourly limit for each address."""

from collections import Counter

import pytest
from sqlalchemy import func, select

from app.api.routes import poi_contributions as routes
from app.models.entities import PlaceImportCandidate

PLACE = {"place_name_vi": "Quán thử", "place_category_l2": "Quán cà phê", "main_street": "Lê Lợi", "latitude": 10.77, "longitude": 106.7}


@pytest.fixture
def counted(monkeypatch):
    counts = Counter()

    def check(key, limit, window):
        assert window == 3600
        counts[key] += 1
        return counts[key] <= limit, max(0, limit - counts[key])

    monkeypatch.setattr(routes, "check_rate_limit", check)
    return counts


def limited(monkeypatch, address="203.0.113.7"):
    # Only this route: the limit on every request needs Redis.
    monkeypatch.setattr(routes, "settings", routes.settings.model_copy(update={"rate_limit_enabled": True}))
    monkeypatch.setattr(routes, "client_ip", lambda request, trusted: address)


def send(client, **changes):
    return client.post("/api/poi-contributions", json=PLACE | changes)


def test_an_address_has_an_hourly_limit_and_a_refused_place_is_not_kept(client, db_session, counted, monkeypatch):
    limited(monkeypatch)
    assert send(client, latitude=200).status_code == 422 and not counted  # a mistake in the form costs nothing
    assert {send(client).status_code for _ in range(routes.CONTRIBUTIONS_PER_HOUR)} == {201}

    refused = send(client)
    assert refused.status_code == 429 and refused.json()["error"]["code"] == "CONTRIBUTION_LIMIT"
    assert refused.headers["Retry-After"] == "3600"
    kept = db_session.scalars(select(PlaceImportCandidate.review_status)).all()
    assert kept == ["pending"] * routes.CONTRIBUTIONS_PER_HOUR
    assert all("203.0.113.7" not in key for key in counted)

    limited(monkeypatch, address="203.0.113.8")
    assert send(client).status_code == 201


def test_no_limit_where_rate_limiting_is_off(client, db_session, counted):
    assert send(client).status_code == 201 and not counted
    assert db_session.scalar(select(func.count()).select_from(PlaceImportCandidate)) == 1
