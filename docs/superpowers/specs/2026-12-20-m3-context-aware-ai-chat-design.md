# M3 — Context-Aware AI Chat, Hybrid Retrieval & Tool Orchestration Design Specification

**Date:** 2026-12-20  
**Work Package:** M3 (`M3-01` – `M3-32`)  
**Pilot Scope:** Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh (TP. Hồ Chí Minh)  
**Contract Baseline:** `1.0.0-m0` (M1 Geo Catalog, M2 Routing/ETA, M4 Shared Selection Sync, M5 Top-5 Optimizer)

---

## 1. Intent & Why

UrbanNexaAI currently has two disconnected chat stacks:
1. `/api/chat/message` (`chat_response_service.py` + `offline_chat_fallback.py`) — stateless, 3 coarse intents, basic keyword search over `POI`, no M2/M5/booking tool orchestration, no conversation session store.
2. `/api/trips` (`services/trip/*`) — SSE chat backed by legacy `TripPlace` integer IDs (disconnected from canonical M1 `POI` UUIDs), raw Goong DistanceMatrix calls (bypassing M2), no offline fallback when LLM is disabled, and no M5 Top-5 or booking integration.

M3 unifies and upgrades AI Chat into a **grounded, stateful, security-hardened, Vietnamese-first conversational GeoAI concierge** that:
- Parses natural Vietnamese (diacritics/unaccented, aliases, money `500k`/`1 triệu`, time `9h`/`9h30`, relative VN dates, must/prefer, accessibility, slot locks, delays) into the exact `StructuredTripRequest` shared with M5,
- Decomposes single- and multi-intent turns across 10 domain intents,
- Retrieves verified published M1 POIs via geospatial (H3/bbox/radius/corridor) + Vietnamese lexical (tokenization + typo tolerance + branch disambiguation) + semantic (E5 / RRF hybrid) retrieval with explicit `unknown` flags and source evidence cards,
- Orchestrates M1 (POI), M2 (routing, time-position, departure windows, GPS delay), M5 (Top-5 plans, comparison, safe diff-based editing, transactional holds), and M4 (selection sync events),
- Operates completely offline via deterministic rule-based fallback when LLM is disabled/unavailable,
- Enforces OWASP LLM01 indirect prompt-injection defense, tool allowlisting, HITL booking confirmation, grounding verification, and PII-safe observability.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Unified canonical IDs (M3-09):** All chat POI cards, route legs, and plans reference canonical M1 `POI.id` (published versions only), with legacy `TripPlace` bridge mapping so Chat, 2D/3D Map (M4), and Planner (M5) stay 100% synchronized.
- **Zero hallucination / strict grounding (M3-15, M3-28):** LLM only narrates verified tool outputs. Deterministic grounding checker verifies every cited POI, price, opening window, and ETA against backend records (`0` unsupported claims on acceptance suite).
- **Full offline capability (M3-08):** Turning off external LLM keeps Vietnamese NLU, POI search, M2 routing, M5 Top-5 planning, comparison, time-position, and safe itinerary editing 100% operational.
- **Defense-in-depth AI security (M3-29):** Direct & indirect prompt-injection sanitization/isolation (especially hostile instructions inside POI descriptions/reviews), strict backend tool allowlist & schema enforcement, XSS sanitization, per-user conversation ownership (`403` on cross-user access), and rate limiting.
- **Quantitative evaluation harness (M3-25..M3-30):** 60-query Vietnamese benchmark (split dev/test) measuring NLU intent/slot F1, Retrieval Recall@5/MRR/NDCG@5 (lexical vs semantic vs hybrid RRF), grounding precision, security interception, and latency/cost telemetry.

### Non-Goals
- Do not break legacy `/api/chat/message` or `/api/trips` endpoints or their existing 250+ automated tests.
- Do not allow the LLM to autonomously execute booking confirmations, cancellations, or payments.

### Anti-Goals
- Never re-ask already-confirmed slots (e.g., `group_size`) or silently guess missing dates/budgets.
- Never claim a preview is "chắc chắn đặt được" (guaranteed bookable).
- Never infer sensitive personal attributes or leak context across conversations/users.

---

## 3. Architecture & Approaches Considered

| Approach | Summary | Trade-offs | Decision |
|---|---|---|---|
| **A. Replace `/api/trips` & `/api/chat/message` directly** | Rewrite existing SSE/chat routes in place. | Breaks 250+ existing `tests/trip/*` and `test_ai_workflows.py` tests; mixes legacy `TripPlace` migration risk into live endpoints. | Rejected |
| **B. Layered M3 Concierge Package (`app/services/m3/`) + Unified APIs + Legacy Compatibility** | Build deep modular `app/services/m3/` (`intents`, `vn_nlu`, `clarifier`, `session_store`, `llm_adapter`, `retrieval`, `security`, `grounding`, `orchestrator`, `telemetry`) exposed via `/api/chat/concierge`, `/api/chat/conversations/*`, `/api/chat/preferences`, `/api/chat/retrieval/search`, `/api/chat/telemetry`, while preserving `/api/chat/message` and `/api/trips` + upgrading `TripChatPage` with unified M3/M5 cards & M4 sync. | Clean separation, 100% backward compatibility, deterministic offline parity, clean seams for 60-query eval & security harness. | **Selected** |

---

## 4. Deep Module Specifications

### 4.1 Multi-Intent Taxonomy & Vietnamese NLU (M3-02, M3-03, M3-04, M3-05)
- **10 Intents:** `discovery`, `route`, `plan`, `compare`, `edit`, `time_prediction`, `departure`, `delay`, `booking_inquiry`, `out_of_scope` (+ `weather` topic).
- **Multi-intent:** Detects composite requests (e.g. `["discovery", "plan"]`, `["delay", "edit"]`) with ordered execution steps.
- **Vietnamese NLU (`vn_nlu.py`):**
  - Unicode NFKD + `đ/Đ → d` folding, alias dictionary + M1 `POI.aliases` matching.
  - Money parser: `500k`, `1 triệu`, `1tr5`, `1.5tr`, `800 ngàn`, `miễn phí / 0đ`; distinguishes per-person (`300k/người`) vs total group budget (`500k cho 2 người`), flags `BUDGET_AMBIGUOUS_PER_PERSON` instead of guessing.
  - Time & VN relative dates (`Asia/Ho_Chi_Minh`): `9h`, `9h30`, `9 giờ rưỡi`, `14:00`, `hôm nay`, `ngày mai`, `ngày kia`, `cuối tuần này`, `thứ 2..chủ nhật`, `dd/mm(/yyyy)`, ISO dates.
  - Party size: digits + VN words (`một mình`, `cặp đôi`, `2 người`, `nhóm 4 bạn`, `gia đình 5 người`).
  - Constraints: `must_visit` vs `prefer`, `slot_locks`, `buffer_min`, `require_wheelchair`, `dietary_tags`, `delay_min`, `query_time` ("12 giờ tôi ở đâu").
  - Contradiction checks: `start_time >= end_time`, negative budget, must & exclude overlap -> asks targeted clarification.
- **Clarifier (`clarifier.py`):** Asks ONLY missing required fields or contradictions; preserves all previously confirmed values; emits interactive `ClarificationChip[]` and form schema hints.

### 4.2 Stateful Context & Revision Store (M3-06)
- DB-backed tables `chat_conversations` & `chat_user_preferences` (SQLAlchemy models registered on `Base`, created in SQLite tests and Alembic migration `0033_m3_chat_state.py`).
- Tracks: `conversation_id`, `user_id` (strict ownership check -> `403` for other users), `request_revision` (increments on every constraint mutation), `structured_request`, `selected_poi_id`, `selected_entrance_id`, `selected_plan_id`, `selected_plan_version`, `completed_stop_ids`, `active_previews`, `pending_edit_diff`, `expires_at` (TTL, default 24h).

### 4.3 Hardened LLM Adapter & Offline Fallback (M3-07, M3-08)
- Versioned prompts in `apps/api/app/prompts/m3_registry.json` (preserving `v3.2.0` manifest intact).
- Adapter wraps `StructuredOutputProvider`: strict Pydantic output validation, explicit tool allowlist (`READ_ONLY_TOOLS` only; mutating/booking tools forbidden to LLM), timeout + bounded retry on transient errors, secret redaction in logs, deterministic offline mock/rule fallback.

### 4.4 Unified M1 Catalog, Hybrid Retrieval & Personalization (M3-09..M3-16)
- **M3-09 Canonical Catalog:** Queries `POI` (`catalog_status == "published"`) + `Experience` + `ExperienceSlot` + `POIEntrance` + `Evidence`; provides `legacy_trip_place_id ↔ poi_id` mapping.
- **M3-10 Geospatial:** H3/bbox/radius/corridor via M1 `catalog_hybrid_query`, always retaining `must_visit` POIs outside the search zone.
- **M3-11 Lexical Search:** Vietnamese tokenization, folded Unicode, alias matching, bounded edit-distance typo tolerance (`<= 1` for 4–6 chars, `<= 2` for `>= 7` chars), category filter, branch disambiguation (distinguishing same-name branches via ward/district/address).
- **M3-12 Semantic & Hybrid RRF:** Integrates local `E5SearchService` when `E5_MODEL_PATH` is available (recording `embedding_model` & `embedding_version`), plus deterministic char/word TF-IDF cosine fallback (explicitly labeled `tfidf-char-fallback-v1`) when E5 weights are absent. Combines lexical + semantic via Reciprocal Rank Fusion: $\text{RRF}(d) = \frac{1}{60 + r_{\text{lex}}(d)} + \frac{1}{60 + r_{\text{sem}}(d)}$.
- **M3-13 Context Filtering:** Filters hours (M1 `catalog_hours`), price, group capacity, mode, dietary, indoor-on-rain; attaches explicit `unknown_flags` (`HOURS_UNKNOWN`, `PRICE_UNKNOWN`, `WEATHER_UNKNOWN`, `CAPACITY_UNKNOWN`).
- **M3-14 POI Ranking:** Configurable weighted score: `intent_match + distance/ETA + freshness + rating_prior`, outputting per-POI score breakdown (M5 owns full itinerary ranking).
- **M3-15 Evidence Cards:** `POIEvidenceCard` with `poi_id`, `name`, `address`, `district`, `ward`, `entrances`, `price_vnd`, `opening_hours`, `open_state`, `verified_at`, `source_url`, `confidence`, `verification_status`, `unknown_flags`.
- **M3-16 Controlled Personalization:** Opt-in preference profile (`GET/PUT/DELETE /api/chat/preferences`), explicit `opt_out` boolean, separates `must` vs `prefer`, rejects sensitive attributes (religion/health/politics/income), deterministic replay for identical requests.

### 4.5 Tool Orchestrator, Grounding & Security (M3-17..M3-24, M3-28, M3-29)
- **Tools:**
  1. `search_pois` (M1 hybrid retrieval + details/entrances/hours)
  2. `get_route` (M2 `resolve_detailed_route` — NEVER LLM-calculated!)
  3. `plan_top5` (M5 Top-5 optimizer using exact shared `StructuredTripRequest`)
  4. `compare_plans` (side-by-side trade-offs, budget/travel/wait/return/slots, `<5` explanation, preview disclaimer)
  5. `edit_itinerary` (revision bump + preview diff preserving `must_visit`, booked slots, completed stops; applied only via `POST .../confirm-edit`)
  6. `time_position_and_departure` (M2 `simulate_position_at_time`, `evaluate_departure_windows`, `build_gps_delay_replan` + M5 replan, with explicit uncertainty notice)
  7. `booking_inquiry` (read-only availability & hold preview; actual hold ONLY via explicit user confirmation endpoint `POST .../confirm-booking` calling M5-19 with `Idempotency-Key`, never LLM-invoked)
- **Security (`security.py`):**
  - OWASP LLM01 detector & structural isolation (`<untrusted_poi_data>` delimiters, strips/neutralizes instruction override payloads in user input AND in POI descriptions/reviews before LLM context assembly).
  - XSS HTML escaping/stripping on rendered user/POI metadata fields.
  - Strict tool allowlist & parameter validator (rejects tampered `user_id`, unauthorized `slot_id`, negative quantities, out-of-range budgets).
  - Sliding-window per-user/IP chat rate limiter.
- **Grounding (`grounding.py`):** Verifies every `poi_id`, price, opening window, and ETA referenced in reply cards/text matches backend tool outputs; computes `grounded_claim_ratio` and `unsupported_claims[]`.

---

## 5. Evaluation & Verification Plan (M3-25..M3-32)
- **60-Query Vietnamese Eval Set (`data/eval/m3_vn_eval_queries.json`):** Split into `dev` (10) and `test` (50: core planning, discovery, routing, comparison, edit, time-position, departure, delay, booking inquiry, ambiguous, multi-intent, typos, out-of-scope, infeasible, prompt injection).
- **Automated Eval Runner (`scripts/run_m3_eval.py`):** Outputs `m3_nlu_eval.csv`, `m3_retrieval_eval.csv` (lexical vs semantic vs hybrid RRF: Recall@5, MRR, NDCG@5), `m3_grounding_eval.json`, `m3_security_eval.json`, `m3_latency_report.json` under `docs/baselines/artifacts/`.
- **Cross-Module E2E (`tests/test_m3_m5_e2e.py`):** Full journey Chat → POI → Route → Top-5 → M4 Selection Sync → Hold Seat → Admin changes entrance/slot → Stale warning & Replan, with `X-Request-ID` tracing.
