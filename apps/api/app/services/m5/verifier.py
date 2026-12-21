"""M5-16: Final M2 detailed route verification, re-simulation, and runner-up backfill."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4
from sqlalchemy.orm import Session

from app.schemas.m5_planner import M5PlanCandidate, StructuredTripRequest
from app.schemas.routing import DetailedRouteRequest, RouteEndpoint
from app.services.m5.ranking import ScoredCandidate
from app.services.m5.scoring import DEFAULT_UTILITY_WEIGHTS, UtilityWeights, compute_utility
from app.services.m5.simulator import (
    DESTINATION_NODE_ID,
    ORIGIN_NODE_ID,
    CandidateNode,
    TravelEdge,
    simulate_sequence,
)
from app.services.routing_service import resolve_detailed_route


class _LiveM2RouteLookup:
    """Calls M2 `resolve_detailed_route` on-demand for finalist leg verification."""

    def __init__(self, db: Session, request: StructuredTripRequest, nodes_by_id: dict[str, CandidateNode]):
        self.db = db
        self.request = request
        self.nodes_by_id = nodes_by_id
        self.network_version = "v1"

    def _endpoint(self, node_id: str) -> RouteEndpoint:
        if node_id == ORIGIN_NODE_ID:
            return RouteEndpoint(
                id=self.request.origin.poi_id or ORIGIN_NODE_ID,
                latitude=self.request.origin.latitude,
                longitude=self.request.origin.longitude,
                entrance_id=self.request.origin.entrance_id,
            )
        if node_id == DESTINATION_NODE_ID:
            return RouteEndpoint(
                id=self.request.destination.poi_id or DESTINATION_NODE_ID,
                latitude=self.request.destination.latitude,
                longitude=self.request.destination.longitude,
                entrance_id=self.request.destination.entrance_id,
            )
        node = self.nodes_by_id[node_id]
        return RouteEndpoint(
            id=node.poi_id,
            latitude=node.latitude,
            longitude=node.longitude,
            entrance_id=node.entrance_id,
        )

    def get_edge(self, from_id: str, to_id: str, departure_at: datetime) -> TravelEdge:
        if from_id == to_id:
            return TravelEdge(duration_sec=0, distance_m=0, status="ok", network_version=self.network_version)
        req = DetailedRouteRequest(
            origin=self._endpoint(from_id),
            destination=self._endpoint(to_id),
            mode=self.request.travel_mode,
            departure_at=departure_at,
            require_wheelchair=self.request.require_wheelchair,
            include_maneuvers=False,
            include_context=False,
        )
        res_det = resolve_detailed_route(req, self.db)
        res = res_det.route
        if res.network_version:
            self.network_version = res.network_version
        if res.status not in {"ok", "fallback_haversine"} or res.duration_sec is None:
            return TravelEdge(
                duration_sec=None,
                distance_m=None,
                status="unavailable",
                is_estimated=True,
                network_version=res.network_version or self.network_version,
            )
        polyline: list[tuple[float, float]] | None = None
        if res.geometry is not None and getattr(res.geometry, "coordinates", None):
            polyline = [(float(pt[1]), float(pt[0])) for pt in res.geometry.coordinates if len(pt) >= 2]
        return TravelEdge(
            duration_sec=int(res.duration_sec),
            distance_m=int(res.distance_m) if res.distance_m is not None else None,
            status=res.status,
            is_estimated=(res.status != "ok" or not bool(res.is_realtime)),
            polyline=polyline,
            network_version=res.network_version or self.network_version,
        )


def verify_finalist_routes(
    db: Session | None,
    plans: list[M5PlanCandidate],
    scored_by_sig: dict[str, ScoredCandidate],
    runner_ups: list[ScoredCandidate],
    request: StructuredTripRequest,
    *,
    max_plans: int = 5,
    max_backfill_checks: int = 5,
    weights: UtilityWeights = DEFAULT_UTILITY_WEIGHTS,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
) -> tuple[list[M5PlanCandidate], str]:
    """Re-verify Top-5 finalists via M2 `resolve_detailed_route`; filter violations & backfill."""
    if db is None or not request.verify_final_routes:
        return plans, "v1"

    verified: list[M5PlanCandidate] = []
    network_version = "v1"

    def _verify_one(plan: M5PlanCandidate, sc: ScoredCandidate) -> M5PlanCandidate | None:
        nonlocal network_version
        nodes_by_id = {n.node_id: n for n in sc.nodes}
        lookup = _LiveM2RouteLookup(db, request, nodes_by_id)
        sim = simulate_sequence(
            sc.nodes,
            request,
            lookup,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )
        if lookup.network_version != "v1":
            network_version = lookup.network_version
        if not sim.feasible:
            return None
        new_u = compute_utility(sc.nodes, sim, request, weights=weights)
        return plan.model_copy(
            update={
                "stops": sim.stops,
                "legs": sim.legs,
                "total_cost_vnd": sim.total_cost_vnd,
                "total_travel_sec": sim.total_travel_sec,
                "total_wait_sec": sim.total_wait_sec,
                "total_service_sec": sim.total_service_sec,
                "estimated_return_at": sim.estimated_return_at or plan.estimated_return_at,
                "utility": new_u,
                "route_verified": all(leg.status == "ok" for leg in sim.legs),
                "network_version": network_version,
            }
        )

    for plan in plans:
        sc = scored_by_sig.get(plan.canonical_signature)
        if sc is None:
            continue
        checked = _verify_one(plan, sc)
        if checked is not None:
            verified.append(checked)

    # Backfill from runner-ups within bounded retry budget if any finalist failed real-route verification
    checks = 0
    for ru in runner_ups:
        if len(verified) >= max_plans or checks >= max_backfill_checks:
            break
        checks += 1
        nodes_by_id = {n.node_id: n for n in ru.nodes}
        lookup = _LiveM2RouteLookup(db, request, nodes_by_id)
        sim = simulate_sequence(
            ru.nodes,
            request,
            lookup,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )
        if not sim.feasible:
            continue
        new_u = compute_utility(ru.nodes, sim, request, weights=weights)
        verified.append(
            M5PlanCandidate(
                plan_id=f"plan-bf-{uuid4().hex[:12]}",
                version=1,
                rank=len(verified) + 1,
                canonical_signature=ru.canonical_signature,
                stops=sim.stops,
                legs=sim.legs,
                total_cost_vnd=sim.total_cost_vnd,
                total_travel_sec=sim.total_travel_sec,
                total_wait_sec=sim.total_wait_sec,
                total_service_sec=sim.total_service_sec,
                estimated_return_at=sim.estimated_return_at or request.end_at,
                buffer_min=request.buffer_min,
                utility=new_u,
                pareto_nondominated=ru.pareto_nondominated,
                route_verified=all(leg.status == "ok" for leg in sim.legs),
                network_version=lookup.network_version,
            )
        )

    for idx, p in enumerate(verified, start=1):
        p.rank = idx
    return verified, network_version
