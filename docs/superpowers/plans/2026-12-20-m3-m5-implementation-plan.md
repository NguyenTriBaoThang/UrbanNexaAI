# M3 (AI Chat) & M5 (Multi-Objective Top-5 Optimization) Implementation Plan

> **For agentic workers:** Implementing end-to-end under `/goal` with TDD, surgical edits, fresh verification gates, and code review at the end.

**Goal:** Deliver all 32 tasks of M5 (`M5-01..M5-32`) and all 32 tasks of M3 (`M3-01..M3-32`) with mathematical exactness, offline resilience, OWASP LLM01 security, upgraded Traveler Web UI, and full benchmark/evaluation evidence.

**Architecture:** Build two deep modular backend packages — `apps/api/app/services/m5/` (pure deterministic simulator, cost, unified inventory, greedy/exhaustive/beam solvers, F/U scoring, Pareto/MMR ranking, M2 verifier, concurrent holds, replanning, departure grid, P1/P2 extensions) and `apps/api/app/services/m3/` (multi-intent VN NLU, clarifier, DB-backed stateful sessions with TTL/RBAC, hardened LLM adapter, unified M1 lexical+semantic+RRF retrieval, OWASP LLM01 security, grounding verifier, M1/M2/M5 tool orchestrator, telemetry) — while keeping legacy `planner_service.py`, `itinerary_suggestions.py`, `/api/chat/message`, and `/api/trips` 100% backward compatible. Upgrade `apps/web` Planner/Compare/Chat UI with M4 `sharedSelectionStore` sync.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Pytest, React 18, TypeScript 5.6, Tailwind CSS, Vite 6.

**Specs:**
- `docs/superpowers/specs/2026-12-20-m5-top5-optimization-design.md`
- `docs/superpowers/specs/2026-12-20-m3-context-aware-ai-chat-design.md`

## Global Constraints
- Never break existing 929+ API tests, 30 web tests, or 6 shared contract tests.
- Never silently drop hard `must_visit` stops or coerce `unknown` price/hours to `0`/open.
- Never allow LLM to invoke booking, cancellation, or payment tools directly.
- Never fabricate GPS/traffic/charger data; gate P1/P2 features honestly.
- Regenerate `docs/openapi.json` so `test_openapi_snapshot_matches_live_paths` passes.
- Zero secrets committed (`python scripts/secret_scan.py` clean).

## Review Focus
1. **Page-7 exact numerical parity:** Floating-point rounding or Jaccard including mandatory `W` would alter Top-5 order (`A-W-Z, B-W-X, C-W-Y, A-W-X, A-W-Y`) or `U` (`0.8154, 0.8051, 0.7957, 0.8145, 0.8141`). Pin with exact assertions in `test_m5_page7_fixture.py`.
2. **Concurrent last-seat overbooking:** Two simultaneous requests racing on a slot with `remaining == group_size` must yield exactly one hold and one `409 SLOT_CAPACITY_CONFLICT`. Pin with transactional contention test.
3. **Indirect prompt injection via POI description:** Malicious instructions inside `POI.description` must never trigger unauthorized tool calls or alter system policy. Pin with security test in `test_m3_security.py`.
4. **Cross-session / cross-user context leakage:** User B accessing User A's `conversation_id` must receive `403` and zero leaked state; editing constraints must monotonically bump `request_revision`. Pin in `test_m3_session_and_nlu.py`.
5. **SQLite vs Postgres timezone & lock compatibility:** SQLite strips `tzinfo` on `DateTime`; all M3/M5 services must normalize via `as_aware()` and handle `with_for_update()` gracefully on SQLite. Pin across unit & API tests.

---

## Task Breakdown

### Phase 1 — M5 Multi-Objective Slot-Aware Top-5 Optimization Engine (`M5-01..M5-24`)
- [ ] **Task 1 (M5-02, M5-03):** Create `apps/api/app/schemas/m5_planner.py` (`StructuredTripRequest`, `StopKind`, `M5Stop`, `M5Leg`, `UtilityBreakdown`, `M5PlanCandidate`, `M5Top5Response`, `M5SelectHoldRequest/Response`, `M5ReplanRequest/Diff`, `M5DepartureGridRequest/Response`, P1/P2 schemas) + unit tests.
- [ ] **Task 2 (M5-05, M5-06, M5-07, M5-08):** Create `apps/api/app/services/m5/cost.py`, `simulator.py`, `inventory.py` (exact second-precision temporal simulation, lunch-break interval selection, strict slot arrival, `B=0` free-only, unknown-price guard, shared hold inventory preventing double-subtraction) + TDD unit tests.
- [ ] **Task 3 (M5-12, M5-13, M5-14, M5-15):** Create `apps/api/app/services/m5/scoring.py` and `ranking.py` (`F(P)` max-coverage, `U(P)` utility with `B=0` weight renormalization, canonical dedup, Pareto dominance filter, MMR Top-5 diversity excluding must-visits from Jaccard) + TDD unit tests.
- [ ] **Task 4 (M5-09, M5-10, M5-11, M5-04, M5-16):** Create `apps/api/app/services/m5/solvers.py` (`greedy_insertion_solve`, `exhaustive_solve` oracle, `beam_search_solve` with multi-group retention, dominance pruning & adaptive widening), `candidates.py` (M1 H3/PostGIS + must-visit preservation + diagnostics), `verifier.py` (M2 `resolve_detailed_route` finalist re-simulation & backfill), and `optimizer.py` (deep facade).
- [ ] **Task 5 (M5-25, M5-26):** Create `apps/api/app/services/m5/page7_fixture.py` & `apps/api/tests/test_m5_page7_fixture.py` proving exact Page-7 utilities (`0.8154, 0.8051, 0.7957, 0.8145, 0.8141`) & all variants (5-min buffer drops Z, W=1 seat infeasible, `B=0`, deadline, unreachable).
- [ ] **Task 6 (M5-17, M5-19, M5-20, M5-21, M5-22, M5-23, M5-24):** Create `apps/api/app/services/m5/service.py` (DB integration, transactional select-and-hold with `Idempotency-Key` & version check, remaining-stop replanning preserving completed/booked/locked, M2 departure grid, P1 ETA uncertainty gate, P2 road-trip S-CDP & EV scaffold) and wire routes in `apps/api/app/api/routes/planner.py` + `tests/test_m5_api_and_holds.py`.
- [ ] **Task 7 (M5-27..M5-30):** Create `scripts/run_m5_benchmark.py` (50 pilot requests: 40 feasible + 10 infeasible, baseline vs greedy vs beam vs exhaustive oracle, NDCG@5, Jaccard, ablation, p50/p95 latency, memory) and export artifacts to `docs/baselines/artifacts/`.

### Phase 2 — M3 Context-Aware AI Chat, Hybrid Retrieval & Tool Orchestration (`M3-01..M3-31`)
- [ ] **Task 8 (M3-02, M3-03, M3-04, M3-05):** Create `apps/api/app/schemas/m3_chat.py`, `apps/api/app/services/m3/intents.py`, `vn_nlu.py`, `clarifier.py` (10-intent + multi-intent taxonomy, Vietnamese diacritic/money/time/date/alias/must-prefer/accessibility/delay parser, contradiction validation, interactive clarification chips) + TDD unit tests.
- [ ] **Task 9 (M3-06, M3-16):** Add SQLAlchemy models `ChatConversation` & `ChatUserPreference` in `apps/api/app/models/m3_entities.py` (imported in `entities.py`) + Alembic migration `0033_m3_chat_state.py`, `apps/api/app/services/m3/session_store.py` (monotonic revision, owner authz, TTL, opt-in/opt-out preferences with sensitive-attribute guard).
- [ ] **Task 10 (M3-09..M3-15):** Create `apps/api/app/services/m3/retrieval.py` (canonical M1 published POI + legacy `TripPlace` bridge, H3/bbox/radius/corridor preserving must-visit, VN lexical + typo tolerance + branch disambiguation, E5/TF-IDF semantic + RRF hybrid, context filtering with `unknown_flags`, weighted POI ranker + `POIEvidenceCard`).
- [ ] **Task 11 (M3-07, M3-08, M3-17..M3-22, M3-24, M3-28, M3-29, M3-30):** Create `apps/api/app/prompts/m3_registry.json`, `apps/api/app/services/m3/security.py`, `grounding.py`, `llm_adapter.py`, `telemetry.py`, `orchestrator.py` (tool allowlist, M1/M2/M5/M4 tool orchestration, safe diff-based edit, HITL booking confirmation, OWASP LLM01 defense, grounding verifier, offline parity, PII-safe latency/cost telemetry) and wire routes in `apps/api/app/api/routes/chat.py`.
- [ ] **Task 12 (M3-25..M3-31):** Create 60-query Vietnamese eval dataset (`data/eval/m3_vn_eval_queries.json`), `scripts/run_m3_eval.py` (NLU F1, Retrieval Recall@5/MRR/NDCG@5 lexical vs semantic vs hybrid, grounding precision, security interception, latency), plus `tests/test_m3_concierge.py`, `tests/test_m3_security.py`, and `tests/test_m3_m5_e2e.py`.

### Phase 3 — Web UI, Contracts, Reports & Final Verification (`M3-23`, `M5-18`, `M3-32`, `M5-32`)
- [ ] **Task 13 (M5-18, M3-23):** Upgrade `apps/web` API clients, `ItinerarySuggestions.tsx` / `PlannerPage.tsx` (Top-5 utility breakdown bars, Pareto/MMR badges, trade-offs, confidence, must/slot lock pills, M4 `sharedSelectionStore` sync), and `TripChatPage.tsx` / new `M3ConciergePanel.tsx` (responsive cards for POI evidence, route summary, Top-5 comparison, clarification chips, time-position/departure, HITL booking confirmation, cancel request, keyboard a11y).
- [ ] **Task 14 (M3-32, M5-32):** Update `packages/shared/` types/contracts, regenerate `docs/openapi.json`, write `docs/baselines/M5-completion-report.md` and `docs/baselines/M3-completion-report.md`.
- [ ] **Task 15 (Verification & Review):** Run full API pytest suite, ruff lint, shared contract tests, web unit tests + `tsc` + `vite build`, `scripts/secret_scan.py`, and dispatch `code-reviewer` + `silent-failure-hunter` on all changes.
