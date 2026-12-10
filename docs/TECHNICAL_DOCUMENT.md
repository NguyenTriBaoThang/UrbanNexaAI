# UrbanNexaAI — Technical Document

| Field | Value |
|---|---|
| **Document Version** | `1.0.0-m0` |
| **Status** | Baseline Approved (`M0-10`) |
| **Last Updated** | `2026-12-10` |
| **Repository** | `https://github.com/NguyenTriBaoThang/UrbanNexaAI` |
| **Baseline Reference** | Commit `70c5409` (tag `legacy`), Alembic head `0030_quote_channel_msg` |
| **Pilot Scope (`P0`)** | Ho Chi Minh City central wards: **Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh** |

> **Evidence Policy:** All capabilities, test counts, and limits reported as implemented are verified against repository files and baseline runs ([M0-01](./baselines/M0-01-baseline.md), [M0-03](./baselines/M0-03-smoke-report.md)). Any performance target without an executed benchmark is explicitly marked **Target / Pending Measurement**.

---

## 1. Purpose, Scope & Versioning

**UrbanNexaAI** (*An Intelligent GeoAI Platform for Urban Discovery, Context-Aware Recommendations, and Slot-Aware Itinerary Optimization*) transitions and standardizes the legacy `LocalExplorerAI` codebase into a modular GeoAI platform across five delivery tracks (`M1`–`M5`) coordinated by `M0`:

- **M0 (Shared Core Foundation):** Governance, standardized monorepo, core DB/API/auth contracts, UI shells, mocks, CI/CD, and release gates.
- **M1 (POI Data Layer & QA):** Multi-source POI ingestion, entrance/slot schemas, H3 Resolution 9 indexing, Admin QA, versioning, and audit trails.
- **M2 (Smart Routing & Matrix):** `RouteRequest`/`MatrixResult` contracts (`meters` / `seconds`), departure-aware travel times, weather/flood contingency, and `unavailable` fallback states.
- **M3 (AI Concierge & Ranking):** `StructuredTripRequest`, conversational RAG/tool orchestration, session revisioning, semantic search, and context-aware re-ranking.
- **M4 (3D City GeoViz):** Three.js 3D digital twin, GLB landmark registry, H3 layers, route geometry rendering, and shared selection state.
- **M5 (Itinerary Planner, Booking & B2B Quotes):** `PlanPreview` & feasibility reasoning, deterministic slot scheduling, 15-minute optimistic seat holds, sandbox payments (VNPay/MoMo), and B2B tour operator quoting.

---

## 2. Actors & Use Cases

| ID | Actor | Use Case | Description & Primary Entry |
|---|---|---|---|
| **UC-01** | Traveler | Urban POI & Experience Discovery | Browse/filter curated POIs and experiences by intent, budget, and open slots (`/explore`, `/places`, `GET /api/pois`, `GET /api/experiences`) |
| **UC-02** | Traveler | 3D Digital Twin & Landmark Inspection | Inspect Saigon 3D cityscape and calibrated GLB heritage landmarks (`/`, `/map-3d`, `GET /api/models-3d/calibration`) |
| **UC-03** | Traveler | Conversational AI Concierge | Express trip intent in natural language (Vietnamese/English) with SSE streaming, clarification prompts, and group feedback (`/chat`, `POST /api/trips`, `POST /api/chat/message`) |
| **UC-04** | Traveler | Deterministic Slot-Aware Planning & Replan | Generate feasible itineraries honoring opening hours, slot capacity, locked stops, and budget; compare versions (`/planner`, `/itinerary/:id`, `/compare`, `POST /api/itineraries/preview`, `POST /api/itineraries/plan`) |
| **UC-05** | Traveler | Seat Hold & Sandbox Checkout | Place a 15-minute optimistic capacity hold on an `ExperienceSlot` and pay via VNPay/MoMo adapter (`/api/bookings`, `/api/payments/*`) |
| **UC-06** | Traveler | Share, Collaborate & Post-Trip Review | Share itinerary links, co-review versions, and submit reviews after marking an itinerary completed (`/shared/:token`, `/collaborate/:token`, `/places/:id`) |
| **UC-07** | Partner (Provider) | Onboarding, Experience & Slot Publishing | Submit partner verification, manage owned POIs/experiences, open/close capacity slots, and approve/reject booking requests (`:8081/partner`, `/api/provider/*`) |
| **UC-08** | Tour Operator | B2B Rate Cards, Quoting & Margin Copilot | Ingest supplier rate cards, generate itemized tour quotes, evaluate margin floors, collect deposit checkout, and reconcile actual invoices (`:8081/operator`, `/api/operator/*`, `/q/:token`) |
| **UC-09** | Administrator | POI Staging QA, Moderation, RBAC & Ops | Review/deduplicate staged OSM/Excel POIs, approve partners, configure encrypted integration secrets, calibrate 3D models, and inspect audit/outbox status (`:8081/admin`, `/api/admin/*`, `/api/ops/status`) |
| **UC-10** | Background Workers | Notification Outbox & Meshy 3D Polling | Deliver transactional email/web-push (`scripts/worker.py`) and poll Meshy 3D generation jobs (`services/meshy.py`) |

---

## 3. Non-Functional Requirements (NFR)

| Category | Requirement | Implementation / Verification Status |
|---|---|---|
| **Correctness & Anti-Hallucination** | LLM/ML components must never invent POIs, opening hours, prices, or impossible transit schedules; hard feasibility is solver-owned. | **Implemented & Verified:** `HeuristicPlanner` filters/schedules strictly over structured DB rows (`tests/test_planner.py`, `tests/trip/`). |
| **Concurrency & Data Integrity** | Seat holds and slot updates must prevent double-booking under concurrent requests. | **Implemented:** Optimistic locking (`version` column on `experience_slots` & `itineraries`) + PostgreSQL row locks (`FOR UPDATE SKIP LOCKED` in outbox worker). |
| **Security & Access Control** | Stateless RS256 JWT, Argon2id password hashing, rotating refresh tokens with theft replay detection, mandatory Admin TOTP MFA, RBAC policies, Fernet vault for integration secrets. | **Implemented & Verified:** `tests/auth/` (72+ tests) and `tests/test_account_recovery.py` (34+ tests). |
| **Resilience & Graceful Degradation** | Core navigation and planning remain operable with explicit error/fallback states when optional external APIs (LLM, Goong, Redis, Open-Meteo) are unavailable. | **Implemented (Key-Gated):** Offline chat fallback (`LLM_FALLBACK_ENABLED`), in-memory rate-limit/cache fallbacks, explicit `503` diagnostic codes when required keys are absent. |
| **Observability** | Every HTTP request/response carries `X-Request-ID` and structured JSON duration/status logs without logging sensitive secrets or raw credentials. | **Implemented (`main.py`);** p95 latency & error-rate dashboards pending `M0-28` & `M0-32` load measurement (**Target / Pending Measurement**). |
| **Accessibility & i18n** | Bilingual Vietnamese (`vi`) / English (`en`) support, keyboard-accessible landmarks/skip links, responsive mobile/desktop layout. | **Implemented (`apps/web/src/i18n.ts`, `docs-site`);** full WCAG audit & UI redesign scheduled in `M0-16` / `M0-23`. |
| **Performance (Latency / Bundle)** | Web/Portal production builds must remain maintainable; backend API latency budgets to be established on staging PostgreSQL + PostGIS. | **Pending Benchmark:** Baseline `apps/web` main JS chunk is `~2.39 MB` (>500 kB Vite warning); code-splitting & p95 profiling scheduled in `M0-23` / `M0-28`. |

---

## 4. System Architecture & Component Boundaries

![UrbanNexaAI System Architecture](../assets/diagrams/system-architecture.jpg)

### 4.1 Monorepo Components

| Component | Path | Responsibility | Key Dependencies |
|---|---|---|---|
| **Traveler Web SPA** | `apps/web/` | 3D Saigon view, catalog exploration, AI chat, slot planner, itinerary timeline, checkout UI | React 18.3, Vite 6, Three.js 0.162, Leaflet, Goong JS, Tailwind CSS |
| **Partner / Operator / Admin Portal** | `apps/portal/` | Multi-role workspace for Partner slot ops, Operator B2B quoting, Admin POI QA, RBAC & integrations | React 18.3, Vite 6, Tailwind CSS, Leaflet, Three.js |
| **Documentation Site** | `docs-site/` | Static technical showcase deployed to GitHub Pages | React 18.3, Vite 6 (`base: './'`, hash routing) |
| **FastAPI Backend** | `apps/api/` | Modular REST/SSE API, security middleware, planner engine, ML gate, payment & routing adapters | FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (head `0030`), PyJWT, Argon2-cffi |
| **ML & 3D Assets** | `models/`, `models_3d/`, `data/`, `Places/` | Model artifacts/metadata, GLB calibration registry, curated/raw datasets | Git LFS for `.glb`, XGBoost/Scikit-learn, `calibration.json` |

### 4.2 Backend Boundary Rules
- **API Layer (`app/api/routes/`):** Validates schemas (`app/schemas/`), enforces RBAC policies (`app/api/guards.py`, `app/api/permissions.py`), delegates business logic to `app/services/`.
- **Service Layer (`app/services/`):** Owns planning (`planner_service.py`, `planner_engine.py`), ranking (`ranking_service.py`, `ml_ranker_service.py`), routing (`routing_service.py`), auth/MFA (`session_service.py`, `mfa_service.py`), bookings (`booking_service.py`), and B2B quotes (`quote/`).
- **Adapter Layer (`app/adapters/` & payment services):** Encapsulates external HTTP/SDK integrations (`llm/`, `routing/goong.py`, `places/google_places.py`, `vnpay.py`, `momo.py`, `meshy.py`).

---

## 5. End-to-End Data Flows

![UrbanNexaAI End-to-End Project Pipeline](../assets/diagrams/end-to-end-pipeline.jpg)

1. **POI Intake & QA Flow (`M1`):**
   `OSM Overpass / Official Data / Places Workbook` → `Staging Batch (place_import_candidates)` → `Fuzzy Deduplication (≥ 0.88) & Geo/Hours Validation` → `Admin QA Approval` → `Published POIs & Experiences (PostGIS SRID 4326 + H3 R9 target)` + `audit_logs`.
2. **AI Concierge & Planning Flow (`M3` + `M2` + `M5`):**
   `User Natural-Language Prompt` → `TRIP_PARSER / Offline Fallback` → `Candidate POI/Experience Retrieval` → `ExperienceSlot Capacity & Opening-Hours Filter` → `Routing Matrix (Goong / Mock)` → `Heuristic Multi-Objective Solver + Ranker Gate (rule-baseline-v1)` → `SSE Itinerary & Reason Codes`.
3. **Booking & Payment Flow (`M5`):**
   `Feasible Itinerary Stop (slot_id)` → `POST /api/bookings` (creates 15-min optimistic hold, decrements `available_reported` with `version` check) → `VNPay/MoMo Checkout Session` → `Signed Return / Idempotent IPN Callback` → `Confirmed Booking` + `Notification Outbox`.
4. **B2B Operator Quoting Flow (`M5`):**
   `Customer Inquiry (Web / Telegram / Zalo)` → `Supplier Rate Cards Lookup` → `Cost Engine + Margin Guardrail` → `Public Quote Link (/q/:token)` → `Deposit Checkout` → `Post-Tour Cost Reconciliation (cost_actuals)`.

---

## 6. Key Sequence Diagrams

### 6.1 AI Concierge & Slot-Aware Itinerary Planning (SSE)

```mermaid
sequenceDiagram
    actor Traveler
    participant Web as apps/web (:8080)
    participant API as FastAPI (/api/trips)
    participant LLM as LLM Provider / Fallback
    participant DB as Postgres/PostGIS
    participant Route as RoutingService (Goong/Mock)
    participant Solver as HeuristicPlanner + Ranker

    Traveler->>Web: Submit prompt ("2 nguoi di Quan 1...")
    Web->>API: POST /api/trips (Bearer / Cookie + X-Request-ID)
    API->>LLM: Parse constraints (Prompt v3.2.0 / StructuredTripRequest)
    alt Missing required fields
        API-->>Web: SSE clarify event (missing constraints)
        Traveler->>Web: Provide answers
        Web->>API: POST /api/trips/{id}/plan
    end
    API->>DB: Query verified POIs, Experiences & open ExperienceSlots
    API->>Route: Compute pairwise travel time & distance matrix
    API->>Solver: Run hard feasibility filter + multi-objective scheduling
    Solver-->>API: Feasible itinerary + rank_score + reason codes
    API->>DB: Persist ItineraryVersion (optimistic version)
    API-->>Web: SSE itinerary event
    Web-->>Traveler: Render timeline, map route & KPI cards
```

### 6.2 Booking 15-Minute Seat Hold & Payment IPN

```mermaid
sequenceDiagram
    actor Traveler
    participant Web as apps/web
    participant API as FastAPI (/api/bookings & /api/payments)
    participant DB as Database (Row/Optimistic Lock)
    participant Gateway as VNPay / MoMo Sandbox
    participant Worker as Outbox Worker (worker.py)

    Traveler->>Web: Reserve slot in itinerary
    Web->>API: POST /api/bookings (itinerary_id, stop_id, slot_id, quantity)
    API->>DB: Check verified email + slot available_reported >= quantity
    API->>DB: Decrement slot capacity (version check) & create 15m hold
    API-->>Web: 201 Booking (awaiting_payment / pending_provider)
    Traveler->>Web: Proceed to checkout
    Web->>API: POST /api/bookings/{id}/checkout
    API->>DB: Insert PaymentTransaction (idempotency_key)
    API-->>Web: Signed Gateway checkout_url
    Traveler->>Gateway: Authorize payment
    Gateway->>API: POST /api/payments/{provider}/ipn (HMAC signed)
    API->>API: Verify HMAC signature & amount match
    API->>DB: Idempotently settle PaymentTransaction & Booking -> confirmed
    API->>DB: Enqueue NotificationDelivery in outbox
    Worker->>DB: Claim queued notification (FOR UPDATE SKIP LOCKED)
    Worker-->>Traveler: Send confirmation email / Web Push
```

### 6.3 Admin POI Staging QA & Publication

```mermaid
sequenceDiagram
    actor Admin
    participant Portal as apps/portal (:8081)
    participant API as FastAPI (/api/admin/place-imports)
    participant DB as Database

    Admin->>Portal: Inspect import batch (OSM / Sai_Gon_Places.xlsx)
    Portal->>API: GET /api/admin/place-imports/{batch_id}/candidates
    API->>DB: Fetch candidates + fuzzy similarity score (>= 0.88)
    API-->>Portal: Candidate list with duplicate warnings
    Admin->>Portal: Verify coords/hours & click Promote
    Portal->>API: POST /api/admin/place-imports/{batch_id}/candidates/{id}/promote
    API->>DB: Create/update POI, Experience & audit_logs entry
    API-->>Portal: 200 Promoted POI
```

---

## 7. Deployment Architecture

```mermaid
flowchart LR
    Internet["Travelers / Partners / Admins"] --> Proxy["Reverse Proxy / Cloudflare Tunnel (HTTPS)"]
    Proxy --> WebC["apps/web (Nginx :8080)"]
    Proxy --> PortalC["apps/portal (Nginx :8081)"]
    Proxy --> APIC["apps/api (FastAPI Uvicorn :8000)"]
    Pages["GitHub Pages (docs-site)"] -. "Static Docs" .-> Internet
    APIC --> PG[("PostgreSQL 16 + PostGIS 3.4")]
    APIC --> Redis[("Redis 7 (Rate Limit & Heartbeat)")]
    WorkerC["Outbox Worker (scripts.worker)"] --> PG
    WorkerC --> Redis
    APIC --> Ext["Goong / OpenAI-Gemini / Open-Meteo / VNPay / MoMo / Meshy"]
```

- **Local Development:** SQLite (or local Docker Postgres/Redis) + Vite dev servers (`:8080`, `:8081`) proxying `/api` to Uvicorn (`:8000`). Note: `apps/api/.env` and root `.env` require valid `DATABASE_URL` and `alembic upgrade head` (`0030`).
- **Containerized Staging/Production (`docker-compose.yml` / `docker-compose.prod.yml`):** Separate `db` (PostGIS 16-3.4), `redis` (7-alpine), `api`, `worker`, `web`, and `portal` services with healthchecks (`/ready`) and read-only `/models` mounts.
- **Static Docs Hosting:** `.github/workflows/deploy-pages.yml` builds `docs-site` and publishes to GitHub Pages (`https://nguyentribaothang.github.io/UrbanNexaAI/`).

---

## 8. Security Architecture

1. **Identity & Sessions:** RS256 asymmetric JWT access tokens (short TTL `900s`, key rotation via `AUTH_JWT_PUBLIC_KEYS_B64`), HTTP-only `SameSite=Lax` rotating refresh cookies with grace-window replay detection and token-family revocation (`token_version`).
2. **Passwords & MFA:** Argon2id hashing (`argon2-cffi`) with transparent legacy upgrade; RFC 6238 TOTP two-factor authentication with encrypted recovery codes (mandatory for `admin` in `production`).
3. **Authorization (RBAC):** Deny-by-default route guards (`public`, `require_user`, `require`) backed by database role-permission mappings (`traveler`, `provider`, `operator`, `admin`) and resource ownership checks.
4. **Transport & HTTP Hardening:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on `/api/auth`, HSTS in production HTTPS, CORS allowlist, and CSRF `Origin` verification for cookie-authenticated unsafe methods.
5. **Rate Limiting & Abuse Protection:** Per-IP hashed buckets (`auth`, `chat`, `costly`, `general`) backed by Redis (with local fallback) plus wrong-password lockout counters in `auth_events`.
6. **Secrets & Data Governance:** Admin-configured third-party keys encrypted at rest with Fernet (`INTEGRATION_SECRETS_KEY`); `scripts/secret_scan.py` enforces zero secrets in Git; datasets carrying `CC BY-NC 4.0` (`hcmc_flood_reports_2002_2026.csv`) are restricted from commercial use ([NOTICE](../NOTICE)).

---

## 9. Roadmap (`M0`–`M5` & `Release`)

| Phase | Priority | Scope & Deliverables | Gate |
|---|---|---|---|
| **M0 — Shared Core Foundation** | `P0` | Repo standardization (`M0-01`–`M0-08`), Technical Docs & Product Design (`M0-09`–`M0-16`), Monorepo/DB/Auth/UI Shell Redesign & Mocks (`M0-17`–`M0-24`), CI/CD & Cross-Module Contracts (`M0-25`–`M0-31`) | Tag `foundation-ready` (`M0-31`) |
| **M1 — POI Data Layer & QA** | `P0` | POI/entrance/slot migration, H3 R9 spatial indexing, Admin map QA & audit trail | Pilot wards verified |
| **M2 — Smart Routing & Matrix** | `P0` / `P1` | `RouteRequest`/`MatrixResult` (m/s), departure-aware matrix, `unavailable` handling, flood-aware detour (`P1`) | Routing contract tests pass |
| **M3 — AI Concierge & Ranking** | `P0` / `P1` | `StructuredTripRequest`, session revision, RAG tool orchestration, consented telemetry re-ranking (`P1`) | Prompt & ranker eval pass |
| **M4 — 3D City GeoViz** | `P0` / `P1` | Shared selection store, unified GLB/GeoJSON registry, H3 heatmaps, 3D route visualization | 3D & map integration pass |
| **M5 — Planner, Booking & B2B** | `P0` / `P1` | `PlanPreview` feasibility contract, Top-5 slot itineraries, dynamic replanning, sandbox payment E2E, B2B reconciliation | Booking & quote E2E pass |
| **Release & Expansion** | `P0` / `P2` | `M0-32` E2E gate (50 valid / 10 infeasible requests, backup/security/rollback); `P2`: inter-province & EV routing | Tag `v1.0.0` |
