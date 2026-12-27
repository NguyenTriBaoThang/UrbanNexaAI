"""M5-12 & M5-13: Submodular max-coverage fit F(P) and multi-objective utility U(P)."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.m5_planner import StructuredTripRequest, UtilityBreakdown
from app.services.m5.cost import compute_stop_cost
from app.services.m5.simulator import CandidateNode, SimulationResult
from app.services.place_facts import LEVEL_RESERVE_VND


@dataclass(frozen=True)
class UtilityWeights:
    fit: float = 0.55
    travel: float = 0.20
    budget: float = 0.15
    wait: float = 0.10
    formula_version: str = "m5-utility-v1"

    def effective_for_budget(self, budget_vnd: int) -> dict[str, float]:
        if budget_vnd == 0:
            denom = self.fit + self.travel + self.wait
            return {
                "fit": self.fit / denom,
                "travel": self.travel / denom,
                "wait": self.wait / denom,
            }
        denom = self.fit + self.travel + self.budget + self.wait
        return {
            "fit": self.fit / denom,
            "travel": self.travel / denom,
            "budget": self.budget / denom,
            "wait": self.wait / denom,
        }


DEFAULT_UTILITY_WEIGHTS = UtilityWeights()
TASTE_FORMULA_VERSION = "m5-utility-v2"


def blend_stop_fit(coverage_fit: float, nodes: list[CandidateNode]) -> float:
    """v2: with a taste every stop should suit the visitor, not only the best one per interest."""
    best = [max(0.0, min(1.0, max(node.group_fits.values(), default=0.0))) for node in nodes]
    return 0.6 * coverage_fit + 0.4 * sum(best) / len(best)


def unknown_price_reserve(nodes: list[CandidateNode], group_size: int) -> int:
    """v2: what stops of unknown price count for when plans are compared on cost. Never shown or added to a total."""
    unknown = sum(compute_stop_cost(node.pricing, group_size).is_unknown for node in nodes)
    return unknown * LEVEL_RESERVE_VND["vua"] * group_size


def compute_coverage_fit(
    nodes: list[CandidateNode],
    intent_weights: dict[str, float],
    *,
    prefer_poi_ids: set[str] | None = None,
    prefer_experience_ids: set[str] | None = None,
    quality_blend: float = 0.0,
    every_stop: bool = False,
    prefer_indoor: bool = False,
) -> tuple[float, dict[str, float]]:
    """Compute F(P) = sum_k w_k * max_{i in P} f_{i,k} with w_k >= 0, sum w_k = 1, f_{i,k} in [0, 1].

    Prevents double-counting identical demand groups across multiple stops.
    """
    if not nodes or not intent_weights:
        return 0.0, {}

    positive = {k: float(v) for k, v in intent_weights.items() if float(v) > 0}
    if not positive:
        return 0.0, {}
    w_sum = sum(positive.values())
    norm_w = {k: v / w_sum for k, v in positive.items()}

    coverage: dict[str, float] = {}
    for group_k in norm_w:
        best = 0.0
        for node in nodes:
            raw = float(node.group_fits.get(group_k, 0.0))
            clamped = max(0.0, min(1.0, raw))
            if clamped > best:
                best = clamped
        coverage[group_k] = best

    fit = sum(norm_w[k] * coverage[k] for k in norm_w)
    if every_stop:
        fit = blend_stop_fit(fit, nodes)

    # Optional bounded soft-preference & quality adjustment (disabled when quality_blend == 0.0)
    if quality_blend > 0.0 and nodes:
        avg_quality = sum(max(0.0, min(1.0, n.quality_score)) for n in nodes) / len(nodes)
        fit = (1.0 - quality_blend) * fit + quality_blend * avg_quality
    if prefer_poi_ids or prefer_experience_ids or prefer_indoor:
        pref_pois = prefer_poi_ids or set()
        pref_exps = prefer_experience_ids or set()
        hits = sum(
            1
            for n in nodes
            if (n.poi_id in pref_pois or (n.experience_id is not None and n.experience_id in pref_exps)
                or (prefer_indoor and n.is_indoor))
        )
        if hits > 0:
            fit = min(1.0, fit + min(0.03, 0.015 * hits))

    return max(0.0, min(1.0, fit)), coverage


def compute_utility(
    nodes: list[CandidateNode],
    sim: SimulationResult,
    request: StructuredTripRequest,
    *,
    weights: UtilityWeights = DEFAULT_UTILITY_WEIGHTS,
    quality_blend: float = 0.0,
) -> UtilityBreakdown:
    """Compute U = 0.55*F + 0.20*(1 - T_travel/H) + 0.15*(1 - C/B) + 0.10*(1 - T_wait/H).

    When B == 0, omits the budget component and renormalizes remaining weights to sum to 1.
    With a taste (v2), F also averages the fit of every stop and C reserves money for unknown prices.
    """
    horizon_sec = float(request.horizon_sec())
    intent_w = request.normalized_intent_weights()
    fit_score, coverage = compute_coverage_fit(
        nodes,
        intent_w,
        prefer_poi_ids=set(request.prefer_poi_ids),
        prefer_experience_ids=set(request.prefer_experience_ids),
        quality_blend=quality_blend,
        every_stop=request.has_taste(),
        prefer_indoor=request.prefer_indoor,
    )
    cost = sim.total_cost_vnd + (unknown_price_reserve(nodes, request.group_size) if request.has_taste() else 0)

    travel_eff = max(0.0, min(1.0, 1.0 - (sim.total_travel_sec / horizon_sec)))
    wait_eff = max(0.0, min(1.0, 1.0 - (sim.total_wait_sec / horizon_sec)))
    eff_weights = weights.effective_for_budget(request.budget_vnd)

    if request.budget_vnd == 0:
        budget_eff: float | None = None
        total_u = (
            eff_weights["fit"] * fit_score
            + eff_weights["travel"] * travel_eff
            + eff_weights["wait"] * wait_eff
        )
    else:
        budget_eff = max(0.0, min(1.0, 1.0 - (cost / float(request.budget_vnd))))
        total_u = (
            eff_weights["fit"] * fit_score
            + eff_weights["travel"] * travel_eff
            + eff_weights["budget"] * budget_eff
            + eff_weights["wait"] * wait_eff
        )

    return UtilityBreakdown(
        formula_version=TASTE_FORMULA_VERSION if request.has_taste() else weights.formula_version,
        fit_score=round(fit_score, 6),
        travel_efficiency=round(travel_eff, 6),
        budget_efficiency=round(budget_eff, 6) if budget_eff is not None else None,
        wait_efficiency=round(wait_eff, 6),
        weights_used={k: round(v, 6) for k, v in eff_weights.items()},
        coverage_by_group={k: round(v, 6) for k, v in coverage.items()},
        total_utility=round(max(0.0, min(1.0, total_u)), 6),
    )
