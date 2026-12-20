# M5 — Multi-Objective Slot-Aware Itinerary Optimization & Top 5 Design Specification

**Date:** 2026-12-20  
**Work Package:** M5 (`M5-01` – `M5-32`)  
**Pilot Scope:** Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh (TP. Hồ Chí Minh)  
**Contract Baseline:** `1.0.0-m0` (`docs/contracts/module_contracts.json`, `0031_m0_frame_schema`, M1 Geo Catalog, M2 Routing/ETA)

---

## 1. Intent & Why

Conventional travel planners either treat venues as static open pins or greedily pick a single schedule without accounting for discrete arrival slots, finite seat capacities, lunch breaks, asymmetric road travel times, or budget ceilings. UrbanNexaAI's existing heuristic planner (`planner_service.py` + `itinerary_suggestions.py`) is a greedy single-pass scheduler that:
- Loads only `Experience` items with slots in Quận 1 (cannot mix `FREE_VISIT` POIs and `BOOKED_SLOT` activities),
- Uses minute-rounded POI-center routes instead of M2 entrance-aware directed matrices and detailed route verification,
- Scores stops additively (double-counting repeated interests) without a unified multi-objective utility breakdown, Pareto dominance filtering, or Maximal Marginal Relevance (MMR) diversity,
- Silently relaxes pinned stops in suggestions instead of enforcing hard `must_visit` invariants with explicit reason codes,
- Leaves `ItineraryLeg` unpopulated and lacks a unified inventory service across planner, replanning, and concurrent booking holds.

M5 builds a deterministic, mathematically auditable, slot-aware multi-objective Top-5 optimization engine that integrates cleanly with M1 (published POI catalog, H3/PostGIS, opening intervals, entrances), M2 (directed time matrix, entrance selection, detailed route polylines, departure windows, GPS delay replan), M3 (shared `StructuredTripRequest` & revision diff), and M4 (selection events).

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Hard feasibility first (0 violations):** Every published itinerary passes exact second-precision temporal simulation, budget bounds, opening intervals/lunch breaks, strict slot arrival windows, shared seat inventory, accessibility/mode entrance rules, and return deadline + buffer.
- **Mathematically exact scoring & diversity:** Submodular coverage `F(P)`, multi-objective utility `U(P)` with transparent breakdown, canonical deduplication, Pareto dominance pruning, and MMR Top-5 diversity excluding mandatory stops from overlap penalties.
- **Exact Page-7 fixture verification:** Reproduce `A/B/C, W (10:00–10:40), X/Y/Z` (2 pax, 09:00–12:00, 500k VND, 9 combos) with exact Top-5 ranking `A-W-Z, B-W-X, C-W-Y, A-W-X, A-W-Y` and exact utilities `0.8154, 0.8051, 0.7957, 0.8145, 0.8141`, plus buffer/capacity/budget=0/unreachable variants.
- **Zero-regression baseline preservation:** Freeze existing `planner_service.py` & `itinerary_suggestions.py` as `baseline` for fair A/B benchmarking and backward-compatible API support.
- **Transactional seat holds & safe replanning:** Prevent concurrent overbooking via row locks + idempotency keys + version revalidation; replan remaining stops without mutating completed stops or confirmed bookings.

### Non-Goals
- Do not fabricate fake GPS calibration datasets or fake live charger/traffic feeds (P1/P2 features remain explicitly gated and honest).
- Do not claim beam search produces a global optimum (only the small-instance exhaustive oracle certifies global optimality).
- Do not fabricate duplicate or infeasible plans merely to return 5 cards.

### Anti-Goals
- Never silently drop a hard `must_visit` POI/experience or auto-relax a locked slot.
- Never treat an `unknown` price as `0 VND` or unknown opening hours as guaranteed open.
- Never treat a preview as a confirmed booking or allow double-counting of held seats.

---

## 3. Architecture & Approaches Considered

| Approach | Summary | Trade-offs | Decision |
|---|---|---|---|
| **A. Rewrite `planner_service.py` in-place** | Mutate existing greedy planner into beam search. | Breaks M5-01 requirement to keep unmodified baseline for apples-to-apples benchmark; high regression risk across 929+ existing tests. | Rejected |
| **B. Deep Modular M5 Engine (`app/services/m5/`) alongside frozen baseline** | Dedicated deep-module package (`candidates`, `simulator`, `cost`, `inventory`, `solvers`, `scoring`, `ranking`, `verifier`, `replan`, `extensions`) sharing exact `StructuredTripRequest` with M3; exposes `/api/itineraries/top5`, `/select-and-hold`, `/replan-remaining`, `/departure-grid`, and `optimizer_mode="m5"` on `/api/itineraries/suggestions`. | Zero regression on legacy baseline; clean test seams; pure deterministic simulator shared by greedy baseline, exhaustive oracle, and beam search; fast benchmarking. | **Selected** |
| **C. External MILP/CP-SAT-only solver** | Rely exclusively on OR-Tools CP-SAT for online requests. | Heavy native dependency not installed in base `requirements.txt`, awkward with non-linear submodular max-coverage + time-dependent piecewise travel times, harder to extract diverse Top-5 Pareto/MMR frontiers directly. | Rejected (use pure-Python branch-and-bound exhaustive oracle for small benchmark instances instead) |

---

## 4. Core Mathematical & Domain Specification

### 4.1 Shared Request Schema (`StructuredTripRequest`, M5-02 / M3-03)
- `origin`, `destination`: `{latitude, longitude, label?, poi_id?, entrance_id?}`
- `start_at`, `end_at`: timezone-aware ISO-8601 (`end_at > start_at`, horizon `H = (end_at - start_at).total_seconds() > 0`)
- `group_size`: `int` (`1..50`)
- `budget_vnd`: `int` (`>= 0`, total group budget)
- `travel_mode`: `walking | motorcycle | car | driving | transit`
- `intent_weights`: `dict[str, float]` (non-negative, normalized to sum `1.0`)
- `must_visit_poi_ids`, `must_visit_experience_ids`: hard constraints (never auto-dropped)
- `prefer_poi_ids`, `prefer_experience_ids`: soft boosts
- `locked_slots`: `list[{poi_id?, experience_id?, slot_id}]` (hard slot locks)
- `excluded_poi_ids`, `excluded_experience_ids` (validated disjoint from `must_visit`)
- `buffer_min`: `int` (`>= 0`, default `0`, subtracted from effective return deadline `end_at - buffer`)
- `require_wheelchair`: `bool`, `indoor_only_if_rain`: `bool`, `dietary_tags`: `list[str]`
- `max_stops`: `int` (`1..8`, default `5`), `beam_width`: `int` (`default 64`), `time_budget_ms`: `int` (`default 2500`), `seed`: `int` (`default 42`)

### 4.2 Stop Model (M5-03)
- `FREE_VISIT` (maps to DB `stop_type="poi_visit"`, `slot_id=None`, `experience_id=None` or optional free experience)
- `BOOKED_SLOT` (maps to DB `stop_type="experience_slot"`, requires non-null `experience_id` and `slot_id`)
- Every stop carries `poi_id`, `entrance_id`, `arrival_at`, `service_start_at`, `departure_at`, `travel_sec_from_prev`, `wait_sec`, `service_duration_sec`, `cost_vnd`, `cost_unknown`, `is_must`, `is_locked_slot`, `reasons`, `data_version`, `slot_version`.

### 4.3 Time Simulation (M5-05)
Given sequence $P = (s_1, \dots, s_m)$ starting at origin $o$ at $D_0 = t_{\text{start}}$ and returning to destination $d$:
- Arrival: $A_j = D_{j-1} + \tau(j-1, j, D_{j-1})$ (using directed M2 time matrix / detailed route).
- `FREE_VISIT`: select earliest opening interval $[o_r, c_r]$ containing the full visit: $S_j = \max(A_j, o_r)$, $D_j = S_j + d_j \le c_r$, $W_j = S_j - A_j$. If none exists $\Rightarrow$ infeasible (`OPENING_HOURS_CONFLICT` / `LUNCH_BREAK_CONFLICT`).
- `BOOKED_SLOT`: strict arrival check $A_j \le \text{slot.start\_at}$ (10:01 misses 10:00!). $S_j = \text{slot.start\_at}$, $W_j = S_j - A_j$, $D_j = \text{slot.end\_at}$.
- Return leg: $A_{\text{ret}} = D_m + \tau(m, d, D_m)$. Hard deadline: $A_{\text{ret}} + \text{buffer} \le t_{\text{end}}$.

### 4.4 Cost & Budget (M5-06)
- Stop cost: $c_j = \text{price\_per\_person} \cdot g + \text{price\_per\_group} + \text{fixed\_fee}$ (using `price_max_vnd` when a range is given under hard budget).
- Total cost: $C(P) = \sum_{j=1}^m c_j + C_{\text{transport}}(P)$.
- Hard check: $C(P) \le B$. If $B = 0$, only verified zero-cost (`0 VND`) stops are feasible. Unknown price (`None`) is NEVER coerced to `0`.

### 4.5 Submodular Coverage Fit `F(P)` & Utility `U(P)` (M5-12, M5-13)
- Submodular max-coverage fit (eliminates double-counting of identical demand groups):
  $$F(P) = \sum_{k} w_k \max_{i \in P} f_{i,k}, \quad w_k \ge 0,\; \sum_k w_k = 1,\; f_{i,k} \in [0, 1]$$
- Multi-objective utility ($H = t_{\text{end}} - t_{\text{start}} > 0$):
  $$U(P) = 0.55 F(P) + 0.20\left(1 - \frac{T_{\text{đi}}}{H}\right) + 0.15\left(1 - \frac{C}{B}\right) + 0.10\left(1 - \frac{T_{\text{chờ}}}{H}\right)$$
- When $B = 0$: drop cost term and renormalize weights: $(0.55/0.85,\; 0.20/0.85,\; 0.10/0.85)$.
- Weights are configurable and labeled with `formula_version = "m5-utility-v1"`; never presented as globally learned optima.

### 4.6 Deduplication, Pareto Frontier & MMR Top-5 Diversity (M5-14, M5-15)
1. **Canonical deduplication:** Signature = `tuple((s.poi_id, s.experience_id, s.slot_id) for s in stops)`. Keep best representative on duplicates.
2. **Pareto dominance:** Objective vector `(F ↑, -C ↑, -T_travel ↑, -T_wait ↑)`. Plan $A$ dominates $B$ iff $A \ge B$ on all 4 axes and strictly $>$ on at least one (tolerance `1e-9`). Keep all non-dominated plans (including ties).
3. **Quality band + MMR Top-5:**
   - Filter to quality band $U_{\text{best}} - U(P) \le \Delta$ ($\Delta = 0.08$, configurable).
   - Pick $P_1 = \arg\max U(P)$ (deterministic tie-break by canonical signature).
   - For $t = 2 \dots 5$, pick:
     $$P_t = \arg\max_{P \notin S} \left[0.8 \cdot U(P) - 0.2 \cdot \max_{Q \in S} J_{\text{opt}}(P, Q)\right]$$
     where $J_{\text{opt}}(P, Q)$ is Jaccard similarity over **optional POIs only** ($\text{POI}(P) \setminus \text{MustPOIs}$).
   - Return $\le 5$ plans; never fabricate duplicates. Record explicit reason if `< 5`.

### 4.7 Solvers & Final M2 Route Verification (M5-09..M5-11, M5-16)
- **Solvers:** (1) `greedy_insertion_solve` (baseline heuristic on shared simulator), (2) `exhaustive_solve` (exact branch-and-bound oracle for small instances, certifies `optimal_or_exhaustive` / `complete_proven_infeasible`), (3) `beam_search_solve` (state tracking visited, time, cost, stops/slots, per-group coverage, remaining musts; dominance pruning; multi-group beam buckets; adaptive beam widening when `< 5` plans found; explicit timeout distinguishing `search_limit_reached` vs `complete_proven_infeasible`).
- **Final M2 Verification:** Top-5 finalists (plus runner-ups) are re-routed via M2 `resolve_detailed_route` (entrance-to-entrance, real departure timestamps, real polylines) and re-simulated; any finalist violating hard constraints after exact M2 routing is dropped and backfilled from runner-ups within bounded retries.

### 4.8 Transactional Hold, Replanning, Departure Grid & P1/P2 Extensions (M5-19..M5-24)
- **M5-19 Select & Hold:** Re-reads plan/catalog/slot versions, revalidates hard constraints, acquires `SELECT ... FOR UPDATE` on `ExperienceSlot` rows, checks shared inventory (`available_reported - active_holds - confirmed_qty >= group_size`), enforces `Idempotency-Key` and 15-min TTL. Zero overbooking under concurrency.
- **M5-20 Replan Remaining:** Locks `completed_stop_ids`, confirmed bookings (never auto-cancelled/mutated), and `locked_slots`; ingests M2 `GpsDelayReplanResponse` or M3 updated constraints; returns structured `ReplanDiff`.
- **M5-21 Departure Grid:** Uses M2 `evaluate_departure_windows` across bounded grid, checks wait/deadline, returns optimal & latest feasible departure in grid with explicit `is_grid_search_only=True` disclaimer.
- **M5-22 (P1) ETA Uncertainty:** Correlated scenario simulation computing $P(\text{on-time}) = N_{\text{feasible}} / N_{\text{total}}$, strictly gated behind `calibrated=True` (falls back to deterministic buffer until local GPS calibration passes).
- **M5-23 (P2) Road Trip S-CDP:** Sequential Corridor Dynamic Programming along M2 chainage order with multi-day lodging & shared budget (`enabled_for_production=False`).
- **M5-24 (P2) EV Extension:** Per-leg SOC tracking (`soc >= min_soc_pct`), plug compatibility, charge duration, verified meal-during-charge flag (`live_charger_status_supported=False`).

---

## 5. Verification & Benchmark Plan (M5-25..M5-32)
- **Page-7 Fixture & Variants (`tests/test_m5_page7_fixture.py`):** Exact 9-combo fixture verifying order & 4-decimal utilities `0.8154, 0.8051, 0.7957, 0.8145, 0.8141`; 5-min buffer drops 3 Z plans; W=1 seat makes all 9 infeasible; `B=0`, deadline, unreachable.
- **50-Request Pilot Benchmark (`scripts/run_m5_benchmark.py`):** 40 feasible + 10 infeasible requests on fixed pilot catalog/matrix/seed; baseline vs greedy vs beam vs exhaustive oracle (small subset); ablation (`greedy`, `beam`, `beam+pareto`, `beam+pareto+mmr`); exports CSV/JSON to `docs/baselines/artifacts/`.
- **Concurrency & E2E (`tests/test_m5_concurrency_and_e2e.py`):** Last-seat concurrent contention, stale version detection, full API contract + UI comparison tests.
