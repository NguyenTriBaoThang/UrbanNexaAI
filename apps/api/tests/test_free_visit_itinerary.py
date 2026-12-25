"""Save, reopen and share trips made of free visits: stops with no experience and no slot, and honest prices."""

import json
from datetime import datetime

import pytest

from app.adapters.routing.provider import RoutingProviderError
from app.core.config import settings
from app.models.entities import Itinerary, ItineraryStop, ItineraryVersion
from app.models.insight_entities import PlaceInsight
from app.services.m5.optimizer import optimize_top5_from_db
from app.services.place_facts import stop_cost
from app.services.place_insights import DIET_NOTE
from app.services.routing_service import RoutingService
from tests.helpers import bearer_for, make_user
from tests.test_place_insights import _labelled, _poi, m5_request

SAVE = "/api/itineraries/top5/select-and-hold"


@pytest.fixture(autouse=True)
def _mock_routing(monkeypatch):
    monkeypatch.setattr(settings, "routing_provider", "mock")


@pytest.fixture
def headers(db_session) -> dict:
    return bearer_for(make_user(db_session, "traveler"))


@pytest.fixture
def free_plan(db_session) -> dict:
    """What the browser sends to save a plan of three free visits, always in this order: free, level, unknown."""
    free = _poi(db_session, "Vườn tượng", "community")
    free.category, free.ticket_info, free.opening_hours = "culture", "Miễn phí", "08:00-09:30"
    level = _labelled(db_session, "Quán có mức giá", {"tien:vua": "ke", "ai:cap_doi": "ke", "gu:an_uong": "suy"})
    level.opening_hours = "10:00-12:00"
    unknown = _labelled(db_session, "Quán chưa rõ giá", {})
    db_session.get(PlaceInsight, unknown.id).roles = ["nhau"]  # hours unknown, suggested from 16:00
    db_session.commit()
    request = m5_request(near=free).model_dump(mode="json") | {
        "end_at": "2030-10-01T19:00:00+07:00", "must_visit_poi_ids": [free.id, level.id, unknown.id],
        "taste": {"companions": "cap_doi", "likes": ["an_uong"]},
    }
    plan = optimize_top5_from_db(db_session, m5_request(near=free).model_validate(request)).plans[0]
    assert [s.cost_basis for s in plan.stops] == ["free", "level", "unknown"]
    return {"plan": plan.model_dump(mode="json"), "trip_request": request, "idempotency_key": "idem-free-visits"}


def _save(client, body: dict, headers: dict) -> str:
    response = client.post(SAVE, json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["itinerary_id"]


def _share(client, saved_id: str, headers: dict):
    token = client.post(f"/api/itineraries/{saved_id}/share", headers=headers).json()["share_token"]
    return client.get(f"/api/shared/itineraries/{token}")


def _assert_honest_prices(trip: dict) -> None:
    assert [s["cost_basis"] for s in trip["stops"]] == ["free", "level", "unknown"]
    assert [s["cost_vnd"] for s in trip["stops"]] == [0, 300_000, None]
    assert (trip["estimated_cost_vnd"], trip["cost_estimated"], trip["unknown_price_count"]) == (300_000, True, 1)
    assert all(s["experience_id"] is None and s["name"] for s in trip["stops"])


def test_free_visit_itinerary_can_be_saved_and_reopened(client, db_session, free_plan, headers):
    saved_id = _save(client, free_plan, headers)
    trip = client.get(f"/api/itineraries/{saved_id}", headers=headers).json()
    _assert_honest_prices(trip)
    stops = trip["stops"]
    assert {(s["stop_kind"], s["slot_id"], s["bookable"], s["availability_known"]) for s in stops} == {("FREE_VISIT", None, False, False)}
    assert [s["hours_known"] for s in stops] == [True, True, False]
    assert [s["price_level"] for s in stops] == [None, "vua", None]
    assert [(s["trust"], s["people_count"]) for s in stops] == [("community", None), ("community", 1), ("community", 1)]
    planned = free_plan["plan"]["stops"]
    assert [datetime.fromisoformat(s["start_at"]) for s in stops] == [datetime.fromisoformat(s["service_start_at"]) for s in planned]
    assert [s["duration_min"] * 60 for s in stops] == [s["service_duration_sec"] for s in planned]
    assert [r["code"] for r in stops[1]["taste_reasons"]] == ["ai:cap_doi", "gu:an_uong"]
    assert trip["intent_weights"] == {"an_uong": 1.0}
    assert (trip["explanation"]["preserved_intents"], trip["explanation"]["lost_intents"]) == (["an_uong"], [])
    assert not {"SLOT_AVAILABLE", "CAPACITY_UNKNOWN"} & set(trip["explanation"]["reason_codes"])
    ids = [s["id"] for s in stops]
    assert [(leg["from_stop_id"], leg["to_stop_id"]) for leg in trip["routes"]] == list(zip([None, *ids], [*ids, None]))
    assert {leg["mode"] for leg in trip["routes"]} == {free_plan["trip_request"]["travel_mode"]}

    assert db_session.get(Itinerary, saved_id).constraints["trip_request"]["taste"]["companions"] == "cap_doi"
    version = db_session.query(ItineraryVersion).one()
    assert version.total_cost_vnd == 300_000
    assert [(s["name"], s["cost_basis"], s["cost_vnd"]) for s in version.stops_snapshot] == [
        ("Vườn tượng", "free", 0), ("Quán có mức giá", "level", 300_000), ("Quán chưa rõ giá", "unknown", None),
    ]


def test_server_ignores_prices_sent_by_the_browser(client, free_plan, headers):
    for stop in free_plan["plan"]["stops"]:
        stop.update(stop_id="same", cost_vnd=7, cost_basis="listed", cost_unknown=False, price_level=None,
                    taste_reasons=[{"code": "x", "vi": "bịa", "en": "made up", "source": "ke"}])
    free_plan["plan"]["total_cost_vnd"] = 21
    saved_id = _save(client, free_plan, headers)
    trip = client.get(f"/api/itineraries/{saved_id}", headers=headers).json()
    _assert_honest_prices(trip)
    assert "bịa" not in json.dumps(trip, ensure_ascii=False)


def test_a_price_that_changed_since_the_plan_is_saved_as_it_is_now(client, db_session, free_plan, headers):
    level_id = free_plan["plan"]["stops"][1]["poi_id"]
    db_session.get(PlaceInsight, level_id).labels = {"tien:binh_dan": "ke"}
    db_session.commit()
    trip = client.get(f"/api/itineraries/{_save(client, free_plan, headers)}", headers=headers).json()
    assert (trip["stops"][1]["cost_vnd"], trip["stops"][1]["price_level"], trip["estimated_cost_vnd"]) == (100_000, "binh_dan", 100_000)


def test_shared_link_opens_with_free_visits(client, free_plan, headers):
    shared = _share(client, _save(client, free_plan, headers), headers)
    assert shared.status_code == 200, shared.text
    _assert_honest_prices(shared.json())


def test_shared_link_hides_the_taste_and_the_company(client, free_plan, headers):
    saved_id = _save(client, free_plan, headers)
    invite = client.post(f"/api/itineraries/{saved_id}/collaboration-invite", headers=headers).json()["invite_url"]
    invited = client.get(f"/api/collaborations/{invite.rsplit('/', 1)[1]}").json()["itinerary"]
    for trip in (_share(client, saved_id, headers).json(), invited):
        text = json.dumps(trip, ensure_ascii=False).casefold()
        for private in ("trip_request", "companions", "cap_doi", "cặp đôi", "an_uong", "couple"):
            assert private not in text, private
        assert trip["intent_weights"] == {} and not any(s["taste_reasons"] for s in trip["stops"])
        assert trip["explanation"]["preserved_intents"] == trip["explanation"]["lost_intents"] == []


def test_reopened_trip_keeps_the_diet_note_and_the_caution(client, db_session, headers):
    meal = _labelled(db_session, "Quán có món chay", {"an:chay": "ke", "ngai:on": "ke"})
    db_session.get(PlaceInsight, meal.id).roles = ["an_trua"]
    unlabelled = _poi(db_session, "Quán chưa có lời kể", "community")
    park = _labelled(db_session, "Công viên", {})
    park.category = "nature"
    for poi in (meal, unlabelled, park):
        poi.opening_hours = "08:00-20:00"
    db_session.commit()
    request = m5_request(near=meal).model_dump(mode="json") | {
        "end_at": "2030-10-01T19:00:00+07:00", "must_visit_poi_ids": [meal.id, unlabelled.id, park.id],
        "taste": {"vegetarian": True, "avoid": ["on"]},
    }
    plan = optimize_top5_from_db(db_session, m5_request(near=meal).model_validate(request)).plans[0].model_dump(mode="json")
    expected = {meal.id: (DIET_NOTE, "ngai:on"), unlabelled.id: (DIET_NOTE, None), park.id: (None, None)}

    def told(stops, place):
        return {place(s): (s["diet_note"], (s["taste_caution"] or {}).get("code")) for s in stops}

    assert told(plan["stops"], lambda s: s["poi_id"]) == expected
    saved_id = _save(client, {"plan": plan, "trip_request": request, "idempotency_key": "idem-diet-note"}, headers)
    trip = client.get(f"/api/itineraries/{saved_id}", headers=headers).json()
    assert told(trip["stops"], lambda s: s["poi"]["id"]) == expected
    assert [s["taste_caution"] for s in trip["stops"]] == [s["taste_caution"] for s in plan["stops"]]

    invite = client.post(f"/api/itineraries/{saved_id}/collaboration-invite", headers=headers).json()["invite_url"]
    invited = client.get(f"/api/collaborations/{invite.rsplit('/', 1)[1]}").json()["itinerary"]
    for seen in (_share(client, saved_id, headers).json(), invited):
        assert set(told(seen["stops"], lambda s: s["poi"]["id"]).values()) == {(None, None)}
        assert DIET_NOTE not in json.dumps(seen, ensure_ascii=False)


def test_free_visits_need_no_verified_email(client, db_session, free_plan):
    unverified = bearer_for(make_user(db_session, "traveler", email_verified_at=None))
    assert free_plan.get("confirm_hold", True) is True  # the default asks for a hold; there is nothing to hold
    _save(client, free_plan, unverified)


def test_saved_trip_survives_a_place_hidden_later(client, db_session, free_plan, headers):
    free_plan["trip_request"]["taste"] = {"companions": "cap_doi", "avoid": ["on"]}
    story = db_session.get(PlaceInsight, free_plan["plan"]["stops"][1]["poi_id"])
    story.labels = story.labels | {"ngai:on": "ke"}
    db_session.commit()
    saved_id = _save(client, free_plan, headers)
    assert "taste_reasons" not in db_session.query(ItineraryVersion).one().stops_snapshot[1]  # worked out on reading
    before = client.get(f"/api/itineraries/{saved_id}", headers=headers).json()["stops"]
    assert ([r["code"] for r in before[1]["taste_reasons"]], before[1]["taste_caution"]["code"]) == (["ai:cap_doi"], "ngai:on")

    first, second = (db_session.get(ItineraryStop, s["id"]).poi for s in before[:2])
    first.verification_status, second.catalog_status, story.active = "hidden", "archived", False
    db_session.commit()
    reopened = client.get(f"/api/itineraries/{saved_id}", headers=headers)
    assert reopened.status_code == 200, reopened.text
    _assert_honest_prices(reopened.json())
    assert [s["trust"] for s in reopened.json()["stops"][:2]] == ["recheck", "recheck"]
    withdrawn = reopened.json()["stops"][1]
    assert (withdrawn["taste_reasons"], withdrawn["taste_caution"], withdrawn["people_count"]) == ([], None, None)
    assert _share(client, saved_id, headers).status_code == 200


def test_saved_trip_opens_when_routing_does_not_answer(client, free_plan, headers, monkeypatch, caplog):
    saved_id = _save(client, free_plan, headers)
    asked = []

    def down(*args, **kwargs):
        asked.append(args)
        raise RoutingProviderError("down at 10.775,106.7")

    monkeypatch.setattr(RoutingService, "get_route", down)
    trip = _share(client, saved_id, headers)
    assert trip.status_code == 200, trip.text
    assert {leg["provider"] for leg in trip.json()["routes"]} == {"mock"}  # labelled as an estimate
    assert len(asked) == 1
    [warning] = [r.getMessage() for r in caplog.records if r.name == "urbannexa.planner"]
    assert "10.775" not in warning


def test_old_rows_without_a_basis():
    slot_stop = ItineraryStop(slot_id="slot", experience_id="exp", cost_vnd=200_000)
    old_free_stop = ItineraryStop(poi_id="poi", cost_vnd=0)
    assert stop_cost(slot_stop)[0] == "listed" and stop_cost(old_free_stop) == ("unknown", None)
    assert stop_cost(slot_stop)[1] == 200_000
    assert stop_cost(ItineraryStop(poi_id="poi", cost_vnd=0, cost_basis="free")) == ("free", 0)


@pytest.mark.parametrize("known", [True, False])
def test_replan_cost_difference_of_free_visits(client, db_session, headers, known):
    place = _poi(db_session, "Vườn tượng", "community")
    place.opening_hours, place.ticket_info = "08:00-20:00", "Miễn phí" if known else None
    db_session.commit()
    request = m5_request(near=place)
    plan = optimize_top5_from_db(db_session, request).plans[0]
    saved_id = _save(client, {
        "plan": plan.model_dump(mode="json"), "trip_request": request.model_dump(mode="json"), "idempotency_key": "idem-replan-free",
    }, headers)
    data = client.post(f"/api/itineraries/{saved_id}/replan-remaining", json={"delay_min": 5}, headers=headers).json()
    assert data["feasible"] is True, data
    assert data["diff"]["cost_delta_vnd"] == (0 if known else None)
