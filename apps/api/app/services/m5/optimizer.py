"""M5 deep facade: candidate generation -> estimated matrix -> solver -> Pareto/MMR -> M2 verification."""

from __future__ import annotations

import time
from datetime import datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.adapters.routing.provider import MockRoutingProvider
from app.schemas.m5_planner import LocalText, M5Top5Response, StructuredTripRequest
from app.services.m5.candidates import activity_notices, generate_m5_candidates
from app.services.m5.ranking import select_diverse_top_k
from app.services.m5.scoring import DEFAULT_UTILITY_WEIGHTS, UtilityWeights
from app.services.m5.cost import StopPricing
from app.services.m5.simulator import (
    DESTINATION_NODE_ID,
    ORIGIN_NODE_ID,
    CandidateNode,
    DictTravelMatrix,
    TravelEdge,
    TravelTimeLookup,
)
from app.services.m5.solvers import (
    _node_is_must, _required_targets, beam_search_solve, exhaustive_solve, greedy_insertion_solve,
)
from app.services.m5.taste import pace_stops
from app.services.m5.verifier import FinalRouteLookup, verify_finalist_routes

_FEWER_STOPS_THAN_PACE = LocalText(
    code="FEWER_STOPS_THAN_PACE",
    vi="Không có đủ điểm phù hợp cho nhịp đi bạn chọn, nên lịch có ít điểm dừng hơn.",
    en="There were fewer suitable places than your chosen pace needs, so the plan has fewer stops.",
)
_TRAVEL_TIME_ESTIMATED = LocalText(
    code="TRAVEL_TIME_ESTIMATED", vi="Thời gian đi là ước tính", en="Travel times are estimates",
)


def build_estimated_matrix(request: StructuredTripRequest, candidates: list[CandidateNode]) -> DictTravelMatrix:
    """Travel times guessed from the straight-line distance: enough to compare places without asking the routing service."""
    provider = MockRoutingProvider()
    points = {
        ORIGIN_NODE_ID: (request.origin.latitude, request.origin.longitude),
        DESTINATION_NODE_ID: (request.destination.latitude, request.destination.longitude),
        **{node.node_id: (node.latitude, node.longitude) for node in candidates},
    }
    edges: dict[tuple[str, str], TravelEdge | int] = {}
    for from_id, start in points.items():
        for to_id, end in points.items():
            if from_id != to_id:
                estimate = provider.get_route(start, end, request.travel_mode)
                edges[(from_id, to_id)] = TravelEdge(
                    duration_sec=estimate.travel_seconds,
                    distance_m=estimate.distance_m,
                    status="fallback_haversine",
                    is_estimated=True,
                )
    return DictTravelMatrix(edges)


def optimize_top5_from_candidates(
    request: StructuredTripRequest,
    candidates: list[CandidateNode],
    matrix: TravelTimeLookup,
    *,
    db: Session | None = None,
    weights: UtilityWeights = DEFAULT_UTILITY_WEIGHTS,
    use_pareto: bool = True,
    use_mmr: bool = True,
    quality_blend: float = 0.0,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
    data_version: str = "v1",
    network_version: str = "v1",
    diagnostics: list | None = None,
    notices: list[LocalText] | None = None,
) -> M5Top5Response:
    """Pure deep entry point for M5 Top-5 optimization over explicit candidates & travel matrix."""
    t0 = time.perf_counter()
    req_id = f"m5-{uuid4().hex[:12]}"

    solve = {"exhaustive": exhaustive_solve, "greedy": greedy_insertion_solve}.get(request.solver_mode, beam_search_solve)
    options = {"weights": weights, "allow_unknown_price": allow_unknown_price, "allow_unknown_hours": allow_unknown_hours}
    pace_min = 1
    if request.taste is not None:
        must_count = len({n.poi_id for n in candidates if _node_is_must(n, *_required_targets(request))})
        pace_min, pace_max = pace_stops(request.taste.pace, request.horizon_sec() / 3600, must_count)
        # Leave room for an explicit meal and gallery alongside a locked workshop.
        pace_max = max(pace_max, min(6, must_count + len(set(request.activity_roles))))
        request = request.model_copy(update={"min_stops": pace_min, "max_stops": pace_max})
    routes = FinalRouteLookup(db, request, candidates, matrix) if db is not None and request.verify_final_routes else None

    # One run, unless the pace asks for more stops than fit: then one stop fewer each time, all within one time budget.
    kept = None
    left_ms = float(request.time_budget_ms)
    minimum = request.min_stops
    while True:
        started = time.perf_counter()
        can_relax = request.taste is not None and minimum > 1
        attempt = request.model_copy(update={
            "min_stops": minimum,
            # Half is held back, so a search that runs out of time still leaves some for shorter plans.
            "time_budget_ms": left_ms / 2 if can_relax else left_ms,
        })
        solved = solve(candidates, attempt, matrix, quality_blend=quality_blend, **options)
        plans, runner_ups, pareto_count, dominated_count, fewer_reason = select_diverse_top_k(
            solved.scored_plans,
            attempt,
            k=5,
            use_pareto=use_pareto,
            use_mmr=use_mmr,
            data_version=data_version,
            network_version=network_version,
        )
        left_ms -= (time.perf_counter() - started) * 1000.0  # asking for routes has its own limit
        reasons = solved.infeasibility_reasons

        if routes is not None and plans:
            scored_by_sig = {sc.canonical_signature: sc for sc in solved.scored_plans}
            plans, reasons = verify_finalist_routes(
                routes, plans, scored_by_sig, runner_ups, attempt,
                use_pareto=use_pareto, use_mmr=use_mmr, quality_blend=quality_blend, **options,
            )
            fewer_reason = None
            if len(plans) < 5:
                fewer_reason = (
                    f"Sau khi tính lại thời gian di chuyển, còn {len(plans)} phương án khác nhau "
                    "đáp ứng các ràng buộc và tiêu chí xếp hạng."
                )
        if kept is None or not kept[0] or len(plans) > len(kept[0]):
            kept = plans, solved, reasons, pareto_count, dominated_count, fewer_reason
        if not can_relax or len(plans) >= 2 or left_ms <= 0:
            break
        minimum -= 1
    plans, solved, reasons, pareto_count, dominated_count, fewer_reason = kept

    if routes is not None and routes.network_version != "v1":
        network_version = routes.network_version
    notices = list(notices or [])
    notices.extend(activity_notices(request, candidates, plans))
    if any(len(plan.stops) < pace_min for plan in plans):
        notices.append(_FEWER_STOPS_THAN_PACE)
    if any(leg.status != "ok" for plan in plans for leg in plan.legs):
        notices.append(_TRAVEL_TIME_ESTIMATED)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    selection_event = None
    if plans:
        top = plans[0]
        selection_event = {
            "selectedPlanId": top.plan_id,
            "planVersion": top.version,
            "selectedPOIId": top.stops[0].poi_id if top.stops else None,
            "selectedEntranceId": top.stops[0].entrance_id if top.stops else None,
            "selectedLegId": top.legs[0].leg_id if top.legs else None,
        }

    return M5Top5Response(
        request_id=req_id,
        request_revision=request.request_revision,
        solver_mode=request.solver_mode,
        search_status=solved.search_status,
        requested_count=5,
        returned_count=len(plans),
        fewer_than_five_reason=fewer_reason,
        plans=plans,
        infeasibility_reasons=reasons if not plans else [],
        candidate_diagnostics=list(diagnostics or []),
        notices=notices,
        evaluated_candidates_count=len(candidates),
        feasible_pool_count=len(solved.scored_plans),
        pareto_front_count=pareto_count,
        dominated_filtered_count=dominated_count,
        elapsed_ms=elapsed_ms,
        data_version=data_version,
        network_version=network_version,
        selection_event=selection_event,
    )


def optimize_top5_from_db(
    db: Session,
    request: StructuredTripRequest,
    *,
    now: datetime | None = None,
    booked_slot_ids: frozenset[str] = frozenset(),
    booked_prices: dict[str, StopPricing] | None = None,
) -> M5Top5Response:
    """End-to-end DB-backed M5 Top-5 optimizer over the M1 catalog; only the final plans ask M2 for routes."""
    notices: list[LocalText] = []
    candidates, diagnostics, data_version = generate_m5_candidates(
        db, request, max_candidates=24, now=now, booked_slot_ids=booked_slot_ids, booked_prices=booked_prices, notices=notices
    )
    if not candidates:
        return M5Top5Response(
            request_id=f"m5-{uuid4().hex[:12]}",
            request_revision=request.request_revision,
            solver_mode=request.solver_mode,
            search_status="complete_proven_infeasible",
            requested_count=5,
            returned_count=0,
            fewer_than_five_reason="Không tìm thấy điểm đến khả dụng nào trong catalog M1 phù hợp yêu cầu.",
            plans=[],
            infeasibility_reasons=["NO_CANDIDATE_POIS"],
            candidate_diagnostics=diagnostics,
            notices=notices,
            evaluated_candidates_count=0,
            data_version=data_version,
            network_version="v1",
        )
    return optimize_top5_from_candidates(
        request,
        candidates,
        build_estimated_matrix(request, candidates),
        db=db,
        allow_unknown_price=True,
        allow_unknown_hours=True,
        data_version=data_version,
        diagnostics=diagnostics,
        notices=notices,
    )
