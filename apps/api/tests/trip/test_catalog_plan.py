import datetime as dt
import json
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.models.trip_entities import TripPlace
from app.services import chat_response_service
from app.services.trip import flow, llm
from app.services.trip.agent import TripParseError, parse_trip, plan, run_search
from app.services.trip.catalog_plan import catalogue_option, short_trip
from tests.helpers import bearer_for, make_user
from tests.trip.conftest import FakeClient, reply

WEEKEND = "Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử"


@pytest.mark.parametrize(
    "message",
    [
        WEEKEND,
        WEEKEND.replace("3 triệu", "3.000.000đ"),
        WEEKEND.replace("3 triệu", "3000000"),
        "Ho Chi Minh City, 2 days, 3,000,000 VND for 2 people, like coffee and history",
        "Saigon 2 days, 3 million VND, 2 people, love coffee and history",
        "Sài Gòn 2 ngày ngân sách 3 triệu cho 2 người thích cà phê và lịch sử",
        WEEKEND + "\\",
        "Saigon 2 days, 3M VND, 2 people, love coffee and history",
        "TP.HCM 2 ngày, 3,0 triệu, 2 người, thích cà phê & lịch sử",
    ],
)
def test_short_request(message):
    trip = short_trip(message)
    assert (trip.destination, trip.days, trip.budget, trip.travelers) == ("tp-hcm", 2, 3_000_000, 2)
    assert trip.preferred_tags == ["cafe-chill", "lich-su"]
    assert trip.travel_mode is None


@pytest.mark.parametrize(
    "message",
    [
        WEEKEND + ", không đi bảo tàng",
        WEEKEND + " từ ngày 22/12",
        WEEKEND + " bằng taxi",
        WEEKEND.replace("3 triệu", "3 triệu mỗi người"),
        WEEKEND.replace("Sài Gòn", "Đà Nẵng"),
        WEEKEND.replace("2 ngày", "12 ngày"),
        WEEKEND.replace("3 triệu", "0 triệu"),
        WEEKEND.replace("3 triệu", "3.000,000đ"),
        WEEKEND.replace("3 triệu", "3.000.000đ/người"),
    ],
)
def test_ambiguous_or_extended_brief_stays_with_general_parser(message):
    assert short_trip(message) is None


@pytest.fixture
def weekend_places(db_session, trip_places):
    for key in ("cf-1", "cf-2"):
        trip_places[key].tags = ["cafe-chill"]
    trip_places["tq-dinh"].tags = ["lich-su"]
    db_session.commit()
    return trip_places


def post_events(client, url, body, headers):
    response = client.post(url, json=body, headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


@pytest.mark.parametrize(
    "response",
    [
        None,
        SimpleNamespace(choices=[]),
        openai.APITimeoutError(request=httpx.Request("POST", "https://example.invalid")),
        reply(("search_places", {"query": "cafe"})),
        reply(("submit_itinerary", "[]")),
        reply(("submit_itinerary", {"summary": "wrong route", "days": []})),
    ],
)
def test_weekend_saved_even_if_ai_does_not_submit(
    client,
    db_session,
    weekend_places,
    monkeypatch,
    response,
):
    def unexpected_classification(*args):
        pytest.fail("Short briefs should not require a classification call")

    monkeypatch.setattr(chat_response_service, "classify_chat_intent", unexpected_classification)
    fake = FakeClient([response])
    monkeypatch.setattr(llm, "chat_client", lambda db: (fake, "test") if response else None)
    headers = bearer_for(make_user(db_session, "traveler"))
    request = post_events(client, "/api/trips", {"message": WEEKEND}, headers)
    assert [e["type"] for e in request] == ["thinking", "trip", "clarify"]
    assert request[-1]["questions"][0]["field"] == "travel_mode"
    assert not fake.calls
    url = f"/api/trips/{request[-1]['trip_id']}"
    events = post_events(client, url + "/plan", {"travel_mode": "grab"} if response else {}, headers)
    assert [e["type"] for e in events] == ["trip", "thinking", "itinerary"]
    assert len(fake.calls) == int(response is not None)
    last = events[-1]
    itinerary = last["itinerary"]
    assert last["version"] == 1
    assert itinerary["conflicts"] == []
    assert itinerary["summary"] != "wrong route"
    assert 0 < itinerary["total_cost"] < 3_000_000
    assert itinerary["stay_place_id"] == weekend_places["o-1"].id
    assert [len(d["stops"]) for d in itinerary["days"]] == [5, 5]
    ids = {stop["place_id"] for d in itinerary["days"] for stop in d["stops"]}
    assert {weekend_places[k].id for k in ("cf-1", "cf-2", "tq-dinh")} <= ids
    assert ids <= {p.id for p in weekend_places.values()}
    saved = client.get(url, headers=headers)
    assert saved.status_code == 200
    assert saved.json()["itinerary"] == itinerary


def test_resend_unfinished_request_keeps_trip_and_transport(client, db_session, weekend_places, monkeypatch):
    monkeypatch.setattr(llm, "chat_client", lambda db: None)
    headers = bearer_for(make_user(db_session, "traveler"))
    request = post_events(client, "/api/trips", {"message": WEEKEND}, headers)
    trip_id = request[-1]["trip_id"]
    with monkeypatch.context() as patch:
        patch.setattr(flow, "catalogue_option", lambda *args: None)
        failed = post_events(client, f"/api/trips/{trip_id}/plan", {"travel_mode": "grab"}, headers)
        assert failed[-1]["type"] == "error"
    result = post_events(client, "/api/trips", {"message": WEEKEND, "trip_id": trip_id}, headers)
    assert result[0]["trip"]["travel_mode"] == "grab"
    assert result[-1]["type"] == "itinerary"
    assert result[-1]["trip_id"] == trip_id
    assert result[-1]["version"] == 1


def test_personalize_only_checked_schedule(db_session, weekend_places):
    trip = short_trip(WEEKEND)
    trip.travel_mode = "grab"
    option = catalogue_option(db_session, trip)
    base, _ = option
    draft = base.model_dump(mode="json")
    draft["summary"] = "Cà phê và lịch sử Sài Gòn"
    draft["days"][0]["stops"][0]["reason"] = "Bữa sáng tại Quận 1"
    fake = FakeClient([reply(("submit_itinerary", draft))])
    (event,) = plan(db_session, fake, "test", trip, None, None, user_messages=[WEEKEND], option=option)
    assert event["itinerary"]["summary"] == draft["summary"]
    assert event["itinerary"]["days"][0]["stops"][0]["reason"] == "Bữa sáng tại Quận 1"
    assert event["itinerary"]["total_cost"] == base.total_cost
    assert len(fake.calls) == 1


def test_infeasible_option_not_returned(db_session, weekend_places):
    trip = short_trip(WEEKEND)
    trip.budget = 100_000
    assert catalogue_option(db_session, trip) is None
    trip.budget = 3_000_000
    trip.start_date = dt.date(2026, 12, 22)
    assert catalogue_option(db_session, trip) is None


@pytest.mark.parametrize(
    "response",
    [
        SimpleNamespace(choices=[]),
        reply(("record_trip", "[]")),
        reply(("record_trip", "null")),
        reply(("record_trip", {"destination": []})),
        reply(("unknown", {})),
    ],
)
def test_malformed_provider_response_is_a_parse_error(response):
    with pytest.raises(TripParseError):
        parse_trip(FakeClient([response]), "test", "đi Sài Gòn", {"tp-hcm": "HCM"}, dt.date.today())


def test_search_finds_affordable_room_beyond_first_eight(db_session, trip_places):
    trip_places["o-1"].price = 4_000_000
    for i in range(8):
        db_session.add(
            TripPlace(
                ext_id=f"room-{i}",
                name=f"Khách sạn số {i}",
                destination="tp-hcm",
                kind="cho-o",
                price=1_400_000 if i == 7 else 5_000_000,
                lat=10.77,
                lon=106.7,
                open_hours={},
                outdoor=False,
                tags=[],
                raw_tags=[],
                description="",
                address="Quận 1",
            )
        )
    db_session.commit()
    trip = short_trip(WEEKEND)
    trip.budget = 2_000_000
    args = {"kind": "cho-o", "query": "khách sạn"}
    _, result = run_search(db_session, trip, lambda _: None, args, {})
    (room,) = json.loads(result)
    assert room["price"] == 1_400_000
    assert room["rank_price_per_person_vnd"] == 700_000
    trip.travelers = 3
    _, result = run_search(db_session, trip, lambda _: None, args, {})
    assert not json.loads(result)
    trip.travelers = 2
    trip.days = 3
    _, result = run_search(db_session, trip, lambda _: None, args, {})
    assert not json.loads(result)


def test_existing_expensive_weekend_can_be_replanned_under_budget(client, db_session, weekend_places, monkeypatch):
    from app.models.trip_entities import TripItinerary

    monkeypatch.setattr(llm, "chat_client", lambda db: None)
    headers = bearer_for(make_user(db_session, "traveler"))
    request = post_events(client, "/api/trips", {"message": WEEKEND}, headers)
    trip_id = request[-1]["trip_id"]
    url = f"/api/trips/{trip_id}"
    post_events(client, url + "/plan", {"travel_mode": "xe-may-rieng"}, headers)
    # Simulate a version written before the exclusive budget rule.
    saved = db_session.query(TripItinerary).filter_by(trip_id=trip_id, version=1).one()
    saved.data = {**saved.data, "itinerary": {**saved.data["itinerary"], "total_cost": 3_833_080}}
    db_session.commit()
    events = post_events(client, url + "/replan", {"changes": {}, "message": "Lập lại dưới ngân sách"}, headers)
    assert events[-1]["type"] == "itinerary" and events[-1]["version"] == 2
    total = events[-1]["itinerary"]["total_cost"]
    assert 0 < total < 3_000_000
    assert client.get(url, headers=headers).json()["itinerary"]["total_cost"] == total
    assert client.get(url + "?version=1", headers=headers).json()["itinerary"]["total_cost"] == 3_833_080


def test_no_budget_fit_offline_reports_limit_without_saving(client, db_session, weekend_places, monkeypatch):
    monkeypatch.setattr(llm, "chat_client", lambda db: None)
    headers = bearer_for(make_user(db_session, "traveler"))
    message = WEEKEND.replace("3 triệu", "100000đ")
    request = post_events(client, "/api/trips", {"message": message}, headers)
    url = f"/api/trips/{request[-1]['trip_id']}"
    events = post_events(client, url + "/plan", {}, headers)
    assert events[-1]["type"] == "error" and "ngân sách nhóm" in events[-1]["message"]
    assert client.get(url, headers=headers).json()["versions"] == []
