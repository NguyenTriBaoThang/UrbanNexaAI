# ADR-005: Shared Deterministic Feasibility Gate Preceding AI/ML Ranking

- **Status:** Accepted (`2026-12-10`)
- **Task:** `M0-14`
- **Owners:** `M3` (AI Concierge & ML), `M5` (Planner)

## Context & Rationale
Freeform LLMs and experimental ML models (`bootstrap_xgboost_pilot`, `quote-win-xgb-synthetic`, flood classifiers) can hallucinate non-existent places, ignore opening hours, overbook seats, or propose infeasible transit legs. Current `PlannerService` already enforces deterministic constraints (`HeuristicPlanner`) and gates unverified rankers behind `rule-baseline-v1`.

## Alternatives Considered
1. **End-to-end LLM itinerary generation:** Rejected — cannot guarantee slot capacity, opening hours, budget caps, or deterministic repeatability.
2. **Allow ML ranker to score all raw POIs before feasibility checks:** Rejected — wastes compute on closed/full venues and risks surfacing infeasible options.

## Decision
Enforce a strict **Shared Feasibility Gate** across `M3` and `M5`:
1. **Solver-Owned Hard Feasibility:** Only verified POIs, open `ExperienceSlot` capacities (or open `poi_visit` hours), budget limits, locked stops, and `M2` travel times may enter candidate sets.
2. **Structured `PlanPreview` & `feasibility_reason` Contract:** Every itinerary response exposes explicit `feasibility_status` and structured `feasibility_reasons[]` (both for feasible and infeasible outcomes).
3. **ML Promotion Gate (`MODEL_VERSIONING.md`):** `M3` rankers may only reorder/score candidates that have already passed hard feasibility, and experimental artifacts remain disabled by default unless verified with human-labeled evaluation data.

## Consequences & Impact
- **Positive:** Guarantees zero hallucinated schedules across both `/chat` (M3) and `/planner` (M5), with transparent explanations for users.
- **Trade-off / Action:** `M3` AI Concierge must translate conversational intent into `StructuredTripRequest` and delegate schedule construction to the shared planner contract.
