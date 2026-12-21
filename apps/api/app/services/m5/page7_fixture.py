"""M5-25 & M5-26: Exact Page-7 reference fixture (A/B/C, W 10:00-10:40, X/Y/Z, 2 pax, 09:00-12:00, 500k)."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.schemas.m5_planner import GeoPoint, SlotLock, StructuredTripRequest
from app.services.m5.cost import StopPricing
from app.services.m5.inventory import SlotInventoryState
from app.services.m5.simulator import (
    DESTINATION_NODE_ID,
    ORIGIN_NODE_ID,
    CandidateNode,
    DictTravelMatrix,
    TimeInterval,
    TravelEdge,
)

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def build_page7_fixture(
    *,
    buffer_min: int = 0,
    w_seats: int = 6,
    budget_vnd: int = 500_000,
    end_hour: int = 12,
    end_minute: int = 0,
    unreachable_nodes: set[str] | None = None,
    solver_mode: str = "beam",
) -> tuple[StructuredTripRequest, list[CandidateNode], DictTravelMatrix]:
    """Build the 9-combination Page-7 synthetic verification fixture.

    Expected Top-5 order & exact 4-decimal utilities (base settings):
      1. A-W-Z  U = 0.8154
      2. B-W-X  U = 0.8051
      3. C-W-Y  U = 0.7957
      4. A-W-X  U = 0.8145
      5. A-W-Y  U = 0.8141
    Variants:
      - buffer_min=5 eliminates all 3 combinations passing through Z (returns at 11:58 -> +5m = 12:03 > 12:00).
      - w_seats=1 with group_size=2 makes all 9 combinations proven infeasible (SLOT_CAPACITY_INSUFFICIENT).
    """
    start_at = datetime(2030, 12, 20, 9, 0, tzinfo=VN_TZ)
    end_at = datetime(2030, 12, 20, end_hour, end_minute, tzinfo=VN_TZ)
    w_start = datetime(2030, 12, 20, 10, 0, tzinfo=VN_TZ)
    w_end = datetime(2030, 12, 20, 10, 40, tzinfo=VN_TZ)
    morning_open = (TimeInterval(datetime(2030, 12, 20, 9, 0, tzinfo=VN_TZ), datetime(2030, 12, 20, 10, 0, tzinfo=VN_TZ)),)
    afternoon_open = (TimeInterval(datetime(2030, 12, 20, 10, 40, tzinfo=VN_TZ), datetime(2030, 12, 20, 12, 0, tzinfo=VN_TZ)),)

    request = StructuredTripRequest(
        origin=GeoPoint(latitude=10.7769, longitude=106.7009, label="Điểm xuất phát Q1"),
        destination=GeoPoint(latitude=10.7769, longitude=106.7009, label="Điểm kết thúc Q1"),
        start_at=start_at,
        end_at=end_at,
        group_size=2,
        budget_vnd=budget_vnd,
        travel_mode="motorcycle",
        intent_weights={"coffee": 1.0, "handicraft": 1.0, "food": 1.0},
        must_visit_poi_ids=["W"],
        locked_slots=[SlotLock(poi_id="W", experience_id="exp-W", slot_id="slot-W-1000")],
        buffer_min=buffer_min,
        min_stops=3,
        max_stops=3,
        solver_mode=solver_mode,  # type: ignore[arg-type]
        quality_delta=0.08,
        mmr_lambda=0.8,
        verify_final_routes=False,
    )

    morning_specs = [
        ("A", "Cafe A (Tân Định)", 30_000, 0.9600, 8, 10),
        ("B", "Cafe B (Sài Gòn)", 40_000, 0.9475, 10, 10),
        ("C", "Cafe C (Bến Thành)", 50_000, 0.9372, 12, 10),
    ]
    afternoon_specs = [
        ("X", "Quán X (Bến Thành)", 30_000, 0.8700, 50, 6, 6),
        ("Y", "Quán Y (Cầu Ông Lãnh)", 40_000, 0.9127, 50, 7, 7),
        ("Z", "Quán Z (Sài Gòn)", 50_000, 0.9646, 62, 8, 8),
    ]

    candidates: list[CandidateNode] = []
    edges: dict[tuple[str, str], TravelEdge | int] = {}
    blocked = unreachable_nodes or set()

    def _edge(u: str, v: str, mins: int) -> None:
        if u in blocked or v in blocked:
            edges[(u, v)] = TravelEdge(duration_sec=None, distance_m=None, status="unavailable")
        else:
            edges[(u, v)] = TravelEdge(duration_sec=mins * 60, distance_m=mins * 350, status="ok")

    for pid, name, pp, fit_val, tr_in, tr_w in morning_specs:
        candidates.append(
            CandidateNode(
                node_id=pid,
                stop_kind="FREE_VISIT",
                poi_id=pid,
                poi_name=name,
                category="coffee",
                latitude=10.778,
                longitude=106.698,
                service_duration_sec=30 * 60,
                pricing=StopPricing(price_per_person_vnd=pp),
                group_fits={"coffee": fit_val, "handicraft": 0.0, "food": 0.0},
                opening_intervals=morning_open,
                hours_known=True,
            )
        )
        _edge(ORIGIN_NODE_ID, pid, tr_in)
        _edge(pid, "W", tr_w)

    w_inv = SlotInventoryState(
        slot_id="slot-W-1000",
        status="open" if w_seats > 0 else "full",
        capacity_total=max(w_seats, 6),
        available_reported=w_seats,
        active_holds=0,
        remaining_available=w_seats,
        version=1,
        expires_at=datetime(2030, 12, 20, 9, 55, tzinfo=timezone.utc),
        is_expired=False,
    )
    candidates.append(
        CandidateNode(
            node_id="W",
            stop_kind="BOOKED_SLOT",
            poi_id="W",
            poi_name="Workshop Gốm W (10:00-10:40)",
            category="handicraft",
            latitude=10.779,
            longitude=106.699,
            service_duration_sec=40 * 60,
            pricing=StopPricing(price_per_person_vnd=100_000),
            group_fits={"coffee": 0.0, "handicraft": 0.9000, "food": 0.0},
            experience_id="exp-W",
            experience_name="Workshop Gốm W",
            slot_id="slot-W-1000",
            slot_start_at=w_start,
            slot_end_at=w_end,
            slot_inventory=w_inv,
        )
    )

    for pid, name, pp, fit_val, dur_m, tr_w, tr_out in afternoon_specs:
        candidates.append(
            CandidateNode(
                node_id=pid,
                stop_kind="FREE_VISIT",
                poi_id=pid,
                poi_name=name,
                category="food",
                latitude=10.775,
                longitude=106.701,
                service_duration_sec=dur_m * 60,
                pricing=StopPricing(price_per_person_vnd=pp),
                group_fits={"coffee": 0.0, "handicraft": 0.0, "food": fit_val},
                opening_intervals=afternoon_open,
                hours_known=True,
            )
        )
        _edge("W", pid, tr_w)
        _edge(pid, DESTINATION_NODE_ID, tr_out)

    return request, candidates, DictTravelMatrix(edges, network_version="page7-fixture-v1")
