"""Save, reopen and share trips made of free visits: stops with no experience and no slot, and honest prices."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import postgresql

from app.adapters.routing.provider import RoutingProviderError
from app.api.dependencies import get_llm_provider
from app.api.routes import ai as ai_routes
from app.core.config import settings
from app.models.entities import POI, Booking, Event, Experience, Itinerary, ItineraryStop, ItineraryVersion, User
from app.models.insight_entities import PlaceInsight
from app.schemas.m5_planner import StructuredTripRequest
from app.services.itinerary_collaboration_service import CollaborationError, create_invite, proposal_summary, review_proposal, submit_proposal
from app.services.m5 import service as m5_service, verifier
from app.services.m5.optimizer import optimize_top5_from_db
from app.services.m5.simulator import as_aware
from app.services.place_facts import stop_cost
from app.services.place_insights import DIET_NOTE
from app.services.routing_service import RoutingService
from tests.conftest import add_slot
from tests.helpers import bearer_for, make_user
from tests.test_ai_workflows import FakeStructuredProvider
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


def test_the_same_save_sent_twice_at_once_waits_for_the_first(client, db_session, free_plan, headers):
    """SQLite has no row locks, so this reads the statements as PostgreSQL gets them."""
    asked = []

    def remember(state):
        asked.append(" ".join(str(state.statement.compile(dialect=postgresql.dialect())).split()))

    event.listen(db_session, "do_orm_execute", remember)
    _save(client, free_plan, headers)
    lock = next(i for i, sql in enumerate(asked) if sql.startswith("SELECT users.id") and sql.endswith("FOR NO KEY UPDATE"))
    assert lock < next(i for i, sql in enumerate(asked) if "FROM itineraries" in sql)  # before looking for the first save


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


def test_saved_trip_opens_and_takes_edits_when_routing_is_not_configured(client, db_session, free_plan, headers, monkeypatch):
    saved_id = _save(client, free_plan, headers)
    monkeypatch.setattr(settings, "routing_provider", "unknown")
    trip = client.get(f"/api/itineraries/{saved_id}", headers=headers)
    assert trip.status_code == 200, trip.text
    assert {leg["provider"] for leg in trip.json()["routes"]} == {"mock"}  # labelled as an estimate
    assert _share(client, saved_id, headers).status_code == 200

    itinerary = db_session.get(Itinerary, saved_id)
    owner = db_session.get(User, itinerary.user_id)
    token = create_invite(db_session, saved_id, owner)
    stops = [{"stop_id": stop["id"]} for stop in trip.json()["stops"]]
    proposal = submit_proposal(db_session, saved_id, owner, itinerary.current_version, stops, token)
    result = review_proposal(db_session, saved_id, owner, proposal.id, "approve")
    assert result["proposal"]["status"] == "approved", result


def test_a_trip_without_a_top5_request_still_says_routing_is_not_configured(client, db_session, saved_free_trip, headers, monkeypatch):
    itinerary = db_session.get(Itinerary, saved_free_trip)
    itinerary.constraints = {key: value for key, value in itinerary.constraints.items() if key != "trip_request"}
    db_session.commit()
    monkeypatch.setattr(settings, "routing_provider", "unknown")
    trip = client.get(f"/api/itineraries/{saved_free_trip}", headers=headers)
    assert (trip.status_code, trip.json()["error"]["code"]) == (503, "ROUTING_NOT_CONFIGURED")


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


@pytest.fixture
def saved_free_trip(client, free_plan, headers) -> str:
    return _save(client, free_plan, headers)


def _replan(client, trip_id: str, headers: dict, **body) -> dict:
    response = client.post(f"/api/itineraries/{trip_id}/replan-remaining", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _asked_by_replan(monkeypatch) -> list:
    """Collects the requests that replanning sends to the optimizer."""
    asked = []
    monkeypatch.setattr(m5_service, "optimize_top5_from_db", lambda db, req, **kw: asked.append(req) or optimize_top5_from_db(db, req, **kw))
    return asked


def test_replan_keeps_taste_and_price_basis(client, db_session, saved_free_trip, headers, monkeypatch):
    asked = _asked_by_replan(monkeypatch)
    data = _replan(client, saved_free_trip, headers, delay_min=30, apply_changes=True)
    assert data["feasible"] is True, data
    assert (asked[0].taste.companions, asked[0].taste.likes) == ("cap_doi", ["an_uong"])
    assert data["preview_plan"]["utility"]["formula_version"] == "m5-utility-v2"
    rows = db_session.get(Itinerary, saved_free_trip).stops
    assert [(row.cost_basis, row.price_level) for row in rows] == [("free", None), ("level", "vua"), ("unknown", None)]
    trip = client.get(f"/api/itineraries/{saved_free_trip}", headers=headers).json()
    _assert_honest_prices(trip)
    assert [r["code"] for r in trip["stops"][1]["taste_reasons"]] == ["ai:cap_doi", "gu:an_uong"]


def test_replan_keeps_the_rules_of_the_saved_request(client, db_session, free_plan, headers, monkeypatch):
    first, second, third = (s["poi_id"] for s in free_plan["plan"]["stops"])
    free_plan["trip_request"] |= {"radius_m": 9000, "excluded_poi_ids": ["left-out"], "indoor_only_if_rain": True}
    free_plan["trip_request"]["taste"] = {"vegetarian": True}
    trip_id = _save(client, free_plan, headers)
    asked = _asked_by_replan(monkeypatch)
    _replan(client, trip_id, headers, delay_min=5, remove_poi_ids=[third])
    [request] = asked
    assert request.taste.vegetarian and request.indoor_only_if_rain and request.radius_m == 9000
    assert request.must_visit_poi_ids == [first, second]  # the place taken out now is no longer required
    assert set(request.excluded_poi_ids) == {"left-out", third}

    itinerary = db_session.get(Itinerary, trip_id)
    itinerary.constraints = json.loads(json.dumps(itinerary.constraints).replace('"companions": null', '"companions": "retired"'))
    db_session.commit()
    _replan(client, trip_id, headers, delay_min=5)
    assert asked[-1].taste.vegetarian  # a code retired later must not stop replanning


def test_a_vegetarian_trip_stays_vegetarian_after_replanning(client, db_session, headers):
    with_option = _labelled(db_session, "Quán có món chay", {"an:chay": "ke"})
    without = _poi(db_session, "Quán không rõ món chay", "community")
    for poi in (with_option, without):
        poi.opening_hours = "08:00-20:00"
    db_session.get(PlaceInsight, with_option.id).roles = ["an_trua"]
    db_session.commit()
    request = m5_request(near=with_option).model_dump(mode="json") | {"taste": {"vegetarian": True}}
    plan = optimize_top5_from_db(db_session, m5_request(near=with_option).model_validate(request)).plans[0]
    trip_id = _save(client, {"plan": plan.model_dump(mode="json"), "trip_request": request, "idempotency_key": "idem-chay"}, headers)
    data = _replan(client, trip_id, headers, delay_min=30)
    assert [s["poi_id"] for s in data["preview_plan"]["stops"]] == [with_option.id]
    assert _replan(client, trip_id, headers, remove_poi_ids=[with_option.id])["feasible"] is False  # the other place is no way out


@pytest.fixture
def trip_after_lunch(client, db_session, headers) -> tuple[str, str, str]:
    """A saved trip whose first stop is a meal, and a second place to eat that is not in it yet."""
    lunch, dinner = (_labelled(db_session, name, {}) for name in ("Bữa đầu", "Bữa sau"))
    for poi in (lunch, dinner):
        poi.opening_hours = "08:00-20:00"
        db_session.get(PlaceInsight, poi.id).roles = ["an_trua"]
    db_session.commit()
    request = m5_request(near=lunch).model_dump(mode="json") | {"must_visit_poi_ids": [lunch.id], "excluded_poi_ids": [dinner.id]}
    plan = optimize_top5_from_db(db_session, m5_request(near=lunch).model_validate(request)).plans[0]
    trip_id = _save(client, {"plan": plan.model_dump(mode="json"), "trip_request": request, "idempotency_key": "idem-lunch"}, headers)
    return trip_id, db_session.get(Itinerary, trip_id).stops[0].id, dinner.id


@pytest.mark.parametrize("lunch_locked,dinner_required", [(True, True), (False, True), (False, False)])
def test_replan_counts_the_meal_already_eaten(client, db_session, trip_after_lunch, headers, lunch_locked, dinner_required):
    trip_id, lunch_id, dinner_poi = trip_after_lunch
    lunch = db_session.get(ItineraryStop, lunch_id)
    lunch.is_locked = lunch.locked = lunch_locked
    itinerary = db_session.get(Itinerary, trip_id)
    itinerary.constraints = itinerary.constraints | {"trip_request": itinerary.constraints["trip_request"] | {"excluded_poi_ids": []}}
    db_session.commit()
    left_at = as_aware(lunch.departure_at)
    data = _replan(client, trip_id, headers, completed_stop_ids=[lunch_id], add_must_poi_ids=[dinner_poi] if dinner_required else [])
    if dinner_required:  # a meal already eaten cannot be dropped, whoever asked for it
        [dinner] = data["preview_plan"]["stops"]
        assert datetime.fromisoformat(dinner["service_start_at"]) >= left_at + timedelta(hours=3)
    else:  # a meal nobody asked for is never waited for
        assert (data["feasible"], data["infeasibility_reasons"]) == (False, ["MEAL_TOO_SOON"])


def test_replan_remembers_a_place_required_in_an_earlier_replan(client, db_session, saved_free_trip, headers, monkeypatch):
    park = _poi(db_session, "Công viên thêm", "community")
    park.category, park.opening_hours = "nature", "08:00-20:00"
    db_session.commit()
    added = _replan(client, saved_free_trip, headers, add_must_poi_ids=[park.id], apply_changes=True)
    assert added["applied"] is True, added
    db_session.expire_all()
    asked = _asked_by_replan(monkeypatch)
    _replan(client, saved_free_trip, headers, delay_min=5)
    _replan(client, saved_free_trip, headers, delay_min=5, remove_poi_ids=[park.id])
    assert [park.id in request.must_visit_poi_ids for request in asked] == [True, False]


def test_a_new_plan_does_not_accept_a_meal_eaten_before_from_the_browser(community_request_body):
    assert StructuredTripRequest.model_validate(community_request_body | {"last_meal": ["2030-10-01T08:00:00+07:00", True]}).last_meal == (None, False)


@pytest.fixture
def community_request_body(db_session) -> dict:
    return m5_request(near=_poi(db_session, "Gốc", "community")).model_dump(mode="json")


def test_replan_of_an_old_trip_with_many_interests(client, db_session, saved_free_trip, headers, monkeypatch):
    itinerary = db_session.get(Itinerary, saved_free_trip)
    itinerary.constraints = {key: value for key, value in itinerary.constraints.items() if key != "trip_request"}
    itinerary.target_intents = {f"tag{i}": float(i) for i in range(25)} | {"wrong": -1.0}
    db_session.commit()
    asked = _asked_by_replan(monkeypatch)
    _replan(client, saved_free_trip, headers, delay_min=5)
    assert asked[0].taste is None and set(asked[0].intent_weights) == {f"tag{i}" for i in range(5, 25)}


def test_a_new_plan_takes_at_most_twenty_interests(client):
    body = {"start_at": "2030-10-01T08:00:00+07:00", "end_at": "2030-10-01T15:00:00+07:00", "group_size": 2, "budget_vnd": 0,
            "intent_weights": {f"tag{i}": 1.0 for i in range(21)}}
    assert client.post("/api/itineraries/preview", json=body).status_code == 422


def test_replan_says_when_travel_times_are_estimates(client, saved_free_trip, headers, monkeypatch):
    def down(*args, **kwargs):
        raise RoutingProviderError("down")

    monkeypatch.setattr(verifier, "resolve_detailed_route", down)
    assert "TRAVEL_TIME_ESTIMATED" in [n["code"] for n in _replan(client, saved_free_trip, headers, delay_min=5)["notices"]]


def test_history_lists_free_visits(client, db_session, saved_free_trip, headers):
    itinerary = db_session.get(Itinerary, saved_free_trip)
    itinerary.completed_at = datetime.now(timezone.utc)
    itinerary.constraints = itinerary.constraints | {"destination_label": None}
    db_session.commit()
    [trip] = client.get("/api/me/itineraries/history", headers=headers).json()
    names = ["Vườn tượng", "Quán có mức giá", "Quán chưa rõ giá"]
    assert (trip["stop_count"], trip["stop_names"], trip["destination_label"]) == (3, names, names[-1])


def test_every_list_shows_the_total_of_the_opened_trip(client, db_session, saved_free_trip, headers):
    itinerary = db_session.get(Itinerary, saved_free_trip)
    itinerary.estimated_cost_vnd, itinerary.completed_at = 999_999, datetime.now(timezone.utc)  # a stored total nobody can trust
    db_session.commit()
    admin = bearer_for(make_user(db_session, "admin"))
    lists = [
        client.get("/api/me/itineraries", headers=headers).json(),
        client.get("/api/me/itineraries/history", headers=headers).json(),
        client.get(f"/api/admin/users/{itinerary.user_id}/history", headers=admin).json()["itineraries"],
        client.get(f"/api/itineraries/{saved_free_trip}/versions", headers=headers).json(),
    ]
    for [row] in lists:
        total = row.get("estimated_cost_vnd", row.get("total_cost_vnd"))
        assert (total, row["cost_estimated"], row["unknown_price_count"]) == (300_000, True, 1)


def test_an_old_ticket_trip_shows_no_invented_total_in_lists(client, db_session, saved_free_trip, headers):
    itinerary = db_session.get(Itinerary, saved_free_trip)
    itinerary.constraints = itinerary.constraints | {"ticket_code": "LE-1"}
    for stop in itinerary.stops:
        stop.cost_basis, stop.cost_vnd = None, 65_000
    version = db_session.query(ItineraryVersion).one()
    version.stops_snapshot = [
        {k: v for k, v in s.items() if k != "cost_basis"} | {"cost_vnd": 65_000, "slot_id": "old"} for s in version.stops_snapshot
    ]
    db_session.commit()
    [trip] = client.get("/api/me/itineraries", headers=headers).json()
    [saved] = client.get(f"/api/itineraries/{saved_free_trip}/versions", headers=headers).json()
    assert (trip["estimated_cost_vnd"], trip["unknown_price_count"]) == (0, 3)
    assert (saved["total_cost_vnd"], saved["unknown_price_count"], {s["cost_vnd"] for s in saved["stops"]}) == (0, 3, {None})


def test_versions_name_free_visits(client, saved_free_trip, headers):
    _replan(client, saved_free_trip, headers, delay_min=5, apply_changes=True)
    rows = client.get(f"/api/itineraries/{saved_free_trip}/versions", headers=headers).json()
    assert [[s["name"] for s in row["stops"]] for row in rows] == [["Vườn tượng", "Quán có mức giá", "Quán chưa rõ giá"]] * 2


def test_comparison_of_free_visits(client, db_session, free_plan, headers):
    first = _save(client, free_plan, headers)
    second = _save(client, free_plan | {"idempotency_key": "idem-second"}, headers)
    def compare() -> dict:
        response = client.get("/api/itinerary-comparisons", params={"first_id": first, "second_id": second}, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    same = compare()
    assert [(s["name"], s["cost_vnd"], s["cost_basis"]) for s in same["first"]["stops"]] == [
        ("Vườn tượng", 0, "free"), ("Quán có mức giá", 300_000, "level"), ("Quán chưa rõ giá", None, "unknown"),
    ]
    assert (same["first"]["unknown_price_count"], same["cost_diff_vnd"], same["order_changed"]) == (1, None, False)
    assert same["added_stop_ids"] == same["removed_stop_ids"] == same["added_experience_ids"] == []

    unknown_a, unknown_b = (db_session.get(Itinerary, trip_id).stops[2] for trip_id in (first, second))
    unknown_id = unknown_b.id
    db_session.delete(unknown_b)
    db_session.commit()
    db_session.expire_all()
    fewer = compare()
    assert (fewer["cost_diff_vnd"], fewer["removed_stop_ids"], fewer["order_changed"]) == (None, [unknown_a.id], True)  # one side is enough
    assert unknown_id not in {s["id"] for s in fewer["second"]["stops"]}
    db_session.delete(unknown_a)
    db_session.commit()
    db_session.expire_all()
    assert compare()["cost_diff_vnd"] == 0


class _Reader(FakeStructuredProvider):
    """Remembers what the model was given."""

    def __init__(self):
        self.seen = []

    def generate(self, system_prompt, user_input, schema):
        self.seen.append(user_input)
        return super().generate(system_prompt, user_input, schema)


@pytest.fixture
def model(client) -> _Reader:
    reader = _Reader()
    client.app.dependency_overrides[get_llm_provider] = lambda: reader
    return reader


def test_feedback_label_accepts_free_visits(client, db_session, saved_free_trip, model):
    response = client.post(f"/api/itineraries/{saved_free_trip}/feedback/label", json={"review_text": "Rất vui.", "rating": 5},
                           headers=bearer_for(make_user(db_session, "admin")))
    assert response.status_code == 200, response.text
    [facts] = model.seen
    assert [(s["title"], s["cost_vnd"]) for s in facts["stops"]] == [("Vườn tượng", 0), ("Quán có mức giá", 300_000), ("Quán chưa rõ giá", None)]
    assert (facts["estimated_cost_vnd"], facts["unknown_price_count"]) == (300_000, 1)
    assert "cap_doi" not in json.dumps(facts)


@pytest.mark.parametrize("category", ["nature", "park"])
def test_weather_advice_counts_nature_places_as_outdoor(client, db_session, saved_free_trip, model, monkeypatch, category):
    garden = db_session.get(Itinerary, saved_free_trip).stops[1]
    garden.poi.category = category
    db_session.commit()
    admin = bearer_for(make_user(db_session, "admin"))
    response = client.post(f"/api/itineraries/{saved_free_trip}/weather-advisory", headers=admin, json={
        "rain_mm_per_hour": 14, "aqi_pm25": 80, "temperature_c": 30, "children_in_group": False, "observed_at": "2030-10-01T09:00:00+07:00",
    })
    assert response.status_code == 200, response.text
    assert [s["title"] for s in model.seen[0]["scheduled_outdoor_activities"]] == [garden.poi.name]
    assert (response.json()["impacted_stop_ids"], response.json()["impacted_experience_ids"]) == ([garden.id], [])
    event = db_session.get(Event, response.json()["event_ids"][0])
    assert (event.target_id, event.event_metadata["experience_title"]) == (garden.poi_id, garden.poi.name)

    asked = []
    monkeypatch.setattr(ai_routes, "current_conditions", lambda *point: asked.append(point) or {})
    weather = client.get(f"/api/itineraries/{saved_free_trip}/weather-data", headers=admin)
    assert (weather.status_code, weather.json()["location"]["name"]) == (200, garden.poi.name)


# --- edits proposed by the people the trip is shared with ---

@pytest.fixture
def shared_trip(client, db_session, free_plan, headers):
    """A saved trip with three unlocked stops that may be visited all day, and a function that sends and approves an edit."""
    for stop in free_plan["plan"]["stops"]:
        db_session.get(POI, stop["poi_id"]).opening_hours = "08:00-20:00"
    db_session.commit()
    trip_id = _save(client, free_plan, headers)
    itinerary = db_session.get(Itinerary, trip_id)
    for stop in itinerary.stops:
        stop.is_locked = stop.locked = False
    db_session.commit()
    friend, owner = make_user(db_session, "traveler"), db_session.get(User, itinerary.user_id)
    token = create_invite(db_session, trip_id, owner)

    def edit(stops: list[dict], approve: bool = True) -> dict:
        proposal = submit_proposal(db_session, trip_id, friend, itinerary.current_version, stops, invite_token=token)
        return review_proposal(db_session, trip_id, owner, proposal.id, "approve") if approve else proposal_summary(proposal)

    return itinerary, edit


def test_collaborator_can_reorder_free_visits(client, db_session, shared_trip, headers):
    itinerary, edit = shared_trip
    a, b, c = (stop.id for stop in itinerary.stops)
    wanted = [{"stop_id": c}, {"stop_id": a}, {"stop_id": b}]
    assert edit(wanted, approve=False)["proposed_stops"] == wanted
    result = edit(wanted)
    assert result["proposal"]["status"] == "approved", result
    trip = client.get(f"/api/itineraries/{itinerary.id}", headers=headers).json()
    stops = trip["stops"]
    assert [s["id"] for s in stops] == [c, a, b] and [s["position"] for s in stops] == [1, 2, 3]
    assert [s["cost_vnd"] for s in stops] == [None, 0, 300_000]
    for before, after in zip(stops, stops[1:]):  # new times, in the new order, with time to travel
        assert datetime.fromisoformat(before["end_at"]) < datetime.fromisoformat(after["arrival_at"])
    assert all(datetime.fromisoformat(s["end_at"]) - datetime.fromisoformat(s["start_at"]) == timedelta(minutes=s["duration_min"]) for s in stops)
    version = client.get(f"/api/itineraries/{itinerary.id}/versions", headers=headers).json()[-1]
    assert [s["name"] for s in version["stops"]] == ["Quán chưa rõ giá", "Vườn tượng", "Quán có mức giá"]
    assert (version["total_cost_vnd"], version["unknown_price_count"]) == (300_000, 1)
    assert db_session.query(ItineraryVersion).filter_by(version_number=2).one().preserved_intents_ratio == 1.0  # "an_uong" is understood


def test_collaborator_can_drop_a_free_visit(client, shared_trip, headers):
    itinerary, edit = shared_trip
    a, _, c = (stop.id for stop in itinerary.stops)
    assert edit([{"stop_id": a}, {"stop_id": c}])["proposal"]["status"] == "approved"
    trip = client.get(f"/api/itineraries/{itinerary.id}", headers=headers).json()
    assert [s["id"] for s in trip["stops"]] == [a, c]
    assert (trip["estimated_cost_vnd"], trip["unknown_price_count"]) == (0, 1)


def test_an_edit_mixes_free_visits_and_a_time_slot(client, db_session, shared_trip, sample_experience, evidence_for, headers):
    itinerary, edit = shared_trip
    a, b, c = (stop.id for stop in itinerary.stops)
    sample_experience.verification_status = sample_experience.poi.verification_status = "simulated"
    slot = add_slot(db_session, sample_experience, start="2030-10-01T05:00:00+00:00")
    result = edit([{"stop_id": a}, {"experience_id": sample_experience.id, "slot_id": slot.id}, {"stop_id": b}])
    assert result["proposal"]["status"] == "approved", result
    trip = client.get(f"/api/itineraries/{itinerary.id}", headers=headers).json()
    assert [s["stop_kind"] for s in trip["stops"]] == ["FREE_VISIT", "BOOKED_SLOT", "FREE_VISIT"]
    assert datetime.fromisoformat(trip["stops"][2]["start_at"]) >= datetime.fromisoformat(trip["stops"][1]["end_at"])


@pytest.mark.parametrize("stops", [
    lambda a, b: [{"stop_id": a}, {"stop_id": a}],
    lambda a, b: [{"stop_id": "someone-elses-stop"}],
    lambda a, b: [{"stop_id": [a]}],
    lambda a, b: [{"experience_id": None, "slot_id": None}],
])
def test_an_edit_may_only_name_free_visits_of_the_trip_once(shared_trip, stops):
    itinerary, edit = shared_trip
    with pytest.raises(CollaborationError) as error:
        edit(stops(*(stop.id for stop in itinerary.stops[:2])))
    assert error.value.status_code == 422


def test_a_locked_free_visit_keeps_its_place_and_time(db_session, shared_trip):
    itinerary, edit = shared_trip
    a, b, c = itinerary.stops
    c.is_locked = c.locked = True
    db_session.commit()
    kept = c.start_at
    with pytest.raises(CollaborationError) as error:
        edit([{"stop_id": a.id}, {"stop_id": b.id}])
    assert error.value.code == "LOCKED_STOPS_CHANGED"
    assert edit([{"stop_id": b.id}, {"stop_id": a.id}, {"stop_id": c.id}])["proposal"]["status"] == "approved"
    assert c.start_at == kept


@pytest.mark.parametrize("change", ["closed", "hidden"])
def test_an_edit_that_no_longer_fits_a_place_is_stale(db_session, shared_trip, change):
    itinerary, edit = shared_trip
    a, b, c = (stop.id for stop in itinerary.stops)
    place = itinerary.stops[0].poi
    if change == "closed":
        place.opening_hours = "08:00-09:00"  # only fits as the first stop
    else:
        place.verification_status = "hidden"
    db_session.commit()
    result = edit([{"stop_id": b}, {"stop_id": a}, {"stop_id": c}])
    assert (result["proposal"]["status"], result["current_version"]) == ("stale", 1)


def test_an_edit_keeps_three_hours_between_main_meals(db_session, shared_trip):
    itinerary, edit = shared_trip
    a, b, c = (stop.id for stop in itinerary.stops)
    for stop in itinerary.stops[1:]:
        db_session.get(PlaceInsight, stop.poi_id).roles = ["an_trua"]
    db_session.commit()
    assert edit([{"stop_id": c}, {"stop_id": b}, {"stop_id": a}])["proposal"]["status"] == "approved"
    first, second = (db_session.get(ItineraryStop, stop_id) for stop_id in (c, b))
    assert as_aware(second.start_at) - as_aware(first.end_at) >= timedelta(hours=3)


@pytest.mark.parametrize("ends,then_open,waits", [
    ("17:00", "08:00-20:00", False),  # the visit fits its guessed evening, but the stops after it do not
    ("19:00", "08:00-12:00", False),  # the next place would be closed by then
    ("19:00", "08:00-20:00", True),
])
def test_a_guessed_time_gives_way_to_the_rest_of_an_edit(db_session, shared_trip, ends, then_open, waits):
    itinerary, edit = shared_trip
    a, b, evening = itinerary.stops
    evening.poi.opening_hours, a.poi.opening_hours = None, then_open  # suggested from 16:00
    itinerary.return_deadline = itinerary.end_at = datetime.fromisoformat(f"2030-10-01T{ends}:00+07:00").astimezone(timezone.utc)
    db_session.commit()
    result = edit([{"stop_id": stop.id} for stop in (evening, a, b)])
    assert result["proposal"]["status"] == "approved", result
    start = as_aware(evening.start_at)
    assert start == (datetime.fromisoformat("2030-10-01T16:00:00+07:00") if waits else as_aware(evening.arrival_at))


@pytest.fixture
def add_slot_stop(db_session, shared_trip, sample_experience):
    """Adds a stop with a time slot, at noon, to the shared trip through an approved edit."""
    itinerary, edit = shared_trip
    sample_experience.verification_status = sample_experience.poi.verification_status = "simulated"
    slot = add_slot(db_session, sample_experience, start="2030-10-01T05:00:00+00:00")
    named = {"experience_id": sample_experience.id, "slot_id": slot.id}

    def add(kept: list[dict]) -> dict:
        assert edit([*kept, named])["proposal"]["status"] == "approved"
        db_session.refresh(itinerary)
        return named

    return add


def test_a_trip_with_only_time_slots_can_be_edited(db_session, shared_trip, add_slot_stop, sample_experience):
    itinerary, edit = shared_trip
    itinerary.constraints = {key: value for key, value in itinerary.constraints.items() if key != "trip_request"}
    noon = add_slot_stop([])
    other = Experience(poi=_poi(db_session, "Xưởng khác", "simulated"), provider=sample_experience.provider, name="Đan giỏ", description="Thử",
                       intent_tags=["handicraft"], duration_min=60, indoor=True, price_basis="per_person", price_vnd=50_000,
                       verification_status="simulated")
    db_session.add(other)
    db_session.commit()
    afternoon = {"experience_id": other.id, "slot_id": add_slot(db_session, other, start="2030-10-01T07:00:00+00:00").id}
    assert edit([noon, afternoon])["proposal"]["status"] == "approved"
    db_session.refresh(itinerary)
    assert [stop.slot_id for stop in itinerary.stops] == [noon["slot_id"], afternoon["slot_id"]]
    assert itinerary.estimated_cost_vnd == 300_000
    assert edit([afternoon, noon])["proposal"]["status"] == "stale"  # slots keep their hours, so the order cannot be turned round
    assert edit([afternoon])["proposal"]["status"] == "approved"


def test_an_edit_cannot_drop_a_stop_with_an_active_booking(db_session, shared_trip, add_slot_stop, sample_experience):
    itinerary, edit = shared_trip
    first = {"stop_id": itinerary.stops[0].id}
    named = add_slot_stop([first])
    stop = itinerary.stops[-1]
    booking = Booking(user_id=itinerary.user_id, provider_id=sample_experience.provider_id, itinerary_id=itinerary.id, itinerary_stop_id=stop.id,
                      experience_id=stop.experience_id, slot_id=stop.slot_id, quantity=2, amount_vnd=200_000, status="confirmed")
    db_session.add(booking)
    db_session.commit()
    assert edit([first])["proposal"]["status"] == "stale"
    assert (booking.status, booking.itinerary_stop_id) == ("confirmed", stop.id)
    assert edit([named])["proposal"]["status"] == "approved"


def test_an_edit_of_an_older_version_is_stale(db_session, shared_trip):
    itinerary, edit = shared_trip
    a, b, c = (stop.id for stop in itinerary.stops)
    waiting = edit([{"stop_id": a}], approve=False)
    assert edit([{"stop_id": b}, {"stop_id": a}, {"stop_id": c}])["proposal"]["status"] == "approved"
    result = review_proposal(db_session, itinerary.id, db_session.get(User, itinerary.user_id), waiting["id"], "approve")
    assert (result["proposal"]["status"], result["current_version"]) == ("stale", 2)
    db_session.refresh(itinerary)
    assert [stop.id for stop in itinerary.stops] == [b, a, c]


def test_an_edit_can_be_approved_while_routing_does_not_answer(shared_trip, monkeypatch):
    itinerary, edit = shared_trip

    def down(*args, **kwargs):
        raise RoutingProviderError("down")

    monkeypatch.setattr(RoutingService, "get_route", down)
    assert edit([{"stop_id": stop.id} for stop in reversed(itinerary.stops)])["proposal"]["status"] == "approved"


# --- another slot after a cancellation ---

@pytest.fixture
def cancelled(db_session, saved_free_trip, sample_experience) -> tuple[Itinerary, Event, Experience]:
    """The saved trip with a fourth stop whose slot was cancelled, and another experience to replace it."""
    itinerary = db_session.get(Itinerary, saved_free_trip)
    db_session.delete(itinerary.stops[2])
    db_session.flush()
    sample_experience.verification_status = sample_experience.poi.verification_status = "simulated"
    place = _poi(db_session, "Xưởng khác", "simulated")
    other = Experience(poi=place, provider=sample_experience.provider, name="Đan giỏ", description="Thử", intent_tags=["food"], duration_min=60,
                       indoor=True, price_basis="per_person", price_vnd=50_000, verification_status="simulated")
    db_session.add(other)
    db_session.commit()
    lost, _ = (add_slot(db_session, item, start="2030-10-01T07:00:00+00:00") for item in (sample_experience, other))
    db_session.add(ItineraryStop(
        itinerary_id=itinerary.id, experience_id=sample_experience.id, slot_id=lost.id, poi_id=sample_experience.poi_id, stop_order=3, position=3,
        arrival_at=lost.start_at, departure_at=lost.end_at, start_at=lost.start_at, end_at=lost.end_at, cost_vnd=80_000, cost_basis="listed",
    ))
    event = Event(event_type="SLOT_CANCELLED", target_type="experience_slot", target_id=lost.id, status="active", event_metadata={})
    db_session.add(event)
    db_session.commit()
    db_session.refresh(itinerary)
    return itinerary, event, other


@pytest.mark.parametrize("known", [True, False])
def test_replan_advice_in_a_trip_with_free_visits(client, db_session, cancelled, headers, model, known):
    itinerary, event, other = cancelled
    affected = itinerary.stops[-1]
    if not known:
        affected.cost_basis = "unknown"
        db_session.commit()
    advice = client.post(f"/api/itineraries/{itinerary.id}/replan-advice", json={"event_id": event.id}, headers=headers)
    assert advice.status_code == 200, advice.text
    [proposal] = advice.json()["proposals"]
    assert proposal["cost_diff_vnd"] == (20_000 if known else None)
    assert (proposal["preserved_intents"], proposal["lost_intents"]) == (["an_uong"], [])  # its tag is "food"
    accepted = client.post(f"/api/itineraries/{itinerary.id}/replan-advice/accept", headers=headers, json={
        "event_id": event.id, "affected_stop_id": affected.id, "candidate_experience_id": other.id,
        "candidate_slot_id": proposal["candidate_slot_id"], "proposal_code": proposal["code"], "base_version": advice.json()["base_version"],
    })
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["estimated_cost_vnd"] == 400_000  # 300,000 for the place with a price level and 100,000 for the new slot


def test_replan_advice_respects_a_vegetarian_trip(client, db_session, cancelled, headers, model):
    itinerary, event, _ = cancelled  # the only replacement is a place to eat that nobody said has vegetarian food
    request = itinerary.constraints["trip_request"]
    itinerary.constraints = itinerary.constraints | {"trip_request": request | {"taste": request["taste"] | {"vegetarian": True}}}
    db_session.commit()
    advice = client.post(f"/api/itineraries/{itinerary.id}/replan-advice", json={"event_id": event.id}, headers=headers)
    assert (advice.status_code, advice.json()["proposals"]) == (200, [])
