"""M5-05 & M5-08: Exact second-precision temporal simulation & hard-constraint validator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Protocol

from app.core.enums import Trust
from app.schemas.m5_planner import M5Leg, M5Stop, StopKind, StopReason, StructuredTripRequest
from app.services.m5.cost import CostEvaluation, StopPricing, check_budget_feasibility, compute_stop_cost, reaches_budget
from app.services.m5.inventory import SlotInventoryState


def as_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@dataclass(frozen=True)
class TimeInterval:
    start_at: datetime
    end_at: datetime


@dataclass(frozen=True)
class CandidateNode:
    """Unified solver node supporting both FREE_VISIT and BOOKED_SLOT stops."""

    node_id: str
    stop_kind: StopKind
    poi_id: str
    poi_name: str
    category: str
    latitude: float
    longitude: float
    service_duration_sec: int
    pricing: StopPricing
    group_fits: dict[str, float] = field(default_factory=dict)
    entrance_id: str | None = None
    entrance_label: str | None = None
    wheelchair_accessible: bool = True
    allowed_modes: tuple[str, ...] = ()
    experience_id: str | None = None
    experience_name: str | None = None
    slot_id: str | None = None
    slot_start_at: datetime | None = None
    slot_end_at: datetime | None = None
    slot_inventory: SlotInventoryState | None = None
    opening_intervals: tuple[TimeInterval, ...] = ()
    hours_known: bool = True
    is_indoor: bool = True
    quality_score: float = 0.75
    verification_status: str = "verified"
    trust: Trust = "recheck"
    people_count: int | None = None
    data_version: str = "v1"
    source_url: str | None = None
    verified_at: datetime | None = None
    reasons: tuple[str, ...] = ()
    is_main_meal: bool = False
    taste_reasons: tuple[StopReason, ...] = ()
    taste_caution: StopReason | None = None
    diet_note: str | None = None


@dataclass(frozen=True)
class TravelEdge:
    duration_sec: int | None
    distance_m: int | None = None
    status: str = "ok"
    is_estimated: bool = False
    polyline: list[tuple[float, float]] | None = None
    network_version: str = "v1"
    transport_cost_vnd: int = 0


class TravelTimeLookup(Protocol):
    def get_edge(self, from_id: str, to_id: str, departure_at: datetime) -> TravelEdge: ...


class DictTravelMatrix:
    """Deterministic directed travel-time lookup keyed by (from_id, to_id)."""

    def __init__(
        self,
        edges: dict[tuple[str, str], TravelEdge | int],
        *,
        time_dependent_fn: Callable[[str, str, datetime], TravelEdge] | None = None,
        network_version: str = "v1",
    ):
        self.edges = edges
        self.time_dependent_fn = time_dependent_fn
        self.network_version = network_version

    def get_edge(self, from_id: str, to_id: str, departure_at: datetime) -> TravelEdge:
        if from_id == to_id:
            return TravelEdge(duration_sec=0, distance_m=0, status="ok", network_version=self.network_version)
        if self.time_dependent_fn is not None:
            return self.time_dependent_fn(from_id, to_id, departure_at)
        raw = self.edges.get((from_id, to_id))
        if raw is None:
            return TravelEdge(duration_sec=None, distance_m=None, status="unavailable", network_version=self.network_version)
        if isinstance(raw, int):
            return TravelEdge(duration_sec=raw, distance_m=max(0, raw * 6), status="ok", network_version=self.network_version)
        return raw


@dataclass(frozen=True)
class StepTransition:
    feasible: bool
    reason_code: str | None = None
    arrival_at: datetime | None = None
    service_start_at: datetime | None = None
    departure_at: datetime | None = None
    travel_sec: int = 0
    wait_sec: int = 0
    stop_cost_vnd: int = 0
    transport_cost_vnd: int = 0
    cost_eval: CostEvaluation | None = None
    edge: TravelEdge | None = None
    last_meal_end_at: datetime | None = None  # when the latest main meal so far was left
    last_meal_required: bool = False  # whether the traveler asked for that meal


@dataclass
class SimulationResult:
    feasible: bool
    stops: list[M5Stop] = field(default_factory=list)
    legs: list[M5Leg] = field(default_factory=list)
    total_cost_vnd: int = 0
    total_travel_sec: int = 0
    total_wait_sec: int = 0
    total_service_sec: int = 0
    estimated_return_at: datetime | None = None
    reason_codes: list[str] = field(default_factory=list)


ORIGIN_NODE_ID = "__ORIGIN__"
DESTINATION_NODE_ID = "__DESTINATION__"
MIN_MEAL_GAP = timedelta(hours=3)  # from leaving one main meal to starting the next


def check_node_static_constraints(
    node: CandidateNode,
    request: StructuredTripRequest,
    *,
    allow_unknown_hours: bool = False,
) -> tuple[bool, str | None]:
    """Validate accessibility, allowed travel mode, opening-hours availability, and slot inventory."""
    if request.require_wheelchair and not node.wheelchair_accessible:
        return False, "ACCESSIBILITY_UNMET"
    if request.indoor_only_if_rain and not node.is_indoor:
        must_set = set(request.must_visit_poi_ids)
        if node.poi_id not in must_set:
            return False, "OUTDOOR_RAIN_FILTERED"
    if node.allowed_modes and request.travel_mode not in node.allowed_modes:
        if not (request.travel_mode == "car" and "driving" in node.allowed_modes) and not (
            request.travel_mode == "driving" and "car" in node.allowed_modes
        ):
            return False, "ENTRANCE_MODE_FORBIDDEN"
    if node.stop_kind == "BOOKED_SLOT":
        if node.slot_id is None or node.slot_start_at is None or node.slot_end_at is None:
            return False, "SLOT_MISSING"
        if node.slot_inventory is not None:
            ok, reason = node.slot_inventory.can_accommodate(request.group_size)
            if not ok:
                return False, reason
    else:
        if not node.hours_known and not allow_unknown_hours:
            return False, "HOURS_UNKNOWN"
    return True, None


def simulate_step(
    *,
    from_node_id: str,
    depart_time: datetime,
    candidate: CandidateNode,
    accumulated_cost_vnd: int,
    allocated_slots: dict[str, int],
    request: StructuredTripRequest,
    matrix: TravelTimeLookup,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
    last_meal_end_at: datetime | None = None,
    last_meal_required: bool = False,
) -> StepTransition:
    """Simulate a single transition `i -> j` using exact second-precision arithmetic."""
    static_ok, static_reason = check_node_static_constraints(
        candidate, request, allow_unknown_hours=allow_unknown_hours
    )
    if not static_ok:
        return StepTransition(feasible=False, reason_code=static_reason)

    edge = matrix.get_edge(from_node_id, candidate.node_id, depart_time)
    if edge.status == "unavailable" or edge.duration_sec is None:
        return StepTransition(feasible=False, reason_code="ROUTE_UNREACHABLE", edge=edge)

    travel_sec = int(edge.duration_sec)
    arrival_at = as_aware(depart_time) + timedelta(seconds=travel_sec)

    # Budget check
    cost_eval = compute_stop_cost(candidate.pricing, request.group_size, strict_budget=True)
    budget_ok, budget_reason = check_budget_feasibility(
        accumulated_cost_vnd,
        cost_eval,
        request.budget_vnd,
        transport_cost_vnd=edge.transport_cost_vnd,
        allow_unknown_price=allow_unknown_price,
    )
    if not budget_ok:
        return StepTransition(feasible=False, reason_code=budget_reason, edge=edge, cost_eval=cost_eval)

    not_before = last_meal_end_at + MIN_MEAL_GAP if candidate.is_main_meal and last_meal_end_at else None
    too_soon = False
    # Only between two meals the traveler asked for is the gap waited out, so optional stops never add idle time.
    asked_for = (
        candidate.poi_id in request.must_visit_poi_ids
        or candidate.experience_id in request.must_visit_experience_ids
    )
    required = asked_for or any(lock.slot_id == candidate.slot_id for lock in request.locked_slots)

    # Slot / opening-window temporal simulation
    if candidate.stop_kind == "BOOKED_SLOT":
        assert candidate.slot_start_at is not None and candidate.slot_end_at is not None
        slot_start = as_aware(candidate.slot_start_at)
        slot_end = as_aware(candidate.slot_end_at)
        # Strict cutoff: arriving at 10:01 for a 10:00 slot is infeasible!
        if arrival_at > slot_start:
            return StepTransition(feasible=False, reason_code="SLOT_ARRIVAL_LATE", arrival_at=arrival_at, edge=edge)
        # Same-slot double-use check
        if candidate.slot_id and candidate.slot_inventory is not None:
            prior = allocated_slots.get(candidate.slot_id, 0)
            rem = candidate.slot_inventory.remaining_available
            if prior > 0 and (rem is None or rem < prior + request.group_size):
                return StepTransition(feasible=False, reason_code="SLOT_CAPACITY_INSUFFICIENT", edge=edge)
        wait_sec = int(round((slot_start - arrival_at).total_seconds()))
        service_start = slot_start
        departure = slot_end
    else:
        # FREE_VISIT: choose earliest opening interval that fully covers [service_start, service_start + duration]
        if candidate.opening_intervals:
            chosen_start: datetime | None = None
            chosen_end: datetime | None = None
            sorted_intervals = sorted(candidate.opening_intervals, key=lambda iv: as_aware(iv.start_at))
            for iv in sorted_intervals:
                iv_start = as_aware(iv.start_at)
                iv_end = as_aware(iv.end_at)
                cand_start = max(arrival_at, iv_start)
                cand_end = cand_start + timedelta(seconds=candidate.service_duration_sec)
                if cand_end <= iv_end:
                    if not_before and cand_start < not_before:
                        too_soon = True  # a later window may still be far enough from the last meal
                        waited_end = not_before + timedelta(seconds=candidate.service_duration_sec)
                        if not (asked_for and last_meal_required) or waited_end > iv_end:
                            continue
                        cand_start, cand_end = not_before, waited_end
                    chosen_start = cand_start
                    chosen_end = cand_end
                    break
            if chosen_start is None or chosen_end is None:
                return StepTransition(
                    feasible=False,
                    # A guessed window is not the place's opening hours, so it gets its own code.
                    reason_code="MEAL_TOO_SOON" if too_soon else (
                        "OPENING_HOURS_CONFLICT" if candidate.hours_known else "SUGGESTED_HOURS_CONFLICT"
                    ),
                    arrival_at=arrival_at,
                    edge=edge,
                )
            service_start = chosen_start
            departure = chosen_end
            wait_sec = int(round((service_start - arrival_at).total_seconds()))
        elif candidate.hours_known and not candidate.opening_intervals:
            # Explicit empty opening intervals with known hours means closed all day!
            return StepTransition(
                feasible=False,
                reason_code="OPENING_HOURS_CONFLICT",
                arrival_at=arrival_at,
                edge=edge,
            )
        else:
            service_start = arrival_at
            departure = arrival_at + timedelta(seconds=candidate.service_duration_sec)
            wait_sec = 0

    if not_before and service_start < not_before:
        return StepTransition(feasible=False, reason_code="MEAL_TOO_SOON", arrival_at=arrival_at, edge=edge)

    # Quick deadline lower bound (before return leg)
    effective_deadline = as_aware(request.end_at) - timedelta(minutes=request.buffer_min)
    if departure > effective_deadline:
        return StepTransition(
            feasible=False,
            # too_soon: only the meal gap pushed the stop past the deadline
            reason_code="MEAL_TOO_SOON" if too_soon else (
                "BUFFER_DEADLINE_EXCEEDED" if request.buffer_min > 0 else "DEADLINE_EXCEEDED"
            ),
            arrival_at=arrival_at,
            service_start_at=service_start,
            departure_at=departure,
            edge=edge,
        )

    return StepTransition(
        feasible=True,
        arrival_at=arrival_at,
        service_start_at=service_start,
        departure_at=departure,
        travel_sec=travel_sec,
        wait_sec=wait_sec,
        stop_cost_vnd=cost_eval.cost_vnd,
        transport_cost_vnd=edge.transport_cost_vnd,
        cost_eval=cost_eval,
        edge=edge,
        last_meal_end_at=departure if candidate.is_main_meal else last_meal_end_at,
        last_meal_required=required if candidate.is_main_meal else last_meal_required,
    )


def simulate_sequence(
    nodes: list[CandidateNode],
    request: StructuredTripRequest,
    matrix: TravelTimeLookup,
    *,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
) -> SimulationResult:
    """Deterministically simulate an entire candidate itinerary from origin to destination."""
    if not nodes:
        return SimulationResult(feasible=False, reason_codes=["EMPTY_ITINERARY"])

    # Verify all hard must-visit POIs, experiences, and locked slots are present
    present_pois = {n.poi_id for n in nodes}
    present_exps = {n.experience_id for n in nodes if n.experience_id}
    present_slots = {n.slot_id for n in nodes if n.slot_id}
    missing_reasons: list[str] = []
    if any(pid not in present_pois for pid in request.must_visit_poi_ids):
        missing_reasons.append("MUST_VISIT_POI_MISSING")
    if any(eid not in present_exps for eid in request.must_visit_experience_ids):
        missing_reasons.append("MUST_VISIT_EXPERIENCE_MISSING")
    if any(lock.slot_id not in present_slots for lock in request.locked_slots):
        missing_reasons.append("LOCKED_SLOT_MISSING")
    if missing_reasons:
        return SimulationResult(feasible=False, reason_codes=missing_reasons)

    # Disallow duplicate POI visits in one itinerary
    if len(present_pois) != len(nodes):
        return SimulationResult(feasible=False, reason_codes=["DUPLICATE_POI_IN_PLAN"])

    must_poi_set = set(request.must_visit_poi_ids)
    must_exp_set = set(request.must_visit_experience_ids)
    locked_slot_set = {lock.slot_id for lock in request.locked_slots}

    current_node_id = ORIGIN_NODE_ID
    current_poi_id = ORIGIN_NODE_ID
    current_label = request.origin.label or "Xuất phát"
    current_entrance_id = request.origin.entrance_id
    current_time = as_aware(request.start_at)
    total_cost = 0
    total_travel = 0
    total_wait = 0
    total_service = 0
    allocated_slots: dict[str, int] = {}
    last_meal_end_at, last_meal_required = request.last_meal
    stops: list[M5Stop] = []
    legs: list[M5Leg] = []

    for idx, node in enumerate(nodes, start=1):
        step = simulate_step(
            from_node_id=current_node_id,
            depart_time=current_time,
            candidate=node,
            accumulated_cost_vnd=total_cost,
            allocated_slots=allocated_slots,
            request=request,
            matrix=matrix,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
            last_meal_end_at=last_meal_end_at,
            last_meal_required=last_meal_required,
        )
        if not step.feasible:
            return SimulationResult(feasible=False, reason_codes=[step.reason_code or "STEP_INFEASIBLE"])

        assert step.arrival_at and step.service_start_at and step.departure_at and step.edge and step.cost_eval
        last_meal_end_at, last_meal_required = step.last_meal_end_at, step.last_meal_required
        total_cost += step.stop_cost_vnd + step.transport_cost_vnd
        total_travel += step.travel_sec
        total_wait += step.wait_sec
        service_sec = int(round((step.departure_at - step.service_start_at).total_seconds()))
        total_service += service_sec
        if node.slot_id:
            allocated_slots[node.slot_id] = allocated_slots.get(node.slot_id, 0) + request.group_size

        is_must = (
            node.poi_id in must_poi_set
            or (node.experience_id is not None and node.experience_id in must_exp_set)
            or (node.slot_id is not None and node.slot_id in locked_slot_set)
        )
        stop_id = f"stop-{idx}-{node.poi_id}"
        legs.append(
            M5Leg(
                leg_id=f"leg-{idx}",
                leg_order=idx,
                from_id=current_poi_id,
                to_id=node.poi_id,
                from_label=current_label,
                to_label=node.poi_name,
                from_entrance_id=current_entrance_id,
                to_entrance_id=node.entrance_id,
                travel_mode=request.travel_mode,
                departure_at=current_time,
                distance_m=step.edge.distance_m,
                duration_sec=step.travel_sec,
                status=step.edge.status,
                is_estimated=step.edge.is_estimated,
                polyline=step.edge.polyline,
                network_version=step.edge.network_version,
            )
        )
        stops.append(
            M5Stop(
                stop_id=stop_id,
                order=idx,
                stop_kind=node.stop_kind,
                poi_id=node.poi_id,
                poi_name=node.poi_name,
                category=node.category,
                latitude=node.latitude,
                longitude=node.longitude,
                entrance_id=node.entrance_id,
                entrance_label=node.entrance_label,
                experience_id=node.experience_id,
                experience_name=node.experience_name,
                slot_id=node.slot_id,
                slot_version=node.slot_inventory.version if node.slot_inventory else None,
                arrival_at=step.arrival_at,
                service_start_at=step.service_start_at,
                departure_at=step.departure_at,
                travel_sec_from_prev=step.travel_sec,
                wait_sec=step.wait_sec,
                service_duration_sec=service_sec,
                cost_vnd=None if step.cost_eval.is_unknown else step.stop_cost_vnd,
                cost_unknown=step.cost_eval.is_unknown,
                cost_basis=step.cost_eval.basis,
                price_level=node.pricing.level,
                is_must=is_must,
                is_locked_slot=node.slot_id in locked_slot_set if node.slot_id else False,
                is_indoor=node.is_indoor,
                availability_status=node.slot_inventory.status if node.slot_inventory else "open",
                remaining_seats=node.slot_inventory.remaining_available if node.slot_inventory else None,
                data_version=node.data_version,
                verification_status=node.verification_status,
                trust=node.trust,
                people_count=node.people_count,
                hours_known=node.hours_known,
                taste_reasons=list(node.taste_reasons),
                taste_caution=node.taste_caution,
                diet_note=node.diet_note,
                reasons=list(node.reasons),
                source_url=node.source_url,
                verified_at=node.verified_at,
            )
        )
        current_node_id = node.node_id
        current_poi_id = node.poi_id
        current_label = node.poi_name
        current_entrance_id = node.entrance_id
        current_time = step.departure_at

    # Final return leg -> destination
    ret_edge = matrix.get_edge(current_node_id, DESTINATION_NODE_ID, current_time)
    if ret_edge.status == "unavailable" or ret_edge.duration_sec is None:
        return SimulationResult(feasible=False, reason_codes=["RETURN_ROUTE_UNREACHABLE"])

    ret_sec = int(ret_edge.duration_sec)
    total_travel += ret_sec
    total_cost += max(0, ret_edge.transport_cost_vnd)
    if request.budget_vnd == 0 and total_cost > 0:
        return SimulationResult(feasible=False, reason_codes=["ZERO_BUDGET_REQUIRES_FREE"])
    if reaches_budget(total_cost, request.budget_vnd):
        return SimulationResult(feasible=False, reason_codes=["BUDGET_EXCEEDED"])

    return_arrival = current_time + timedelta(seconds=ret_sec)
    effective_deadline = as_aware(request.end_at) - timedelta(minutes=request.buffer_min)
    if return_arrival > effective_deadline:
        code = "BUFFER_DEADLINE_EXCEEDED" if request.buffer_min > 0 else "DEADLINE_EXCEEDED"
        return SimulationResult(feasible=False, reason_codes=[code], estimated_return_at=return_arrival)

    legs.append(
        M5Leg(
            leg_id=f"leg-{len(legs) + 1}",
            leg_order=len(legs) + 1,
            from_id=nodes[-1].poi_id,
            to_id=DESTINATION_NODE_ID,
            from_label=current_label,
            to_label=request.destination.label or "Điểm kết thúc",
            from_entrance_id=current_entrance_id,
            to_entrance_id=request.destination.entrance_id,
            travel_mode=request.travel_mode,
            departure_at=current_time,
            distance_m=ret_edge.distance_m,
            duration_sec=ret_sec,
            status=ret_edge.status,
            is_estimated=ret_edge.is_estimated,
            polyline=ret_edge.polyline,
            network_version=ret_edge.network_version,
        )
    )

    return SimulationResult(
        feasible=True,
        stops=stops,
        legs=legs,
        total_cost_vnd=total_cost,
        total_travel_sec=total_travel,
        total_wait_sec=total_wait,
        total_service_sec=total_service,
        estimated_return_at=return_arrival,
        reason_codes=["ALL_HARD_CONSTRAINTS_SATISFIED"],
    )
