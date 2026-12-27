"""M5-09, M5-10, M5-11: Greedy baseline, Exhaustive Oracle, and Multi-Group Beam Search solvers."""

from __future__ import annotations

import random
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable

from app.schemas.m5_planner import SearchStatus, StructuredTripRequest
from app.services.m5.ranking import ScoredCandidate, build_canonical_signature
from app.services.m5.scoring import (
    DEFAULT_UTILITY_WEIGHTS, UtilityWeights, blend_stop_fit, compute_utility, unknown_price_reserve,
)
from app.services.m5.simulator import (
    DESTINATION_NODE_ID,
    ORIGIN_NODE_ID,
    CandidateNode,
    TravelTimeLookup,
    as_aware,
    simulate_sequence,
    simulate_step,
)


@dataclass
class SolverOutput:
    scored_plans: list[ScoredCandidate]
    search_status: SearchStatus
    infeasibility_reasons: list[str] = field(default_factory=list)
    expanded_states: int = 0
    elapsed_ms: float = 0.0


def _required_targets(request: StructuredTripRequest) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    return (
        frozenset(request.must_visit_poi_ids),
        frozenset(request.must_visit_experience_ids),
        frozenset(lock.slot_id for lock in request.locked_slots),
    )


def _satisfies_all_musts(
    nodes: list[CandidateNode],
    must_pois: frozenset[str],
    must_exps: frozenset[str],
    locked_slots: frozenset[str],
) -> bool:
    if must_pois and not must_pois.issubset({n.poi_id for n in nodes}):
        return False
    if must_exps and not must_exps.issubset({n.experience_id for n in nodes if n.experience_id}):
        return False
    if locked_slots and not locked_slots.issubset({n.slot_id for n in nodes if n.slot_id}):
        return False
    return True


def _remaining_must_count(
    visited_pois: frozenset[str],
    visited_exps: frozenset[str],
    visited_slots: frozenset[str],
    must_pois: frozenset[str],
    must_exps: frozenset[str],
    locked_slots: frozenset[str],
) -> int:
    """Admissible lower bound on additional stops needed to satisfy all remaining hard must targets."""
    return max(
        len(must_pois - visited_pois),
        len(must_exps - visited_exps),
        len(locked_slots - visited_slots),
    )


def _node_is_must(
    node: CandidateNode,
    must_pois: frozenset[str],
    must_exps: frozenset[str],
    locked_slots: frozenset[str],
) -> bool:
    return (
        node.poi_id in must_pois
        or (node.experience_id is not None and node.experience_id in must_exps)
        or (node.slot_id is not None and node.slot_id in locked_slots)
    )


def _validate_must_presence(
    candidates: list[CandidateNode],
    request: StructuredTripRequest,
) -> list[str]:
    reasons: list[str] = []
    avail_pois = {c.poi_id for c in candidates}
    avail_exps = {c.experience_id for c in candidates if c.experience_id}
    avail_slots = {c.slot_id for c in candidates if c.slot_id}
    for pid in request.must_visit_poi_ids:
        if pid not in avail_pois:
            reasons.append("MUST_VISIT_POI_NOT_AVAILABLE")
            break
    for eid in request.must_visit_experience_ids:
        if eid not in avail_exps:
            reasons.append("MUST_VISIT_EXPERIENCE_NOT_AVAILABLE")
            break
    for lock in request.locked_slots:
        if lock.slot_id not in avail_slots:
            reasons.append("LOCKED_SLOT_NOT_AVAILABLE")
            break
    return reasons


def greedy_insertion_solve(
    candidates: list[CandidateNode],
    request: StructuredTripRequest,
    matrix: TravelTimeLookup,
    *,
    weights: UtilityWeights = DEFAULT_UTILITY_WEIGHTS,
    quality_blend: float = 0.0,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
) -> SolverOutput:
    """M5-09: Deterministic greedy insertion baseline using the shared simulator."""
    t0 = time.perf_counter()
    missing = _validate_must_presence(candidates, request)
    if missing:
        return SolverOutput(
            scored_plans=[],
            search_status="complete_proven_infeasible",
            infeasibility_reasons=missing,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    must_pois, must_exps, locked_slots = _required_targets(request)
    # Deterministic order seeded by request.seed for ties
    rng = random.Random(request.seed)
    ordered = sorted(candidates, key=lambda n: (n.node_id, rng.random()))
    must_nodes = [n for n in ordered if _node_is_must(n, must_pois, must_exps, locked_slots)]
    opt_nodes = [n for n in ordered if not _node_is_must(n, must_pois, must_exps, locked_slots)]

    # Group must nodes by POI/slot requirement (pick best feasible representative per required target)
    seq: list[CandidateNode] = []
    used_pois: set[str] = set()
    failure_reasons: Counter[str] = Counter()

    # Sort must nodes by slot start time if booked, else earliest opening interval
    def _must_sort_key(n: CandidateNode):
        if n.slot_start_at:
            return (0, as_aware(n.slot_start_at))
        if n.opening_intervals:
            return (1, as_aware(n.opening_intervals[0].start_at))
        return (2, as_aware(request.start_at))

    for req_node in sorted(must_nodes, key=_must_sort_key):
        if req_node.poi_id in used_pois:
            continue
        best_pos_seq: list[CandidateNode] | None = None
        best_pos_u = -1.0
        for pos in range(len(seq) + 1):
            trial = seq[:pos] + [req_node] + seq[pos:]
            # Relax must-check while still inserting musts one by one; those in the trial stay required
            trial_req = request.model_copy(update={
                "must_visit_poi_ids": [p for p in request.must_visit_poi_ids if p in {n.poi_id for n in trial}],
                "must_visit_experience_ids": [
                    e for e in request.must_visit_experience_ids if e in {n.experience_id for n in trial}
                ],
                "locked_slots": [lock for lock in request.locked_slots if lock.slot_id in {n.slot_id for n in trial}],
            })
            sim = simulate_sequence(
                trial, trial_req, matrix,
                allow_unknown_price=allow_unknown_price,
                allow_unknown_hours=allow_unknown_hours,
            )
            if sim.feasible:
                u = compute_utility(trial, sim, request, weights=weights, quality_blend=quality_blend).total_utility
                if u > best_pos_u:
                    best_pos_u = u
                    best_pos_seq = trial
            else:
                failure_reasons.update(sim.reason_codes)
        if best_pos_seq is not None:
            seq = best_pos_seq
            used_pois.add(req_node.poi_id)

    plans: list[ScoredCandidate] = []
    expanded = 0

    # Greedily insert optional stops up to max_stops
    while len(seq) < request.max_stops:
        best_next: ScoredCandidate | None = None
        for cand in opt_nodes:
            if cand.poi_id in used_pois:
                continue
            for pos in range(len(seq) + 1):
                trial = seq[:pos] + [cand] + seq[pos:]
                expanded += 1
                sim = simulate_sequence(
                    trial, request, matrix,
                    allow_unknown_price=allow_unknown_price,
                    allow_unknown_hours=allow_unknown_hours,
                )
                if not sim.feasible:
                    failure_reasons.update(sim.reason_codes)
                    continue
                ub = compute_utility(trial, sim, request, weights=weights, quality_blend=quality_blend)
                sc = ScoredCandidate(
                    nodes=trial,
                    sim=sim,
                    utility=ub,
                    canonical_signature=build_canonical_signature(trial),
                )
                if len(trial) >= request.min_stops:
                    plans.append(sc)
                if best_next is None or sc.utility.total_utility > best_next.utility.total_utility:
                    best_next = sc
        if best_next is None:
            break
        seq = list(best_next.nodes)
        used_pois = {n.poi_id for n in seq}

    # Check if base sequence (musts only) is feasible
    if seq and len(seq) >= request.min_stops:
        sim = simulate_sequence(
            seq, request, matrix,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
        )
        if sim.feasible:
            ub = compute_utility(seq, sim, request, weights=weights, quality_blend=quality_blend)
            plans.append(
                ScoredCandidate(
                    nodes=seq,
                    sim=sim,
                    utility=ub,
                    canonical_signature=build_canonical_signature(seq),
                )
            )
        else:
            failure_reasons.update(sim.reason_codes)

    elapsed = (time.perf_counter() - t0) * 1000.0
    if not plans:
        reasons = [code for code, _ in failure_reasons.most_common(5)] or ["NO_FEASIBLE_PLAN"]
        return SolverOutput(
            scored_plans=[],
            search_status="beam_complete",
            infeasibility_reasons=reasons,
            expanded_states=expanded,
            elapsed_ms=elapsed,
        )
    return SolverOutput(
        scored_plans=plans,
        search_status="beam_complete",
        expanded_states=expanded,
        elapsed_ms=elapsed,
    )


def exhaustive_solve(
    candidates: list[CandidateNode],
    request: StructuredTripRequest,
    matrix: TravelTimeLookup,
    *,
    weights: UtilityWeights = DEFAULT_UTILITY_WEIGHTS,
    quality_blend: float = 0.0,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> SolverOutput:
    """M5-09: Exact DFS branch-and-bound exhaustive oracle for small instances."""
    t0 = time.perf_counter()
    deadline_perf = t0 + (request.time_budget_ms / 1000.0)
    missing = _validate_must_presence(candidates, request)
    if missing:
        return SolverOutput(
            scored_plans=[],
            search_status="complete_proven_infeasible",
            infeasibility_reasons=missing,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    must_pois, must_exps, locked_slots = _required_targets(request)
    ordered_cands = sorted(candidates, key=lambda n: n.node_id)
    results: list[ScoredCandidate] = []
    failure_reasons: Counter[str] = Counter()
    expanded = 0
    timed_out = False

    def dfs(
        seq: list[CandidateNode],
        visited_pois: frozenset[str],
        visited_exps: frozenset[str],
        visited_slots: frozenset[str],
        last_node_id: str,
        curr_time: datetime,
        curr_cost: int,
        allocated_slots: dict[str, int],
        last_meal_end_at: datetime | None,
        last_meal_required: bool,
    ) -> None:
        nonlocal expanded, timed_out
        if timed_out:
            return
        if time.perf_counter() > deadline_perf or (cancel_check is not None and cancel_check()):
            timed_out = True
            return

        rem_must = _remaining_must_count(
            visited_pois, visited_exps, visited_slots, must_pois, must_exps, locked_slots
        )
        slots_left = request.max_stops - len(seq)
        # Prune if we don't have enough remaining stop positions to visit all remaining musts
        if rem_must > slots_left:
            return

        if len(seq) >= request.min_stops and rem_must == 0:
            sim = simulate_sequence(
                seq, request, matrix,
                allow_unknown_price=allow_unknown_price,
                allow_unknown_hours=allow_unknown_hours,
            )
            if sim.feasible:
                ub = compute_utility(seq, sim, request, weights=weights, quality_blend=quality_blend)
                results.append(
                    ScoredCandidate(
                        nodes=list(seq),
                        sim=sim,
                        utility=ub,
                        canonical_signature=build_canonical_signature(seq),
                    )
                )
            else:
                failure_reasons.update(sim.reason_codes)

        if len(seq) >= request.max_stops:
            return

        for cand in ordered_cands:
            if cand.poi_id in visited_pois:
                continue
            expanded += 1
            step = simulate_step(
                from_node_id=last_node_id,
                depart_time=curr_time,
                candidate=cand,
                accumulated_cost_vnd=curr_cost,
                allocated_slots=allocated_slots,
                request=request,
                matrix=matrix,
                allow_unknown_price=allow_unknown_price,
                allow_unknown_hours=allow_unknown_hours,
                last_meal_end_at=last_meal_end_at,
                last_meal_required=last_meal_required,
            )
            if not step.feasible:
                if step.reason_code:
                    failure_reasons[step.reason_code] += 1
                continue
            assert step.departure_at is not None
            next_alloc = dict(allocated_slots)
            if cand.slot_id:
                next_alloc[cand.slot_id] = next_alloc.get(cand.slot_id, 0) + request.group_size
            dfs(
                seq + [cand],
                visited_pois | {cand.poi_id},
                visited_exps | ({cand.experience_id} if cand.experience_id else set()),
                visited_slots | ({cand.slot_id} if cand.slot_id else set()),
                cand.node_id,
                step.departure_at,
                curr_cost + step.stop_cost_vnd + step.transport_cost_vnd,
                next_alloc,
                step.last_meal_end_at,
                step.last_meal_required,
            )

    dfs(
        [],
        frozenset(),
        frozenset(),
        frozenset(),
        ORIGIN_NODE_ID,
        as_aware(request.start_at),
        0,
        {},
        *request.last_meal,
    )

    elapsed = (time.perf_counter() - t0) * 1000.0
    if timed_out:
        status: SearchStatus = "search_limit_reached"
    elif not results:
        status = "complete_proven_infeasible"
    else:
        status = "optimal_or_exhaustive"
    reasons = [code for code, _ in failure_reasons.most_common(5)] if not results else []
    if not results and not reasons:
        reasons = ["NO_FEASIBLE_PLAN"]
    return SolverOutput(
        scored_plans=results,
        search_status=status,
        infeasibility_reasons=reasons,
        expanded_states=expanded,
        elapsed_ms=elapsed,
    )


@dataclass
class _BeamState:
    nodes: list[CandidateNode]
    visited_pois: frozenset[str]
    visited_exps: frozenset[str]
    visited_slots: frozenset[str]
    last_node_id: str
    curr_time: datetime
    curr_cost: int
    total_travel_sec: int
    total_wait_sec: int
    allocated_slots: dict[str, int]
    coverage: dict[str, float]
    remaining_must: int
    heuristic_score: float
    signature: str
    primary_group: str
    last_meal_end_at: datetime | None = None
    last_meal_required: bool = False


def _beam_heuristic(
    nodes: list[CandidateNode],
    coverage: dict[str, float],
    intent_weights: dict[str, float],
    total_travel_sec: int,
    total_wait_sec: int,
    curr_cost: int,
    request: StructuredTripRequest,
    remaining_must: int,
    weights: UtilityWeights,
) -> float:
    horizon = float(request.horizon_sec())
    fit = sum(intent_weights[k] * coverage.get(k, 0.0) for k in intent_weights)
    if request.has_taste():
        fit = blend_stop_fit(fit, nodes)
        curr_cost += unknown_price_reserve(nodes, request.group_size)
    travel_eff = max(0.0, 1.0 - total_travel_sec / horizon)
    wait_eff = max(0.0, 1.0 - total_wait_sec / horizon)
    eff = weights.effective_for_budget(request.budget_vnd)
    if request.budget_vnd == 0:
        u = eff["fit"] * fit + eff["travel"] * travel_eff + eff["wait"] * wait_eff
    else:
        budget_eff = max(0.0, 1.0 - curr_cost / float(request.budget_vnd))
        u = eff["fit"] * fit + eff["travel"] * travel_eff + eff["budget"] * budget_eff + eff["wait"] * wait_eff
    # Reward completing must-visits promptly so states with musts stay in the beam
    must_bonus = -0.15 * remaining_must
    return u + must_bonus


def _run_beam_pass(
    candidates: list[CandidateNode],
    request: StructuredTripRequest,
    matrix: TravelTimeLookup,
    *,
    beam_width: int,
    deadline_perf: float,
    weights: UtilityWeights,
    quality_blend: float,
    allow_unknown_price: bool,
    allow_unknown_hours: bool,
    cancel_check: Callable[[], bool] | None,
) -> tuple[list[ScoredCandidate], Counter[str], int, bool, bool]:
    """Run one beam search pass; returns (plans, failure_reasons, expanded, timed_out, pruned_any)."""
    must_pois, must_exps, locked_slots = _required_targets(request)
    intent_w = request.normalized_intent_weights()
    ordered_cands = sorted(candidates, key=lambda n: n.node_id)
    effective_deadline = as_aware(request.end_at) - timedelta(minutes=request.buffer_min)

    last_meal_end_at, last_meal_required = request.last_meal
    initial_rem_must = len(must_pois) + len(must_exps) + len(locked_slots)
    beam: list[_BeamState] = [
        _BeamState(
            nodes=[],
            visited_pois=frozenset(),
            visited_exps=frozenset(),
            visited_slots=frozenset(),
            last_node_id=ORIGIN_NODE_ID,
            curr_time=as_aware(request.start_at),
            curr_cost=0,
            total_travel_sec=0,
            total_wait_sec=0,
            allocated_slots={},
            coverage={k: 0.0 for k in intent_w},
            remaining_must=initial_rem_must,
            heuristic_score=0.0,
            signature="",
            primary_group="root",
            last_meal_end_at=last_meal_end_at,
            last_meal_required=last_meal_required,
        )
    ]

    completed: dict[str, ScoredCandidate] = {}
    failure_reasons: Counter[str] = Counter()
    expanded = 0
    timed_out = False
    pruned_any = False

    for depth in range(1, request.max_stops + 1):
        if time.perf_counter() > deadline_perf or (cancel_check is not None and cancel_check()):
            timed_out = True
            break

        next_states: list[_BeamState] = []
        remaining_slots_after = request.max_stops - depth

        for state in beam:
            if time.perf_counter() > deadline_perf or (cancel_check is not None and cancel_check()):
                timed_out = True
                break

            for cand in ordered_cands:
                if cand.poi_id in state.visited_pois:
                    continue
                expanded += 1
                next_pois = state.visited_pois | {cand.poi_id}
                next_exps = state.visited_exps | ({cand.experience_id} if cand.experience_id else set())
                next_slots = state.visited_slots | ({cand.slot_id} if cand.slot_id else set())
                next_rem_must = _remaining_must_count(
                    next_pois, next_exps, next_slots, must_pois, must_exps, locked_slots
                )
                if next_rem_must > remaining_slots_after:
                    continue

                step = simulate_step(
                    from_node_id=state.last_node_id,
                    depart_time=state.curr_time,
                    candidate=cand,
                    accumulated_cost_vnd=state.curr_cost,
                    allocated_slots=state.allocated_slots,
                    request=request,
                    matrix=matrix,
                    allow_unknown_price=allow_unknown_price,
                    allow_unknown_hours=allow_unknown_hours,
                    last_meal_end_at=state.last_meal_end_at,
                    last_meal_required=state.last_meal_required,
                )
                if not step.feasible:
                    if step.reason_code:
                        failure_reasons[step.reason_code] += 1
                    continue
                assert step.departure_at is not None

                next_nodes = state.nodes + [cand]
                next_cost = state.curr_cost + step.stop_cost_vnd + step.transport_cost_vnd
                next_travel = state.total_travel_sec + step.travel_sec
                next_wait = state.total_wait_sec + step.wait_sec
                next_alloc = dict(state.allocated_slots)
                if cand.slot_id:
                    next_alloc[cand.slot_id] = next_alloc.get(cand.slot_id, 0) + request.group_size
                next_cov = {
                    k: max(state.coverage.get(k, 0.0), max(0.0, min(1.0, float(cand.group_fits.get(k, 0.0)))))
                    for k in intent_w
                }
                sig = build_canonical_signature(next_nodes)

                # If all musts satisfied and min_stops reached, evaluate full plan (including return leg)
                if depth >= request.min_stops and next_rem_must == 0:
                    ret_edge = matrix.get_edge(cand.node_id, DESTINATION_NODE_ID, step.departure_at)
                    if ret_edge.status == "unavailable" or ret_edge.duration_sec is None:
                        failure_reasons["RETURN_ROUTE_UNREACHABLE"] += 1
                    elif step.departure_at + timedelta(seconds=int(ret_edge.duration_sec)) > effective_deadline:
                        failure_reasons[
                            "BUFFER_DEADLINE_EXCEEDED" if request.buffer_min > 0 else "DEADLINE_EXCEEDED"
                        ] += 1
                    else:
                        sim = simulate_sequence(
                            next_nodes, request, matrix,
                            allow_unknown_price=allow_unknown_price,
                            allow_unknown_hours=allow_unknown_hours,
                        )
                        if sim.feasible:
                            ub = compute_utility(next_nodes, sim, request, weights=weights, quality_blend=quality_blend)
                            prev_c = completed.get(sig)
                            if prev_c is None or ub.total_utility > prev_c.utility.total_utility:
                                completed[sig] = ScoredCandidate(
                                    nodes=next_nodes,
                                    sim=sim,
                                    utility=ub,
                                    canonical_signature=sig,
                                )
                        else:
                            failure_reasons.update(sim.reason_codes)

                # Determine primary group bucket for multi-group beam diversity
                best_g = max(intent_w.keys(), key=lambda g: next_cov.get(g, 0.0)) if intent_w else "general"
                h_score = _beam_heuristic(
                    next_nodes, next_cov, intent_w, next_travel, next_wait, next_cost, request, next_rem_must, weights
                )
                next_states.append(
                    _BeamState(
                        nodes=next_nodes,
                        visited_pois=next_pois,
                        visited_exps=next_exps,
                        visited_slots=next_slots,
                        last_node_id=cand.node_id,
                        curr_time=step.departure_at,
                        curr_cost=next_cost,
                        total_travel_sec=next_travel,
                        total_wait_sec=next_wait,
                        allocated_slots=next_alloc,
                        coverage=next_cov,
                        remaining_must=next_rem_must,
                        heuristic_score=h_score,
                        signature=sig,
                        primary_group=f"{best_g}:{next_rem_must}:{cand.category}",
                        last_meal_end_at=step.last_meal_end_at,
                        last_meal_required=step.last_meal_required,
                    )
                )

        if not next_states:
            break

        # Dominance collapsing within same (last_node_id, visited_pois, remaining_must, last meal):
        # states whose last meal differs in end time or being asked for allow different next stops.
        best_by_key: dict[tuple[str, frozenset[str], int, datetime | None, bool], _BeamState] = {}
        for st in next_states:
            dkey = (st.last_node_id, st.visited_pois, st.remaining_must, st.last_meal_end_at, st.last_meal_required)
            prev = best_by_key.get(dkey)
            if prev is None:
                best_by_key[dkey] = st
            else:
                # Non-exact heuristic collapsing -> mark pruned_any so we never falsely claim proven_infeasible
                pruned_any = True
                if (
                    st.heuristic_score > prev.heuristic_score + 1e-9
                    or (
                        abs(st.heuristic_score - prev.heuristic_score) <= 1e-9
                        and (st.curr_time, st.curr_cost, st.signature) < (prev.curr_time, prev.curr_cost, prev.signature)
                    )
                ):
                    best_by_key[dkey] = st
        deduped_states = list(best_by_key.values())

        # Multi-group beam retention: guarantee representation across distinct group/category buckets
        if len(deduped_states) > beam_width:
            pruned_any = True
            buckets: dict[str, list[_BeamState]] = {}
            for st in deduped_states:
                buckets.setdefault(st.primary_group, []).append(st)
            for b_list in buckets.values():
                b_list.sort(key=lambda s: (-s.heuristic_score, s.signature))

            selected: list[_BeamState] = []
            selected_sigs: set[str] = set()
            # Round-robin across buckets first so rare categories survive
            per_bucket_quota = max(1, beam_width // max(1, len(buckets) * 2))
            for b_key in sorted(buckets):
                for st in buckets[b_key][:per_bucket_quota]:
                    if len(selected) < beam_width and st.signature not in selected_sigs:
                        selected.append(st)
                        selected_sigs.add(st.signature)
            # Fill remaining beam slots by global heuristic score
            if len(selected) < beam_width:
                rest = [s for s in deduped_states if s.signature not in selected_sigs]
                rest.sort(key=lambda s: (-s.heuristic_score, s.signature))
                selected.extend(rest[: beam_width - len(selected)])
            beam = selected
        else:
            deduped_states.sort(key=lambda s: (-s.heuristic_score, s.signature))
            beam = deduped_states

    return list(completed.values()), failure_reasons, expanded, timed_out, pruned_any


def beam_search_solve(
    candidates: list[CandidateNode],
    request: StructuredTripRequest,
    matrix: TravelTimeLookup,
    *,
    weights: UtilityWeights = DEFAULT_UTILITY_WEIGHTS,
    quality_blend: float = 0.0,
    allow_unknown_price: bool = False,
    allow_unknown_hours: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> SolverOutput:
    """M5-10 & M5-11: Configurable multi-group beam search with adaptive widening & timeout."""
    t0 = time.perf_counter()
    deadline_perf = t0 + (request.time_budget_ms / 1000.0)
    missing = _validate_must_presence(candidates, request)
    if missing:
        return SolverOutput(
            scored_plans=[],
            search_status="complete_proven_infeasible",
            infeasibility_reasons=missing,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    plans, reasons, expanded, timed_out, pruned_any = _run_beam_pass(
        candidates,
        request,
        matrix,
        beam_width=request.beam_width,
        deadline_perf=deadline_perf,
        weights=weights,
        quality_blend=quality_blend,
        allow_unknown_price=allow_unknown_price,
        allow_unknown_hours=allow_unknown_hours,
        cancel_check=cancel_check,
    )

    expanded_pass = False
    # M5-11: Adaptive widening if fewer than 5 distinct plans found and beam pruned states & time left
    if len(plans) < 5 and pruned_any and not timed_out and time.perf_counter() < deadline_perf:
        wider = min(512, max(request.beam_width * 2, 128))
        plans2, reasons2, expanded2, timed_out2, pruned_any2 = _run_beam_pass(
            candidates,
            request,
            matrix,
            beam_width=wider,
            deadline_perf=deadline_perf,
            weights=weights,
            quality_blend=quality_blend,
            allow_unknown_price=allow_unknown_price,
            allow_unknown_hours=allow_unknown_hours,
            cancel_check=cancel_check,
        )
        expanded += expanded2
        expanded_pass = True
        if len(plans2) >= len(plans):
            plans = plans2
            reasons = reasons2
        timed_out = timed_out2
        pruned_any = pruned_any2

    elapsed = (time.perf_counter() - t0) * 1000.0
    if timed_out:
        status: SearchStatus = "search_limit_reached"
    elif not plans:
        # Only declare proven infeasible when neither timeout nor beam pruning occurred
        status = "complete_proven_infeasible" if not pruned_any else "search_limit_reached"
    elif expanded_pass:
        status = "beam_expanded"
    else:
        status = "beam_complete"

    infeas = [code for code, _ in reasons.most_common(5)] if not plans else []
    if not plans and not infeas:
        infeas = ["NO_FEASIBLE_PLAN"]
    return SolverOutput(
        scored_plans=plans,
        search_status=status,
        infeasibility_reasons=infeas,
        expanded_states=expanded,
        elapsed_ms=elapsed,
    )
