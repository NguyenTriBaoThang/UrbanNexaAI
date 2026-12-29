import datetime as dt
import threading
from collections import Counter
from dataclasses import replace

import httpx
import openai
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models.entities import POI, Evidence
from app.models.insight_entities import PlaceInsight
from app.models.trip_entities import AssistantRun, Trip as TripRow, TripPlace
from app.services.assistant import compose, llm, pipeline, pool as pool_module, reader, vetter
from app.services.assistant.brief import ROLES, WHOLE_DAY_NOTE, Brief, BriefError, Edits, cut_short, edited, from_tool
from app.services.m5.candidates import LOCAL_TZ
from app.services.place_facts import PlacePrice
from scripts.import_insights import import_bundle
from scripts.import_itineraries import CuratedBundle, import_itineraries
from scripts.import_place_photos import Photo, PhotoBundle, import_photos
from scripts.import_place_references import ReferenceBundle, import_references
from tests.assistant.conftest import PLACES, bundle, events_of, keep_all, verdict
from tests.helpers import make_user, sign_in
from tests.trip.conftest import FakeClient, reply

NOW = dt.datetime(2026, 12, 28, 10, 0, tzinfo=LOCAL_TZ)
SAID = "tối mai dắt người yêu đi ăn rồi cà phê yên tĩnh, 800k"


def evening(**over) -> dict:
    return {
        "hieu": "Tối mai hai người đi ăn và cà phê yên tĩnh.", "ngon_ngu": "vi", "di_voi": "cap_doi", "so_nguoi": 2, "tien_vnd": 800_000, "tien_cho": "ca_nhom",
        "bang_chung": [{"truong": "di_voi", "chu": "dắt người yêu"}, {"truong": "tien_vnd", "chu": "800k"}, {"truong": "tranh", "chu": "yên tĩnh"}], "gu": ["ca_phe"], "uu_tien": ["kk:yen_tinh"],
        "tranh": ["ngai:on"], "tranh_vai": [], "luu_y": [], "phuong_an": [
            {"ten": "Ăn rồi cà phê", "y": "Tối nhẹ nhàng.", "bat_dau": "18:00", "khe": [{"vai": ["an_toi"], "phut": 70, "lam_gi": "Ăn tối"}, {"vai": ["ca_phe"], "phut": 60, "lam_gi": "Cà phê"}]},
            {"ten": "Cà phê rồi ăn", "y": "Nói chuyện trước.", "bat_dau": "17:30", "khe": [{"vai": ["ca_phe"], "phut": 60, "lam_gi": "Cà phê"}, {"vai": ["an_toi"], "phut": 70, "lam_gi": "Ăn tối"}]},
        ],
    } | over


def weekend(days: int) -> dict:
    day = lambda n: {"ten": f"Ngày {n}", "y": "Đi chơi.", "bat_dau": "10:00", "khe": [  # noqa: E731
        {"vai": ["bao_tang", "tham_quan"], "phut": 60, "lam_gi": "Xem"}, {"vai": ["an_trua"], "phut": 60, "lam_gi": "Ăn trưa"}, {"vai": ["ca_phe"], "phut": 60, "lam_gi": "Cà phê"}]}
    return evening(so_ngay=days, tien_vnd=None, uu_tien=[], tranh=[], bang_chung=[], phuong_an=[day(n + 1) for n in range(min(days, 3))])


def ask(client, message=SAID, **body):
    return events_of(client.post("/api/assistant/messages", json={"message": message, **body}))


def last(events, kind):
    return next(event for event in reversed(events) if event["type"] == kind)


def names(option, day=0) -> list[str]:
    return [option["places"][str(stop["place_id"])]["name"] for stop in option["itinerary"]["days"][day]["stops"]]


# The brief


def test_a_fact_is_said_only_when_its_quote_is_in_the_message():
    brief = from_tool(evening(ngay="2026-12-29", bang_chung=[
        {"truong": "di_voi", "chu": "DẮT NGƯỜI YÊU"}, {"truong": "tien_vnd", "chu": "hai triệu"}, {"truong": "ngay", "chu": "tối mai"}]), SAID, NOW)
    assert set(brief.said) == {"companions", "date"}
    assert brief.travelers == 2 and brief.budget_vnd is None  # a budget nobody named must not bind the plan


def test_garbage_fields_are_dropped_one_by_one():
    brief = from_tool(evening(so_nguoi="nhiều", di_voi="hoang_de", ngay="hôm nào", khu=["q1", "sao_hoa"], tranh=["ngai:on", "x"], phuong_an=[
        {"ten": "A", "y": "", "bat_dau": "18:00, chắc vậy", "khe": [{"vai": ["phi_thuyen"], "phut": 30}, "rác", {"vai": ["an_toi"], "phut": 900}]}, 5]), SAID, NOW)
    assert (brief.travelers, brief.companions, brief.areas, brief.avoid) == (3, "ban_be", ["q1"], ["ngai:on"])
    assert [(slot.roles, slot.minutes) for slot in brief.plans[0].slots] == [(["an_toi"], 240)]
    with pytest.raises(BriefError):
        from_tool(evening(phuong_an=[{"khe": []}]), SAID, NOW)


@pytest.mark.parametrize("written, title", [
    ("Ngày 1: Hương vị Bắc", "Hương vị Bắc"), ("Day 2 - Old town", "Old town"),  # the screen numbers the days itself
    ("Ngày 8 tháng 3", "Ngày 8 tháng 3"), ("Ngày 1:", "Lịch đi chơi"),
])
def test_a_title_does_not_number_its_day(written, title):
    plan = {"ten": written, "y": "", "bat_dau": "18:00", "khe": [{"vai": ["ca_phe"], "phut": 60, "lam_gi": "x"}]}
    assert from_tool(evening(phuong_an=[plan]), SAID, NOW).plans[0].title == title


@pytest.mark.parametrize("start, quote, date, begins", [
    ("18:00", None, dt.date(2026, 12, 28), 1080),  # later today still works
    ("08:00", None, dt.date(2026, 12, 29), 480),  # that hour has passed: tomorrow
    ("10:15", None, dt.date(2026, 12, 28), 630),  # minutes away, not passed: still today
    ("08:00", "hôm nay", dt.date(2026, 12, 28), 630),  # they said today, so leave soon instead
])
def test_the_day_never_starts_in_the_past(start, quote, date, begins):
    plan = {"ten": "A", "y": "", "bat_dau": start, "khe": [{"vai": ["ca_phe"], "phut": 60, "lam_gi": "x"}]}
    proof = [{"truong": "ngay", "chu": quote}] if quote else []
    brief = from_tool(evening(ngay="2026-12-28", bang_chung=proof, phuong_an=[plan]), "đi chơi hôm nay", NOW)
    assert (brief.date, brief.plans[0].start) == (date, begins)


@pytest.mark.parametrize("clock, quote, start, date, begins", [
    ((23, 0), "chiều nay", "15:00", dt.date(2026, 12, 29), 900),  # the afternoon is over: tomorrow afternoon
    ((23, 0), "Chiều nay", "23:15", dt.date(2026, 12, 29), 900),  # even when the model wrote down the present hour
    ((23, 0), "tối nay", "19:00", dt.date(2026, 12, 28), 1410),  # the evening is not over
    ((16, 0), "chiều nay", "15:00", dt.date(2026, 12, 28), 990),  # neither is the afternoon
])
def test_a_part_of_today_that_has_passed_moves_to_tomorrow(clock, quote, start, date, begins):
    plan = {"ten": "A", "y": "", "bat_dau": start, "khe": [{"vai": ["ca_phe"], "phut": 60, "lam_gi": "x"}]}
    brief = from_tool(evening(ngay="2026-12-28", bat_dau=start, bang_chung=[{"truong": "ngay", "chu": quote}], phuong_an=[plan, plan]),
                      "chiều nay hay tối nay đi cà phê", NOW.replace(hour=clock[0], minute=clock[1]))
    assert (brief.date, [plan.start for plan in brief.plans]) == (date, [begins, begins])
    moved = date.day == 29
    assert brief.moved == moved and ("date" in brief.said) != moved
    assert not edited(brief, Edits(date=dt.date(2026, 12, 30)), NOW.date()).moved


def test_an_hour_of_today_that_has_passed_moves_to_tomorrow():
    plan = {"ten": "A", "y": "", "bat_dau": "15:00", "khe": [{"vai": ["ca_phe"], "phut": 60, "lam_gi": "x"}]}
    proof = [{"truong": "ngay", "chu": "hôm nay"}, {"truong": "bat_dau", "chu": "3 giờ chiều"}]
    brief = from_tool(evening(ngay="2026-12-28", bat_dau="15:00", bang_chung=proof, phuong_an=[plan]), "hôm nay 3 giờ chiều", NOW.replace(hour=22))
    assert (brief.date, brief.plans[0].start, brief.moved) == (dt.date(2026, 12, 29), 900, True)


def test_edits_move_the_whole_day_and_refuse_nonsense():
    brief = from_tool(evening(ngay="2026-12-29"), SAID, NOW)
    later = edited(brief, Edits(start=1110, travelers=4), NOW.date())
    assert [plan.start for plan in later.plans] == [1110, 1080] and later.travelers == 4 and {"start", "travelers"} <= set(later.said)
    for wrong in (Edits(date=dt.date(2026, 12, 1)), Edits(end=600)):
        with pytest.raises(ValueError):
            edited(brief, wrong, NOW.date())


@pytest.mark.parametrize("said, quote, avoid", [
    ("Tối mai đi ăn", None, []),
    ("Tối mai đi ăn, đừng ồn quá", "đừng ồn", ["nhau"]),
    ("Tối mai đi ăn, không nhậu nha", "nhậu", ["nhau"]),  # the refusal stands right before the quote
    ("Tối mai đi ăn, ko nhậu", "ko nhậu", ["nhau"]),
    ("Dinner tomorrow, no bars please", "no bars", ["nhau"]),
    ("Tối mai đi ăn", "không nhậu", []),  # never said
    ("Có 800k, đi ăn rồi nhậu", "ăn rồi nhậu", []),
    ("Tối mai đi ăn rồi nhậu", "đi ăn rồi nhậu", []),  # said, but nothing is refused
    ("Mai cà phê với xem tranh, quán có không gian rộng", "xem tranh", []),
    ("Mai cà phê ở quán có không gian rộng", "không gian rộng", []),
])
def test_what_to_avoid_needs_a_refusal_in_the_words_of_the_visitor(said, quote, avoid):
    proof = [{"truong": name, "chu": quote} for name in ("tranh", "tranh_vai")] if quote else []
    brief = from_tool(evening(tranh=["ngai:ket_xe"], tranh_vai=["nhau"], bang_chung=proof), said, NOW)
    assert (brief.avoid_roles, bool(brief.avoid)) == (avoid, bool(avoid))


def test_a_quiet_place_shuts_out_noise_but_no_kind_of_place():
    said, everything = "Chiều mai ngồi quán yên tĩnh đọc sách", ["nhau", "bar", "karaoke", "cho"]
    proof = [{"truong": name, "chu": "yên tĩnh"} for name in ("tranh", "tranh_vai")]
    brief = from_tool(evening(tranh=["ngai:on"], tranh_vai=everything, bang_chung=proof), said, NOW)
    assert (brief.avoid, brief.avoid_roles) == (["ngai:on"], [])


def test_a_kind_of_place_in_the_plan_is_not_shut_out():
    proof = [{"truong": "tranh_vai", "chu": "không nhậu"}]
    brief = from_tool(evening(tranh_vai=["nhau", "ca_phe", "an_toi"], bang_chung=proof), "Tối mai đi ăn, cà phê, không nhậu", NOW)
    assert brief.avoid_roles == ["nhau"]


def test_a_fact_quoted_under_its_neighbour_still_counts():
    said = "Nhóm 10 người đi ăn, mỗi người 300k, tụi mình ăn chay"
    proof = [{"truong": "so_nguoi", "chu": "10 người"}, {"truong": "tien_cho", "chu": "mỗi người 300k"}, {"truong": "an_chay", "chu": "ăn chay"}]
    brief = from_tool(evening(so_nguoi=10, tien_vnd=300_000, tien_cho="moi_nguoi", bang_chung=proof), said, NOW)
    assert brief.budget_vnd == 3_000_000 and brief.vegetarian and {"budget_vnd", "vegetarian"} <= set(brief.said)
    assert not from_tool(evening(an_chay=False, bang_chung=proof), said, NOW).vegetarian
    snacks = [{"truong": "an_chay", "chu": "ăn vặt"}]  # quoted, but it says nothing about meat
    assert not from_tool(evening(bang_chung=snacks), "Mai đi ăn vặt", NOW).vegetarian
    whose = [{"truong": "tien_cho", "chu": "cho cả nhóm"}]  # says whose money it is, not how much
    assert from_tool(evening(bang_chung=whose), "Lên lịch cho cả nhóm", NOW).budget_vnd is None


def test_an_area_the_model_missed_is_taken_from_the_message(client, pool, ai):
    ai(reply(("lap_lich", evening())), keep_all)
    understood = last(ask(client, "tối mai đi ăn ở quận 1"), "understood")
    assert understood["brief"]["areas"] == ["q1"] and {"field": "areas", "vi": "Quận 1", "en": "Quận 1", "said": True} in understood["facts"]
    ai(reply(("lap_lich", evening(khu=["q1"]))), keep_all)  # what the model did hear stands
    assert last(ask(client, "tối mai đi ăn ở quận 1 hoặc quận 3"), "understood")["brief"]["areas"] == ["q1"]


def test_only_the_latest_message_names_an_area(client, pool, ai):
    before = [{"role": "user", "text": "mai đi thủ đức chơi"}, {"role": "user", "text": "à mà thôi"}]
    ai(reply(("lap_lich", evening())), keep_all)
    assert last(ask(client, "tối mai đi ăn đâu cũng được", conversation=before), "understood")["brief"]["areas"] == []


def test_a_settled_area_goes_when_the_message_turns_it_down():
    before = from_tool(evening(khu=["q1", "q3"], bang_chung=[{"truong": "khu", "chu": "quận 1, quận 3"}]), "đi quận 1, quận 3", NOW)
    now = from_tool(evening(), SAID, NOW)
    assert reader.keep_settled(now, before).areas == ["q1", "q3"]
    assert reader.keep_settled(now, before, ["q1"]).areas == ["q3"]
    none_left = reader.keep_settled(now, before, ["q1", "q3"])
    assert none_left.areas == [] and "areas" not in none_left.said


def test_a_search_hears_the_area_too(client, pool, ai):
    ai(reply(("tim_cho", {"vai": ["ca_phe"]})))
    assert "chưa có chỗ nào" in last(ask(client, "tìm quán cà phê ở thủ đức"), "answer")["text"]  # every café here is in Quận 1
    ai(reply(("tim_cho", {"vai": ["ca_phe"]})))
    assert last(ask(client, "tìm quán cà phê ở quận 1"), "places")["places"]


def test_a_wish_is_never_also_a_thing_to_avoid():
    brief = from_tool(evening(tranh=["la:lan_dau"], uu_tien=["la:lan_dau"], bang_chung=[{"truong": "tranh", "chu": "không rành"}]), "Tụi mình không rành Sài Gòn", NOW)
    assert (brief.wants, brief.avoid) == (["la:lan_dau"], [])


def halves(**over) -> dict:
    """A morning option and an afternoon option."""
    half = lambda start: {"ten": start, "y": "", "bat_dau": start, "khe": [{"vai": ["ca_phe"], "phut": 60, "lam_gi": "x"}, {"vai": ["an_trua", "an_toi"], "phut": 60, "lam_gi": "y"}]}  # noqa: E731
    return evening(**{"ngay": "2026-12-29", "bang_chung": [], "tien_vnd": None, "uu_tien": [], "tranh": [], "phuong_an": [half("10:30"), half("17:00")]} | over)


@pytest.mark.parametrize("said, over, short", [
    ("Mai hai đứa đi chơi một ngày ở quận 1", {}, True),
    ("We have one day in Saigon", {}, True),
    ("Mai đi sáng hoặc chiều đều được", {}, False),  # half a day is what they asked for
    ("Hôm nào đó một ngày nào rảnh thì đi", {}, False),
    ("Mai đi chơi cả ngày, từ 2 giờ chiều", {"bat_dau": "14:00", "bang_chung": [{"truong": "bat_dau", "chu": "2 giờ chiều"}]}, False),
    ("Hôm nay đi chơi cả ngày", {"ngay": "2026-12-28", "bang_chung": [{"truong": "ngay", "chu": "hôm nay"}]}, False),  # part of it is gone
    ("Đi chơi cả ngày hai ngày liền", {"so_ngay": 2}, False),
])
def test_a_whole_day_is_told_from_half_of_one(said, over, short):
    assert cut_short(from_tool(halves(**over), said, NOW), said, NOW.date()) == short


def tomorrow() -> str:
    return (dt.datetime.now(LOCAL_TZ).date() + dt.timedelta(days=1)).isoformat()


def test_half_days_for_a_whole_day_are_read_once_more(client, pool, ai):
    whole = weekend(1)["phuong_an"][0]
    whole["khe"] += [{"vai": ["ca_phe"], "phut": 60, "lam_gi": "Cà phê"}, {"vai": ["an_toi"], "phut": 60, "lam_gi": "Ăn tối"}]
    fake = ai(reply(("lap_lich", halves(ngay=tomorrow()))), reply(("lap_lich", halves(ngay=tomorrow(), phuong_an=[whole]))), keep_all)
    understood = last(ask(client, "Mai hai đứa đi chơi một ngày"), "understood")
    assert WHOLE_DAY_NOTE in fake.calls[1]["messages"][1]["content"] and len(understood["brief"]["plans"][0]["slots"]) == 5


@pytest.mark.parametrize("second", [openai.APITimeoutError(request=httpx.Request("POST", "https://x")), reply(("lap_lich", {"phuong_an": []}))])
def test_the_first_reading_stands_when_the_second_fails(client, pool, ai, second):
    ai(reply(("lap_lich", halves(ngay=tomorrow()))), second, keep_all)
    events = ask(client, "Mai hai đứa đi chơi một ngày")
    assert [plan["title"] for plan in last(events, "understood")["brief"]["plans"]] == ["10:30", "17:00"] and last(events, "options")


# The composer


def day_of(spots, plan_index=0, **over):
    brief = from_tool(evening(ngay="2026-12-29", **over), SAID, NOW)
    plan = compose.stretched(brief.plans[plan_index])
    offers = compose.shortlist(spots, plan, brief, brief.date)
    return brief, plan, offers


def test_every_stop_fits_hours_route_and_end(pool):
    spots = pool_module.load(pool, [dt.date(2026, 12, 29)])
    brief, plan, offers = day_of(spots, ket_thuc="21:00")
    built = compose.compose(plan, offers, brief, brief.date, used=compose.Counter())[0]
    for visit in built.visits:
        assert any(opens <= visit.arrive and visit.leave <= closes for opens, closes in visit.spot.hours[brief.date][0])
    assert built.visits[-1].leave <= 21 * 60
    assert all(after.arrive >= before.leave + after.travel for before, after in zip(built.visits, built.visits[1:]))


def test_vegetarians_only_get_places_known_for_it(pool):
    spots = pool_module.load(pool, [dt.date(2026, 12, 29)])
    _, _, offers = day_of(spots, an_chay=True)
    assert {spot.name for spot in offers[0]} == {"Bếp Chay An Nhiên", "Đậu Hũ Lá Sen"}


def test_a_place_that_takes_a_whole_share_is_never_offered(pool):
    spots = pool_module.load(pool, [dt.date(2026, 12, 29)])
    dear = next(spot for spot in spots if "an_toi" in spot.roles)
    dear.price = PlacePrice("level", 400_000, "thoai_mai")
    offered = lambda brief: {spot.id for row in compose.shortlist(spots, brief.plans[0], brief, brief.date) for spot in row}  # noqa: E731
    brief = from_tool(evening(ngay="2026-12-29"), SAID, NOW)
    assert brief.budget_vnd == 800_000 and dear.id not in offered(brief)
    assert dear.id in offered(brief.model_copy(update={"budget_vnd": 1_200_000})) and dear.id in offered(brief.model_copy(update={"budget_vnd": None}))


def test_a_day_named_after_an_area_starts_there(pool, monkeypatch):
    began = []
    build = compose.build
    monkeypatch.setattr(compose, "build", lambda *args, **over: began.append(over["area"]) or build(*args, **over))
    brief, spots = from_tool(evening(ngay="2026-12-29"), SAID, NOW), pool_module.load(pool, [dt.date(2026, 12, 29)])

    def areas(title: str) -> set[str]:
        began.clear()
        compose.shortlist(spots, brief.plans[0].model_copy(update={"title": title}), brief, brief.date)
        return set(began)
    assert areas("Một tối ở Quận 3") == {"q3"} and areas("Tối nhẹ nhàng") == areas("Củ Chi") == set(compose.CENTRAL)  # nobody asked to go that far


def test_known_hours_win_between_equals_and_closed_days_are_out(pool):
    monday, tuesday = dt.date(2026, 12, 28), dt.date(2026, 12, 29)
    spots = {spot.name: spot for spot in pool_module.load(pool, [monday, tuesday])}
    museum = spots["Bảo Tàng Phố Xưa"]
    assert museum.hours[monday] == ([], True) and museum.hours[tuesday] == ([(480, 1020)], True)
    brief = from_tool(evening(), SAID, NOW)
    twin = compose.score(museum, "bao_tang", brief, compose.Counter(), tuesday)
    museum.hours[tuesday] = (museum.hours[tuesday][0], False)
    assert twin > compose.score(museum, "bao_tang", brief, compose.Counter(), tuesday)
    # A sight every first visit is about beats a plain one, except for people who live here.
    sight, home = replace(museum, labels={"la:lan_dau": "suy"}), brief.model_copy(update={"identity": "o_lau"})
    plain = replace(museum, labels={})
    gain = lambda who: compose.score(sight, "bao_tang", who, compose.Counter(), tuesday) - compose.score(plain, "bao_tang", who, compose.Counter(), tuesday)  # noqa: E731
    assert gain(brief) > 0 == gain(home)


def test_a_free_afternoon_before_dinner_is_not_a_failure(pool):
    spots = pool_module.load(pool, [dt.date(2026, 12, 29)])
    day = {"ten": "Cả ngày", "y": "", "bat_dau": "09:00", "khe": [
        {"vai": ["bao_tang", "tham_quan"], "phut": 60, "lam_gi": "Xem"}, {"vai": ["ca_phe"], "phut": 60, "lam_gi": "Cà phê"}, {"vai": ["an_toi"], "phut": 70, "lam_gi": "Ăn tối"}]}
    brief, plan, offers = day_of(spots, phuong_an=[day], tien_vnd=None)
    visits = compose.compose(plan, offers, brief, brief.date, used=compose.Counter())[0].visits
    assert visits[1].leave < 15 * 60 and visits[2].role == "an_toi" and visits[2].arrive >= 1050


def test_leaving_a_stop_out_keeps_the_numbers_of_the_others(pool):
    spots = pool_module.load(pool, [dt.date(2026, 12, 29)])
    day = {"ten": "Chiều", "y": "", "bat_dau": "15:00", "khe": [
        {"vai": ["ca_phe"], "phut": 60, "lam_gi": "Cà phê"}, {"vai": ["bao_tang", "tham_quan"], "phut": 60, "lam_gi": "Xem"}, {"vai": ["an_toi"], "phut": 70, "lam_gi": "Ăn tối"}]}
    brief, plan, offers = day_of(spots, phuong_an=[day], tien_vnd=None)
    far = next(spot for spot in spots if spot.name == "Trà Gốc Me")
    far.lat += 0.3
    days = compose.compose(plan, [[far], *offers[1:]], brief, brief.date, used=compose.Counter())
    assert len(days) > 1
    for built in days:  # the days share their first stops, so renumbering one must not touch the next
        assert built.dropped == [0] and [visit.slot for visit in built.visits] == [1, 2]


# A turn


def test_guest_gets_two_itineraries_with_every_step_shown(client, pool, ai):
    model = ai(reply(("lap_lich", evening())), keep_all)
    events = ask(client)
    assert [event["id"] for event in events if event["type"] == "step" and event["status"] == "done"] == ["read", "find", "vet", "build"]
    facts = {fact["field"]: fact["said"] for fact in last(events, "understood")["facts"]}
    assert facts["companions"] and facts["budget_vnd"] and not facts["date"]
    options = last(events, "options")["options"]
    assert [option["title"] for option in options] == ["Ăn rồi cà phê", "Cà phê rồi ăn"]
    assert not set(names(options[0])) & set(names(options[1]))
    assert "Cà Phê Ngã Tư" not in names(options[0]) + names(options[1])  # known for its noise
    assert all(option["itinerary"]["total_cost"] < 800_000 for option in options)
    assert {"vi": "Yên tĩnh", "en": "Quiet", "ok": True} in options[0]["checks"]
    assert events[-1] == {"type": "done"}
    run = pool.get(AssistantRun, events[0]["id"])
    assert (run.kind, run.status, run.user_id) == ("plan", "done", None) and run.guest_key and "testclient" not in run.guest_key
    assert [step["type"] for step in run.steps][-1] == "options"
    assert [call["reasoning_effort"] for call in model.calls] == [reader.EFFORT, vetter.EFFORT] and SAID in model.calls[0]["messages"][1]["content"]


@pytest.mark.parametrize("name, sent", [("gemini-3.5-flash-lite", "minimal"), ("gpt-5", "low"), ("gpt-4o-mini", None)])
def test_each_model_gets_an_effort_it_knows(name, sent):
    client = FakeClient([reply(("tra_loi", {"tra_loi": "x"}))])
    llm.Model(client, name).call("", "", [reader.SAY], effort="minimal")
    assert client.calls[0].get("reasoning_effort") == sent


def test_one_lone_cafe_does_not_make_the_dinners_the_same(client, pool, ai):
    ai(reply(("lap_lich", evening())), lambda request: verdict(request, lambda name: name in ("Trà Gốc Me", "Quán Bến Nghé", "Đậu Hũ Lá Sen")))
    first, second = last(ask(client), "options")["options"]
    assert set(names(first)) & set(names(second)) == {"Trà Gốc Me"}


def test_the_same_places_twice_are_one_itinerary(client, pool, ai):
    ai(reply(("lap_lich", evening())), lambda request: verdict(request, lambda name: name in ("Trà Gốc Me", "Quán Bến Nghé")))
    event = last(ask(client), "options")
    assert len(event["options"]) == 1 and "một lịch" in event["notes"][0]["vi"]


def test_the_visitor_is_told_when_the_day_moved(client, pool, ai, monkeypatch):
    today, turn = dt.datetime.now(LOCAL_TZ).replace(hour=23, minute=0), pipeline.Turn
    monkeypatch.setattr(pipeline, "Turn", lambda **sent: turn(**sent, now=today))
    ai(reply(("lap_lich", evening(ngay=today.date().isoformat(), bang_chung=[{"truong": "ngay", "chu": "chiều nay"}]))), keep_all)
    events = ask(client, "chiều nay đi ăn rồi cà phê")
    assert "đã qua" in last(events, "options")["notes"][0]["vi"]
    assert not next(fact for fact in last(events, "understood")["facts"] if fact["field"] == "date")["said"]


def test_struck_out_places_never_appear_and_the_gap_is_named(client, pool, ai):
    pottery = evening(phuong_an=[{"ten": "Gốm", "y": "", "bat_dau": "14:00", "khe": [
        {"vai": ["vui_choi"], "phut": 90, "lam_gi": "Nặn gốm", "tim": ["gốm"]}, {"vai": ["ca_phe"], "phut": 60, "lam_gi": "Cà phê"}, {"vai": ["an_vat"], "phut": 45, "lam_gi": "Ăn chè"}]}])
    no_pottery = lambda request: verdict(request, lambda name: "Gốm" not in name)  # noqa: E731
    ai(reply(("lap_lich", pottery)), no_pottery, no_pottery)
    events = ask(client)
    option = last(events, "options")["options"][0]
    assert not any("Gốm" in name for name in names(option)) and option["missing"] == ["gốm"]
    assert {"vi": "gốm", "en": "gốm", "ok": False} in option["checks"]


def test_a_stop_too_far_from_the_rest_is_looked_for_again(client, pool, ai):
    more = [(f"Cà Phê Hẻm {n}", ["ca_phe"], {"gu:ca_phe": "ke"}, None) for n in range(20)]
    import_bundle(pool, bundle([*PLACES, *more]))
    pool.scalar(select(POI).where(POI.name == "Trà Gốc Me")).latitude += 0.3
    pool.commit()
    only_far = lambda request: verdict(request, lambda name: "Cà Phê" not in name)  # noqa: E731
    ai(reply(("lap_lich", evening(phuong_an=evening()["phuong_an"][:1]))), only_far, keep_all)
    events = ask(client)
    option = last(events, "options")["options"][0]
    assert option["missing"] == [] and any("Cà Phê Hẻm" in name for name in names(option))
    assert [event["status"] for event in events if event.get("id") == "widen"] == ["running", "done"]


def test_a_crowded_provider_gets_a_third_try(client, pool, ai, monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    ai(crowded(), crowded(), reply(("lap_lich", evening())), keep_all)
    assert last(ask(client), "options")["vetted"] is True


def crowded(status=503):
    kind = openai.RateLimitError if status == 429 else openai.InternalServerError
    return kind("busy", response=httpx.Response(status, request=httpx.Request("POST", "https://x")), body=None)


class TwoModels(FakeClient):
    """Each model has its own answers. An answer is an error, a reply, or (event to wait for, reply)."""

    def __init__(self, **answers):
        super().__init__([])
        self.answers = {name: list(given) for name, given in answers.items()}

    def _create(self, **request):
        self.calls.append(request["model"])
        answer = self.answers[request["model"]].pop(0)
        if isinstance(answer, tuple):
            answer[0].wait(5)
            answer = answer[1]
        if isinstance(answer, Exception):
            raise answer
        return answer


HELLO = reply(("tra_loi", {"tra_loi": "từ chính"}))
SPARE = reply(("tra_loi", {"tra_loi": "từ dự phòng"}))


@pytest.mark.parametrize("status", [503, 429])
def test_the_spare_model_steps_in_at_once(monkeypatch, status):
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: pytest.fail("nobody should wait"))
    model = llm.Model(TwoModels(main=[crowded(status)], spare=[SPARE]), "main", "spare")
    assert model.call("", "", [reader.SAY]) == ("tra_loi", {"tra_loi": "từ dự phòng"}) and model.answered == ["spare"]


def test_a_slow_model_races_the_spare_one(monkeypatch):
    monkeypatch.setattr(llm, "HEDGE_S", 0.02)
    late = threading.Event()
    model = llm.Model(TwoModels(main=[(late, HELLO)], spare=[SPARE]), "main", "spare")
    assert model.call("", "", [reader.SAY])[1] == {"tra_loi": "từ dự phòng"}
    late.set()


def test_an_unusable_spare_answer_waits_for_the_first_model(monkeypatch):
    monkeypatch.setattr(llm, "HEDGE_S", 0.02)
    late = threading.Event()
    client = TwoModels(main=[(late, HELLO)] * 2, spare=[reply(content="")])
    model = llm.Model(client, "main", "spare")
    threading.Timer(0.1, late.set).start()
    assert model.call("", "", [reader.SAY])[1] == {"tra_loi": "từ chính"} and client.calls == ["main", "spare", "main"] and model.answered == ["main"]


@pytest.mark.parametrize("spare", [crowded(429), "silent"])
def test_a_request_that_hangs_is_sent_again_when_the_spare_model_is_no_help(monkeypatch, spare):
    monkeypatch.setattr(llm, "HEDGE_S", 0.02)
    late = threading.Event()
    client = TwoModels(main=[(late, SPARE), HELLO], spare=[(late, SPARE) if spare == "silent" else spare])
    model = llm.Model(client, "main", "spare")
    assert model.call("", "", [reader.SAY])[1] == {"tra_loi": "từ chính"} and client.calls == ["main", "spare", "main"]
    late.set()


def test_a_day_without_requests_left_is_not_called_a_minute(monkeypatch):
    error = openai.RateLimitError("Generate content requests per day limit exceeded. Please retry in 13h48m37.3s.", response=crowded(429).response, body=None)
    with pytest.raises(llm.AssistantError) as raised:
        llm.Model(TwoModels(main=[error], spare=[error]), "main", "spare").call("", "", [reader.SAY])
    assert raised.value.code == "ai_busy" and "hôm nay" in raised.value.vi


def test_a_quick_answer_never_calls_the_spare_model():
    client = TwoModels(main=[HELLO], spare=[])
    assert llm.Model(client, "main", "spare").call("", "", [reader.SAY])[1] == {"tra_loi": "từ chính"} and client.calls == ["main"]


@pytest.mark.parametrize("main, spare, code", [(503, 503, "ai_down"), (429, 429, "ai_busy"), (429, 503, "ai_down")])
def test_both_models_failing_is_said(monkeypatch, main, spare, code):
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    client = TwoModels(main=[crowded(main)] * 2, spare=[crowded(spare)] * 2)
    with pytest.raises(llm.AssistantError) as raised:
        llm.Model(client, "main", "spare").call("", "", [reader.SAY])
    assert raised.value.code == code


def test_the_trace_names_the_models_that_answered(client, pool, ai, monkeypatch):
    monkeypatch.setattr("app.core.config.settings.assistant_fallback_model", "gemini-3.1-flash-lite")
    ai(crowded(), reply(("lap_lich", evening())), keep_all)
    assert pool.get(AssistantRun, ask(client)[0]["id"]).model == "gemini-3.1-flash-lite, gemini-3.5-flash-lite"


@pytest.mark.parametrize("areas", [[], ["thuduc"]])  # nothing is there in Thủ Đức, so only the wider search finds places
def test_nothing_left_is_said_plainly(client, pool, ai, areas):
    nothing = lambda request: verdict(request, lambda name: False)  # noqa: E731
    ai(reply(("lap_lich", evening(khu=areas))), nothing, nothing)
    error = last(ask(client), "error")
    assert error["code"] == "no_plan" and "Ăn tối" in error["vi"]
    assert "đổi khu" in error["vi"] and "Kho" not in error["vi"] and "catalog" not in error["en"]  # there were places, so the catalog is not to blame


def test_an_empty_catalog_is_named_as_the_cause(client, pool, ai):
    sing = {"ten": "Hát", "y": "", "bat_dau": "19:00", "khe": [{"vai": ["karaoke"], "phut": 90, "lam_gi": "Hát karaoke"}]}  # nobody here has one
    ai(reply(("lap_lich", evening(phuong_an=[sing]))), keep_all)
    error = last(ask(client), "error")
    assert error["code"] == "no_plan" and "Kho địa điểm chưa có chỗ hợp cho: Hát karaoke" in error["vi"]


def test_a_silent_vetter_is_admitted(client, pool, ai):
    ai(reply(("lap_lich", evening())), openai.APITimeoutError(httpx.Request("POST", "https://x")))
    events = ask(client)
    assert last(events, "options")["vetted"] is False
    assert [event["status"] for event in events if event.get("id") == "vet"] == ["running", "failed"]


@pytest.mark.parametrize("answer, code", [
    (openai.APITimeoutError(httpx.Request("POST", "https://x")), "ai_down"),
    (openai.RateLimitError("quota", response=httpx.Response(429, request=httpx.Request("POST", "https://x")), body=None), "ai_busy"),
])
def test_when_the_ai_fails_the_visitor_is_told(client, pool, ai, answer, code):
    ai(answer)
    events = ask(client)
    assert last(events, "error")["code"] == code and events[-1]["type"] == "done"
    assert pool.get(AssistantRun, events[0]["id"]).status == "failed"


def test_without_a_provider_the_visitor_is_told(client, pool, monkeypatch):
    monkeypatch.setattr("app.services.assistant.llm.chat_client", lambda db: None)
    assert last(ask(client), "error")["code"] == "ai_off"


def test_several_days_make_one_trip_and_one_day_can_be_redone(client, pool, ai):
    ai(reply(("lap_lich", weekend(5))), keep_all, keep_all, keep_all)
    events = ask(client, "đi chơi 5 ngày")
    payload = last(events, "options")
    [trip] = payload["options"]
    assert len(trip["itinerary"]["days"]) == 3 and "3 ngày" in payload["notes"][0]["vi"]
    assert trip["itinerary"]["stay_place_id"] is None and not trip["itinerary"]["conflicts"]
    draft = {"days": trip["itinerary"]["days"], "summary": ""}
    ai(keep_all)
    changed = last(ask(client, "", action="redo_day", day=1, brief=trip["brief"], draft=draft), "itinerary")
    assert names(changed, 0) == names(trip, 0) and names(changed, 2) == names(trip, 2)
    assert not set(names(changed, 1)) & set(names(trip, 1))


def reasons(option, day=0) -> list[str]:
    return [stop["reason"] for stop in option["itinerary"]["days"][day]["stops"]]


def food(pool, places: dict[str, tuple[str, list[str]]]) -> None:
    """Add places given as name: (role, dishes visitors mention)."""
    import_bundle(pool, bundle([*PLACES, *((name, [role], {"gu:an_uong": "ke"}, None) for name, (role, _) in places.items())]))
    for name, (_, dishes) in places.items():
        pool.scalar(select(PlaceInsight).join(POI, POI.id == PlaceInsight.poi_id).where(POI.name == name)).keywords = dishes
    pool.commit()


def lunch(*stops, start="11:00", **over) -> dict:
    """One plan whose stops are (role, what the model wrote)."""
    plan = {"ten": "Ăn", "y": "", "bat_dau": start, "khe": [{"vai": [role], "phut": 45, "lam_gi": what} for role, what in stops]}
    return evening(tien_vnd=None, uu_tien=[], tranh=[], bang_chung=[], di_voi="ban_be", gu=[], phuong_an=[plan], **over)


def test_every_role_has_words_for_a_stop():
    assert set(pipeline._DOING) == ROLES


def test_a_stop_is_described_by_its_place_not_by_the_plan(client, pool, ai):
    food(pool, {"Quán Cô Tư": ("an_trua", ["phá lấu", "khô bò"])})
    ai(reply(("lap_lich", lunch(("an_trua", "Ăn trưa cơm tấm Sài Gòn đặc trưng"), ("ca_phe", "Cà phê vợt")))), lambda request: verdict(request, lambda name: name in ("Quán Cô Tư", "Trà Gốc Me")))
    option = last(ask(client), "options")["options"][0]
    assert names(option) == ["Quán Cô Tư", "Trà Gốc Me"]
    assert reasons(option)[0].startswith("Ăn trưa: phá lấu, khô bò.") and "cơm tấm" not in reasons(option)[0] and "vợt" not in reasons(option)[1]


def test_a_dish_the_model_names_is_served_there(client, pool, ai):
    food(pool, {"Quán Cô Tư": ("an_trua", ["bò kho", "cơm tấm"]), **{f"Bếp Số {n}": ("an_trua", ["phá lấu"]) for n in range(8)}})
    ai(reply(("lap_lich", lunch(("an_trua", "Ăn trưa cơm tấm"), ("ca_phe", "Cà phê")))), keep_all)
    option = last(ask(client), "options")["options"][0]
    assert names(option)[0] == "Quán Cô Tư" and reasons(option)[0].startswith("Ăn trưa: cơm tấm, bò kho")


def test_a_plain_stop_leaves_the_named_dish_to_the_next_one(client, pool, ai):
    food(pool, {f"Phá Lấu Số {n}": ("an_vat", ["phá lấu"]) for n in range(4)})
    ai(reply(("lap_lich", lunch(("an_vat", "Ăn vặt"), ("ca_phe", "Cà phê"), ("an_vat", "Ăn phá lấu"), start="14:00"))),
       lambda request: verdict(request, lambda name: "Phá Lấu" in name or name in ("Chè Bà Tám", "Trà Gốc Me")))
    first, _, second = names(last(ask(client), "options")["options"][0])
    assert first == "Chè Bà Tám" and "Phá Lấu" in second


def test_one_dish_out_of_reach_does_not_cost_the_others(pool):
    food(pool, {"Quán Cô Tư": ("an_trua", ["cơm tấm"]), "Quán Dì Sáu": ("an_vat", ["phá lấu"]), "Kem Ngõ Nhỏ": ("an_vat", ["kem"])})
    brief = from_tool(lunch(("an_trua", "Ăn trưa cơm tấm"), ("an_vat", "Ăn phá lấu"), start="13:00"), "", NOW)
    spots = {spot.name: spot for spot in pool_module.load(pool, [brief.date])}
    spots["Cơm Nhà Vườn"].people = 5000  # far better known than the place that has the dish
    spots["Quán Dì Sáu"].lat += 0.3
    kept = [[spots["Cơm Nhà Vườn"], spots["Quán Cô Tư"]], [spots["Quán Dì Sáu"], spots["Kem Ngõ Nhỏ"]]]
    built = compose.compose(brief.plans[0], kept, brief, brief.date, used=Counter())[0]
    assert [visit.spot.name for visit in built.visits] == ["Quán Cô Tư", "Kem Ngõ Nhỏ"]


def test_a_dish_of_another_day_returns_only_where_nothing_else_is_left(pool):
    food(pool, {"Quán Cô Tư": ("an_trua", ["cơm"]), "Phá Lấu Số 1": ("an_vat", ["phá lấu"]), "Phá Lấu Số 2": ("an_trua", ["phá lấu"])})
    brief = from_tool(lunch(("an_trua", "Ăn trưa"), ("an_vat", "Ăn vặt"), start="13:00"), "", NOW)
    spots = {spot.name: spot for spot in pool_module.load(pool, [brief.date])}
    kept = [[spots["Phá Lấu Số 2"], spots["Quán Cô Tư"]], [spots["Phá Lấu Số 1"]]]
    built = compose.compose(brief.plans[0], kept, brief, brief.date, used=Counter({"phá lấu": 1}))[0]
    assert [visit.spot.name for visit in built.visits] == ["Quán Cô Tư", "Phá Lấu Số 1"]


def test_one_dish_twice_a_day_only_for_the_visitor_who_named_it(pool):
    food(pool, {"Cơm Tấm Cô Tư": ("an_sang", ["cơm tấm"]), "Quán Dì Sáu": ("an_trua", ["cơm tấm"]), "Bếp Cô Út": ("an_trua", ["bún chả"])})
    brief = from_tool(lunch(("an_sang", "Ăn sáng cơm tấm"), ("an_trua", "Ăn trưa cơm tấm"), start="09:00"), "", NOW)
    spots = {spot.name: spot for spot in pool_module.load(pool, [brief.date])}
    kept = [[spots["Cơm Tấm Cô Tư"]], [spots["Quán Dì Sáu"], spots["Bếp Cô Út"]]]

    def lunches() -> str:
        return compose.compose(brief.plans[0], kept, brief, brief.date, used=Counter())[0].visits[1].spot.name

    assert lunches() == "Bếp Cô Út"
    brief.plans[0].slots[1].dish = "cơm tấm"
    assert lunches() == "Quán Dì Sáu"


def test_dim_sum_is_written_two_ways():
    assert pool_module.dishes_in("Ăn sáng dim sum, bún bò") == ["dimsum", "bún bò"] and pool_module.says("tiệm dimsum", "dim sum")


def test_a_dish_does_not_come_back_in_the_same_trip(client, pool, ai):
    food(pool, {f"Phá Lấu Số {n}": ("an_vat", ["phá lấu"]) for n in range(6)} | {"Kem Ngõ Nhỏ": ("an_vat", ["kem"]), "Súp Cua Dì Ba": ("an_vat", ["súp cua"]), "Bánh Flan Cô Út": ("an_vat", ["bánh flan"])})
    day = lunch(("an_vat", "Ăn vặt"), ("ca_phe", "Cà phê"), ("an_vat", "Ăn vặt nữa"), start="14:00")["phuong_an"][0]
    offal = lambda request: verdict(request, lambda name: "Bà Tám" not in name and "Cầu Mống" not in name)  # noqa: E731
    ai(reply(("lap_lich", lunch(so_ngay=2) | {"phuong_an": [day, day | {"ten": "Ngày sau"}]})), offal, offal)
    [trip] = last(ask(client, "đi 2 ngày"), "options")["options"]
    assert sum("Phá Lấu" in name for name in [*names(trip, 0), *names(trip, 1)]) == 1


def test_a_corrected_fact_plans_again_without_reading_again(client, pool, ai):
    ai(reply(("lap_lich", evening())), keep_all)
    brief = last(ask(client), "understood")["brief"]
    model = ai(keep_all)
    events = ask(client, "", action="edit", brief=brief, facts={"travelers": 4})
    assert len(model.calls) == 1 and last(events, "options")["options"][0]["brief"]["travelers"] == 4
    assert last(ask(client, "", action="edit", brief=brief, facts={"end": 60}), "error")["code"] == "bad_fact"


def test_guest_changes_one_stop_in_words(client, pool, ai):
    ai(reply(("lap_lich", evening())), keep_all)
    option = last(ask(client), "options")["options"][0]
    tea = pool.query(TripPlace).filter_by(name="Trà Gốc Me").one()
    ai(reply(("search_places", {"query": "trà", "kind": "cafe"})), reply(("edit_itinerary", {"summary": "Đổi quán cà phê.", "ops": [{"op": "replace_stop", "day": 1, "stop": 2, "place_id": tea.id}]})))
    events = ask(client, "đổi quán cà phê khác", brief=option["brief"], draft={"days": option["itinerary"]["days"], "summary": ""})
    changed = last(events, "itinerary")
    assert names(changed) == [names(option)[0], "Trà Gốc Me"] and changed["changed"] == [[0, 1]]
    assert pool.query(TripRow).count() == 0


@pytest.mark.parametrize("tool, args, kind, text", [
    ("tim_cho", {"vai": ["ca_phe"], "can": ["kk:yen_tinh"]}, "places", "2 chỗ"),
    ("tim_cho", {"vai": ["karaoke"]}, "answer", "chưa có chỗ nào"),
    ("tra_loi", {"tra_loi": "Chào bạn."}, "answer", "Chào bạn."),
    ("hoi_lai", {"cau_hoi": [{"hoi": "Đi lúc nào?", "goi_y": ["Tối nay", "Cuối tuần"]}]}, "ask", None),
])
def test_other_messages_get_what_they_need(client, pool, ai, tool, args, kind, text):
    ai(reply((tool, args)))
    event = last(ask(client), kind)
    assert text is None or text in event["text"]
    assert pool.query(AssistantRun).one().kind == "message"


def test_weather_numbers_come_from_the_forecast(client, pool, ai, monkeypatch):
    row = {"forecast_date": "2026-12-29", "precipitation_probability_pct": 40, "temperature_2m_min_c": 23.4, "temperature_2m_max_c": 32.6}
    monkeypatch.setattr("app.services.trip.forecast.get_daily_forecasts", lambda *a, **k: [row])
    ai(reply(("xem_thoi_tiet", {"ngay": "2026-12-29"})))
    assert last(ask(client, "mai mưa không"), "answer")["text"] == "Thứ Ba 29/12: 23 đến 33 độ, khả năng mưa 40%."


# Saving


def chosen(client, ai):
    ai(reply(("lap_lich", evening())), keep_all)
    option = last(ask(client), "options")["options"][0]
    return option, {"brief": option["brief"], "draft": {"days": option["itinerary"]["days"], "summary": option["idea"]}, "conversation": [{"role": "user", "text": SAID}]}


def test_guest_itinerary_moves_into_the_account_after_signing_in(client, pool, ai):
    option, body = chosen(client, ai)
    assert client.post("/api/assistant/trips", json=body).status_code == 401
    sign_in(client, make_user(pool, "traveler"))
    body["draft"]["days"][0]["stops"][0]["est_cost"] = 1  # prices sent by the browser are ignored
    saved = client.post("/api/assistant/trips", json=body).json()
    assert saved["version"] == 1 and names(saved) == names(option) and saved["itinerary"]["total_cost"] == option["itinerary"]["total_cost"]
    trip = client.get(f"/api/trips/{saved['trip_id']}").json()
    assert trip["trip"]["brief"]["travelers"] == 2 and trip["versions"] == [1]
    assert trip["places"] == saved["places"] and all(place["trust"] for place in trip["places"].values())


def test_saved_trip_keeps_a_version_per_change_and_a_replan_waits_for_the_choice(client, pool, ai):
    sign_in(client, make_user(pool, "traveler"))
    _, body = chosen(client, ai)
    trip_id = client.post("/api/assistant/trips", json=body).json()["trip_id"]
    ai(reply(("edit_itinerary", {"summary": "Ăn sớm hơn.", "ops": [{"op": "retime_stop", "day": 1, "stop": 1, "start_time": "17:30"}]})))
    assert last(ask(client, "ăn lúc 17:30", trip_id=trip_id), "itinerary")["version"] == 2
    ai(reply(("change_trip", {"text": "Đổi thành 4 người nhé?", "changes": {"travelers": 4}})))
    pending = last(ask(client, "đi 4 người", trip_id=trip_id), "confirm_replan")
    ai(reply(("lap_lich", evening(so_nguoi=4, bang_chung=[{"truong": "so_nguoi", "chu": "4 người"}]))), keep_all)
    option = last(ask(client, pending["message"], action="replan", trip_id=trip_id), "options")["options"][1]
    assert client.get(f"/api/trips/{trip_id}").json()["versions"] == [1, 2]
    assert option["brief"]["budget_vnd"] == 800_000  # settled before, not heard again
    body = {"trip_id": trip_id, "brief": option["brief"], "draft": {"days": option["itinerary"]["days"], "summary": ""}}
    assert client.post("/api/assistant/trips", json=body).json()["version"] == 3
    assert client.get(f"/api/trips/{trip_id}").json()["trip"]["travelers"] == 4


def test_trust_labels_survive_a_late_day_and_going_back(client, pool, ai):
    sign_in(client, make_user(pool, "traveler"))
    _, body = chosen(client, ai)
    trip_id = client.post("/api/assistant/trips", json=body).json()["trip_id"]
    offered = client.post(f"/api/trips/{trip_id}/disruptions", json={"version": 1, "kind": "late", "day_index": 0, "stop_index": 0, "minutes": 15}).json()
    applied = client.post(f"/api/trips/{trip_id}/proposals/{offered['proposal_id']}/apply", json={"option": 0}).json()
    restored = client.post(f"/api/trips/{trip_id}/restore/1").json()
    opened = client.get(f"/api/trips/{trip_id}").json()
    assert opened["version"] == 3
    assert all(place["trust"]["vi"] and place["area"] for shown in (applied, restored, opened) for place in shown["places"].values())


def test_other_peoples_trips_do_not_exist(client, pool, ai):
    sign_in(client, make_user(pool, "traveler"))
    _, body = chosen(client, ai)
    trip_id = client.post("/api/assistant/trips", json=body).json()["trip_id"]
    client.cookies.clear()
    assert client.post("/api/assistant/messages", json={"message": "x", "trip_id": trip_id}).status_code == 401
    sign_in(client, make_user(pool, "traveler"))
    assert client.post("/api/assistant/messages", json={"message": "x", "trip_id": trip_id}).status_code == 404
    assert client.post("/api/assistant/trips", json=body | {"trip_id": trip_id}).status_code == 404


def test_an_invented_place_or_role_is_refused(client, pool, ai):
    sign_in(client, make_user(pool, "traveler"))
    _, body = chosen(client, ai)
    body["draft"]["days"][0]["stops"][0]["place_id"] = 999_999
    assert client.post("/api/assistant/trips", json=body).status_code == 422
    body["brief"]["plans"][0]["slots"][0]["roles"] = ["phi_thuyen"]
    assert client.post("/api/assistant/messages", json={"action": "redo_day", "brief": body["brief"], "draft": body["draft"]}).status_code == 422


def test_guest_limit_counts_plannings_only(client, pool, ai, monkeypatch):
    monkeypatch.setattr("app.core.config.settings.assistant_guest_plans_per_day", 1)
    ai(reply(("tra_loi", {"tra_loi": "Chào."})), reply(("lap_lich", evening())), keep_all)
    ask(client, "chào")
    option = last(ask(client), "options")["options"][0]
    model = ai(reply(("answer", {"text": "Quán này yên tĩnh."})))
    assert last(ask(client, "nữa đi"), "error")["code"] == "guest_limit" and not model.calls  # refused before the model is paid
    held = {"brief": option["brief"], "draft": {"days": option["itinerary"]["days"], "summary": ""}}
    assert last(ask(client, "quán này sao", **held), "answer")["text"] == "Quán này yên tĩnh."
    sign_in(client, make_user(pool, "traveler"))
    ai(reply(("lap_lich", evening())), keep_all)
    assert last(ask(client), "options")


def test_only_administrators_read_traces(client, pool, ai):
    ai(reply(("tra_loi", {"tra_loi": "Chào."})))
    run_id = ask(client, "chào")[0]["id"]
    assert client.get("/api/assistant/runs").status_code == 401
    sign_in(client, make_user(pool, "traveler"))
    assert client.get("/api/assistant/runs").status_code == 403
    sign_in(client, make_user(pool, "admin"))
    assert [run["id"] for run in client.get("/api/assistant/runs").json()] == [run_id]
    detail = client.get(f"/api/assistant/runs/{run_id}").json()
    assert detail["message"] == "chào" and detail["steps"][-1]["text"] == "Chào."
    assert Brief.model_fields  # the schema stays importable for the portal types


# Hand-written days


def written(**over) -> dict:
    return {"key": "toi-doi", "title": "Tối hai người", "idea": "Viết tay.", "companions": ["cap_doi"], "interests": ["ca_phe"], "identity": [], "transport": "xe_may",
            "price_level": None, "start_min": 1080, "stops": [{"place": "k_6", "role": "an_toi", "minutes": 70, "at": None, "note": "Ăn ở bến"},
                                                              {"place": "k_8", "role": "ca_phe", "minutes": 60, "at": None, "note": "Ngồi hiên"}]} | over


def import_days(db, *days):
    report = import_itineraries(db, CuratedBundle.model_validate({"format": "saigon-itineraries-v1", "generated_at": "2026-12-28T10:00:00+07:00", "itineraries": days}))
    db.commit()
    return report


def test_a_matching_hand_written_day_comes_first_and_whole(client, pool, ai):
    assert import_days(pool, written(), written(key="thieu", stops=[{"place": "khong_co", "role": "ca_phe", "minutes": 60}] * 2)) == {"imported": 2, "withdrawn": 0, "usable": 1}
    ai(reply(("lap_lich", evening())), keep_all)
    first, second = last(ask(client), "options")["options"]
    assert (first["source"], first["title"], names(first)) == ("curated", "Tối hai người", ["Quán Bến Nghé", "Cà Phê Hiên Vắng"]) and second["source"] == "assistant"
    ai(reply(("lap_lich", evening())), lambda request: verdict(request, lambda name: name != "Quán Bến Nghé"))
    assert {option["source"] for option in last(ask(client), "options")["options"]} == {"assistant"}
    assert import_days(pool)["withdrawn"] == 2


def test_the_notes_of_a_hand_written_day_are_not_what_was_asked_for(client, pool, ai):
    import_days(pool, written())
    nothing = lambda request: verdict(request, lambda name: False)  # noqa: E731
    ai(reply(("lap_lich", evening())), nothing, nothing)
    error = last(ask(client), "error")
    assert error["code"] == "no_plan" and "Ăn tối" in error["vi"] and "Ăn ở bến" not in error["vi"]


def test_a_short_hand_written_day_does_not_stand_in_for_a_whole_one(client, pool, ai):
    import_days(pool, written())
    evening_out = evening()["phuong_an"][0]
    longer = evening_out | {"khe": [*evening_out["khe"], {"vai": ["an_vat", "ca_phe"], "phut": 60, "lam_gi": "x"}, {"vai": ["ca_phe"], "phut": 60, "lam_gi": "y"}]}
    ai(reply(("lap_lich", evening(phuong_an=[longer, longer]))), keep_all)
    assert {option["source"] for option in last(ask(client), "options")["options"]} == {"assistant"}


def test_a_place_comes_with_who_vouches_for_it(client, pool, ai):
    """Approved pages are listed, one that nobody approved is not."""
    now = dt.datetime.now(dt.timezone.utc)
    for poi in pool.scalars(select(POI)).all():
        for uri, status in (("https://example.com/gio", "verified"), ("https://example.com/cho-duyet", "pending"), ("tay:ghi-chep", "verified")):
            pool.add(Evidence(source_uri=uri, source_type="official", source_label="Trang của quán", target_type="poi", target_id=poi.id, target_revision=poi.data_revision,
                              fields_covered=["name"], verification_status=status, observed_at=now, verified_at=now,
                              expires_at=now + dt.timedelta(days=30)))
    pool.commit()
    ai(reply(("lap_lich", evening())), keep_all)
    places = last(ask(client), "options")["options"][0]["places"]
    insights = {row.poi_id: row for row in pool.scalars(select(PlaceInsight))}
    for place in places.values():
        details, insight = place["details"], insights[place["poi_id"]]
        assert (details["people"], details["month"], details["position"]) == (insight.people_count, insight.latest_month, insight.position)
        assert [(page["url"], page["label"]) for page in details["sources"]] == [("https://example.com/gio", "Trang của quán")]


def test_a_place_comes_with_its_photos_and_what_visitors_say(client, pool, ai):
    photo = {"url": "https://photos.example.com/a=w800", "source_url": "https://example.com/pho", "credit": "Nguyễn A", "license": None}
    listed = PhotoBundle.model_validate({"format": "saigon-photos-v1", "places": [{"key": f"k_{n}", "photos": [photo]} for n in range(20)] + [{"key": "la", "photos": [photo]}]})
    assert import_photos(pool, listed) == {"changed": 20, "with_photos": 20, "unknown": 1}
    for insight in pool.scalars(select(PlaceInsight)):
        insight.tips = ["Nên đến sớm."]
    pool.commit()
    ai(reply(("lap_lich", evening())), keep_all)
    places = last(ask(client), "options")["options"][0]["places"]
    assert places
    for place in places.values():
        assert place["photo_url"] == photo["url"] and place["details"]["photos"] == [photo] and place["details"]["tips"] == ["Nên đến sớm."]
    assert import_photos(pool, PhotoBundle(format="saigon-photos-v1", places=[]))["with_photos"] == 0


def test_an_introduction_stands_in_for_stories_and_names_its_page(client, pool, ai):
    page = {"url": "https://vi.wikipedia.org/wiki/A", "label": "Wikipedia", "seen_on": "2026-12-29"}
    listed = ReferenceBundle.model_validate({"format": "saigon-references-v1", "places": [{"key": f"k_{n}", "about": "Xây năm 1880.", "links": [page]} for n in range(20)]})
    assert import_references(pool, listed) == {"changed": 20, "with_links": 20, "unknown": 0}
    told = pool.scalars(select(PlaceInsight).order_by(PlaceInsight.source_key)).all()
    for insight in told:
        insight.summary = None
    pool.commit()
    ai(reply(("lap_lich", evening())), keep_all)
    for place in last(ask(client), "options")["options"][0]["places"].values():
        assert (place["description"], place["details"]["about"], place["details"]["links"]) == ("Xây năm 1880.", "Xây năm 1880.", [page])
    assert import_references(pool, ReferenceBundle(format="saigon-references-v1", places=[]))["with_links"] == 0


@pytest.mark.parametrize("url", ["http://example.com/a.jpg", "javascript:alert(1)", "https://user@example.com/a.jpg", "/images/places/../../x.jpg"])
def test_a_photo_needs_a_safe_link(url):
    with pytest.raises(ValidationError):
        Photo(url=url, source_url="https://example.com/", credit="A")
