"""Suggested visiting hours when opening hours are unknown, and the gap between main meals."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from app.models.insight_entities import PlaceInsight
from app.schemas.m5_planner import GeoPoint, SlotLock, StructuredTripRequest
from app.services.m5.candidates import generate_m5_candidates
from app.services.m5.cost import StopPricing
from app.services.m5.optimizer import optimize_top5_from_candidates, optimize_top5_from_db
from app.services.m5.simulator import (
    DESTINATION_NODE_ID, ORIGIN_NODE_ID, CandidateNode, DictTravelMatrix, TimeInterval,
)
from app.services.m5.taste import suggested_windows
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


def _solve(nodes: list[CandidateNode], start: str, end: str, mode: str, slow=(), **overrides):
    point = GeoPoint(latitude=10.775, longitude=106.7)
    request = StructuredTripRequest(
        origin=point, destination=point, start_at=_at(start), end_at=_at(end), group_size=2,
        budget_vnd=600_000, solver_mode=mode, verify_final_routes=False, **overrides,
    )
    ids = [ORIGIN_NODE_ID, DESTINATION_NODE_ID, *(n.node_id for n in nodes)]
    edges = {(a, b): 0 for a in ids for b in ids if a != b}
    edges.update({pair: 1800 for pair in slow})
    return optimize_top5_from_candidates(request, nodes, DictTravelMatrix(edges), allow_unknown_hours=True)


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
