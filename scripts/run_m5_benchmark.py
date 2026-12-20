"""M5-27..M5-30: Reproducible 50-request Saigon pilot benchmark, oracle gap & ablation study."""

from __future__ import annotations

import csv
import json
import math
import platform
import statistics
import sys
import tracemalloc
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "apps" / "api"))

from app.schemas.m5_planner import GeoPoint, SlotLock, StructuredTripRequest
from app.services.m5.cost import StopPricing
from app.services.m5.inventory import SlotInventoryState
from app.services.m5.optimizer import optimize_top5_from_candidates
from app.services.m5.page7_fixture import build_page7_fixture
from app.services.m5.ranking import jaccard_optional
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
ARTIFACTS_DIR = REPO_ROOT / "docs" / "baselines" / "artifacts"


def _haversine_sec(lat1: float, lon1: float, lat2: float, lon2: float, speed_mps: float = 5.5) -> tuple[int, int]:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    dist = int(round(2 * r * math.asin(math.sqrt(a)) * 1.32))
    dur = max(120, int(round(dist / speed_mps)))
    return dist, dur


def build_saigon_pilot_corpus() -> tuple[list[CandidateNode], dict[str, CandidateNode]]:
    """Curated 12-node Saigon 4-ward pilot corpus (Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh)."""
    day = datetime(2030, 12, 20, tzinfo=VN_TZ)
    all_day = (TimeInterval(day.replace(hour=7, minute=30), day.replace(hour=21, minute=0)),)
    split_lunch = (
        TimeInterval(day.replace(hour=8, minute=0), day.replace(hour=11, minute=30)),
        TimeInterval(day.replace(hour=13, minute=0), day.replace(hour=17, minute=0)),
    )

    def _slot_inv(slot_id: str, seats: int, status: str = "open") -> SlotInventoryState:
        return SlotInventoryState(
            slot_id=slot_id,
            status=status,
            capacity_total=max(seats, 8),
            available_reported=seats,
            active_holds=0,
            remaining_available=seats,
            version=1,
            expires_at=day.replace(hour=23, minute=0).astimezone(timezone.utc),
            is_expired=False,
        )

    nodes = [
        CandidateNode(
            node_id="poi-buu-dien",
            stop_kind="FREE_VISIT",
            poi_id="poi-buu-dien",
            poi_name="Bưu điện Trung tâm Sài Gòn",
            category="culture",
            latitude=10.7798,
            longitude=106.6999,
            service_duration_sec=40 * 60,
            pricing=StopPricing(price_per_person_vnd=0, is_free_verified=True),
            group_fits={"culture": 0.95, "sightseeing": 0.90, "coffee": 0.10, "food": 0.0, "handicraft": 0.0},
            opening_intervals=all_day,
            quality_score=0.95,
        ),
        CandidateNode(
            node_id="poi-dinh-doc-lap",
            stop_kind="FREE_VISIT",
            poi_id="poi-dinh-doc-lap",
            poi_name="Dinh Độc Lập",
            category="culture",
            latitude=10.7770,
            longitude=106.6953,
            service_duration_sec=55 * 60,
            pricing=StopPricing(price_per_person_vnd=40_000),
            group_fits={"culture": 0.96, "sightseeing": 0.92, "coffee": 0.0, "food": 0.0, "handicraft": 0.0},
            opening_intervals=split_lunch,
            quality_score=0.96,
        ),
        CandidateNode(
            node_id="poi-nha-tho-tan-dinh",
            stop_kind="FREE_VISIT",
            poi_id="poi-nha-tho-tan-dinh",
            poi_name="Nhà thờ Tân Định",
            category="sightseeing",
            latitude=10.7891,
            longitude=106.6908,
            service_duration_sec=35 * 60,
            pricing=StopPricing(price_per_person_vnd=0, is_free_verified=True),
            group_fits={"sightseeing": 0.93, "culture": 0.82, "coffee": 0.0, "food": 0.0, "handicraft": 0.0},
            opening_intervals=split_lunch,
            quality_score=0.91,
        ),
        CandidateNode(
            node_id="poi-bao-tang-my-thuat",
            stop_kind="FREE_VISIT",
            poi_id="poi-bao-tang-my-thuat",
            poi_name="Bảo tàng Mỹ thuật TP.HCM",
            category="culture",
            latitude=10.7699,
            longitude=106.6992,
            service_duration_sec=50 * 60,
            pricing=StopPricing(price_per_person_vnd=30_000),
            group_fits={"culture": 0.92, "handicraft": 0.55, "sightseeing": 0.80, "coffee": 0.0, "food": 0.0},
            opening_intervals=all_day,
            quality_score=0.90,
        ),
        CandidateNode(
            node_id="poi-cafe-saigon",
            stop_kind="FREE_VISIT",
            poi_id="poi-cafe-saigon",
            poi_name="Cà phê Vợt Sài Gòn",
            category="coffee",
            latitude=10.7812,
            longitude=106.6975,
            service_duration_sec=35 * 60,
            pricing=StopPricing(price_per_person_vnd=45_000),
            group_fits={"coffee": 0.94, "food": 0.35, "culture": 0.25, "sightseeing": 0.20, "handicraft": 0.0},
            opening_intervals=all_day,
            quality_score=0.88,
        ),
        CandidateNode(
            node_id="poi-cafe-tan-dinh",
            stop_kind="FREE_VISIT",
            poi_id="poi-cafe-tan-dinh",
            poi_name="Cà phê Sân vườn Tân Định",
            category="coffee",
            latitude=10.7885,
            longitude=106.6915,
            service_duration_sec=35 * 60,
            pricing=StopPricing(price_per_person_vnd=60_000),
            group_fits={"coffee": 0.90, "sightseeing": 0.45, "food": 0.20, "culture": 0.10, "handicraft": 0.0},
            opening_intervals=all_day,
            quality_score=0.86,
        ),
        CandidateNode(
            node_id="poi-cho-ben-thanh",
            stop_kind="FREE_VISIT",
            poi_id="poi-cho-ben-thanh",
            poi_name="Chợ Bến Thành Ẩm thực",
            category="food",
            latitude=10.7721,
            longitude=106.6983,
            service_duration_sec=45 * 60,
            pricing=StopPricing(price_per_person_vnd=75_000),
            group_fits={"food": 0.95, "culture": 0.55, "sightseeing": 0.70, "coffee": 0.25, "handicraft": 0.20},
            opening_intervals=all_day,
            quality_score=0.89,
        ),
        CandidateNode(
            node_id="poi-banh-xeo-col",
            stop_kind="FREE_VISIT",
            poi_id="poi-banh-xeo-col",
            poi_name="Bánh Xèo Cầu Ông Lãnh",
            category="food",
            latitude=10.7662,
            longitude=106.6968,
            service_duration_sec=45 * 60,
            pricing=StopPricing(price_per_person_vnd=65_000),
            group_fits={"food": 0.92, "culture": 0.30, "sightseeing": 0.15, "coffee": 0.0, "handicraft": 0.0},
            opening_intervals=all_day,
            quality_score=0.87,
        ),
        CandidateNode(
            node_id="slot-gom-1000",
            stop_kind="BOOKED_SLOT",
            poi_id="poi-workshop-gom",
            poi_name="Workshop Gốm Sài Gòn",
            category="handicraft",
            latitude=10.7785,
            longitude=106.6962,
            service_duration_sec=60 * 60,
            pricing=StopPricing(price_per_person_vnd=150_000),
            group_fits={"handicraft": 0.97, "culture": 0.65, "coffee": 0.0, "food": 0.0, "sightseeing": 0.25},
            experience_id="exp-gom",
            experience_name="Làm gốm thủ công",
            slot_id="slot-gom-1000",
            slot_start_at=day.replace(hour=10, minute=0),
            slot_end_at=day.replace(hour=11, minute=0),
            slot_inventory=_slot_inv("slot-gom-1000", seats=6),
            quality_score=0.95,
        ),
        CandidateNode(
            node_id="slot-theu-1400",
            stop_kind="BOOKED_SLOT",
            poi_id="poi-workshop-theu",
            poi_name="Workshop Thêu Tay Bến Thành",
            category="handicraft",
            latitude=10.7735,
            longitude=106.6970,
            service_duration_sec=60 * 60,
            pricing=StopPricing(price_per_person_vnd=120_000),
            group_fits={"handicraft": 0.91, "culture": 0.60, "coffee": 0.10, "food": 0.0, "sightseeing": 0.20},
            experience_id="exp-theu",
            experience_name="Thêu tay nghệ thuật",
            slot_id="slot-theu-1400",
            slot_start_at=day.replace(hour=14, minute=0),
            slot_end_at=day.replace(hour=15, minute=0),
            slot_inventory=_slot_inv("slot-theu-1400", seats=4),
            quality_score=0.91,
        ),
        CandidateNode(
            node_id="slot-full-1100",
            stop_kind="BOOKED_SLOT",
            poi_id="poi-workshop-full",
            poi_name="Workshop Sơn Mài (Hết chỗ)",
            category="handicraft",
            latitude=10.7755,
            longitude=106.6990,
            service_duration_sec=60 * 60,
            pricing=StopPricing(price_per_person_vnd=180_000),
            group_fits={"handicraft": 0.99, "culture": 0.70},
            experience_id="exp-full",
            experience_name="Sơn mài truyền thống",
            slot_id="slot-full-1100",
            slot_start_at=day.replace(hour=11, minute=0),
            slot_end_at=day.replace(hour=12, minute=0),
            slot_inventory=_slot_inv("slot-full-1100", seats=1, status="open"),
            quality_score=0.94,
        ),
        CandidateNode(
            node_id="poi-no-wheelchair",
            stop_kind="FREE_VISIT",
            poi_id="poi-no-wheelchair",
            poi_name="Lầu cổ Cầu Ông Lãnh (Không xe lăn)",
            category="culture",
            latitude=10.7680,
            longitude=106.6950,
            service_duration_sec=40 * 60,
            pricing=StopPricing(price_per_person_vnd=20_000),
            group_fits={"culture": 0.85, "sightseeing": 0.75},
            opening_intervals=all_day,
            wheelchair_accessible=False,
            quality_score=0.80,
        ),
    ]
    return nodes, {n.node_id: n for n in nodes}


def build_matrix_for_request(req: StructuredTripRequest, nodes: list[CandidateNode], *, block_node: str | None = None) -> DictTravelMatrix:
    speed = {"walking": 1.35, "motorcycle": 6.5, "car": 5.5, "driving": 5.5, "transit": 4.2}.get(req.travel_mode, 5.5)
    coords = {
        ORIGIN_NODE_ID: (req.origin.latitude, req.origin.longitude),
        DESTINATION_NODE_ID: (req.destination.latitude, req.destination.longitude),
        **{n.node_id: (n.latitude, n.longitude) for n in nodes},
    }
    edges: dict[tuple[str, str], TravelEdge | int] = {}
    for u, (lat1, lon1) in coords.items():
        for v, (lat2, lon2) in coords.items():
            if u == v:
                continue
            if block_node and (u == block_node or v == block_node):
                edges[(u, v)] = TravelEdge(duration_sec=None, distance_m=None, status="unavailable")
            else:
                # Add slight asymmetry (+8% northbound) to exercise directed routing
                dist, dur = _haversine_sec(lat1, lon1, lat2, lon2, speed)
                if lat2 > lat1:
                    dur = int(round(dur * 1.08))
                edges[(u, v)] = TravelEdge(duration_sec=dur, distance_m=dist, status="ok", network_version="pilot-bench-v1")
    return DictTravelMatrix(edges, network_version="pilot-bench-v1")


def build_50_pilot_requests() -> list[dict]:
    """40 feasible + 10 intentionally infeasible requests across all 4 pilot wards."""
    day = datetime(2030, 12, 20, tzinfo=VN_TZ)
    origins = [
        ("Tân Định", 10.7891, 106.6908),
        ("Sài Gòn", 10.7798, 106.6999),
        ("Bến Thành", 10.7721, 106.6983),
        ("Cầu Ông Lãnh", 10.7662, 106.6968),
    ]
    intent_profiles = [
        {"culture": 0.5, "coffee": 0.5},
        {"food": 0.5, "culture": 0.5},
        {"handicraft": 0.5, "food": 0.5},
        {"coffee": 0.34, "handicraft": 0.33, "food": 0.33},
        {"sightseeing": 0.5, "culture": 0.5},
        {"culture": 0.4, "coffee": 0.3, "food": 0.3},
        {"handicraft": 0.6, "coffee": 0.4},
        {"food": 0.4, "sightseeing": 0.3, "culture": 0.3},
    ]
    modes = ["motorcycle", "walking", "car", "motorcycle"]
    cases: list[dict] = []

    # 40 feasible requests
    for i in range(40):
        ward_name, lat, lon = origins[i % 4]
        mode = modes[i % 4]
        intents = intent_profiles[i % len(intent_profiles)]
        group_size = (i % 4) + 1
        start_h = 8 + (i % 3)
        dur_h = 4 + (i % 4)
        budget = 0 if (i % 10 == 9) else (300_000 + (i % 5) * 200_000) * group_size
        must_pois = ["poi-buu-dien"] if (i % 8 == 0) else []
        locked_slots = (
            [SlotLock(poi_id="poi-workshop-gom", experience_id="exp-gom", slot_id="slot-gom-1000")]
            if (i % 9 == 1 and start_h <= 9 and budget >= 150_000 * group_size)
            else []
        )
        req = StructuredTripRequest(
            origin=GeoPoint(latitude=lat, longitude=lon, label=ward_name),
            destination=GeoPoint(latitude=lat, longitude=lon, label=ward_name),
            start_at=day.replace(hour=start_h, minute=0),
            end_at=day.replace(hour=start_h + dur_h, minute=0),
            group_size=group_size,
            budget_vnd=budget,
            travel_mode=mode,  # type: ignore[arg-type]
            intent_weights=intents,
            must_visit_poi_ids=must_pois,
            locked_slots=locked_slots,
            buffer_min=(i % 3) * 5,
            max_stops=3,
            min_stops=2 if budget > 0 else 1,
            verify_final_routes=False,
            seed=42,
        )
        cases.append({"id": f"M5-F-{i+1:02d}", "expected_feasible": True, "request": req, "block_node": None, "small_oracle": i < 12})

    # 10 infeasible requests with known ground-truth reason families
    infeasible_specs = [
        ("M5-I-01", {"group_size": 3, "budget_vnd": 900_000, "locked_slots": [SlotLock(poi_id="poi-workshop-full", experience_id="exp-full", slot_id="slot-full-1100")]}, None, "SLOT_CAPACITY_INSUFFICIENT"),
        ("M5-I-02", {"group_size": 2, "budget_vnd": 100_000, "must_visit_poi_ids": ["poi-workshop-gom"]}, None, "BUDGET_EXCEEDED"),
        ("M5-I-03", {"start_at": day.replace(hour=10, minute=15), "end_at": day.replace(hour=12, minute=0), "locked_slots": [SlotLock(poi_id="poi-workshop-gom", experience_id="exp-gom", slot_id="slot-gom-1000")]}, None, "SLOT_ARRIVAL_LATE"),
        ("M5-I-04", {"start_at": day.replace(hour=11, minute=40), "end_at": day.replace(hour=12, minute=40), "must_visit_poi_ids": ["poi-dinh-doc-lap"]}, None, "OPENING_HOURS_CONFLICT"),
        ("M5-I-05", {"require_wheelchair": True, "must_visit_poi_ids": ["poi-no-wheelchair"]}, None, "ACCESSIBILITY_UNMET"),
        ("M5-I-06", {"budget_vnd": 0, "must_visit_poi_ids": ["poi-cho-ben-thanh"]}, None, "ZERO_BUDGET_REQUIRES_FREE"),
        ("M5-I-07", {"must_visit_poi_ids": ["poi-dinh-doc-lap"]}, "poi-dinh-doc-lap", "ROUTE_UNREACHABLE"),
        ("M5-I-08", {"start_at": day.replace(hour=9, minute=0), "end_at": day.replace(hour=9, minute=40), "must_visit_poi_ids": ["poi-dinh-doc-lap"]}, None, "DEADLINE_EXCEEDED"),
        ("M5-I-09", {"start_at": day.replace(hour=9, minute=0), "end_at": day.replace(hour=10, minute=10), "buffer_min": 25, "must_visit_poi_ids": ["poi-dinh-doc-lap"]}, None, "BUFFER_DEADLINE_EXCEEDED"),
        ("M5-I-10", {"must_visit_poi_ids": ["poi-does-not-exist"]}, None, "MUST_VISIT_POI_NOT_AVAILABLE"),
    ]
    for cid, overrides, block_node, exp_reason in infeasible_specs:
        base = {
            "origin": GeoPoint(latitude=10.7798, longitude=106.6999, label="Sài Gòn"),
            "destination": GeoPoint(latitude=10.7798, longitude=106.6999, label="Sài Gòn"),
            "start_at": day.replace(hour=9, minute=0),
            "end_at": day.replace(hour=14, minute=0),
            "group_size": 2,
            "budget_vnd": 600_000,
            "travel_mode": "motorcycle",
            "intent_weights": {"culture": 0.5, "handicraft": 0.5},
            "max_stops": 3,
            "min_stops": 1,
            "verify_final_routes": False,
            "seed": 42,
        }
        base.update(overrides)
        cases.append(
            {
                "id": cid,
                "expected_feasible": False,
                "expected_reason": exp_reason,
                "request": StructuredTripRequest(**base),
                "block_node": block_node,
                "small_oracle": False,
            }
        )
    return cases


def _ndcg_at_5(utilities: list[float], ideal_utilities: list[float]) -> float:
    if not ideal_utilities:
        return 1.0 if not utilities else 0.0
    dcg = sum((2 ** u - 1.0) / math.log2(i + 2) for i, u in enumerate(utilities[:5]))
    idcg = sum((2 ** u - 1.0) / math.log2(i + 2) for i, u in enumerate(sorted(ideal_utilities, reverse=True)[:5]))
    return round(dcg / idcg, 4) if idcg > 0 else 1.0


def _mean_pairwise_optional_jaccard(plans, must_pois: set[str]) -> float:
    if len(plans) < 2:
        return 0.0
    sets = [{s.poi_id for s in p.stops if s.poi_id not in must_pois} for p in plans]
    vals = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            vals.append(jaccard_optional(sets[i], sets[j]))
    return round(sum(vals) / len(vals), 4) if vals else 0.0


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    nodes, by_id = build_saigon_pilot_corpus()
    cases = build_50_pilot_requests()

    # 0. Verify Page-7 fixture snapshot
    p7_req, p7_cands, p7_mat = build_page7_fixture(solver_mode="beam")
    p7_res = optimize_top5_from_candidates(p7_req, p7_cands, p7_mat)
    page7_summary = {
        "codes": ["-".join(s.poi_id for s in p.stops) for p in p7_res.plans],
        "utilities": [round(p.utility.total_utility, 4) for p in p7_res.plans],
        "exact_match": (
            ["-".join(s.poi_id for s in p.stops) for p in p7_res.plans] == ["A-W-Z", "B-W-X", "C-W-Y", "A-W-X", "A-W-Y"]
            and [round(p.utility.total_utility, 4) for p in p7_res.plans] == [0.8154, 0.8051, 0.7957, 0.8145, 0.8141]
        ),
    }

    # Pre-compute exhaustive oracle on small feasible subset (12 requests)
    oracle_best_u: dict[str, list[float]] = {}
    for case in cases:
        if case["small_oracle"]:
            req = case["request"].model_copy(update={"solver_mode": "exhaustive", "time_budget_ms": 5000})
            mat = build_matrix_for_request(req, nodes, block_node=case["block_node"])
            ores = optimize_top5_from_candidates(req, nodes, mat, use_pareto=False, use_mmr=False)
            oracle_best_u[case["id"]] = [p.utility.total_utility for p in ores.plans]

    configs = [
        ("greedy_baseline", "greedy", False, False),
        ("beam_only", "beam", False, False),
        ("beam_pareto", "beam", True, False),
        ("beam_pareto_mmr", "beam", True, True),
    ]

    summary_rows = {}
    csv_rows = []

    tracemalloc.start()
    for cfg_name, solver_mode, use_pareto, use_mmr in configs:
        latencies: list[float] = []
        hard_violations = 0
        total_plans_returned = 0
        feasible_hits = 0
        feasible_total = 0
        infeas_total = 0
        infeas_correct = 0
        reason_hits = 0
        oracle_gaps: list[float] = []
        ndcg_scores: list[float] = []
        jaccards: list[float] = []
        fits: list[float] = []
        costs: list[int] = []
        travels: list[float] = []
        waits: list[float] = []

        for case in cases:
            req = case["request"].model_copy(update={"solver_mode": solver_mode})
            mat = build_matrix_for_request(req, nodes, block_node=case["block_node"])
            res = optimize_top5_from_candidates(req, nodes, mat, use_pareto=use_pareto, use_mmr=use_mmr)
            latencies.append(res.elapsed_ms)

            # Re-verify every returned plan against exact simulator -> count hard violations
            for plan in res.plans:
                total_plans_returned += 1
                seq_nodes = [
                    next(n for n in nodes if n.poi_id == s.poi_id and (s.slot_id is None or n.slot_id == s.slot_id))
                    for s in plan.stops
                ]
                check = simulate_sequence(seq_nodes, req, mat)
                if not check.feasible:
                    hard_violations += 1

            if case["expected_feasible"]:
                feasible_total += 1
                if res.returned_count > 0:
                    feasible_hits += 1
                    top_u = res.plans[0].utility.total_utility
                    fits.append(res.plans[0].utility.fit_score)
                    costs.append(res.plans[0].total_cost_vnd)
                    travels.append(res.plans[0].total_travel_sec / 60.0)
                    waits.append(res.plans[0].total_wait_sec / 60.0)
                    jaccards.append(_mean_pairwise_optional_jaccard(res.plans, set(req.must_visit_poi_ids)))
                    if case["id"] in oracle_best_u and oracle_best_u[case["id"]]:
                        oracle_top = oracle_best_u[case["id"]][0]
                        oracle_gaps.append(max(0.0, oracle_top - top_u))
                        ndcg_scores.append(_ndcg_at_5([p.utility.total_utility for p in res.plans], oracle_best_u[case["id"]]))
            else:
                infeas_total += 1
                if res.returned_count == 0:
                    infeas_correct += 1
                    if case["expected_reason"] in res.infeasibility_reasons:
                        reason_hits += 1

            if cfg_name == "beam_pareto_mmr":
                csv_rows.append(
                    {
                        "request_id": case["id"],
                        "expected_feasible": case["expected_feasible"],
                        "returned_count": res.returned_count,
                        "search_status": res.search_status,
                        "top_utility": round(res.plans[0].utility.total_utility, 4) if res.plans else "",
                        "top_fit": round(res.plans[0].utility.fit_score, 4) if res.plans else "",
                        "top_cost_vnd": res.plans[0].total_cost_vnd if res.plans else "",
                        "top_travel_min": round(res.plans[0].total_travel_sec / 60.0, 2) if res.plans else "",
                        "top_wait_min": round(res.plans[0].total_wait_sec / 60.0, 2) if res.plans else "",
                        "mean_opt_jaccard": _mean_pairwise_optional_jaccard(res.plans, set(req.must_visit_poi_ids)),
                        "elapsed_ms": res.elapsed_ms,
                        "infeasibility_reasons": "|".join(res.infeasibility_reasons),
                    }
                )

        sorted_lat = sorted(latencies)
        p50 = round(statistics.median(sorted_lat), 2)
        p95 = round(sorted_lat[min(len(sorted_lat) - 1, int(math.ceil(0.95 * len(sorted_lat))) - 1)], 2)
        summary_rows[cfg_name] = {
            "total_requests": len(cases),
            "feasible_requests": feasible_total,
            "infeasible_requests": infeas_total,
            "feasible_success_rate": round(feasible_hits / max(1, feasible_total), 4),
            "infeasible_detection_rate": round(infeas_correct / max(1, infeas_total), 4),
            "infeasible_reason_accuracy": round(reason_hits / max(1, infeas_total), 4),
            "hard_violation_count": hard_violations,
            "hard_violation_rate": round(hard_violations / max(1, total_plans_returned), 6),
            "total_plans_returned": total_plans_returned,
            "mean_oracle_gap_small": round(statistics.mean(oracle_gaps), 6) if oracle_gaps else None,
            "max_oracle_gap_small": round(max(oracle_gaps), 6) if oracle_gaps else None,
            "mean_ndcg_at_5": round(statistics.mean(ndcg_scores), 4) if ndcg_scores else None,
            "mean_optional_jaccard": round(statistics.mean(jaccards), 4) if jaccards else None,
            "mean_coverage_fit": round(statistics.mean(fits), 4) if fits else None,
            "mean_cost_vnd": int(round(statistics.mean(costs))) if costs else None,
            "mean_travel_min": round(statistics.mean(travels), 2) if travels else None,
            "mean_wait_min": round(statistics.mean(waits), 2) if waits else None,
            "p50_latency_ms": p50,
            "p95_latency_ms": p95,
        }

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    report = {
        "benchmark_version": "m5-pilot-50-v1",
        "seed": 42,
        "corpus_size": len(nodes),
        "hardware": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "peak_memory_kb": round(peak_bytes / 1024.0, 1),
        },
        "page7_fixture": page7_summary,
        "ablation": summary_rows,
    }

    (ARTIFACTS_DIR / "m5_benchmark_summary.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (ARTIFACTS_DIR / "m5_benchmark_requests.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
