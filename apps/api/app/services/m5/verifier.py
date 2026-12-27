"""M5-16: Final M2 detailed route verification, re-simulation, and runner-up backfill."""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from datetime import datetime

from sqlalchemy.orm import Session

from app.schemas.m5_planner import M5PlanCandidate, StructuredTripRequest
from app.schemas.routing import DetailedRouteRequest, RouteEndpoint
from app.services.m5.ranking import ScoredCandidate, select_diverse_top_k
from app.services.m5.scoring import DEFAULT_UTILITY_WEIGHTS, UtilityWeights, compute_utility
from app.services.m5.simulator import (
    DESTINATION_NODE_ID,
    ORIGIN_NODE_ID,
    CandidateNode,
    TravelEdge,
    TravelTimeLookup,
    simulate_sequence,
)
from app.services.routing_service import resolve_detailed_route

logger = logging.getLogger("urbannexa.m5.verifier")

# Per trip request, shared by every plan that is checked.
MAX_ROUTE_CALLS = 30
# ponytail: checked between calls, so one hanging call can overrun it by the provider's own timeout and retries;
# pass a shorter timeout down to the provider if that shows up in practice.
ROUTE_BUDGET_SEC = 3.0


class FinalRouteLookup:
    """Asks M2 `resolve_detailed_route` once per pair of points, for all the plans of one trip request.

    Once the service fails or the limits are reached, the remaining legs keep the local estimate, marked as such.
    """

    def __init__(
        self,
        db: Session | None,
        request: StructuredTripRequest,
        candidates: list[CandidateNode],
        estimates: TravelTimeLookup,
    ):
        self.db = db
        self.request = request
        self.nodes_by_id = {n.node_id: n for n in candidates}
        self.estimates = estimates
        self.network_version = "v1"
        self.known: dict[tuple, TravelEdge] = {}
        self.calls = 0
        self.spent_sec = 0.0
        self.failed = False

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
        origin, destination = self._endpoint(from_id), self._endpoint(to_id)
        pair = (
            origin.latitude, origin.longitude, origin.entrance_id,
            destination.latitude, destination.longitude, destination.entrance_id,
        )
        if pair in self.known:
            return self.known[pair]
        edge = None
        if not self.failed and self.calls < MAX_ROUTE_CALLS and self.spent_sec < ROUTE_BUDGET_SEC:
            edge = self._ask(origin, destination, departure_at)
        if edge is None:
            estimate = self.estimates.get_edge(from_id, to_id, departure_at)
            edge = replace(estimate, status="fallback_haversine", is_estimated=True)
        self.known[pair] = edge
        return edge

    def _ask(self, origin: RouteEndpoint, destination: RouteEndpoint, departure_at: datetime) -> TravelEdge | None:
        """The service's answer, "no such road" included; None when it could not answer."""
        req = DetailedRouteRequest(
            origin=origin,
            destination=destination,
            mode=self.request.travel_mode,
            departure_at=departure_at,
            require_wheelchair=self.request.require_wheelchair,
            include_maneuvers=False,
            include_context=False,
        )
        self.calls += 1
        started = time.perf_counter()
        try:
            res = resolve_detailed_route(req, self.db).route
        except Exception as error:  # whatever broke, the traveler still gets a plan
            self.failed = True
            logger.warning("Routing failed while checking final plans: %s", type(error).__name__)
            return None
        finally:
            self.spent_sec += time.perf_counter() - started
        if res.status == "unavailable":
            # A bad entrance concerns this leg only; anything else means the service is not answering.
            self.failed = res.reason_code != "ENTRANCE_UNAVAILABLE"
            logger.warning("Routing gave no answer while checking final plans: %s", res.reason_code)
            return None
        if res.network_version:
            self.network_version = res.network_version
        if res.status not in {"ok", "fallback_haversine"} or res.duration_sec is None:
            return TravelEdge(
                duration_sec=None,
                distance_m=None,
                status="unavailable",
                is_estimated=True,
                network_version=self.network_version,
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
            network_version=self.network_version,
        )


def verify_finalist_routes(
    routes: FinalRouteLookup,
    plans: list[M5PlanCandidate],
    scored_by_sig: dict[str, ScoredCandidate],
    runner_ups: list[ScoredCandidate],
    request: StructuredTripRequest,
    *,
    max_plans: int = 5,
    max_backfill_checks: int = 5,
    use_pareto: bool = True,
    use_mmr: bool = True,
    quality_blend: float = 0.0,
    weights: UtilityWeights = DEFAULT_UTILITY_WEIGHTS,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
) -> tuple[list[M5PlanCandidate], list[str]]:
    """Re-verify Top-5 finalists via M2 `resolve_detailed_route`; filter violations & backfill.

    Returns the plans that hold and why the others did not.
    """
    if not plans:
        return [], []
    reasons: list[str] = []

    def _check(cand: ScoredCandidate) -> ScoredCandidate | None:
        sim = simulate_sequence(
            cand.nodes,
            request,
            routes,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )
        if not sim.feasible:
            reasons.extend(sim.reason_codes)
            return None
        utility = compute_utility(cand.nodes, sim, request, weights=weights, quality_blend=quality_blend)
        return replace(cand, sim=sim, utility=utility)

    # Keep the original IDs for selected plans. Scores and similarity depend on
    # the checked journey times and the *new* order, so none of them carry over.
    ids = {plan.canonical_signature: plan.plan_id for plan in plans}
    pool = [checked for plan in plans if (checked := _check(scored_by_sig[plan.canonical_signature])) is not None]

    def rank() -> list[M5PlanCandidate]:
        selected, *_ = select_diverse_top_k(
            pool, request, k=max_plans, use_pareto=use_pareto, use_mmr=use_mmr,
            data_version=plans[0].data_version, network_version=routes.network_version,
        )
        for plan in selected:
            plan.plan_id = ids.get(plan.canonical_signature, plan.plan_id)
            plan.route_verified = all(leg.status == "ok" for leg in plan.legs)
        return selected

    selected = rank()
    # A reserve can miss the quality threshold or dominate an earlier choice.
    # Count only eligible alternatives towards the limit.
    for runner_up in runner_ups[:max_backfill_checks]:
        if len(selected) >= max_plans:
            break
        checked = _check(runner_up)
        if checked is not None:
            pool.append(checked)
            selected = rank()

    return selected, list(dict.fromkeys(reasons))
