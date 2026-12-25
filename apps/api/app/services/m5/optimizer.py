"""M5 deep facade: candidate generation -> M2 matrix -> solver -> Pareto/MMR -> M2 verification."""

from __future__ import annotations

import time
from datetime import datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.schemas.m5_planner import LocalText, M5Top5Response, StructuredTripRequest
from app.schemas.routing import MatrixEndpoint, MatrixRequest
from app.services.m5.candidates import generate_m5_candidates
from app.services.m5.ranking import select_diverse_top_k
from app.services.m5.scoring import DEFAULT_UTILITY_WEIGHTS, UtilityWeights
from app.services.m5.simulator import (
    DESTINATION_NODE_ID,
    ORIGIN_NODE_ID,
    CandidateNode,
    DictTravelMatrix,
    TravelEdge,
    TravelTimeLookup,
)
from app.services.m5.solvers import beam_search_solve, exhaustive_solve, greedy_insertion_solve
from app.services.m5.verifier import verify_finalist_routes
from app.services.routing_matrix import compute_directed_matrix


def build_m2_matrix_lookup(
    db: Session,
    request: StructuredTripRequest,
    candidates: list[CandidateNode],
) -> tuple[DictTravelMatrix, str]:
    """Compute asymmetric O x D directed travel-time matrix via M2 `compute_directed_matrix`."""
    endpoints: list[MatrixEndpoint] = [
        MatrixEndpoint(
            id=ORIGIN_NODE_ID,
            latitude=request.origin.latitude,
            longitude=request.origin.longitude,
            entrance_id=request.origin.entrance_id,
        ),
        MatrixEndpoint(
            id=DESTINATION_NODE_ID,
            latitude=request.destination.latitude,
            longitude=request.destination.longitude,
            entrance_id=request.destination.entrance_id,
        ),
    ]
    for node in candidates:
        endpoints.append(
            MatrixEndpoint(
                id=node.node_id,
                latitude=node.latitude,
                longitude=node.longitude,
                entrance_id=node.entrance_id,
            )
        )

    # Tile into M2-compliant blocks (<= 25 cells per compute_directed_matrix call)
    from app.core.config import settings as app_settings

    max_cells = max(1, int(getattr(app_settings, "routing_max_matrix_size", 25)))
    chunk = max(1, int(max_cells ** 0.5))
    edges: dict[tuple[str, str], TravelEdge | int] = {}
    net_ver = "v1"
    for i in range(0, len(endpoints), chunk):
        o_slice = endpoints[i : i + chunk]
        for j in range(0, len(endpoints), chunk):
            d_slice = endpoints[j : j + chunk]
            mat_req = MatrixRequest(
                origins=o_slice,
                destinations=d_slice,
                mode=request.travel_mode,
                departure_at=request.start_at,
            )
            res = compute_directed_matrix(mat_req, db)
            if res.network_version:
                net_ver = res.network_version
            for cell in res.cells:
                edges[(cell.origin_id, cell.destination_id)] = TravelEdge(
                    duration_sec=int(cell.duration_sec) if cell.duration_sec is not None else None,
                    distance_m=int(cell.distance_m) if cell.distance_m is not None else None,
                    status=cell.status,
                    is_estimated=(cell.status != "ok"),
                    network_version=res.network_version or net_ver,
                )
    return DictTravelMatrix(edges, network_version=net_ver), net_ver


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

    if request.solver_mode == "exhaustive":
        solved = exhaustive_solve(
            candidates, request, matrix,
            weights=weights,
            quality_blend=quality_blend,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )
    elif request.solver_mode == "greedy":
        solved = greedy_insertion_solve(
            candidates, request, matrix,
            weights=weights,
            quality_blend=quality_blend,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )
    else:
        solved = beam_search_solve(
            candidates, request, matrix,
            weights=weights,
            quality_blend=quality_blend,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )

    plans, runner_ups, pareto_count, dominated_count, fewer_reason = select_diverse_top_k(
        solved.scored_plans,
        request,
        k=5,
        use_pareto=use_pareto,
        use_mmr=use_mmr,
        data_version=data_version,
        network_version=network_version,
    )

    if db is not None and request.verify_final_routes and plans:
        scored_by_sig = {sc.canonical_signature: sc for sc in solved.scored_plans}
        plans, verified_net = verify_finalist_routes(
            db,
            plans,
            scored_by_sig,
            runner_ups,
            request,
            weights=weights,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )
        if verified_net != "v1":
            network_version = verified_net
        if len(plans) < 5 and fewer_reason is None:
            fewer_reason = (
                f"Sau kiểm tra tuyến đường thực M2 còn {len(plans)} phương án thỏa toàn bộ ràng buộc cứng."
            )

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
        infeasibility_reasons=solved.infeasibility_reasons if not plans else [],
        candidate_diagnostics=list(diagnostics or []),
        notices=list(notices or []),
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
) -> M5Top5Response:
    """End-to-end DB-backed M5 Top-5 optimizer consuming M1 catalog & M2 directed matrix."""
    notices: list[LocalText] = []
    candidates, diagnostics, data_version = generate_m5_candidates(
        db, request, max_candidates=24, now=now, booked_slot_ids=booked_slot_ids, notices=notices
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
    matrix, network_version = build_m2_matrix_lookup(db, request, candidates)
    return optimize_top5_from_candidates(
        request,
        candidates,
        matrix,
        db=db,
        allow_unknown_price=True,
        allow_unknown_hours=True,
        data_version=data_version,
        network_version=network_version,
        diagnostics=diagnostics,
        notices=notices,
    )
