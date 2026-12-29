import math

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models.trip_entities import Trip as TripRow, TripPlace
from app.services.assistant import stays
from app.services.assistant.brief import from_tool
from scripts.import_stays import LEVEL_VND, StayBundle, import_stays
from tests.assistant.conftest import keep_all
from tests.assistant.test_assistant import NOW, ask, evening, last, names, weekend
from tests.helpers import make_user, sign_in
from tests.trip.conftest import reply

# (key, area, tier, listed price, steps away from the places of the pool)
ROOMS = [("gan-vua", "q1", "vua", 900_000, 1), ("gan-re", "q1", "binh_dan", 300_000, 2), ("gan-sang", "q1", "thoai_mai", 4_000_000, 1),
         ("xa-vua", "q7", "vua", 700_000, 30), ("khong-gia", "q1", "vua", None, 0), ("khong-ro", "q1", None, None, 0)]


def rooms(items=ROOMS) -> StayBundle:
    step = math.degrees(280 / 6_371_008.8)
    return StayBundle.model_validate({"format": "saigon-stays-v1", "stays": [{
        "key": key, "name": f"Khách sạn {key}", "area": area, "lat": 10.770 - step * away, "lng": 106.691, "address": None, "stars": None, "tier": tier, "website": None, "near": [], "photos": [],
        "position": {"source": "osm", "ref": f"node/{n + 900}", "license": "ODbL-1.0"}, "price_vnd": price,
        "price_source": "https://hotel.example/rooms" if price else None, "price_seen_on": "2026-12-29" if price else None} for n, (key, area, tier, price, away) in enumerate(items)]})


@pytest.fixture
def hotels(pool):
    import_stays(pool, rooms())
    pool.commit()
    return pool


def plan(client, ai, message="đi chơi 3 ngày", days=3, **over) -> dict:
    ai(reply(("lap_lich", weekend(days) | over)), *[keep_all] * days)
    return last(ask(client, message), "options")


def stay_of(event) -> str:
    return event["places"][str(event["itinerary"]["stay_place_id"])]["name"].removeprefix("Khách sạn ")


def test_a_trip_of_several_days_gets_a_stay_and_two_to_swap_to(client, hotels, ai):
    [trip] = plan(client, ai)["options"]
    itinerary, stay = trip["itinerary"], trip["places"][str(trip["itinerary"]["stay_place_id"])]
    assert stay["kind"] == "cho-o" and stay["id"] == trip["stays"][0]["id"] and len({room["id"] for room in trip["stays"]}) == 3
    assert {room["details"]["tier"] for room in trip["stays"]} == {"binh_dan", "vua", "thoai_mai"}  # cheaper and dearer, not three alike
    assert itinerary["cost_breakdown"]["cho_o"] == 900_000 * 2  # one room for two people, for two nights
    assert all(day["legs"][0]["from_place_id"] == day["legs"][-1]["to_place_id"] == stay["id"] for day in itinerary["days"])
    assert stay["area"] == "Quận 1" and stay["trust"]["code"] == "stay" and not itinerary["conflicts"]


@pytest.mark.parametrize("days, over, message", [
    (1, {}, "đi chơi 1 ngày"),
    (3, {"cho_o": "co_roi", "bang_chung": [{"truong": "cho_o", "chu": "ở nhà bạn"}]}, "đi chơi 3 ngày, ở nhà bạn"),
    (3, {"la": "o_lau"}, "mình ở Sài Gòn lâu rồi, đi chơi 3 ngày"),
])
def test_nobody_gets_a_room_they_do_not_need(client, hotels, ai, days, over, message):
    payload = plan(client, ai, message, days, **over)
    assert all(option["itinerary"]["stay_place_id"] is None and "stays" not in option for option in payload["options"])
    assert not any("tiền phòng" in note["vi"] for note in payload["notes"])


def test_a_word_about_the_room_counts_only_when_it_was_written():
    quote = [{"truong": "cho_o", "chu": "ở nhà bạn"}, {"truong": "khu_o", "chu": "ngủ quận 3"}]
    brief = from_tool(weekend(2) | {"cho_o": "co_roi", "khu_o": ["q3"], "bang_chung": quote}, "đi 2 ngày, ngủ quận 3", NOW)
    assert (brief.stay, brief.stay_areas) == (None, ["q3"])


def test_three_people_take_two_rooms(client, hotels, ai):
    [trip] = plan(client, ai, so_nguoi=3, di_voi="ban_be")["options"]
    assert trip["itinerary"]["cost_breakdown"]["cho_o"] == 900_000 * 2 * 2


def money(amount: int, **over) -> dict:
    return {"tien_vnd": amount, "tien_cho": "ca_nhom", "so_nguoi": 2, "di_voi": "cap_doi", "bang_chung": [{"truong": "tien_vnd", "chu": f"{amount}"}], **over}


def test_the_room_and_the_days_stay_below_the_budget_together(client, hotels, ai):
    [trip] = plan(client, ai, "đi 3 ngày, 3000000", **money(3_000_000))["options"]
    assert trip["itinerary"]["total_cost"] < 3_000_000 and trip["itinerary"]["cost_breakdown"]["cho_o"] > 0
    assert trip["brief"]["budget_vnd"] == 3_000_000  # what they said, not what the room left
    limits = [room["price"] * 2 for room in trip["stays"]]
    assert max(limits) < 3_000_000 and all(room["price"] for room in trip["stays"])  # an unknown price cannot be promised to fit


def test_when_no_room_fits_the_trip_still_comes_and_says_so(client, hotels, ai):
    payload = plan(client, ai, "đi 3 ngày, 900000", **money(900_000))
    assert payload["options"][0]["itinerary"]["stay_place_id"] is None and "chưa gồm tiền phòng" in payload["notes"][0]["vi"]


def test_the_stay_is_changed_and_dropped_without_a_model(client, hotels, ai):
    [trip] = plan(client, ai)["options"]
    ai()  # any call to the model would fail
    sent = {"brief": trip["brief"], "draft": {"days": trip["itinerary"]["days"], "stay_place_id": trip["itinerary"]["stay_place_id"], "summary": ""}}
    other = trip["stays"][1]
    changed = last(ask(client, "", action="stay", stay=other["id"], **sent), "itinerary")
    assert changed["itinerary"]["stay_place_id"] == other["id"] and changed["stays"][1]["id"] == trip["stays"][0]["id"]  # the way back is one press
    assert [names(changed, day) for day in range(3)] == [names(trip, day) for day in range(3)]
    assert changed["itinerary"]["total_cost"] != trip["itinerary"]["total_cost"]
    another = last(ask(client, "", action="stay", stay="other", **sent), "itinerary")
    assert another["itinerary"]["stay_place_id"] not in (None, trip["itinerary"]["stay_place_id"])
    none = last(ask(client, "", action="stay", stay="none", **sent), "itinerary")
    assert none["itinerary"]["stay_place_id"] is None and none["stays"] == [] and none["brief"]["stay"] == "have"
    assert last(ask(client, "", action="stay", stay=999_999, **sent), "error")["code"] == "no_stay"


def test_an_unaffordable_room_is_refused(client, hotels, ai):
    [trip] = plan(client, ai, "đi 3 ngày, 3000000", **money(3_000_000))["options"]
    dear = hotels.scalar(select(TripPlace).where(TripPlace.ext_id == "stay:gan-sang")).id
    sent = {"brief": trip["brief"], "draft": {"days": trip["itinerary"]["days"], "stay_place_id": trip["itinerary"]["stay_place_id"], "summary": ""}}
    assert last(ask(client, "", action="stay", stay=dear, **sent), "error")["code"] == "no_stay"


def test_the_chosen_stay_outlives_a_new_day_a_correction_and_saving(client, hotels, ai):
    sign_in(client, make_user(hotels, "traveler"))
    [trip] = plan(client, ai, "đi 3 ngày, 6000000", **money(6_000_000))["options"]
    pick = trip["stays"][1]["id"]
    draft = {"days": trip["itinerary"]["days"], "stay_place_id": pick, "summary": ""}
    saved = client.post("/api/assistant/trips", json={"brief": trip["brief"], "draft": draft})
    assert saved.status_code == 200 and saved.json()["itinerary"]["stay_place_id"] == pick
    trip_id = saved.json()["trip_id"]
    ai(keep_all)
    redone = last(ask(client, "", action="redo_day", day=1, trip_id=trip_id), "itinerary")
    assert redone["itinerary"]["stay_place_id"] == pick and redone["itinerary"]["total_cost"] < 6_000_000
    ai(keep_all, keep_all, keep_all)
    [corrected] = last(ask(client, "", action="edit", facts={"travelers": 1}, trip_id=trip_id), "options")["options"]
    assert corrected["itinerary"]["stay_place_id"] == pick
    ai()
    assert last(ask(client, "", action="stay", stay="none", trip_id=trip_id), "itinerary")["version"] == 3
    hotels.expire_all()
    assert hotels.get(TripRow, trip_id).spec["brief"]["stay"] == "have"


def test_hotels_are_found_by_area_and_price(client, hotels, ai):
    ai(reply(("tim_cho", {"ngon_ngu": "vi", "vai": ["cho_o"], "khu": ["q7"]})))
    found = last(ask(client, "tìm khách sạn ở quận 7"), "places")
    assert [place["name"] for place in found["places"]] == ["Khách sạn xa-vua"] and "mỗi phòng mỗi đêm" in found["text"]
    ai(reply(("tim_cho", {"ngon_ngu": "vi", "vai": ["cho_o"], "khu": ["cuchi"]})))
    assert "chưa có chỗ ở" in last(ask(client, "khách sạn củ chi"), "answer")["text"]


def test_a_list_of_stays_replaces_the_one_before_it(hotels):
    old = TripPlace(ext_id="cu-1", destination="tp-hcm", name="Cũ", kind="cho-o", lat=10.77, lon=106.7, price=1, source="x")
    hotels.add(old)
    hotels.commit()
    assert import_stays(hotels, rooms(ROOMS[:2])) == {"added": 0, "changed": 0, "withdrawn": 5} and not old.active
    hotels.commit()
    assert [room.ext_id for room in stays.load(hotels)] == ["stay:gan-vua", "stay:gan-re"]


def test_prices_say_where_they_come_from(hotels):
    known = {room.ext_id: (room.price, room.price_basis) for room in stays.load(hotels)}
    assert known["stay:gan-vua"] == (900_000, "listed") and known["stay:khong-gia"] == (LEVEL_VND["vua"], "level") and known["stay:khong-ro"] == (0, "unknown")
    item = rooms().stays[0].model_dump(mode="json")
    with pytest.raises(ValidationError):
        StayBundle.model_validate({"format": "saigon-stays-v1", "stays": [item | {"price_source": None}]})
