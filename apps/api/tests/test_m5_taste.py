"""Suggested visiting hours, the gap between main meals, and planning by the visitor's taste and pace."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.models.entities import POI
from app.models.insight_entities import PlaceInsight
from app.schemas.m5_planner import GeoPoint, SlotLock, StructuredTripRequest, TripTaste
from app.services.m5.candidates import generate_m5_candidates
from app.services.m5.cost import StopPricing
from app.services.m5 import optimizer, verifier
from app.services.m5.optimizer import build_estimated_matrix, optimize_top5_from_candidates, optimize_top5_from_db
from app.services.m5.scoring import compute_utility
from app.services.m5.simulator import (
    DESTINATION_NODE_ID, ORIGIN_NODE_ID, CandidateNode, DictTravelMatrix, TimeInterval, simulate_sequence,
)
from app.services.m5.taste import pace_stops, pick_by_taste, suggested_windows, taste_fits, taste_reasons
from app.services.place_insights import DIET_NOTE, LABELS
from tests.conftest import add_evidence, add_slot
from tests.test_place_insights import _poi, community_poi, m5_request  # noqa: F401  (fixture)

SOLVERS = ("beam", "greedy", "exhaustive")
GAP = timedelta(hours=3)


def _at(hhmm: str) -> datetime:
    return datetime.fromisoformat(f"2030-10-01T{hhmm}:00+07:00")


def _node(name: str, *windows: tuple[str, str], meal: bool = False, minutes: int = 45) -> CandidateNode:
    return CandidateNode(
        node_id=name, stop_kind="FREE_VISIT", poi_id=name, poi_name=name, category="food",
        latitude=10.775, longitude=106.7, service_duration_sec=minutes * 60,
        pricing=StopPricing(is_free_verified=True), hours_known=False, is_main_meal=meal,
        opening_intervals=tuple(TimeInterval(_at(a), _at(b)) for a, b in windows),
    )


def _request(start: str, end: str, **overrides) -> StructuredTripRequest:
    point = GeoPoint(latitude=10.775, longitude=106.7)
    return StructuredTripRequest(**{
        "origin": point, "destination": point, "start_at": _at(start), "end_at": _at(end), "group_size": 2,
        "budget_vnd": 600_000, "verify_final_routes": False, **overrides,
    })


def _matrix(nodes: list[CandidateNode], slow=()) -> DictTravelMatrix:
    ids = [ORIGIN_NODE_ID, DESTINATION_NODE_ID, *(n.node_id for n in nodes)]
    edges = {(a, b): 0 for a in ids for b in ids if a != b}
    edges.update({pair: 1800 for pair in slow})
    return DictTravelMatrix(edges)


def _solve(nodes: list[CandidateNode], start: str, end: str, mode: str, slow=(), **overrides):
    request = _request(start, end, solver_mode=mode, **overrides)
    return optimize_top5_from_candidates(request, nodes, _matrix(nodes, slow), allow_unknown_hours=True)


def _meal_gaps(plan, meals: set[str]) -> list[timedelta]:
    stops = [s for s in plan.stops if s.poi_id in meals]
    return [b.service_start_at - a.departure_at for a, b in zip(stops, stops[1:])]


def test_suggested_windows():
    assert suggested_windows(["an_trua", "an_toi"], {}) == [(10.5, 14), (17, 21.5)]
    assert suggested_windows(["bar"], {"khung:chieu": "suy"}) == [(18, 24)]      # nhãn suy không mở thêm
    assert suggested_windows([], {}) == [(8, 21)]
    assert suggested_windows(["an_trua"], {"khung:chieu": "ke"}) == [(10.5, 17)]  # merged
    assert suggested_windows(["bar"], {"khung:sang": "ke"}) == [(7, 11), (18, 24)]
    assert suggested_windows(["homestay"], {}) == [(8, 21)]


def test_suggested_hours_never_look_like_opening_hours(db_session, community_poi):
    node = generate_m5_candidates(db_session, m5_request(community_poi))[0][0]
    day = _at("00:00")
    assert node.opening_intervals == (TimeInterval(day + timedelta(hours=7), day + timedelta(hours=17)),)
    assert node.hours_known is False and node.is_main_meal is False
    stops = [s for p in optimize_top5_from_db(db_session, m5_request(community_poi)).plans for s in p.stops]
    assert stops and all(s.hours_known is False for s in stops)


def test_suggested_hours_end_at_midnight(db_session, community_poi):
    db_session.query(PlaceInsight).one().roles = ["bar"]
    db_session.commit()
    node = generate_m5_candidates(db_session, m5_request(community_poi))[0][0]
    assert node.opening_intervals[0].end_at == _at("00:00") + timedelta(days=1)


@pytest.mark.parametrize("roles, active, expected", [
    (["an_toi"], True, True), (["an_vat"], True, False), (["an_toi"], False, True), (["tam_linh"], False, True),
])
def test_main_meal_comes_from_stories_or_the_food_category(db_session, community_poi, roles, active, expected):
    insight = db_session.query(PlaceInsight).one()
    insight.roles, insight.active = roles, active  # no active story: category food
    db_session.commit()
    assert generate_m5_candidates(db_session, m5_request(community_poi))[0][0].is_main_meal is expected


def test_known_hours_stay_hard(db_session, community_poi):
    community_poi.structured_hours = {"days": {"tue": [{"open": "09:00", "close": "11:00"}]}}
    db_session.commit()
    request = m5_request(community_poi).model_copy(update={"start_at": _at("13:00"), "end_at": _at("18:00")})
    assert generate_m5_candidates(db_session, request)[0][0].hours_known is True
    assert optimize_top5_from_db(db_session, request).plans == []


@pytest.mark.parametrize("mode", SOLVERS)
def test_main_meals_are_three_hours_apart(mode):
    windows = (("10:30", "14:00"), ("17:00", "21:30"))
    nodes = [_node("A", *windows, meal=True), _node("B", *windows, meal=True), _node("C", ("08:00", "21:00"))]
    short = _solve(nodes, "11:00", "15:00", mode)
    assert short.plans and all(sum(s.poi_id in {"A", "B"} for s in p.stops) <= 1 for p in short.plans)

    # both are asked for: one lunch, one dinner (ranking alone would skip the long wait)
    long = _solve(nodes, "11:00", "21:00", mode, must_visit_poi_ids=["A", "B"])
    gaps = [g for p in long.plans for g in _meal_gaps(p, {"A", "B"})]
    assert gaps and all(g >= GAP for g in gaps)


@pytest.mark.parametrize("mode", SOLVERS)
def test_mandatory_meals_too_close_say_why(mode):
    nodes = [_node(n, ("08:00", "21:00"), meal=True) for n in "AB"]
    result = _solve(nodes, "11:00", "15:00", mode, must_visit_poi_ids=["A", "B"])
    assert result.plans == [] and "MEAL_TOO_SOON" in result.infeasibility_reasons


def test_beam_keeps_the_order_whose_earlier_meal_allows_dinner():
    nodes = [
        _node("A", ("08:00", "21:00"), meal=True, minutes=30),
        _node("B", ("08:00", "21:00"), minutes=90),
        _node("C", ("13:30", "14:00"), minutes=30),
        _node("D", ("15:00", "15:45"), meal=True),
    ]
    # B first travels less, so it outscores A first, but its lunch ends too late for D.
    result = _solve(
        nodes, "11:00", "18:00", "beam", slow=[(ORIGIN_NODE_ID, "A")], min_stops=4, max_stops=4,
        must_visit_poi_ids=["A", "B", "C", "D"],
    )
    assert [[s.poi_id for s in p.stops] for p in result.plans] == [["A", "B", "C", "D"]]


@pytest.mark.parametrize("mode", SOLVERS)
def test_two_required_meals_wait_for_each_other(mode):
    nodes = [_node(n, ("08:00", "21:00"), meal=True) for n in "AB"]
    result = _solve(nodes, "11:00", "21:00", mode, must_visit_poi_ids=["A", "B"])
    assert result.plans
    for plan in result.plans:
        assert all(g >= GAP for g in _meal_gaps(plan, {"A", "B"}))
        assert plan.stops[1].wait_sec > 0 and plan.total_wait_sec == plan.stops[1].wait_sec


@pytest.mark.parametrize("mode", SOLVERS)
def test_an_optional_meal_is_never_waited_for(mode):
    nodes = [_node(n, ("08:00", "21:00"), meal=True) for n in "AB"]
    both_optional = _solve(nodes, "11:00", "21:00", mode)
    assert both_optional.plans
    assert all(len(p.stops) == 1 and p.total_wait_sec == 0 for p in both_optional.plans)

    one_required = _solve(nodes, "11:00", "21:00", mode, must_visit_poi_ids=["A"])
    assert one_required.plans
    assert all(s.wait_sec == 0 for p in one_required.plans for s in p.stops if s.poi_id == "B")


@pytest.mark.parametrize("mode", SOLVERS)
def test_required_meal_whose_window_closes_before_the_gap_ends_says_why(mode):
    nodes = [_node("A", ("11:00", "12:00"), meal=True), _node("B", ("08:00", "14:00"), meal=True)]
    result = _solve(nodes, "11:00", "21:00", mode, must_visit_poi_ids=["A", "B"])
    assert result.plans == [] and "MEAL_TOO_SOON" in result.infeasibility_reasons


def test_required_experience_waits_too():
    nodes = [_node("A", ("08:00", "21:00"), meal=True),
             replace(_node("B", ("08:00", "21:00"), meal=True), experience_id="exp-b")]
    result = _solve(nodes, "11:00", "21:00", "beam", must_visit_poi_ids=["A"], must_visit_experience_ids=["exp-b"])
    assert result.plans and all(g >= GAP for p in result.plans for g in _meal_gaps(p, {"A", "B"}))


@pytest.mark.parametrize("mode", SOLVERS)
def test_an_optional_meal_never_makes_a_required_one_wait(mode):
    nodes = [_node(n, ("08:00", "21:00"), meal=True) for n in "AB"]
    result = _solve(nodes, "11:00", "21:00", mode, must_visit_poi_ids=["A"])
    assert result.plans
    for plan in result.plans:
        assert "A" in [s.poi_id for s in plan.stops] and plan.total_wait_sec == 0


def _night_request(poi, **overrides) -> StructuredTripRequest:
    return m5_request(poi).model_copy(update={"start_at": _at("21:00"), "end_at": _at("23:00"), **overrides})


def test_required_place_with_unknown_hours_is_not_refused_by_a_guess(db_session):
    poi = _poi(db_session, "Quán chưa rõ giờ", "community")  # no story, so no roles: suggested 8-21
    request = _night_request(poi, must_visit_poi_ids=[poi.id])
    stops = [s for p in optimize_top5_from_db(db_session, request).plans for s in p.stops]
    assert stops and all(s.poi_id == poi.id and s.hours_known is False for s in stops)


def test_required_place_keeps_its_suggested_window_when_it_fits(db_session):
    poi = _poi(db_session, "Quán chưa rõ giờ", "community")
    request = m5_request(poi).model_copy(update={"must_visit_poi_ids": [poi.id]})
    day = _at("00:00")
    assert generate_m5_candidates(db_session, request)[0][0].opening_intervals == (
        TimeInterval(day + timedelta(hours=8), day + timedelta(hours=21)),
    )


def test_missing_a_guessed_window_is_not_an_opening_hours_conflict(db_session):
    poi = _poi(db_session, "Quán chưa rõ giờ", "community")
    result = optimize_top5_from_db(db_session, _night_request(poi))
    assert result.plans == []
    assert "SUGGESTED_HOURS_CONFLICT" in result.infeasibility_reasons
    assert "OPENING_HOURS_CONFLICT" not in result.infeasibility_reasons


def test_required_place_with_known_hours_stays_refused(db_session):
    poi = _poi(db_session, "Quán có giờ", "community")
    poi.structured_hours = {"days": {"tue": [{"open": "09:00", "close": "11:00"}]}}
    db_session.commit()
    result = optimize_top5_from_db(db_session, _night_request(poi, must_visit_poi_ids=[poi.id]))
    assert result.plans == [] and "OPENING_HOURS_CONFLICT" in result.infeasibility_reasons


@pytest.mark.parametrize("mode", SOLVERS)
def test_a_locked_slot_meal_lets_the_next_required_meal_wait(mode):
    booked = replace(
        _node("A", meal=True), stop_kind="BOOKED_SLOT", experience_id="exp-a", slot_id="slot-a",
        slot_start_at=_at("11:00"), slot_end_at=_at("11:45"),
    )
    result = _solve(
        [booked, _node("B", ("08:00", "21:00"), meal=True)], "11:00", "21:00", mode,
        locked_slots=[SlotLock(slot_id="slot-a")], must_visit_poi_ids=["B"],
    )
    assert result.plans and all(_meal_gaps(p, {"A", "B"}) == [GAP] for p in result.plans)


def test_beam_keeps_the_order_whose_last_meal_was_required():
    meal_times = (("11:00", "11:30"), ("15:00", "15:30"))
    nodes = [
        _node("A", *meal_times, meal=True, minutes=30),
        _node("B", *meal_times, meal=True, minutes=30),
        _node("D", ("16:00", "16:30"), minutes=30),
        _node("C", ("16:30", "21:00"), meal=True),
    ]
    # Both orders leave their second meal at 15:30. A then B travels less, but only B then A lets C wait.
    result = _solve(
        nodes, "10:00", "21:00", "beam", slow=[("B", "A")], min_stops=4, max_stops=4,
        must_visit_poi_ids=["A", "C", "D"],
    )
    assert [[s.poi_id for s in p.stops] for p in result.plans] == [["B", "A", "D", "C"]]


def _place(category: str = "food", **values) -> POI:
    return POI(**{"id": "p", "name": "Quán thử", "category": category, "tags": [], **values})


def _told(**labels: str) -> PlaceInsight:
    """Labels written as ai__cap_doi="ke"."""
    return PlaceInsight(poi_id="p", roles=[], labels={key.replace("__", ":"): source for key, source in labels.items()})


def _fit(insight: PlaceInsight | None, poi: POI | None = None, **taste) -> float:
    taste = {"likes": ["ca_phe"], **taste}
    return taste_fits(poi or _place(), insight, TripTaste(**taste), 0.65)[taste["likes"][0] if taste["likes"] else "general"]


def test_told_label_beats_inferred_and_missing_label_is_neutral():
    assert _fit(_told(gu__ca_phe="ke")) == 0.9
    assert _fit(_told(gu__ca_phe="suy")) == 0.7
    unlabelled = _told(gu__ca_phe="ke")
    assert _fit(unlabelled, companions="cap_doi") == _fit(unlabelled)
    assert _fit(None, companions="cap_doi", identity="o_lau", vibe=["yen_tinh"], avoid=["on"]) == _fit(None)


@pytest.mark.parametrize("quality", [0.0, 0.65, 1.0])
def test_a_label_never_ranks_a_place_below_the_same_place_without_it(quality):
    def fit(category: str, source: str | None) -> float:
        insight = _told(gu__ca_phe=source) if source else None
        return taste_fits(_place(category), insight, TripTaste(likes=["ca_phe"]), quality)["ca_phe"]

    assert fit("cafe", "ke") > fit("cafe", "suy") >= fit("cafe", None) > 0.7
    assert (fit("food", "ke"), fit("food", "suy"), fit("food", None)) == (0.9, 0.7, 0.0)


def test_interest_without_a_label_falls_back_to_the_kind_of_place():
    assert _fit(None, _place("cafe")) > 0.8 and _fit(None, _place("food")) == 0
    for like, category in {
        "an_uong": "an-uong", "nhau": "giai-tri", "the_thao": "giai-tri", "tam_linh": "culture",
        "thien_nhien": "nature", "chup_anh": "tham-quan", "mua_sam": "shopping", "handicraft": "handicraft",
    }.items():
        assert _fit(None, _place(category), likes=[like]) > 0.8, like


@pytest.mark.parametrize("tag, liked", [
    ("tourism:museum", {"lich_su"}), ("historic:ruins", {"lich_su"}), ("tourism:gallery", {"nghe_thuat"}),
    ("tourism:artwork", {"nghe_thuat"}), ("amenity:theatre", {"nghe_thuat"}), ("amenity:place_of_worship", {"tam_linh"}),
    ("amenity:marketplace", {"mua_sam"}), ("shop:mall", {"mua_sam"}), ("shop:books", {"mua_sam"}), ("source:osm", set()),
])
def test_tags_say_what_a_place_to_see_is(tag, liked):
    place = _place("tham-quan", tags=[tag])
    likes = ["lich_su", "nghe_thuat", "tam_linh", "mua_sam", "chup_anh", "thien_nhien", "an_uong"]
    fits = taste_fits(place, None, TripTaste(likes=likes), 0.65)
    assert {like for like, fit in fits.items() if fit} == liked | {"chup_anh"}
    assert {fits[like] for like in liked} <= {fits["chup_anh"]}  # as strong as a matching category
    for like in liked:
        reason = taste_reasons(place, None, TripTaste(likes=[like]))[0][0]
        assert reason.source == "catalog" and reason.vi in ("Gần với gu của bạn: văn hoá", "Gần với gu của bạn: mua sắm")


def test_other_answers_add_once_per_field_and_stay_within_one():
    place = _told(gu__ca_phe="suy", ai__cap_doi="ke", la__o_lau="suy", kk__yen_tinh="ke", kk__dong_vui="ke")
    assert _fit(place, companions="cap_doi") == 0.8
    assert _fit(place, identity="o_lau") == 0.75
    assert _fit(place, vibe=["yen_tinh", "dong_vui"]) == 0.8
    assert _fit(_told(gu__ca_phe="ke", ai__cap_doi="ke", kk__yen_tinh="ke"), companions="cap_doi", vibe=["yen_tinh"]) == 1.0
    assert _fit(None, likes=[], companions="cap_doi") == 0.65  # no interest picked: "general"


def test_only_interests_make_a_place_relevant():
    couples = _told(ai__cap_doi="ke")
    assert _fit(couples, _place("food"), companions="cap_doi") == 0
    assert _fit(couples, _place("cafe"), companions="cap_doi") > _fit(couples, _place("cafe"))


def test_first_timers_are_sent_to_landmarks():
    landmark, insight = _place("culture", is_landmark=True), _told(gu__ca_phe="suy")
    assert _fit(insight, landmark, identity="lan_dau") == 0.8
    assert _fit(insight, landmark, identity="o_lau") == 0.7
    reasons, _ = taste_reasons(landmark, None, TripTaste(identity="lan_dau"))
    assert [(r.code, r.source) for r in reasons] == [("landmark", "catalog")]


def test_avoided_label_lowers_the_fit_and_becomes_the_caution():
    noisy = _told(gu__ca_phe="ke", ngai__on="ke", ngai__xep_hang="suy")
    assert _fit(noisy, avoid=["on"]) == 0.7
    assert _fit(noisy, avoid=["xep_hang", "on"]) == 0.6
    assert taste_reasons(_place(), noisy, TripTaste(avoid=["on"]))[1].code == "ngai:on"
    assert taste_reasons(_place(), noisy, TripTaste(avoid=["xep_hang", "on"]))[1].code == "ngai:on"  # told first
    assert taste_reasons(_place(), noisy, TripTaste(likes=["ca_phe"]))[1] is None  # nobody asked to avoid it


def test_reasons_come_from_real_labels():
    insight = _told(gu__ca_phe="suy", kk__yen_tinh="ke", ai__cap_doi="ke")
    taste = TripTaste(companions="cap_doi", vibe=["yen_tinh"], likes=["ca_phe"])
    reasons, caution = taste_reasons(_place(), insight, taste)
    assert [r.vi for r in reasons] == ["Người kể hay đi cặp đôi", "Người kể thấy không gian yên tĩnh"]
    assert [r.source for r in reasons] == ["ke", "ke"] and caution is None
    assert taste_reasons(_place(), None, taste) == ([], None)


def test_catalog_reason_names_the_kind_of_place_not_the_interest():
    # A cinema is entertainment; nothing says people drink there.
    reasons, _ = taste_reasons(_place("giai-tri"), None, TripTaste(likes=["nhau", "bar_nhac"]))
    assert [(r.source, r.vi) for r in reasons] == [("catalog", "Gần với gu của bạn: giải trí")]


def test_inferred_reason_is_not_worded_as_a_visitor_claim():
    ids = {group: [code.split(":")[1] for code in LABELS if code.startswith(f"{group}:")] for group in ("ai", "gu", "la", "kk", "ngai")}
    inferred = PlaceInsight(poi_id="p", roles=[], labels=dict.fromkeys(LABELS, "suy"))
    tastes = [TripTaste(companions=x) for x in ids["ai"]] + [TripTaste(identity=x) for x in ids["la"]]
    tastes += [TripTaste(likes=[x]) for x in [*ids["gu"], "handicraft", "relaxation"]]
    tastes += [TripTaste(vibe=[x]) for x in ids["kk"]] + [TripTaste(avoid=[x]) for x in ids["ngai"]]
    said = []
    for insight in (inferred, None):
        for category in ("cafe", "an-uong", "giai-tri", "tham-quan", "culture", "nature", "shopping", "handicraft", "relaxation"):
            for taste in tastes:
                reasons, caution = taste_reasons(_place(category, is_landmark=True), insight, taste)
                said += [*reasons, *([caution] if caution else [])]
    assert {r.source for r in said} == {"suy", "catalog"}
    assert not any("kể" in r.vi or "visitor" in r.en.lower() for r in said)


def _story(db_session, name: str, roles: list[str], labels: dict[str, str]) -> POI:
    poi = _poi(db_session, name, "community")
    db_session.add(PlaceInsight(
        poi_id=poi.id, source_key=f"test:{poi.id}", area="thu", roles=roles, labels=labels, summary="Ngon.",
        tips=[], cautions=[], people_count=1, latest_month="2026-11", position={},
        generated_at=datetime.now(timezone.utc), active=True, created_poi=True,
    ))
    db_session.commit()
    return poi


def _codes(notices) -> set[str]:
    return {n.code for n in notices}


def test_vegetarian_is_hard_for_meals(db_session):
    green = _story(db_session, "Quán có món chay", ["an_trua"], {"an:chay": "ke"})
    unknown = _story(db_session, "Quán chưa rõ món chay", ["an_trua"], {})
    cafe = _story(db_session, "Quán nước", ["ca_phe"], {})
    request = m5_request(green).model_copy(update={"taste": TripTaste(vegetarian=True)})
    response = optimize_top5_from_db(db_session, request)
    notes = {s.poi_id: s.diet_note for p in response.plans for s in p.stops}
    assert notes == {green.id: DIET_NOTE, cafe.id: None}
    assert [d.reason_code for d in response.candidate_diagnostics if d.poi_id == unknown.id] == ["VEGETARIAN_UNKNOWN"]

    # Chosen by the visitor: it stays, with the same note.
    request = request.model_copy(update={"must_visit_poi_ids": [unknown.id]})
    stops = [s for p in optimize_top5_from_db(db_session, request).plans for s in p.stops if s.poi_id == unknown.id]
    assert stops and all(s.diet_note == DIET_NOTE for s in stops)


def test_booked_experience_at_an_unlabelled_restaurant_follows_the_vegetarian_rule(db_session, sample_experience):
    craft, sample_experience.poi = sample_experience.poi, _story(db_session, "Quán chưa rõ món chay", ["an_trua"], {})
    sample_experience.verification_status = "verified"
    add_evidence(db_session, sample_experience)
    slot = add_slot(db_session, sample_experience, start="2030-10-01T04:00:00+00:00")
    request = m5_request(sample_experience.poi).model_copy(update={"excluded_poi_ids": [craft.id]})
    assert [n.slot_id for n in generate_m5_candidates(db_session, request)[0]] == [slot.id]

    vegetarian = request.model_copy(update={"taste": TripTaste(vegetarian=True)})
    nodes, diagnostics, _ = generate_m5_candidates(db_session, vegetarian)
    assert nodes == [] and {d.reason_code for d in diagnostics} == {"EXCLUDED_BY_USER", "VEGETARIAN_UNKNOWN"}

    locked = vegetarian.model_copy(update={"locked_slots": [SlotLock(slot_id=slot.id)]})
    plans = optimize_top5_from_db(db_session, locked).plans
    assert plans and all([(s.slot_id, s.diet_note) for s in p.stops] == [(slot.id, DIET_NOTE)] for p in plans)


def test_too_few_vegetarian_places_is_said_out_loud(db_session):
    poi = _story(db_session, "Quán có món chay", ["an_trua"], {"an:chay": "ke"})
    vegetarian = m5_request(poi).model_copy(update={"taste": TripTaste(vegetarian=True)})
    response = optimize_top5_from_db(db_session, vegetarian)
    assert "NOT_ENOUGH_VEGETARIAN" in {n.code for n in response.notices}
    # Said even when nothing at all can be planned.
    nothing = optimize_top5_from_db(db_session, vegetarian.model_copy(update={"excluded_poi_ids": [poi.id]}))
    assert nothing.plans == [] and _codes(nothing.notices) == {"NOT_ENOUGH_VEGETARIAN"}

    between_meals = vegetarian.model_copy(update={"start_at": _at("14:00"), "end_at": _at("17:00")})
    assert "NOT_ENOUGH_VEGETARIAN" not in _codes(optimize_top5_from_db(db_session, between_meals).notices)
    assert "NOT_ENOUGH_VEGETARIAN" not in _codes(optimize_top5_from_db(db_session, m5_request(poi)).notices)
    _story(db_session, "Quán chay thứ hai", ["an_toi"], {"an:chay": "ke"})
    assert "NOT_ENOUGH_VEGETARIAN" not in _codes(optimize_top5_from_db(db_session, vegetarian).notices)


def test_no_taste_keeps_the_old_formula(db_session, community_poi):
    request = m5_request(community_poi)
    results = []
    for taste in (None, TripTaste(), TripTaste(pace="day")):
        plan = optimize_top5_from_db(db_session, request.model_copy(update={"taste": taste})).plans[0]
        results.append(plan.utility)
        assert plan.stops[0].taste_reasons == [] and plan.stops[0].taste_caution is None
    assert results[0] == results[1] == results[2]
    # v1: 0.55 fit + 0.20 travel + 0.15 budget + 0.10 wait; the unknown price costs nothing there
    assert results[0].formula_version == "m5-utility-v1"
    assert (results[0].fit_score, results[0].budget_efficiency) == (0.65, 1.0)

    liked = request.model_copy(update={"taste": TripTaste(likes=["ca_phe"])})
    assert optimize_top5_from_db(db_session, liked).plans[0].utility.formula_version == "m5-utility-v2"


def test_interests_from_the_older_field_still_count_beside_a_taste(db_session, community_poi):
    request = m5_request(community_poi).model_copy(update={
        "intent_weights": {"food": 1.0}, "taste": TripTaste(companions="mot_minh"),
    })
    node = generate_m5_candidates(db_session, request)[0][0]
    assert list(node.group_fits) == ["food"] and node.group_fits["food"] > 0.9  # kind of place, plus "ai:mot_minh"
    assert [r.code for r in node.taste_reasons] == ["ai:mot_minh"]
    likes = request.model_copy(update={"taste": TripTaste(likes=["ca_phe", "lich_su", "ca_phe"])})
    assert likes.normalized_intent_weights() == {"ca_phe": 0.5, "lich_su": 0.5}


def _utility(nodes, **overrides):
    request = _request("08:00", "18:00", **overrides)
    sim = simulate_sequence(nodes, request, _matrix(nodes), allow_unknown_price=True, allow_unknown_hours=True)
    assert sim.feasible
    return compute_utility(nodes, sim, request), sim


def test_taste_formula_counts_every_stop():
    nodes = [replace(_node(name, ("08:00", "21:00")), group_fits={"ca_phe": fit}) for name, fit in (("A", 0.9), ("B", 0.5))]
    taste = TripTaste(likes=["ca_phe"])
    assert _utility(nodes, taste=taste)[0].fit_score == pytest.approx(0.6 * 0.9 + 0.4 * 0.7)
    assert _utility(nodes, intent_weights={"ca_phe": 1.0})[0].fit_score == pytest.approx(0.9)


def test_indoor_preference_improves_fit_without_excluding_outdoors():
    park = replace(_node("park", ("08:00", "21:00")), group_fits={"general": 0.7}, is_indoor=False)
    gallery = replace(park, is_indoor=True)
    regular, _ = _utility([park], intent_weights={"general": 1.0})
    rainy, _ = _utility([park], intent_weights={"general": 1.0}, prefer_indoor=True)
    covered, _ = _utility([gallery], intent_weights={"general": 1.0}, prefer_indoor=True)
    assert regular.fit_score == rainy.fit_score < covered.fit_score


def test_unknown_price_never_scores_as_cheaper():
    known, unknown = (
        replace(_node(name, ("08:00", "21:00")), group_fits={"ca_phe": 0.9}, pricing=pricing)
        for name, pricing in (("A", StopPricing(price_per_person_vnd=100_000)), ("B", StopPricing(None, basis="unknown")))
    )
    taste = TripTaste(likes=["ca_phe"])
    utility, sim = _utility([unknown], taste=taste)
    assert utility.budget_efficiency == pytest.approx(1 - 300_000 / 600_000) and sim.total_cost_vnd == 0
    assert utility.total_utility < _utility([known], taste=taste)[0].total_utility
    assert _utility([unknown], intent_weights={"ca_phe": 1.0})[0].budget_efficiency == 1.0  # v1 unchanged
    assert _utility([unknown], taste=taste, budget_vnd=100_000)[0].budget_efficiency == 0.0  # still feasible


def test_narrow_beam_keeps_the_places_that_fit_better():
    # Once A is in, every pair covers the interest equally: only the fit of every stop tells F and G from the rest.
    nodes = [
        replace(_node(name, ("08:00", "21:00")), group_fits={"ca_phe": fit})
        for name, fit in (("A", 0.9), ("B", 0.1), ("C", 0.1), ("D", 0.1), ("E", 0.1), ("F", 0.8), ("G", 0.85))
    ]
    taste = TripTaste(likes=["ca_phe"], pace="day")  # 5 hours: at least 3 stops
    result = _solve(nodes, "08:00", "13:00", "beam", beam_width=4, taste=taste)
    assert {s.poi_id for s in result.plans[0].stops} == {"A", "F", "G"}


@pytest.mark.parametrize("taste", [
    {"likes": ["khong_co"]}, {"companions": "ca_phe"}, {"identity": ""}, {"vibe": ["on"]}, {"avoid": ["yen_tinh"]}, {"pace": "nhanh"},
    {"likes": ["ca_phe"] * 15}, {"vibe": ["yen_tinh"] * 3}, {"avoid": ["on"] * 7},
])
def test_unknown_taste_code_is_rejected(client, community_poi, taste):
    body = m5_request(community_poi).model_dump(mode="json")
    assert client.post("/api/itineraries/top5", json=body | {"taste": taste}).status_code == 422
    with pytest.raises(ValidationError):
        TripTaste(**taste)


def test_every_code_can_be_picked_and_repeats_are_dropped():
    codes = {group: [c.split(":")[1] for c in LABELS if c.startswith(f"{group}:")] for group in ("gu", "kk", "ngai")}
    everything = {"likes": [*codes["gu"], "handicraft", "relaxation"], "vibe": codes["kk"], "avoid": codes["ngai"]}
    assert TripTaste(**everything).model_dump(include=set(everything)) == everything
    taste = TripTaste(likes=["ca_phe", "lich_su", "ca_phe"], vibe=["yen_tinh"] * 2, avoid=["on", "on"])
    assert (taste.likes, taste.vibe, taste.avoid) == (["ca_phe", "lich_su"], ["yen_tinh"], ["on"])


def test_reasons_reach_the_api(client, community_poi):
    body = m5_request(community_poi).model_dump(mode="json")
    response = client.post("/api/itineraries/top5", json=body | {"taste": {"companions": "mot_minh"}}).json()
    stop = response["plans"][0]["stops"][0]
    assert stop["taste_reasons"][0]["vi"] == "Người kể hay đi một mình" and stop["taste_caution"] is None
    # One place for a 7 hour trip, and the mock provider only estimates.
    assert [n["code"] for n in response["notices"]] == ["FEWER_STOPS_THAN_PACE", "TRAVEL_TIME_ESTIMATED"]


def _liking(name: str, **fits: float) -> CandidateNode:
    return replace(_node(name, ("08:00", "21:00")), group_fits=fits)


def test_one_taste_cannot_take_every_seat():
    cafes = [_liking(f"cafe-{i:02}", ca_phe=0.9, lich_su=0.0) for i in range(30)]
    history = [_liking(f"history-{i}", ca_phe=0.0, lich_su=0.5 + i / 100) for i in range(5)]
    picked = pick_by_taste(cafes + history, ["ca_phe", "lich_su"], 24)
    assert len(picked) == len({n.node_id for n in picked}) == 24
    assert {n.node_id for n in history} <= {n.node_id for n in picked}
    assert [n.node_id for n in picked[:4]] == ["cafe-00", "history-4", "cafe-01", "history-3"]


def test_a_place_no_taste_wants_only_takes_a_seat_left_over():
    nodes = [_liking("other", ca_phe=0.0), _liking("weak", ca_phe=0.1), _liking("best", ca_phe=0.9)]
    assert [n.node_id for n in pick_by_taste(nodes, ["ca_phe"], 2)] == ["best", "weak"]
    assert [n.node_id for n in pick_by_taste(nodes, ["ca_phe", "lich_su"], 24)] == ["best", "weak", "other"]


def test_required_places_do_not_use_up_the_seats(db_session):
    places = [_poi(db_session, f"Quán {i}", "community") for i in range(4)]
    request = m5_request(places[0]).model_copy(update={"must_visit_poi_ids": [places[0].id, places[1].id]})
    nodes = generate_m5_candidates(db_session, request, max_candidates=1)[0]
    assert len(nodes) == 3 and {places[0].id, places[1].id} <= {n.poi_id for n in nodes}


@pytest.mark.parametrize("pace, hours, expected", [("thong_tha", 5, 1), ("vua", 5, 2), ("day", 5, 3), ("day", 14, 6), ("vua", 1, 1)])
def test_pace_sets_the_minimum(pace, hours, expected):
    assert pace_stops(pace, hours, 0)[0] == expected


def test_pace_never_drops_required_places():
    assert pace_stops("thong_tha", 5, 4)[1] >= 4
    assert pace_stops("thong_tha", 5, 0) == (1, 2) and pace_stops("day", 14, 0) == (6, 6)
    nodes = [_liking(name, ca_phe=0.9) for name in "ABCD"]
    result = _solve(nodes, "08:00", "13:00", "beam", taste=TripTaste(pace="thong_tha"), must_visit_poi_ids=list("ABCD"))
    assert result.plans and all(len(p.stops) == 4 for p in result.plans)


@pytest.mark.parametrize("mode", SOLVERS)
def test_every_solver_keeps_the_minimum(mode):
    nodes = [_liking(name, ca_phe=fit) for name, fit in zip("ABCD", (0.9, 0.2, 0.2, 0.2))]
    result = _solve(nodes, "08:00", "18:00", mode, min_stops=3, max_stops=4)
    assert result.plans and all(len(p.stops) >= 3 for p in result.plans)

    # Without a taste nobody asked for a pace: the traveler's own minimum is never lowered.
    too_few = _solve(nodes[:2], "08:00", "18:00", mode, min_stops=3, max_stops=4)
    assert too_few.plans == [] and too_few.notices == []


@pytest.mark.parametrize("mode", SOLVERS)
def test_pace_overrides_the_stop_limits(mode):
    nodes = [_liking(name, ca_phe=0.9) for name in "ABCDE"]
    result = _solve(nodes, "08:00", "13:00", mode, taste=TripTaste(pace="day"), min_stops=1, max_stops=1)
    assert result.plans and all(3 <= len(p.stops) <= 4 for p in result.plans)
    assert result.notices == []


def test_pace_relaxes_and_says_so(db_session, community_poi):
    request = m5_request(community_poi).model_copy(update={"taste": TripTaste(pace="day")})
    response = optimize_top5_from_db(db_session, request)
    assert response.plans and "FEWER_STOPS_THAN_PACE" in _codes(response.notices)
    assert all(len(p.stops) == 1 for p in response.plans)
    assert "FEWER_STOPS_THAN_PACE" not in _codes(optimize_top5_from_db(db_session, m5_request(community_poi)).notices)


def test_all_relaxing_runs_share_one_time_budget(monkeypatch):
    given = []

    def slow_solver(candidates, request, matrix, **_):
        given.append((request.min_stops, request.time_budget_ms))
        clock[0] += request.time_budget_ms / 1000  # uses everything it was given
        return SimpleNamespace(scored_plans=[], search_status="search_limit_reached", infeasibility_reasons=["NO_FEASIBLE_PLAN"])

    clock = [0.0]
    monkeypatch.setattr(optimizer, "time", SimpleNamespace(perf_counter=lambda: clock[0]))
    monkeypatch.setattr(optimizer, "beam_search_solve", slow_solver)
    result = _solve([_liking("A", ca_phe=0.9)], "08:00", "18:00", "beam", taste=TripTaste(pace="day"), time_budget_ms=1000)
    assert [minimum for minimum, _ in given] == [6, 5, 4, 3, 2, 1]
    assert sum(budget for _, budget in given) <= 1000 and given[-1][1] > 0
    assert result.plans == [] and result.search_status == "search_limit_reached"


def _spread_out(db_session, count: int) -> list[POI]:
    """Places far enough apart that no two legs join the same pair of points."""
    places = [_poi(db_session, f"Quán {i:02}", "community") for i in range(count)]
    for i, poi in enumerate(places):
        poi.category = "sightseeing"  # not a meal, so nothing has to wait
        poi.latitude, poi.longitude = 10.765 + (i % 5) * 0.004, 106.69 + (i // 5) * 0.004
    db_session.commit()
    return places


def _routes(monkeypatch, answer=None) -> list[tuple]:
    """Stand in for the routing service. `answer(n, origin, destination)` may raise or change the n-th route."""
    asked = []

    def resolve(request, _db):
        asked.append(tuple((p.latitude, p.longitude) for p in (request.origin, request.destination)))
        route = {"status": "ok", "duration_sec": 600, "distance_m": 2000, "geometry": None, "network_version": "road-1",
                 "is_realtime": False, "reason_code": None}
        return SimpleNamespace(route=SimpleNamespace(**route | ((answer and answer(len(asked), *asked[-1])) or {})))

    monkeypatch.setattr(verifier, "resolve_detailed_route", resolve)
    return asked


def test_estimated_matrix_is_local_and_marked():
    nodes = [_liking("A", ca_phe=0.9), replace(_liking("B", ca_phe=0.9), latitude=10.795)]
    matrix = build_estimated_matrix(_request("08:00", "12:00"), nodes)
    edge = matrix.get_edge("A", "B", _at("08:00"))
    assert 2800 < edge.distance_m < 3000  # 2.2 km in a straight line, times 1.3
    assert edge.is_estimated and edge.status == "fallback_haversine" and edge.duration_sec > 0
    ids = [ORIGIN_NODE_ID, DESTINATION_NODE_ID, "A", "B"]
    assert all(matrix.get_edge(a, b, _at("08:00")).duration_sec is not None for a in ids for b in ids)


def test_comparing_candidates_makes_no_routing_call(db_session, monkeypatch):
    places, asked = _spread_out(db_session, 24), _routes(monkeypatch)
    request = m5_request(places[0]).model_copy(update={"taste": TripTaste(pace="day"), "verify_final_routes": False})
    response = optimize_top5_from_db(db_session, request)
    assert response.evaluated_candidates_count == 24 and len(response.plans) == 5
    assert asked == [] and "TRAVEL_TIME_ESTIMATED" in _codes(response.notices)
    assert all(leg.is_estimated for p in response.plans for leg in p.legs)

    response = optimize_top5_from_db(db_session, request.model_copy(update={"verify_final_routes": True}))
    assert len(response.plans) == 5 and 0 < len(asked) <= verifier.MAX_ROUTE_CALLS == 30
    assert len(set(asked)) == len(asked)  # a pair two plans share is asked once


def test_routing_failure_still_returns_plans(db_session, monkeypatch):
    def fail(n, *_):
        if n >= 3:
            raise RuntimeError("down")

    places, asked = _spread_out(db_session, 8), _routes(monkeypatch, fail)
    request = m5_request(places[0]).model_copy(update={"taste": TripTaste(pace="vua")})  # 7 hours: 3 stops, 4 legs
    response = optimize_top5_from_db(db_session, request)
    assert response.plans and not any(p.route_verified for p in response.plans)
    assert "TRAVEL_TIME_ESTIMATED" in _codes(response.notices)
    assert [n.vi for n in response.notices if n.code == "TRAVEL_TIME_ESTIMATED"] == ["Thời gian đi là ước tính"]
    assert len(asked) == 3  # not asked again once it failed
    legs = [leg for p in response.plans for leg in p.legs]
    assert {(leg.status, leg.is_estimated) for leg in legs if leg.network_version != "road-1"} == {("fallback_haversine", True)}


@pytest.mark.parametrize("reason, calls", [("ROUTING_PROVIDER_ERROR", 1), ("ENTRANCE_UNAVAILABLE", 2)])
def test_a_route_the_service_could_not_answer_is_estimated(db_session, monkeypatch, reason, calls):
    place = _spread_out(db_session, 3)[2]
    asked = _routes(monkeypatch, lambda *_: {"status": "unavailable", "reason_code": reason, "duration_sec": None})
    request = m5_request(place).model_copy(update={
        "must_visit_poi_ids": [place.id], "max_stops": 1,
        "origin": GeoPoint(latitude=10.78, longitude=106.7), "destination": GeoPoint(latitude=10.785, longitude=106.7),
    })
    response = optimize_top5_from_db(db_session, request)
    assert len(response.plans) == 1 and not response.plans[0].route_verified
    assert len(asked) == calls  # one bad entrance says nothing about the other legs


def test_routing_limits_leave_the_rest_estimated(db_session, monkeypatch):
    places, asked = _spread_out(db_session, 24), _routes(monkeypatch)
    request = m5_request(places[0]).model_copy(update={"taste": TripTaste(pace="day")})
    monkeypatch.setattr(verifier, "MAX_ROUTE_CALLS", 6)
    plans = optimize_top5_from_db(db_session, request).plans
    assert len(asked) == 6 and plans[0].route_verified and not plans[-1].route_verified

    asked.clear()
    monkeypatch.setattr(verifier, "ROUTE_BUDGET_SEC", 0.0)
    response = optimize_top5_from_db(db_session, request)
    assert asked == [] and response.plans and "TRAVEL_TIME_ESTIMATED" in _codes(response.notices)


def test_all_routes_answered_needs_no_notice(db_session, monkeypatch):
    places = _spread_out(db_session, 3)
    _routes(monkeypatch)
    response = optimize_top5_from_db(db_session, m5_request(places[0]).model_copy(update={"max_stops": 1}))
    assert response.plans and all(p.route_verified for p in response.plans) and response.notices == []


def test_a_place_no_road_reaches_is_still_dropped(db_session, monkeypatch):
    places = _spread_out(db_session, 6)
    island = (places[5].latitude, places[5].longitude)
    _routes(monkeypatch, lambda _n, a, b: {"status": "unreachable", "duration_sec": None} if island in (a, b) else None)
    request = m5_request(places[0]).model_copy(update={"max_stops": 1})
    plans = optimize_top5_from_db(db_session, request).plans
    assert plans and places[5].id not in {s.poi_id for p in plans for s in p.stops}
    required = optimize_top5_from_db(db_session, request.model_copy(update={"must_visit_poi_ids": [places[5].id]}))
    assert required.plans == [] and required.infeasibility_reasons == ["ROUTE_UNREACHABLE"]
    assert "còn 0 phương án" in required.fewer_than_five_reason


def test_pace_relaxes_when_real_roads_are_too_slow(db_session, monkeypatch):
    places = _spread_out(db_session, 4)
    _routes(monkeypatch, lambda *_: {"duration_sec": 5400})
    request = m5_request(places[0]).model_copy(update={"taste": TripTaste(pace="day")})  # 7 hours: 4 stops need 5 legs
    response = optimize_top5_from_db(db_session, request)
    assert response.plans and all(p.route_verified and len(p.stops) < 4 for p in response.plans)
    assert "FEWER_STOPS_THAN_PACE" in _codes(response.notices)


def test_strengths_follow_the_verified_times(db_session, monkeypatch):
    places = _spread_out(db_session, 6)
    start = (places[0].latitude, places[0].longitude)
    slow = {}
    # The nearest place by distance turns out to be the slowest one by road.
    _routes(monkeypatch, lambda _n, a, b: {"duration_sec": slow.setdefault(b if a == start else a, 3000 - 400 * len(slow))})
    plans = optimize_top5_from_db(db_session, m5_request(places[0]).model_copy(update={"max_stops": 1})).plans
    assert len(plans) > 1 and len({p.total_travel_sec for p in plans}) > 1
    shortest = min(p.total_travel_sec for p in plans)
    for plan in plans:
        assert any("Thời gian di chuyển ngắn nhất" in s for s in plan.strengths) == (plan.total_travel_sec == shortest)
        assert any("Di chuyển nhiều hơn" in t for t in plan.trade_offs) == (plan.total_travel_sec - shortest >= 120)


def test_backfilled_plan_is_described_too():
    nodes = [replace(_liking(name, general=0.9), latitude=10.775 + i / 100) for i, name in enumerate("AB")]
    request = _request("08:00", "18:00", max_stops=1, verify_final_routes=True)
    matrix = _matrix(nodes)
    solved = optimizer.beam_search_solve(nodes, request, matrix, allow_unknown_hours=True).scored_plans
    first = optimize_top5_from_candidates(request, nodes[:1], matrix, allow_unknown_hours=True, data_version="v7").plans
    routes = verifier.FinalRouteLookup(None, request, nodes, matrix)
    routes.failed = True
    plans, reasons = verifier.verify_finalist_routes(
        routes, first, {c.canonical_signature: c for c in solved}, [c for c in solved if c.nodes[0].node_id == "B"],
        request, allow_unknown_hours=True,
    )
    assert reasons == [] and [p.stops[0].poi_id for p in plans] == ["A", "B"] and [p.rank for p in plans] == [1, 2]
    assert plans[1].strengths and plans[1].confidence_level == "medium" and plans[1].data_version == "v7"
    assert all(leg.is_estimated and leg.status != "ok" for p in plans for leg in p.legs)


@pytest.mark.parametrize("verify", [False, True])
def test_plan_with_an_unknown_price_is_never_called_cheapest(db_session, monkeypatch, verify):
    places = _spread_out(db_session, 4)
    _routes(monkeypatch)
    for poi in places[:2]:
        poi.ticket_info = "Miễn phí"
    db_session.commit()
    request = m5_request(places[0]).model_copy(update={"max_stops": 1, "quality_delta": 1.0, "verify_final_routes": verify})
    plans = optimize_top5_from_db(db_session, request).plans
    assert {bool(p.unknown_price_count) for p in plans} == {True, False}
    assert not any("Tiết kiệm" in s for p in plans if p.unknown_price_count for s in p.strengths)
    assert any("Tiết kiệm" in s for p in plans if not p.unknown_price_count for s in p.strengths)


def test_too_many_interest_weights_are_rejected(client, community_poi):
    body = m5_request(community_poi).model_dump(mode="json")
    weights = {f"k{i}": 1.0 for i in range(21)}
    assert client.post("/api/itineraries/top5", json=body | {"intent_weights": weights}).status_code == 422
    del weights["k20"]
    assert client.post("/api/itineraries/top5", json=body | {"intent_weights": weights}).status_code == 200


def test_final_roads_change_rank_and_backfill_only_admissible_plans(db_session, monkeypatch):
    nodes = [replace(_liking(name, general=0.9), latitude=10.78 + i / 100) for i, name in enumerate("ABCDEF")]
    request = _request("08:00", "18:00", max_stops=1, verify_final_routes=True)
    # Tied estimates. On the road A loses, F (first reserve) ties the new best B.
    minutes = {node.latitude: duration for node, duration in zip(nodes, (30, 5, 10, 15, 20, 5), strict=True)}
    _routes(monkeypatch, lambda _n, a, b: {"duration_sec": 60 * minutes[max(a[0], b[0])]})
    response = optimize_top5_from_candidates(request, nodes, _matrix(nodes), db=db_session, allow_unknown_hours=True)
    assert [p.stops[0].poi_id for p in response.plans] == ["B", "F"]
    assert [p.rank for p in response.plans] == [1, 2]
    assert response.fewer_than_five_reason and "2 phương án" in response.fewer_than_five_reason
    best = response.plans[0]
    assert best.mmr_score == best.utility.total_utility and best.total_travel_sec == 600
    assert response.selection_event["selectedPlanId"] == best.plan_id


def test_final_roads_apply_quality_band_to_reserves(db_session, monkeypatch):
    nodes = [replace(_liking(name, general=0.9), latitude=10.78 + i / 100) for i, name in enumerate("ABCDE")]
    request = _request("08:00", "18:00", max_stops=1, quality_delta=0, verify_final_routes=True)
    matrix = _matrix(nodes, slow=[(ORIGIN_NODE_ID, node.node_id) for node in nodes[1:]])
    _routes(monkeypatch)
    options = dict(db=db_session, allow_unknown_hours=True, use_pareto=False, use_mmr=False)
    tied = optimize_top5_from_candidates(request, nodes, matrix, **options)
    assert len(tied.plans) == 5 and tied.fewer_than_five_reason is None
    assert all(p.mmr_score is None for p in tied.plans[1:])
    _routes(monkeypatch, lambda _n, a, b: {"duration_sec": 1800} if nodes[0].latitude not in (a[0], b[0]) else None)
    result = optimize_top5_from_candidates(request, nodes, matrix, **options)
    assert len(result.plans) == 1 and result.plans[0].stops[0].poi_id == "A"


def test_request_for_lunch_and_exhibition_uses_hours_and_specific_tags(db_session):
    cafe = _poi(db_session, "Nhà hàng", "community")
    gallery = _poi(db_session, "Phòng tranh", "community")
    theatre = _poi(db_session, "Sân khấu", "community")
    gallery.category, gallery.tags = "tham-quan", ["tourism:gallery"]
    theatre.category, theatre.tags = "giai-tri", ["amenity:theatre"]
    cafe.structured_hours = {"days": {"tue": [{"open": "08:00", "close": "13:00"}]}}
    db_session.commit()
    request = _request(
        "09:00", "12:00", taste=TripTaste(likes=["an_uong", "nghe_thuat"]),
        activity_roles=["an_trua", "trien_lam"],
    )
    nodes = {node.poi_id: node for node in generate_m5_candidates(db_session, request)[0]}
    assert nodes[cafe.id].opening_intervals == (TimeInterval(_at("10:30"), _at("13:00")),)
    assert nodes[gallery.id].group_fits["nghe_thuat"] > nodes[theatre.id].group_fits["nghe_thuat"] == 0
    plans = optimize_top5_from_db(db_session, request).plans
    assert plans and [stop.poi_id for stop in plans[0].stops] == [gallery.id, cafe.id]
    assert plans[0].stops[-1].service_start_at >= _at("10:30")
    assert not any(n.code.startswith("ACTIVITY_MISSING_") and "#1" in n.vi for n in optimize_top5_from_db(db_session, request).notices)
    cafe.structured_hours = {"days": {"tue": [{"open": "08:00", "close": "10:00"}]}}
    db_session.commit()
    assert cafe.id not in {node.poi_id for node in generate_m5_candidates(db_session, request)[0]}


def test_cost_comparison_uses_the_cheapest_visible_plan():
    nodes = [
        replace(_liking(name, general=fit), pricing=StopPricing(price_per_person_vnd=price))
        for name, fit, price in [("A", 1.0, 158_000), ("B", 0.95, 110_000), ("C", 0.1, 10_000)]
    ]
    result = _solve(nodes, "09:00", "12:00", "exhaustive", max_stops=1, intent_weights={"general": 1.0})
    by_cost = {plan.total_cost_vnd: plan for plan in result.plans}
    assert set(by_cost) == {316_000, 220_000}
    assert any("96,000 ₫" in item for item in by_cost[316_000].trade_offs)
    assert any("Tiết kiệm" in item for item in by_cost[220_000].strengths)
