"""M5-05..M5-15, M5-25, M5-26: Page-7 exact verification, variants, simulator & scoring unit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.schemas.m5_planner import GeoPoint, SlotLock, StructuredTripRequest
from app.services.m5.cost import StopPricing, check_budget_feasibility, compute_stop_cost
from app.services.m5.inventory import SlotInventoryState
from app.services.m5.optimizer import optimize_top5_from_candidates
from app.services.m5.page7_fixture import build_page7_fixture
from app.services.m5.scoring import compute_coverage_fit, compute_utility
from app.services.m5.simulator import (
    DESTINATION_NODE_ID,
    ORIGIN_NODE_ID,
    CandidateNode,
    DictTravelMatrix,
    TimeInterval,
    TravelEdge,
    simulate_sequence,
)

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _plan_code(plan) -> str:
    return "-".join(s.poi_id for s in plan.stops)


def test_m5_25_page7_exact_top5_order_and_utilities_beam_and_exhaustive():
    for mode in ("beam", "exhaustive"):
        req, cands, mat = build_page7_fixture(solver_mode=mode)
        res = optimize_top5_from_candidates(req, cands, mat)
        assert res.returned_count == 5
        assert res.feasible_pool_count == 9
        assert res.pareto_front_count == 9
        assert res.dominated_filtered_count == 0

        codes = [_plan_code(p) for p in res.plans]
        utilities = [round(p.utility.total_utility, 4) for p in res.plans]
        assert codes == ["A-W-Z", "B-W-X", "C-W-Y", "A-W-X", "A-W-Y"], f"mode={mode} got {codes}"
        assert utilities == [0.8154, 0.8051, 0.7957, 0.8145, 0.8141], f"mode={mode} got {utilities}"

        # Mandatory W must be excluded from Jaccard penalty -> B-W-X & C-W-Y have max_jaccard == 0.0
        assert res.plans[1].max_jaccard_to_prior == 0.0
        assert res.plans[2].max_jaccard_to_prior == 0.0
        assert round(res.plans[3].max_jaccard_to_prior, 4) == round(1 / 3, 4)
        for plan in res.plans:
            assert plan.is_booking_confirmed is False
            assert "preview" in plan.preview_disclaimer.lower() or "chưa giữ chỗ" in plan.preview_disclaimer.lower()


def test_m5_26_page7_buffer_5min_eliminates_all_3_z_plans():
    req, cands, mat = build_page7_fixture(buffer_min=5, solver_mode="exhaustive")
    res = optimize_top5_from_candidates(req, cands, mat)
    assert res.feasible_pool_count == 6
    assert all("Z" not in _plan_code(p) for p in res.plans)
    assert res.returned_count == 5


def test_m5_26_page7_w_one_seat_makes_all_9_infeasible_without_dropping_must():
    req, cands, mat = build_page7_fixture(w_seats=1, solver_mode="exhaustive")
    res = optimize_top5_from_candidates(req, cands, mat)
    assert res.returned_count == 0
    assert res.search_status == "complete_proven_infeasible"
    assert "SLOT_CAPACITY_INSUFFICIENT" in res.infeasibility_reasons


def test_m5_26_page7_unreachable_w_and_tight_deadline():
    req_u, cands_u, mat_u = build_page7_fixture(unreachable_nodes={"W"}, solver_mode="exhaustive")
    res_u = optimize_top5_from_candidates(req_u, cands_u, mat_u)
    assert res_u.returned_count == 0
    assert "ROUTE_UNREACHABLE" in res_u.infeasibility_reasons

    req_d, cands_d, mat_d = build_page7_fixture(end_hour=11, end_minute=0, solver_mode="exhaustive")
    res_d = optimize_top5_from_candidates(req_d, cands_d, mat_d)
    assert res_d.returned_count == 0
    assert "DEADLINE_EXCEEDED" in res_d.infeasibility_reasons


def test_m5_05_strict_slot_arrival_10_01_fails_10_00_and_lunch_break_waits():
    start = datetime(2030, 12, 20, 9, 45, tzinfo=VN_TZ)
    end = datetime(2030, 12, 20, 15, 0, tzinfo=VN_TZ)
    req = StructuredTripRequest(
        origin=GeoPoint(latitude=10.77, longitude=106.70),
        destination=GeoPoint(latitude=10.77, longitude=106.70),
        start_at=start,
        end_at=end,
        group_size=2,
        budget_vnd=500_000,
        intent_weights={"culture": 1.0},
        verify_final_routes=False,
    )
    # Arriving at 09:45 + 16 min = 10:01 for strict 10:00 slot -> MUST FAIL
    slot_node = CandidateNode(
        node_id="S1",
        stop_kind="BOOKED_SLOT",
        poi_id="P1",
        poi_name="Museum Slot",
        category="culture",
        latitude=10.77,
        longitude=106.70,
        service_duration_sec=3600,
        pricing=StopPricing(price_per_person_vnd=50_000),
        group_fits={"culture": 0.9},
        experience_id="E1",
        slot_id="SL1",
        slot_start_at=datetime(2030, 12, 20, 10, 0, tzinfo=VN_TZ),
        slot_end_at=datetime(2030, 12, 20, 11, 0, tzinfo=VN_TZ),
    )
    mat_late = DictTravelMatrix({(ORIGIN_NODE_ID, "S1"): 16 * 60, ("S1", DESTINATION_NODE_ID): 10 * 60})
    sim_late = simulate_sequence([slot_node], req, mat_late)
    assert not sim_late.feasible
    assert "SLOT_ARRIVAL_LATE" in sim_late.reason_codes

    # Lunch break test: open 08:00-11:30 and 13:00-17:00; arrive at 11:10 for 60m visit -> cannot finish before 11:30,
    # so must wait until 13:00 and depart 14:00 (wait = 110m)!
    lunch_node = CandidateNode(
        node_id="L1",
        stop_kind="FREE_VISIT",
        poi_id="PL1",
        poi_name="Bảo tàng nghỉ trưa",
        category="culture",
        latitude=10.77,
        longitude=106.70,
        service_duration_sec=60 * 60,
        pricing=StopPricing(price_per_person_vnd=0, is_free_verified=True),
        group_fits={"culture": 0.9},
        opening_intervals=(
            TimeInterval(datetime(2030, 12, 20, 8, 0, tzinfo=VN_TZ), datetime(2030, 12, 20, 11, 30, tzinfo=VN_TZ)),
            TimeInterval(datetime(2030, 12, 20, 13, 0, tzinfo=VN_TZ), datetime(2030, 12, 20, 17, 0, tzinfo=VN_TZ)),
        ),
    )
    req_lunch = req.model_copy(update={"start_at": datetime(2030, 12, 20, 11, 0, tzinfo=VN_TZ)})
    mat_lunch = DictTravelMatrix({(ORIGIN_NODE_ID, "L1"): 10 * 60, ("L1", DESTINATION_NODE_ID): 10 * 60})
    sim_lunch = simulate_sequence([lunch_node], req_lunch, mat_lunch)
    assert sim_lunch.feasible
    assert sim_lunch.stops[0].service_start_at == datetime(2030, 12, 20, 13, 0, tzinfo=VN_TZ)
    assert sim_lunch.stops[0].wait_sec == 110 * 60


def test_m5_06_and_m5_13_zero_budget_renormalization_and_unknown_price_guard():
    # Unknown price must NEVER be treated as 0 VND
    unk_eval = compute_stop_cost(StopPricing(price_per_person_vnd=None, is_free_verified=False), group_size=2)
    assert unk_eval.is_unknown is True
    ok, reason = check_budget_feasibility(0, unk_eval, budget_vnd=0)
    assert not ok and reason == "PRICE_UNKNOWN"

    # Price range uses upper bound under hard budget
    range_eval = compute_stop_cost(
        StopPricing(price_per_person_vnd=50_000, price_max_per_person_vnd=90_000), group_size=2, strict_budget=True
    )
    assert range_eval.cost_vnd == 180_000 and range_eval.used_upper_bound is True

    # B == 0 drops budget term and renormalizes weights (0.55/0.85, 0.20/0.85, 0.10/0.85)
    start = datetime(2030, 12, 20, 9, 0, tzinfo=VN_TZ)
    end = datetime(2030, 12, 20, 12, 0, tzinfo=VN_TZ)
    req_zero = StructuredTripRequest(
        origin=GeoPoint(latitude=10.77, longitude=106.70),
        destination=GeoPoint(latitude=10.77, longitude=106.70),
        start_at=start,
        end_at=end,
        group_size=2,
        budget_vnd=0,
        intent_weights={"culture": 1.0},
        verify_final_routes=False,
    )
    free_node = CandidateNode(
        node_id="F1",
        stop_kind="FREE_VISIT",
        poi_id="PF1",
        poi_name="Bưu điện Trung tâm",
        category="culture",
        latitude=10.77,
        longitude=106.70,
        service_duration_sec=40 * 60,
        pricing=StopPricing(price_per_person_vnd=0, is_free_verified=True),
        group_fits={"culture": 1.0},
        opening_intervals=(TimeInterval(start, end),),
    )
    paid_node = CandidateNode(
        node_id="P1",
        stop_kind="FREE_VISIT",
        poi_id="PP1",
        poi_name="Paid Cafe",
        category="culture",
        latitude=10.77,
        longitude=106.70,
        service_duration_sec=30 * 60,
        pricing=StopPricing(price_per_person_vnd=50_000),
        group_fits={"culture": 1.0},
        opening_intervals=(TimeInterval(start, end),),
    )
    closed_node = CandidateNode(
        node_id="C_CLOSED",
        stop_kind="FREE_VISIT",
        poi_id="PC1",
        poi_name="Closed Museum",
        category="culture",
        latitude=10.77,
        longitude=106.70,
        service_duration_sec=30 * 60,
        pricing=StopPricing(price_per_person_vnd=0, is_free_verified=True),
        group_fits={"culture": 1.0},
        opening_intervals=(),
        hours_known=True,
    )
    outdoor_node = CandidateNode(
        node_id="O_RAIN",
        stop_kind="FREE_VISIT",
        poi_id="PO1",
        poi_name="Outdoor Park",
        category="culture",
        latitude=10.77,
        longitude=106.70,
        service_duration_sec=30 * 60,
        pricing=StopPricing(price_per_person_vnd=0, is_free_verified=True),
        group_fits={"culture": 1.0},
        opening_intervals=(TimeInterval(start, end),),
        is_indoor=False,
    )
    mat = DictTravelMatrix(
        {
            (ORIGIN_NODE_ID, "F1"): 9 * 60,
            ("F1", DESTINATION_NODE_ID): 9 * 60,
            (ORIGIN_NODE_ID, "P1"): 5 * 60,
            ("P1", DESTINATION_NODE_ID): 5 * 60,
            (ORIGIN_NODE_ID, "C_CLOSED"): 5 * 60,
            ("C_CLOSED", DESTINATION_NODE_ID): 5 * 60,
            (ORIGIN_NODE_ID, "O_RAIN"): 5 * 60,
            ("O_RAIN", DESTINATION_NODE_ID): 5 * 60,
        }
    )
    req_zero_rain = req_zero.model_copy(update={"indoor_only_if_rain": True})
    res = optimize_top5_from_candidates(req_zero_rain, [free_node, paid_node, closed_node, outdoor_node], mat)
    assert res.returned_count == 1
    assert res.plans[0].stops[0].poi_id == "PF1"
    u = res.plans[0].utility
    assert u.budget_efficiency is None
    assert "budget" not in u.weights_used
    assert pytest.approx(sum(u.weights_used.values()), abs=1e-4) == 1.0
    # Expected U = (0.55/0.85)*1.0 + (0.20/0.85)*(1 - 18/180) + (0.10/0.85)*1.0 = (0.55 + 0.18 + 0.10)/0.85 = 0.83/0.85
    assert pytest.approx(u.total_utility, abs=1e-4) == 0.83 / 0.85


def test_m5_12_submodular_coverage_avoids_double_counting():
    n1 = CandidateNode("n1", "FREE_VISIT", "p1", "Food 1", "food", 10.77, 106.70, 1800, StopPricing(is_free_verified=True), {"food": 0.9, "culture": 0.0})
    n2 = CandidateNode("n2", "FREE_VISIT", "p2", "Food 2", "food", 10.77, 106.70, 1800, StopPricing(is_free_verified=True), {"food": 0.85, "culture": 0.0})
    n3 = CandidateNode("n3", "FREE_VISIT", "p3", "Museum", "culture", 10.77, 106.70, 1800, StopPricing(is_free_verified=True), {"food": 0.0, "culture": 0.8})
    w = {"food": 0.5, "culture": 0.5}
    f_two_food, _ = compute_coverage_fit([n1, n2], w)
    f_diverse, _ = compute_coverage_fit([n1, n3], w)
    assert pytest.approx(f_two_food, abs=1e-6) == 0.45  # max(0.9, 0.85) * 0.5 = 0.45, NOT 0.875!
    assert pytest.approx(f_diverse, abs=1e-6) == 0.85
