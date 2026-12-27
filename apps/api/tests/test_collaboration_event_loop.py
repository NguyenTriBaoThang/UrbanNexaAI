"""Collaboration waits for row locks in a worker thread. On the event loop, PostgreSQL and a failed booking request would stop the API."""

import asyncio

import pytest
from sqlalchemy.orm import sessionmaker

from app.api.routes import collaboration
from app.core.config import settings
from app.models.entities import Itinerary, User
from tests.helpers import sign_in
from tests.test_free_visit_itinerary import _mock_routing, _save, free_plan, headers  # noqa: F401  (fixtures)
from tests.test_place_insights import community_poi  # noqa: F401  (fixture)

ORIGIN = {"origin": "http://testserver"}


@pytest.fixture
def on_loop(monkeypatch, db_session) -> dict[str, list[bool]]:
    """For each call that locks a row: did it run on the event loop?"""
    seen: dict[str, list[bool]] = {}

    def watch(name):
        real = getattr(collaboration, name)

        def call(*args, **kwargs):
            if name != "find_invite_itinerary" or kwargs.get("lock"):
                try:
                    asyncio.get_running_loop()
                    seen.setdefault(name, []).append(True)
                except RuntimeError:
                    seen.setdefault(name, []).append(False)
            return real(*args, **kwargs)

        monkeypatch.setattr(collaboration, name, call)

    for name in ("create_invite", "revoke_invite", "find_invite_itinerary", "submit_proposal", "review_proposal"):
        watch(name)
    monkeypatch.setattr(collaboration, "SessionLocal", sessionmaker(bind=db_session.get_bind(), expire_on_commit=False))
    monkeypatch.setattr(settings, "web_app_url", "http://testserver")
    return seen


def test_row_locks_are_never_waited_for_on_the_event_loop(client, db_session, free_plan, headers, on_loop):  # noqa: F811
    trip_id = _save(client, free_plan, headers)
    owner = db_session.get(User, db_session.get(Itinerary, trip_id).user_id)
    sign_in(client, owner)
    invite = client.post(f"/api/itineraries/{trip_id}/collaboration-invite", headers=ORIGIN).json()["invite_url"].split("/")[-1]
    stops = [{"stop_id": stop["id"]} for stop in client.get(f"/api/itineraries/{trip_id}").json()["stops"]]

    def until(socket, kind: str) -> dict:
        while (message := socket.receive_json())["type"] != kind:
            assert message["type"] != "error", message
        return message

    with client.websocket_connect("/api/collaborations/ws", headers=ORIGIN) as guest:
        guest.send_json({"type": "authenticate", "token": invite})
        until(guest, "authenticated")
        guest.send_json({"type": "submit_proposal", "base_version": 1, "stops": stops})
        first = until(guest, "proposal_created")["proposal"]["id"]
        guest.send_json({"type": "review_proposal", "proposal_id": first, "decision": "reject"})
        assert until(guest, "proposal_reviewed")["proposal"]["status"] == "rejected"
        guest.send_json({"type": "submit_proposal", "base_version": 1, "stops": stops})
        second = until(guest, "proposal_created")["proposal"]["id"]
    with client.websocket_connect(f"/api/itineraries/{trip_id}/collaboration/ws", headers=ORIGIN) as mine:
        mine.send_json({"type": "review_proposal", "proposal_id": second, "decision": "approve"})
        assert until(mine, "proposal_reviewed")["proposal"]["status"] == "approved"
    assert client.delete(f"/api/itineraries/{trip_id}/collaboration-invite", headers=ORIGIN).status_code == 204

    assert set(on_loop) == {"create_invite", "revoke_invite", "find_invite_itinerary", "submit_proposal", "review_proposal"}
    assert not any(any(calls) for calls in on_loop.values()), on_loop
