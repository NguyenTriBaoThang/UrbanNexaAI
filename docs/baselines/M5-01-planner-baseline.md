# M5-01 — Baseline Planner Audit & Freeze Record

**Date:** 2026-12-20  
**Baseline Commit:** `cbef683` (`main`)  
**Scope:** Freeze existing `/api/itineraries/suggestions` and `/api/itineraries/plan` behavior as the unmodified reference baseline for M5 benchmarking.

## 1. Frozen Baseline Architecture

| Component | Source File | Current Behavior |
|---|---|---|
| Suggestion Orchestrator | `apps/api/app/services/itinerary_suggestions.py` | Bounded BFS (`attempts < 40`, `len(options) < 5`) over 5 styles (`balanced`, `budget`, `nearby`, `relaxed`, `interests`) plus pin-relaxation subsets (`combinations`, cap 32) and single-stop exclusions (`excluded_experience_ids`). Deduplicates by `tuple(experience_id)` only. |
| Greedy Planner | `apps/api/app/services/planner_service.py` + `planner_engine.py` | Iterative greedy loop (`max 6 stops`, stops scanning after `5` unpinned candidates/step). Loads `Experience` rows in `Quận 1` with overlapping `ExperienceSlot`s only (cannot schedule `FREE_VISIT` POIs). |
| Routing Integration | `RoutingService.get_route` | Point-to-point POI-center lookup rounded to integer minutes (`duration_min`). Does not call M2 `compute_directed_matrix`, `select_entrance_for_poi`, or `resolve_detailed_route`. |
| Ranking | `RecommendationService` + `MLRankerService` / `ranker_baseline.py` | Additive tag match (`score`) with optional XGBoost/rule-baseline ranker + 0.08 community rating prior + Open-Meteo rain rule. No submodular coverage `F(P)`, no multi-objective utility `U(P)`, no Pareto dominance filter, no MMR diversity. |

## 2. Observed Baseline Limitations & Pin-Relaxation Cases

1. **Silent Pin Relaxation:** When `locked_experience_ids` or `locked_poi_ids` is infeasible (e.g. slot full or over budget), `suggest_itineraries()` iterates `lock_scenarios` and drops user pins, reporting `relaxed_experience_names` / `relaxed_poi_names`. Under M5 hard-constraint rules (`M5-08`), explicit `must_visit` items must NEVER be auto-dropped; instead the solver returns structured infeasibility reason codes.
2. **Additive Double-Counting:** Visiting three `food` experiences sums three food scores, starving secondary interests (`culture`, `handicraft`).
3. **No `FREE_VISIT` Support:** Public landmarks without `ExperienceSlot` rows cannot be included.
4. **No Buffer / Lunch-Break Simulation:** Minute-level checks miss exact arrival cutoffs (e.g. `10:01` vs `10:00` slot) and midday closing intervals.
5. **Replanning Inventory Gap:** `replanning_service.py` checks `AvailabilityService.can_fit()` without subtracting active seat holds (`held_seats_by_slot`).

## 3. Baseline Preservation Rule
- `apps/api/app/services/planner_service.py` and `apps/api/app/services/itinerary_suggestions.py` remain intact as `optimizer_mode="baseline"`.
- All M5 benchmarks (`scripts/run_m5_benchmark.py`) compare the frozen baseline against the new `apps/api/app/services/m5/` engine on identical catalog snapshots, time windows, travel matrices, and seeds.
