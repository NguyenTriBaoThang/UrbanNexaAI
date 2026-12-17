<div align="center">

<p align="center">
  <img src="./assets/images/logo.png" alt="UrbanNexaAI Logo" height="180" />
</p>

# UrbanNexaAI

<p align="center">
  <b>An Intelligent GeoAI Platform for Urban Discovery, Context-Aware Recommendations, and Slot-Aware Itinerary Optimization</b><br/>
  <i>AI Concierge · Smart Routing · 3D City Digital Twin · H3 Spatial POI & QA · Slot-Aware Feasibility Solver · B2B Quote & Booking Commerce</i>
</p>

<p align="center">
  <a href="https://nguyentribaothang.github.io/UrbanNexaAI/">
    <img src="./assets/images/btn-technical-document.svg" alt="Technical Documentation Portal" width="400"/>
  </a>
</p>

<p align="center">
  <a href="https://github.com/NguyenTriBaoThang/UrbanNexaAI/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/NguyenTriBaoThang/UrbanNexaAI/ci.yml?label=CI&logo=githubactions" alt="CI Status"/>
  </a>
  <a href="https://github.com/NguyenTriBaoThang/UrbanNexaAI">
    <img src="https://img.shields.io/badge/Repository-NguyenTriBaoThang%2FUrbanNexaAI-teal?logo=github" alt="Repository"/>
  </a>
  <a href="https://www.urbannexa.ai/">
    <img src="https://img.shields.io/badge/Deployment-urbannexa.ai-0F766E?logo=googlechrome" alt="Deployment URL"/>
  </a>
  <a href="./LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License"/>
  </a>
  <a href="./docs/baselines/M0-01-baseline.md">
    <img src="https://img.shields.io/badge/Baseline_Tests-766_API_+_18_Web-success?logo=pytest" alt="Test Evidence"/>
  </a>
  <img src="https://img.shields.io/badge/Python-3.12+-3776AB?logo=python" alt="Python 3.12+"/>
  <img src="https://img.shields.io/badge/React-18.3-61DAFB?logo=react" alt="React 18.3"/>
  <img src="https://img.shields.io/badge/FastAPI-0.142+-009688?logo=fastapi" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/Three.js-WebGL_3D-black?logo=threedotjs" alt="Three.js"/>
</p>

<p align="center">
  <a href="http://localhost:8080/"><strong>Traveler Web App (:8080)</strong></a>
  &nbsp;•&nbsp;
  <a href="http://localhost:8081/"><strong>Partner & Admin Portal (:8081)</strong></a>
  &nbsp;•&nbsp;
  <a href="./ARCHITECTURE.md"><strong>System Architecture</strong></a>
  &nbsp;•&nbsp;
  <a href="./MODEL_VERSIONING.md"><strong>Model Registry & ML</strong></a>
  &nbsp;•&nbsp;
  <a href="./docs/api.md"><strong>API Reference</strong></a>
  &nbsp;•&nbsp;
  <a href="./docs/PROJECT_STATUS.md"><strong>Project Status</strong></a>
</p>

<img src="./assets/images/banner.jpg" alt="UrbanNexaAI Banner" width="100%"/>

<p align="center">
  <sub><b>Origin & Migration Notice:</b> UrbanNexaAI builds upon <a href="https://github.com/NguyenTriBaoThang/LocalExplorerAI">NguyenTriBaoThang/LocalExplorerAI</a> (baseline snapshot <code>70c5409</code> / tag <code>legacy</code>, upstream commit <code>9be79d0</code>). See <a href="./docs/baselines/M0-05-repo-migration.md">M0-05 Repo Migration</a> for contributor remote update steps.</sub>
</p>

</div>

---

## 1. Problem & Objectives

### The Urban Travel & Discovery Problem
Conventional map and travel apps treat cities as static pins on a 2D map. In practice, **a venue being open on a map does not mean a traveler can actually join an experience there when they arrive**:
- Craft workshops, dining tastings, and guided cultural sessions run on **discrete arrival windows with strict seat capacities**.
- Manual multi-stop planning overlooks inter-district travel friction, midday heat/rain, and closing-time overlaps.
- Unconstrained LLM chatbots frequently hallucinate non-existent places, stale prices, or physically infeasible schedules.

### Objectives & Pilot Scope
**UrbanNexaAI** solves this with a deterministic **temporal-spatial four-tier model**:

$$\text{POI (Point of Interest)} \longrightarrow \text{Experience (Activity)} \longrightarrow \text{ExperienceSlot (Time Window + Capacity)} \longrightarrow \text{Feasible Itinerary}$$

- **Urban Pilot Area (`P0`):** Central Ho Chi Minh City wards — **Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh**.
- **Core Acceptance Priority (`P0`):** Hard feasibility verification (time windows, seat availability, travel legs, budget caps) before any AI ranking or LLM response generation.
- **Post-Baseline (`P1`) & Expansion (`P2`):** Human-labeled telemetry rankers (`P1`) and inter-province / EV routing extensions (`P2`).

---

## 2. End-to-End Platform & 5 Functional Modules (`M1`–`M5`)

<p align="center">
  <img src="./assets/diagrams/end-to-end-pipeline.jpg" alt="UrbanNexaAI End-to-End Project Pipeline" width="100%"/>
</p>

<p align="center">
  <img src="./assets/diagrams/baselines-functional-modules.jpg" alt="UrbanNexaAI Baselines & Major Functional Modules" width="100%"/>
</p>

> Built on top of **M0 — Shared Core Foundation** (monorepo standardization, RS256 JWT + TOTP MFA + RBAC, PostgreSQL/PostGIS + Alembic, shared API/store contracts, CI/CD).

### Module Overview

| Module | Domain | Implemented Baseline | Target / Enhanced Scope | Pipeline Visual |
|---|---|---|---|---|
| **M1 — POI Data Layer & QA** | Multi-source POI repository, staging import, H3 R9 spatial indexing, Admin QA | Catalog API (`/api/pois`, `/api/experiences`), staging CSV/XLSX/OSM import (`places_admin.py`), fuzzy duplicate detection (`≥ 0.88`), audit logs | Multi-source validated POI & entrance registry, H3 Resolution 9 cell assignment, full versioning/rollback | [Admin POI & QA](#m1--admin-poi-management--qa-pipeline) |
| **M2 — Smart Routing & Matrix** | Travel-time matrix, multimodal routing, weather/flood awareness | Goong Directions & Geocoding adapter with TTL cache, Open-Meteo weather/AQI integration, deterministic rain contingency rules | Standardized `RouteRequest` / `MatrixResult` (meters/seconds, departure-aware, `unavailable` states), OSRM/GraphHopper & flood-aware detouring | [Smart Routing](#m2--smart-routing--slot-aware-itinerary-pipeline) |
| **M3 — AI Concierge & Ranking** | Natural-language constraint extraction, RAG, context-aware recommendation | Multi-turn SSE `/api/trips`, Prompt Catalog `v3.2.0` (20 workflows), offline fallback parser, `rule-baseline-v1` + experimental `bootstrap_xgboost_pilot` & E5 search | Context-aware AI Concierge with `StructuredTripRequest`, session revision control, verified human-labeled re-ranking | [AI Concierge](#m3--ai-concierge--chatbot-pipeline) |
| **M4 — 3D City GeoViz** | 3D Digital Twin, GLB landmark viewer, interactive map shell | Three.js `CityHero3D` Saigon skyline, `/map-3d` GLB viewer (9 Git LFS models + `models_3d/calibration.json`), Meshy 3D worker, landmark stories | Unified GLB/GeoJSON registry, H3 heatmaps, synchronized route geometry & shared selection state | [3D Visualization](#m4--3d-city-visualization-pipeline) |
| **M5 — Itinerary, Booking & B2B** | Slot-aware feasibility solver, 15m seat holds, payments, B2B operator quotes | Deterministic heuristic planner, dynamic replanning, 15-min optimistic seat holds, VNPay/MoMo HMAC adapters, B2B quoting & margin guardrails | Top-5 slot-aware multi-objective itineraries, `PlanPreview` feasibility reason contract, live sandbox payment smoke & quote reconciliation | [Smart Routing](#m2--smart-routing--slot-aware-itinerary-pipeline) |

#### M1 — Admin POI Management & QA Pipeline
<p align="center">
  <img src="./assets/diagrams/admin-poi-qa-pipeline.jpg" alt="UrbanNexaAI Admin POI Management and QA Pipeline" width="100%"/>
</p>

#### M2 & M5 — Smart Routing & Slot-Aware Itinerary Pipeline
<p align="center">
  <img src="./assets/diagrams/smart-routing-itinerary-pipeline.jpg" alt="UrbanNexaAI Smart Routing and Slot-Aware Itinerary Pipeline" width="100%"/>
</p>

#### M3 — AI Concierge / Chatbot Pipeline
<p align="center">
  <img src="./assets/diagrams/ai-concierge-chatbot-pipeline.jpg" alt="UrbanNexaAI AI Concierge and Chatbot Pipeline" width="100%"/>
</p>

#### M4 — 3D City Visualization Pipeline
<p align="center">
  <img src="./assets/diagrams/3d-city-visualization-pipeline.jpg" alt="UrbanNexaAI 3D City Visualization Pipeline" width="100%"/>
</p>

---

## 3. Verified vs In-Progress Feature Matrix

> Evidence below is strictly grounded in baseline verification ([M0-01](./docs/baselines/M0-01-baseline.md), [M0-03](./docs/baselines/M0-03-smoke-report.md)).

| Capability | Status | Evidence / Notes |
|---|---|---|
| **Traveler SPA (`apps/web`)** | **Verified (Build & Unit)** | `18/18` unit tests (`test-trip.mjs`), `tsc --noEmit` & `vite build` exit `0` |
| **Partner / Operator / Admin Portal (`apps/portal`)** | **Verified (Build)** | `tsc -b` & `vite build` exit `0` |
| **Static Docs Portal (`docs-site`)** | **Verified (Build)** | `tsc -b` & `vite build` exit `0` |
| **Backend API (`apps/api`)** | **Verified (766 Pytest)** | `ruff check` clean, Alembic head `0030_quote_channel_msg`, `766/766` pytest passing (`APP_ENV=test`) |
| **Auth, RBAC & TOTP MFA** | **Verified** | RS256 JWT, rotating refresh cookies, Argon2id, RFC 6238 TOTP, account recovery (`106+` tests) |
| **Deterministic Planner & Trip SSE** | **Verified** | Hard feasibility constraints, locked stops, multi-turn SSE replanning (`263` planner/trip tests) |
| **B2B Tour Quoting & Margin Guard** | **Verified (Code & Tests)** | Rate cards, cost engine, margin floor checks, synthetic `quote-win` model (`31+` tests; requires operator org seed in local DB) |
| **Goong Routing & LLM Concierge (Live)** | **Implemented (Key-Gated)** | Works with mock/offline fallback (`LLM_FALLBACK_ENABLED=true`); live calls require `GOONG_API_KEY` & `GEMINI_API_KEY`/`OPENAI_API_KEY` |
| **VNPay / MoMo Payments** | **Implemented (Sandbox Adapter)** | HMAC-SHA512 / HMAC-SHA256 verified in tests; live checkout disabled until merchant credentials & HTTPS Return/IPN URLs are set |
| **ML Rankers & Flood Classifier** | **Experimental** | Active API uses `rule-baseline-v1`; `bootstrap_xgboost_pilot`, `quote-win`, and flood risk models remain non-production ([MODEL_VERSIONING.md](./MODEL_VERSIONING.md)) |

---

## 4. System Architecture & Technology Stack

<p align="center">
  <img src="./assets/diagrams/system-architecture.jpg" alt="UrbanNexaAI System Architecture" width="100%"/>
</p>

| Layer | Technologies |
|---|---|
| **Traveler Web (`apps/web`)** | React 18.3, TypeScript 5.6, Vite 6, Three.js 0.162, Leaflet, Goong JS, Tailwind CSS, PWA |
| **Partner & Admin Portal (`apps/portal`)** | React 18.3, TypeScript 5.6, Vite 6, Tailwind CSS, Leaflet, Three.js |
| **Docs Portal (`docs-site`)** | React 18.3, TypeScript 5.6, Vite 6 (GitHub Pages hash-routed static build) |
| **Backend API (`apps/api`)** | Python 3.12/3.13, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, Alembic (30 revisions) |
| **Database & Cache** | PostgreSQL 16 + PostGIS 3.4 (SQLite supported for local tests), Redis 7 (optional rate-limit/heartbeat) |
| **Security & Vault** | PyJWT (RS256), Argon2-cffi, PyOTP (RFC 6238), Fernet AES encryption for integration keys |
| **AI & ML Tooling** | OpenAI/Gemini structured prompts (`v3.2.0`), XGBoost, Scikit-learn, Sentence-Transformers (`multilingual-e5-small`) |

See [ARCHITECTURE.md](./ARCHITECTURE.md) for component, ERD, and sequence diagrams.

---

## 5. Quick Start

### Prerequisites
- **Git** + **Git LFS** (required to pull the 9 `.glb` models in `apps/web/public/models_3d/`)
- **Node.js** `20+` & **npm** `10+`
- **Python** `3.12` or `3.13`
- *(Optional)* **Docker** & **Docker Compose v2**

### Option A — Docker Compose (Full Stack)

```bash
git clone https://github.com/NguyenTriBaoThang/UrbanNexaAI.git
cd UrbanNexaAI
cp .env.example .env
# Set required secrets in .env (or generate RS256 keys; see Option B)
docker compose up --build
```

Services started by `docker-compose.yml`:
- **Traveler Web App:** `http://localhost:8080`
- **Partner & Admin Portal:** `http://localhost:8081`
- **FastAPI Backend & Swagger Docs:** `http://localhost:8000/docs`

Local Compose connects the API and worker to the bundled PostGIS service. Use `COMPOSE_DATABASE_URL` for a different PostgreSQL instance. The standalone API reads `DATABASE_URL`. The notification worker requires PostgreSQL.

### Option B — Local Manual Development (Windows PowerShell)

1. **Backend API (`apps/api`):**
   ```powershell
   cd apps/api
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt

   # Copy env template and point DATABASE_URL to a local SQLite or Postgres instance
   Copy-Item ..\..\.env.example .env

   # Generate RS256 JWT keys (required in every environment)
   python -m scripts.generate_auth_keys

   # Apply migrations or initialize an empty local SQLite database at head (0031_m0_frame_schema)
   alembic upgrade head

   # Start API server
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --no-access-log --ws-max-size 65536
   ```

2. **Traveler Web App (`apps/web`):**
   ```powershell
   cd apps/web
   npm ci
   npm run dev
   # Open http://localhost:8080
   ```

3. **Partner & Admin Portal (`apps/portal`):**
   ```powershell
   cd apps/portal
   npm ci
   npm run dev
   # Open http://localhost:8081
   ```

4. **Static Docs Site (`docs-site`):**
   ```powershell
   cd docs-site
   npm ci
   npm run dev
   ```

---

## 6. Live Demo Walkthrough & Product Previews

Follow the 5–7 minute guided walkthrough in [DEMO_SCRIPT.md](./DEMO_SCRIPT.md):
1. **3D Saigon Digital Twin (`/`)**: Interactive Three.js cityscape, day/night toggle, and radar POI markers.
2. **Explore & Filters (`/explore`, `/places`)**: Intent tags, budget/party filters, synchronized Leaflet map, and 3D tilt cards.
3. **AI Concierge (`/chat`)**: Natural-language Vietnamese/English multi-turn planning with SSE progress events.
4. **Slot-Aware Planner & Itinerary (`/planner`, `/itinerary/:id`, `/compare`)**: Deterministic scheduling, road segments, and version comparison.
5. **3D Landmark Viewer (`/map-3d`)**: Calibrated GLB models for Saigon heritage landmarks.
6. **Partner, Operator & Admin Portals (`:8081`)**: Experience slot management, B2B quote margin copilot, and POI QA moderation.

<table align="center" width="100%">
<tr>
<td align="center" width="33%">
  <img src="./assets/screenshots/home_3d.png" width="100%" alt="3D WebGL Saigon Cityscape"/>
  <br/><b>3D WebGL Digital Twin</b>
</td>
<td align="center" width="33%">
  <img src="./assets/screenshots/explore.png" width="100%" alt="Curated Catalog & 3D Tilt Cards"/>
  <br/><b>Catalog & 3D Tilt Cards</b>
</td>
<td align="center" width="33%">
  <img src="./assets/screenshots/planner.png" width="100%" alt="Slot-Aware Route Planner"/>
  <br/><b>Slot-Aware Route Planner</b>
</td>
</tr>
<tr>
<td align="center" width="33%">
  <img src="./assets/screenshots/itinerary.png" width="100%" alt="Timeline & Route KPIs"/>
  <br/><b>Timeline & Road Segments</b>
</td>
<td align="center" width="33%">
  <img src="./assets/screenshots/map_3d.png" width="100%" alt="3D Landmark Viewer"/>
  <br/><b>3D Landmark Viewer (GLB)</b>
</td>
<td align="center" width="33%">
  <img src="./assets/screenshots/provider.png" width="100%" alt="Partner & Operator Portal"/>
  <br/><b>Partner & Admin Portal</b>
</td>
</tr>
</table>

---

## 7. Data, Assets & Model Governance

- **Catalog & Survey Data (`data/`, `Places/`):** Field-survey workbook (`Places/Sai_Gon_Places.xlsx`), OpenStreetMap District 1 dumps (`ODbL 1.0`), and Wikimedia Commons manifests (`CC0` / `CC BY` / `CC BY-SA`). Governed by fail-closed staging approval before production publish.
- **Historical Flood Dataset (`data/raw/hcmc_flood_reports_2002_2026.csv`):** DataSuds DOI `10.23708/8Y16HU` (**CC BY-NC 4.0 — non-commercial research only**).
- **3D Models (`apps/web/public/models_3d/*.glb`, `models_3d/calibration.json`):** 9 `.glb` files (~770 MiB) tracked via Git LFS.
- **ML Artifacts (`models/`):** Governed by [MODEL_VERSIONING.md](./MODEL_VERSIONING.md); weak-label and synthetic artifacts are gated out of production by default.
- **Attribution & Asset Audit:** Full license notices in [LICENSE](./LICENSE), [NOTICE](./NOTICE), and [M0-08 Asset Manifest](./docs/baselines/M0-08-asset-manifest.md).

---

## 8. Testing & Verification

```powershell
# 1. Backend API Lint, Migrations & Pytest (Windows/local test mode)
cd apps/api
.\.venv\Scripts\python.exe -m ruff check app/ tests/ --select E9,F63,F7,F82
.\.venv\Scripts\python.exe -m alembic history
$env:APP_ENV="test"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q

# 2. Traveler Web Unit Tests, Typecheck & Build
cd apps/web
npm run test
npm run lint
npm run build

# 3. Partner & Admin Portal Typecheck & Build
cd apps/portal
npm run lint
npm run build

# 4. Documentation Site Build
cd docs-site
npm run build

# 5. Tracked Secret Scan
cd ../..
.\apps\api\.venv\Scripts\python.exe scripts/secret_scan.py
```

---

## 9. Contributing, Git Rules & Security

- **Branching & Merge Order:** Follow [BRANCHING.md](./BRANCHING.md) (`main` protected, `foundation/m0`, and module branches `feature/m1`–`feature/m5` opening after `foundation-ready`).
- **Pull Requests & Code Ownership:** All PRs require [.github/PULL_REQUEST_TEMPLATE.md](./.github/PULL_REQUEST_TEMPLATE.md), Conventional Commits (`commitlint.config.js`), passing CI checks, and review from [.github/CODEOWNERS](./.github/CODEOWNERS).
- **Contribution & Security Policies:** Read [.github/CONTRIBUTING.md](./.github/CONTRIBUTING.md) and [.github/SECURITY.md](./.github/SECURITY.md). Never commit `.env` files, SQLite snapshots, or private keys.
- **Backlog Tracking:** See [M0-07 Backlog Board](./docs/baselines/M0-07-backlog.md) and `.github/ISSUE_TEMPLATE/`.

---

## 10. Known Limitations & Boundaries

1. **External Credentials Required for Live Mode:** Goong routing/geocoding, Gemini/OpenAI chat completions, Meshy 3D generation, and VNPay/MoMo checkout require valid API/merchant credentials (plus HTTPS Return/IPN URLs for payments). Without them, the platform operates via mock/offline fallbacks where enabled.
2. **Legacy Local SQLite Snapshot (`apps/api/local_explorer.sqlite3`):** Checked-in/local dev snapshots prior to migration `0030` require `alembic upgrade head` and operator org seeding before testing B2B quote endpoints (see [M0-03 Smoke Report](./docs/baselines/M0-03-smoke-report.md)).
3. **Experimental ML Models:** `bootstrap_xgboost_pilot`, `quote-win-xgb-synthetic`, and flood-risk classifiers lack live human-labeled/sensor ground truth and must not replace deterministic feasibility checks.
4. **Windows Sandbox `TestClient` Note:** Running `pytest` inside restricted Windows sandboxes that block loopback sockets hangs `starlette.testclient.TestClient`; run backend tests in a normal local shell with `APP_ENV=test` and `-p no:cacheprovider`.

---

## 11. Repository Structure & Documentation Index

```text
UrbanNexaAI/
├── .github/                   # CI/CD workflows, CODEOWNERS, PR & Issue templates
├── apps/
│   ├── api/                   # FastAPI backend (routers, services, Alembic migrations, 766 tests)
│   ├── portal/                # Partner, Operator & Admin Portal (React/Vite :8081)
│   └── web/                   # Traveler Web App (React/Three.js/Leaflet :8080)
├── assets/                    # UrbanNexaAI logo, banner, screenshots & 7 pipeline diagrams
├── data/                      # Catalogs, OSM raw data, training templates, experiments
├── docs/                      # Technical documentation & M0 baseline reports
├── docs-site/                 # GitHub Pages static documentation site
├── models/                    # Staged ML artifacts & metadata
├── models_3d/                 # 3D landmark calibration registry
├── notebooks/                 # Training & evaluation Colab notebooks
├── Places/                    # Field-survey POI workbook
├── scripts/                   # DB ops, secret scan, GitHub backlog sync & ML scripts
├── ARCHITECTURE.md            # System architecture specification
├── BRANCHING.md               # Git branching, review & merge queue rules
├── DEMO_SCRIPT.md             # 5–7 minute live demo script
├── MODEL_VERSIONING.md        # Model & heuristic governance policy
├── LICENSE & NOTICE           # MIT license & third-party data/asset attributions
└── docker-compose*.yml        # Container orchestration definitions
```

### Key Documentation Links
- [M0-01 Baseline Report](./docs/baselines/M0-01-baseline.md) · [M0-02 Codebase Inventory](./docs/baselines/M0-02-inventory.md) · [M0-03 Smoke Report](./docs/baselines/M0-03-smoke-report.md)
- [M0-05 Repo Migration](./docs/baselines/M0-05-repo-migration.md) · [M0-06 Git Governance](./docs/baselines/M0-06-git-governance.md) · [M0-07 Backlog Board](./docs/baselines/M0-07-backlog.md) · [M0-08 Asset Manifest](./docs/baselines/M0-08-asset-manifest.md)
- [System Architecture](./ARCHITECTURE.md) · [Model Versioning](./MODEL_VERSIONING.md) · [API Reference](./docs/api.md) · [Project Status](./docs/PROJECT_STATUS.md) · [Demo Script](./DEMO_SCRIPT.md)
- App Guides: [Backend API](./apps/api/README.md) · [Traveler Web](./apps/web/README.md) · [Portal](./apps/portal/README.md) · [Docs Site](./docs-site/README.md)
