<div align="center">

<p align="center">
  <img src="./assets/images/logo.png" alt="UrbanNexaAI Logo" height="140" />
</p>

# UrbanNexaAI: Intelligent GeoAI Platform

<p align="center">
  <b>An Intelligent GeoAI Platform for Urban Discovery, Context-Aware Recommendations, and Slot-Aware Itinerary Optimization</b><br/>
  <i>Saigon Travel Guide · AI Concierge · Street-Network Routing · WebGL 3D Landmarks · H3 Spatial POI QA · Slot-Aware Feasibility Solver</i>
</p>

<p align="center">
  <a href="https://nguyentribaothang.github.io/UrbanNexaAI/">
    <img src="./assets/images/btn-technical-document.svg" alt="Technical Documentation Portal" width="360"/>
  </a>
</p>

<p align="center">
  <a href="https://github.com/NguyenTriBaoThang/UrbanNexaAI/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/NguyenTriBaoThang/UrbanNexaAI/ci.yml?label=CI&logo=githubactions" alt="CI Status"/>
  </a>
  <a href="https://github.com/NguyenTriBaoThang/UrbanNexaAI">
    <img src="https://img.shields.io/badge/Repository-NguyenTriBaoThang%2FUrbanNexaAI-teal?logo=github" alt="Repository"/>
  </a>
  <a href="./LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License"/>
  </a>
  <img src="https://img.shields.io/badge/Tests-929_API_+_30_Web_+_10_Contracts-success?logo=pytest" alt="Test Suite"/>
  <img src="https://img.shields.io/badge/Python-3.12+-3776AB?logo=python" alt="Python 3.12+"/>
  <img src="https://img.shields.io/badge/React-18.3-61DAFB?logo=react" alt="React 18.3"/>
  <img src="https://img.shields.io/badge/FastAPI-0.142+-009688?logo=fastapi" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/Three.js-WebGL_3D-black?logo=threedotjs" alt="Three.js"/>
</p>

<p align="center">
  <a href="./apps/web/README.md"><strong>Traveler Web & 3D GeoViz (apps/web)</strong></a>
  &nbsp;•&nbsp;
  <a href="./apps/api/README.md"><strong>Backend API, Routing & AI (apps/api)</strong></a>
  &nbsp;•&nbsp;
  <a href="./apps/portal/README.md"><strong>Partner & Admin Portal (apps/portal)</strong></a>
  &nbsp;•&nbsp;
  <a href="./ARCHITECTURE.md"><strong>Architecture</strong></a>
  &nbsp;•&nbsp;
  <a href="./docs/api.md"><strong>API Reference</strong></a>
</p>

<img src="./assets/images/banner.jpg" alt="UrbanNexaAI: Intelligent GeoAI Platform Banner" width="100%"/>

</div>

---

## 1. Overview & Core Problem

Conventional map and travel apps treat cities as static pins on a 2D map. In practice, **a venue being open on a map does not guarantee a traveler can join an experience when they arrive**:
- Cultural workshops, guided heritage visits, and dining sessions operate on **discrete arrival windows with finite seat capacities**.
- Multi-stop urban trips are constrained by real street-network travel times, entrance access rules, midday heat/rain, and budget ceilings.
- Unconstrained LLM chatbots frequently hallucinate unverified places, stale prices, or physically infeasible schedules.

**UrbanNexaAI** addresses this through a deterministic **four-tier temporal-spatial model**:

$$\text{POI (Verified Place \& Entrances)} \longrightarrow \text{Experience (Activity)} \longrightarrow \text{ExperienceSlot (Time Window + Capacity)} \longrightarrow \text{Feasible Itinerary}$$

- **Urban Focus:** Ho Chi Minh City (with verified central pilot coverage across **Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh** and citywide catalog discovery).
- **Hard Feasibility First:** Opening windows, remaining seats, street-network travel legs, and group budgets are verified deterministically before AI ranking or natural-language generation.

---

## 2. System Architecture & Sub-System Guides

<p align="center">
  <img src="./assets/diagrams/system-architecture.jpg" alt="UrbanNexaAI System Architecture" width="100%"/>
</p>

To keep this main README concise, **detailed pipeline diagrams and product UI screenshots are organized inside each sub-system's dedicated README**:

| Sub-System | Directory & Port | Responsibilities | Detailed Diagrams & Screenshots Inside |
|---|---|---|---|
| **Backend GeoAI, Smart Routing & AI Engine** | [`apps/api/`](./apps/api/README.md) (`:8000`) | 33 FastAPI routers, PostGIS/SQLite + Alembic (`31` revisions), Street-Network Routing & Corridor Detours, AI Concierge SSE, Slot-Aware Planner, RS256 Auth/RBAC | End-to-End Pipeline, Functional Baselines, Smart Routing Pipeline, AI Concierge Pipeline |
| **Traveler Web & 3D GeoViz Application** | [`apps/web/`](./apps/web/README.md) (`:8080`) | Saigon Editorial Travel UI (Light/Dark), 3D Tilt Postcards, WebGL 3D Saigon Landmarks (`.glb`), Interactive Directions Studio, AI Chat, Travel Guides | 3D City Visualization Pipeline + 5 Product UI Previews |
| **Partner, Operator & Admin Portal** | [`apps/portal/`](./apps/portal/README.md) (`:8081`) | Admin POI Moderation & H3 Res 9 QA, Partner Experience & Slot Calendar, B2B Tour Quoting & Margin Guard, TOTP MFA & Audit Console | Admin POI Management & QA Pipeline + Portal Console Preview |
| **Shared Contracts & Schemas** | [`packages/shared/`](./packages/shared/README.md) | Cross-module JSON Schemas, TypeScript types, and contract validation tests (`10/10`) | OpenAPI & Schema Governance |

---

## 3. Functional Capabilities Summary

| Capability Domain | Key Highlights |
|---|---|
| **POI Data Layer & H3 QA** | Multi-source Saigon POI catalog (`1,070+` verified places), `poi_entrances` & `poi_footprints`, H3 Resolution 9 indexing, source-scoped expiring `Evidence`, and quarantined staging import QA. |
| **Street-Network Routing & ETA** | Multimodal routing (`Goong` + optional local `Valhalla` pedestrian graph), mode/wheelchair-aware entrance selection, asymmetric travel-time matrices, polyline corridor POI search, detour insertion cost ($\Delta\tau$), and Open-Meteo weather/AQI context. |
| **AI Concierge & Context Ranking** | Bilingual (VI/EN) multi-turn trip planning over SSE (`/api/trips/stream`), structured constraint extraction (`v3.2.0`), deterministic `rule-baseline-v1` ranker, and gated ML experiments (`MODEL_VERSIONING.md`). |
| **WebGL 3D City & Saigon Travel UI** | Synchronized Three.js WebGL 2 + Goong GL 3D landmarks (*Dinh Độc Lập, Bitexco, Nhà thờ Đức Bà, Chợ Bến Thành, Nhà hát TP, Landmark 81*), 3D perspective postcards (`TiltCard3D`), and Saigon editorial handbook (`/guides`). |
| **Slot-Aware Planner, Booking & B2B** | Multi-objective feasible itinerary solver, dynamic delay replanning, 15-minute optimistic seat holds, VNPay/MoMo HMAC sandbox adapters, and B2B tour operator quote & margin copilot. |

---

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend (`apps/web`, `apps/portal`, `docs-site`)** | React 18.3, TypeScript 5.6, Vite 6, Three.js 0.162, Goong JS, Leaflet, Tailwind CSS, PWA |
| **Backend (`apps/api`)** | Python 3.12+, FastAPI 0.142+, Pydantic v2, SQLAlchemy 2.0, GeoAlchemy2, Alembic (`0031_m0_frame_schema`) |
| **Data, Cache & Routing** | PostgreSQL 16 + PostGIS 3.4 (SQLite supported for local dev/tests), Redis 7, Goong API, Valhalla |
| **Security & AI/ML** | RS256 JWT + Rotating Refresh Cookies, Argon2id, RFC 6238 TOTP MFA, Fernet Vault, Gemini/OpenAI, XGBoost |

---

## 5. Quick Start

### Prerequisites
- **Git** + **Git LFS** (for 3D `.glb` landmark assets in `apps/web/public/models_3d/`)
- **Node.js** `20+` & **npm** `10+`
- **Python** `3.12+`
- *(Optional)* **Docker** & **Docker Compose v2**

### Option A — Docker Compose
```bash
git clone https://github.com/NguyenTriBaoThang/UrbanNexaAI.git
cd UrbanNexaAI
cp .env.example .env
# Populate AUTH_JWT_PRIVATE_KEY_B64 (run `python -m scripts.generate_auth_keys` in apps/api)
docker compose up --build
```

### Option B — Local Development (Windows PowerShell)

1. **Backend API (`http://localhost:8000/docs`):**
   ```powershell
   cd apps/api
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   Copy-Item ..\..\.env.example .env
   python -m scripts.generate_auth_keys
   alembic upgrade head
   python -m scripts.sync_rbac
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --ws-max-size 65536
   ```

2. **Traveler Web (`http://localhost:8080`):**
   ```powershell
   npm --prefix apps/web ci
   npm --prefix apps/web run dev
   ```

3. **Partner & Admin Portal (`http://localhost:8081`):**
   ```powershell
   npm --prefix apps/portal ci
   npm --prefix apps/portal run dev
   ```

---

## 6. Verification & Quality Gates

```powershell
# 1. Backend Lint & Full Pytest Suite
cd apps/api
.\.venv\Scripts\python.exe -m ruff check app/ tests/ --select E9,F63,F7,F82
$env:APP_ENV = "test"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q
cd ../..

# 2. Shared Module Contracts
npm run test:contract:modules

# 3. Traveler Web Unit Tests, Typecheck & Production Build
npm --prefix apps/web test
npm --prefix apps/web run build

# 4. Partner & Admin Portal Typecheck & Build
npm --prefix apps/portal run lint
npm --prefix apps/portal run build

# 5. Repository Secret Scan
python scripts/secret_scan.py
```

---

## 7. Repository Structure & Governance

```text
UrbanNexaAI/
├── apps/
│   ├── api/                   # FastAPI backend, routing engine, AI workflows & migrations
│   ├── portal/                # Partner, Tour Operator & Admin Portal (:8081)
│   └── web/                   # Traveler Web App & WebGL 3D Saigon Guide (:8080)
├── packages/shared/           # Shared JSON Schemas, TypeScript types & contract tests
├── deploy/valhalla/           # Optional local pedestrian routing container & graph builder
├── assets/                    # Brand assets, architecture/pipeline diagrams & UI previews
├── data/                      # Curated catalogs, OSM raw data & evaluation manifests
├── docs/                      # Architecture specs, OpenAPI snapshot & baseline reports
├── docs-site/                 # Static documentation portal (GitHub Pages)
├── models/                    # Governed ML artifacts & metadata
├── scripts/                   # Dev launchers, DB backups, secret scanner & evaluation scripts
├── ARCHITECTURE.md            # Detailed C4, ERD & sequence specifications
├── BRANCHING.md               # Branch protection & Conventional Commits rules
├── MODEL_VERSIONING.md        # ML model & deterministic baseline governance
└── LICENSE & NOTICE           # MIT License & open-data attributions (ODbL / CC BY-SA)
```

- **Origin & Attribution:** Built upon [NguyenTriBaoThang/LocalExplorerAI](https://github.com/NguyenTriBaoThang/LocalExplorerAI) (baseline `70c5409`). Full data and 3D/photo licenses are documented in [LICENSE](./LICENSE) and [NOTICE](./NOTICE).
- **Security & Contribution:** Follow [.github/CONTRIBUTING.md](./.github/CONTRIBUTING.md), [.github/SECURITY.md](./.github/SECURITY.md), and [BRANCHING.md](./BRANCHING.md). Never commit `.env` files, private keys, or raw GPS traces.
