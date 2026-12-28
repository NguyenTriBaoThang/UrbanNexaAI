"""M5-14 & M5-15: Canonical deduplication, Pareto dominance filtering, and MMR Top-5 diversity."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from app.schemas.m5_planner import M5PlanCandidate, StructuredTripRequest, UtilityBreakdown
from app.services.m5.simulator import CandidateNode, SimulationResult


_EPS = 1e-9


@dataclass
class ScoredCandidate:
    nodes: list[CandidateNode]
    sim: SimulationResult
    utility: UtilityBreakdown
    canonical_signature: str
    pareto_nondominated: bool = True


def build_canonical_signature(nodes: list[CandidateNode]) -> str:
    """Canonical signature across POI, experience, slot, and visit order."""
    parts = [f"{n.poi_id}:{n.experience_id or '-'}:{n.slot_id or '-'}" for n in nodes]
    return "->".join(parts)


def deduplicate_scored(candidates: list[ScoredCandidate]) -> list[ScoredCandidate]:
    """Keep the highest-utility representative per canonical signature."""
    best_by_sig: dict[str, ScoredCandidate] = {}
    for cand in candidates:
        prev = best_by_sig.get(cand.canonical_signature)
        if prev is None or cand.utility.total_utility > prev.utility.total_utility + _EPS:
            best_by_sig[cand.canonical_signature] = cand
    return list(best_by_sig.values())


def _unknown_price_pois(cand: ScoredCandidate) -> set[str]:
    return {stop.poi_id for stop in cand.sim.stops if stop.cost_basis == "unknown"}


def _uses_fallback(cand: ScoredCandidate) -> bool:
    return any(leg.status != "ok" for leg in cand.sim.legs)


def _pareto_axes(cand: ScoredCandidate) -> tuple[tuple[float, int, int, int], set[str], bool]:
    """(fit↑, -cost↑, -travel↑, -wait↑) and the stops the cost leaves out."""
    sim = cand.sim
    return (cand.utility.fit_score, -sim.total_cost_vnd, -sim.total_travel_sec, -sim.total_wait_sec), _unknown_price_pois(cand), _uses_fallback(cand)


def _beats(a: tuple, b: tuple) -> bool:
    """True iff `a` is >= `b` on every axis and strictly better on >= 1."""
    (va, unknown_a, fallback_a), (vb, unknown_b, fallback_b) = a, b
    # The total leaves unknown prices out, so `a` is only known to cost no more when `b` leaves out the same stops.
    return (
        # A straight-line estimate cannot establish dominance over a routed journey.
        (not fallback_a or fallback_b) and unknown_a <= unknown_b and va != vb
        and va[0] >= vb[0] and va[1] >= vb[1] and va[2] >= vb[2] and va[3] >= vb[3]
    )


def _dominates(a: ScoredCandidate, b: ScoredCandidate) -> bool:
    return _beats(_pareto_axes(a), _pareto_axes(b))


def filter_pareto_nondominated(candidates: list[ScoredCandidate]) -> tuple[list[ScoredCandidate], int]:
    """Filter dominated plans on (fit↑, cost↓, travel↓, wait↓), preserving exact ties."""
    front: list[tuple] = []
    # Best first: whatever beats a plan comes before it, so comparing with the front so far is enough.
    for axes, cand in sorted(((_pareto_axes(c), c) for c in candidates), key=lambda item: item[0][0], reverse=True):
        cand.pareto_nondominated = not any(_beats(other, axes) for other in front)
        if cand.pareto_nondominated:
            front.append(axes)
    nondominated = [c for c in candidates if c.pareto_nondominated]
    return nondominated, len(candidates) - len(nondominated)


def optional_poi_set(cand: ScoredCandidate, must_poi_ids: set[str], must_exp_ids: set[str], locked_slot_ids: set[str]) -> set[str]:
    """Return optional POIs only, excluding mandatory must-visit stops from overlap penalties."""
    result: set[str] = set()
    for node in cand.nodes:
        is_must = (
            node.poi_id in must_poi_ids
            or (node.experience_id is not None and node.experience_id in must_exp_ids)
            or (node.slot_id is not None and node.slot_id in locked_slot_ids)
        )
        if not is_must:
            result.add(node.poi_id)
    return result


def jaccard_optional(set_a: set[str], set_b: set[str]) -> float:
    if not set_a and not set_b:
        return 0.0
    union = set_a | set_b
    return len(set_a & set_b) / len(union) if union else 0.0


def _describe_strengths_and_tradeoffs(
    cand: ScoredCandidate,
    pool: list[ScoredCandidate],
    request: StructuredTripRequest,
) -> tuple[list[str], list[str], str]:
    strengths: list[str] = []
    trade_offs: list[str] = []

    any_unknown = bool(_unknown_price_pois(cand))
    # A plan with an unknown price is never the cheapest one, nor the one others are measured against.
    cheapest = None if any_unknown else min(
        (c for c in pool if not _unknown_price_pois(c)), key=lambda c: c.sim.total_cost_vnd,
    )
    any_level = any(s.cost_basis == "level" for s in cand.sim.stops)
    min_travel = min(c.sim.total_travel_sec for c in pool)
    max_fit = max(c.utility.fit_score for c in pool)
    min_wait = min(c.sim.total_wait_sec for c in pool)

    if cand.utility.fit_score >= max_fit - 0.005:
        strengths.append(f"Độ phù hợp sở thích cao nhất ({cand.utility.fit_score:.2f})")
    if cheapest is not None:
        extra = cand.sim.total_cost_vnd - cheapest.sim.total_cost_vnd
        if extra <= 0:
            strengths.append(f"Tiết kiệm chi phí nhất ({'ước tính ' if any_level else ''}{cand.sim.total_cost_vnd:,} ₫)")
        else:
            estimated = any_level or any(s.cost_basis == "level" for s in cheapest.sim.stops)
            trade_offs.append(f"Chi phí cao hơn phương án rẻ nhất {'ước tính ' if estimated else ''}{extra:,} ₫")
    if cand.sim.total_travel_sec <= min_travel:
        strengths.append(f"Thời gian di chuyển ngắn nhất ({round(cand.sim.total_travel_sec / 60)} phút)")
    elif cand.sim.total_travel_sec - min_travel >= 120:
        trade_offs.append(
            f"Di chuyển nhiều hơn phương án ngắn nhất {round((cand.sim.total_travel_sec - min_travel) / 60)} phút"
        )
    if cand.sim.total_wait_sec <= min_wait and cand.sim.total_wait_sec == 0:
        strengths.append("Không phát sinh thời gian chờ")
    elif cand.sim.total_wait_sec >= 600:
        trade_offs.append(f"Có thời gian chờ {round(cand.sim.total_wait_sec / 60)} phút trước ca/giờ mở cửa")

    if not strengths:
        strengths.append(f"Cân bằng tốt giữa sở thích ({cand.utility.fit_score:.2f}) và lịch trình")

    all_verified = all(s.trust == "verified" for s in cand.sim.stops)
    if all_verified and not any_unknown and not any_level:
        confidence = "high"
    elif any_unknown:
        confidence = "low"
        trade_offs.append("Có điểm chưa xác minh đầy đủ chi phí hoặc khung giờ")
    else:
        confidence = "medium"

    return strengths, trade_offs, confidence


def build_plan(
    cand: ScoredCandidate, pool: list[ScoredCandidate], request: StructuredTripRequest, **fields
) -> M5PlanCandidate:
    """The plan shown to the traveler, described against the plans in `pool`."""
    strengths, trade_offs, confidence = _describe_strengths_and_tradeoffs(cand, pool, request)
    return M5PlanCandidate(
        version=1,
        canonical_signature=cand.canonical_signature,
        stops=cand.sim.stops,
        legs=cand.sim.legs,
        total_cost_vnd=cand.sim.total_cost_vnd,
        total_travel_sec=cand.sim.total_travel_sec,
        total_wait_sec=cand.sim.total_wait_sec,
        total_service_sec=cand.sim.total_service_sec,
        estimated_return_at=cand.sim.estimated_return_at or request.end_at,
        buffer_min=request.buffer_min,
        utility=cand.utility,
        pareto_nondominated=cand.pareto_nondominated,
        strengths=strengths,
        trade_offs=trade_offs,
        confidence_level=confidence,  # type: ignore[arg-type]
        **fields,
    )


def select_diverse_top_k(
    candidates: list[ScoredCandidate],
    request: StructuredTripRequest,
    *,
    k: int = 5,
    use_pareto: bool = True,
    use_mmr: bool = True,
    data_version: str = "v1",
    network_version: str = "v1",
) -> tuple[list[M5PlanCandidate], list[ScoredCandidate], int, int, str | None]:
    """Deduplicate, Pareto-filter, apply quality band Δ, and select Top-K via MMR.

    Returns: (selected_plans, remaining_ranked_pool, pareto_count, dominated_count, fewer_than_five_reason)
    """
    deduped = deduplicate_scored(candidates)
    if not deduped:
        return [], [], 0, 0, "Không có phương án khả thi nào thỏa toàn bộ ràng buộc cứng."

    if use_pareto:
        working, dominated_count = filter_pareto_nondominated(deduped)
    else:
        working, dominated_count = list(deduped), 0
    pareto_count = len(working)

    # Sort deterministically by (-total_utility, canonical_signature)
    working.sort(key=lambda c: (-c.utility.total_utility, c.canonical_signature))
    best_u = working[0].utility.total_utility

    # Quality band: keep candidates with U_best - U <= quality_delta
    in_band = [c for c in working if (best_u - c.utility.total_utility) <= request.quality_delta + _EPS]
    out_of_band = working[len(in_band):]  # sorted by utility, so the band is its head

    must_pois = set(request.must_visit_poi_ids)
    must_exps = set(request.must_visit_experience_ids)
    locked_slots = {lock.slot_id for lock in request.locked_slots}
    opt_sets = {c.canonical_signature: optional_poi_set(c, must_pois, must_exps, locked_slots) for c in in_band}

    selected_scored: list[tuple[ScoredCandidate, float | None, float]] = []
    # Among comparable plans make the default selection one with a route
    # for every leg. Within each group the utility order is stable.
    remaining = sorted(in_band, key=_uses_fallback)
    lam = request.mmr_lambda

    while remaining and len(selected_scored) < k:
        if not selected_scored or not use_mmr:
            chosen = remaining.pop(0)
            max_j = 0.0
            if selected_scored:
                chosen_opt = opt_sets[chosen.canonical_signature]
                max_j = max(
                    jaccard_optional(chosen_opt, opt_sets[prev.canonical_signature])
                    for prev, _, _ in selected_scored
                )
            selected_scored.append((chosen, chosen.utility.total_utility if not selected_scored else None, max_j))
        else:
            best_idx = 0
            best_key: tuple[float, float, str] | None = None
            best_mmr = -1e9
            best_max_j = 0.0
            for idx, cand in enumerate(remaining):
                cand_opt = opt_sets[cand.canonical_signature]
                max_j = max(
                    jaccard_optional(cand_opt, opt_sets[prev.canonical_signature])
                    for prev, _, _ in selected_scored
                )
                mmr_val = lam * cand.utility.total_utility - (1.0 - lam) * max_j
                # Deterministic tie-break: higher MMR, then higher U, then smaller signature
                sort_key = (round(mmr_val, 10), round(cand.utility.total_utility, 10), "")
                if best_key is None or (
                    (sort_key[0], sort_key[1]) > (best_key[0], best_key[1])
                    or (
                        (sort_key[0], sort_key[1]) == (best_key[0], best_key[1])
                        and cand.canonical_signature < remaining[best_idx].canonical_signature
                    )
                ):
                    best_key = sort_key
                    best_idx = idx
                    best_mmr = mmr_val
                    best_max_j = max_j
            chosen = remaining.pop(best_idx)
            selected_scored.append((chosen, round(best_mmr, 6), round(best_max_j, 6)))

    # The traveler can compare only the plans shown, never a discarded runner-up.
    visible = [cand for cand, _, _ in selected_scored]
    plans: list[M5PlanCandidate] = []
    for rank_idx, (cand, mmr_val, max_j) in enumerate(selected_scored, start=1):
        plans.append(
            build_plan(
                cand, visible, request,
                plan_id=f"plan-{uuid4().hex[:12]}",
                rank=rank_idx,
                mmr_score=mmr_val,
                max_jaccard_to_prior=max_j,
                data_version=data_version,
                network_version=network_version,
            )
        )

    fewer_reason: str | None = None
    if len(plans) < k:
        if out_of_band:
            fewer_reason = (
                f"Chỉ có {len(plans)} phương án khác biệt nằm trong ngưỡng chất lượng Δ≤{request.quality_delta:.2f} "
                f"so với phương án tốt nhất ({len(out_of_band)} phương án khác có điểm thấp hơn đáng kể). Không tạo phương án trùng lặp."
            )
        else:
            fewer_reason = (
                f"Chỉ tìm thấy {len(plans)} phương án không trùng lặp thỏa toàn bộ ràng buộc cứng "
                "(khung giờ, ca đặt chỗ, ngân sách, điểm bắt buộc). Không bịa thêm cho đủ 5."
            )

    runner_ups = remaining + out_of_band
    return plans, runner_ups, pareto_count, dominated_count, fewer_reason
