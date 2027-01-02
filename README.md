<div align="center">

<p align="center">
  <img src="./assets/images/logo.png" alt="UrbanNexaAI Logo" height="180" />
</p>

# UrbanNexaAI

<p align="center">
  <b>GeoAI Platform for Urban Discovery and Slot-Aware Itinerary Planning in Ho Chi Minh City</b><br/>
  <i>3D WebGL Landmarks · AI Travel Concierge · Street Routing &amp; ETA · H3 Spatial Analysis · Group Budgets · Experience Booking · Tour Operator Quoting</i>
</p>

<p align="center">
  <a href="https://nguyentribaothang.github.io/UrbanNexaAI/">
    <img src="./assets/images/btn-technical-document.svg" alt="Open UrbanNexaAI technical documentation" width="400"/>
  </a>
</p>

<p align="center">
  <a href="https://github.com/NguyenTriBaoThang/UrbanNexaAI/actions/workflows/ci.yml">
    <img src="https://github.com/NguyenTriBaoThang/UrbanNexaAI/actions/workflows/ci.yml/badge.svg" alt="CI Pipeline"/>
  </a>
  <a href="https://github.com/NguyenTriBaoThang/UrbanNexaAI">
    <img src="https://img.shields.io/badge/Repository-NguyenTriBaoThang%2FUrbanNexaAI-teal?logo=github" alt="UrbanNexaAI repository"/>
  </a>
  <a href="./LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License"/>
  </a>
  <a href="./apps/api/README.md">
    <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&amp;logoColor=white" alt="Python 3.12"/>
    <img src="https://img.shields.io/badge/FastAPI-0.142+-009688?logo=fastapi&amp;logoColor=white" alt="FastAPI 0.142 or later"/>
  </a>
  <a href="./apps/web/README.md">
    <img src="https://img.shields.io/badge/React-18.3-163D45?logo=react" alt="React 18.3"/>
    <img src="https://img.shields.io/badge/Three.js-WebGL_3D-black?logo=threedotjs" alt="Three.js and WebGL"/>
  </a>
</p>

<p align="center">
  <a href="http://localhost:8080/"><strong>Explore Web App</strong></a>
  &nbsp;•&nbsp;
  <a href="http://localhost:8081/"><strong>Partner &amp; Admin Portal</strong></a>
  &nbsp;•&nbsp;
  <a href="./ARCHITECTURE.md"><strong>System Architecture</strong></a>
  &nbsp;•&nbsp;
  <a href="./MODEL_VERSIONING.md"><strong>Model Registry &amp; ML</strong></a>
  &nbsp;•&nbsp;
  <a href="./docs/api.md"><strong>API Reference</strong></a>
  &nbsp;•&nbsp;
  <a href="./.github/workflows/ci.yml"><strong>Build &amp; Test Workflow</strong></a>
</p>

<img src="./assets/images/banner.png" alt="UrbanNexaAI — AI travel planning, smart routing and 3D city exploration in Ho Chi Minh City" width="100%"/>

</div>

---

## 📌 Executive Overview

### The Core Problem

A museum may still be open when a group arrives, even though the last guided tour has departed. A workshop may have one seat left for a party of two. A café that looks close on the map may take a long detour to reach from the nearest accessible entrance.

These details determine whether a day in Ho Chi Minh City works in practice. Travelers need to know **where to go, when to arrive, how many people can join and what the entire group will spend**.

### The UrbanNexaAI Solution

UrbanNexaAI connects a city guide, a conversational trip planner and a booking system. Travelers explore places and build routes. Local providers publish activities and availability. Tour operators prepare group quotes, while administrators review the places, entrances and source records behind each recommendation.

The platform models each bookable stop in four layers.

$$\text{Place and entrance} \longrightarrow \text{Experience} \longrightarrow \text{Time slot and seats} \longrightarrow \text{Itinerary}$$

> **Example request**<br/>
> “Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử, ăn uống”<br/>
> *Two days in Saigon for two people, with a group budget of 3,000,000 VND and an interest in coffee, history and food.*

In the [itinerary shown below](./assets/screenshots/readme/ai-itinerary.jpg), the estimated group cost is **2,796,000 VND**, leaving **204,000 VND** before accommodation. The estimate excludes lodging and travel to and from the city. Prices and availability depend on the selected dates and the catalog at planning time.

---

## 📸 Product Screenshots

<table align="center" width="100%">
<tr>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/saigon-home.jpg">
    <img src="./assets/screenshots/readme/saigon-home.jpg" width="100%" alt="Saigon travel guide hero with the AI trip planner input and category strip"/>
  </a>
  <br/><b>Saigon Travel Guide</b>
</td>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/ai-itinerary.jpg">
    <img src="./assets/screenshots/readme/ai-itinerary.jpg" width="100%" alt="Two-day Saigon group itinerary with daily timeline, route map and estimated budget"/>
  </a>
  <br/><b>AI Concierge &amp; Trip Budget</b>
</td>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/landmark-map.jpg">
    <img src="./assets/screenshots/readme/landmark-map.jpg" width="100%" alt="Independence Palace in the unified 3D urban map with landmark presets and camera angles"/>
  </a>
  <br/><b>3D Landmark Explorer</b>
</td>
</tr>
<tr>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/places.jpg">
    <img src="./assets/screenshots/readme/places.jpg" width="100%" alt="Ho Chi Minh City place directory with category, neighborhood and 3D interior filters"/>
  </a>
  <br/><b>Places &amp; Local Experiences</b>
</td>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/vietnamese-cuisine.jpg">
    <img src="./assets/screenshots/readme/vietnamese-cuisine.jpg" width="100%" alt="Interactive 2.5D exploded-layer breakdown of Saigon beef pho and Vietnamese dishes"/>
  </a>
  <br/><b>Vietnamese Cuisine 2.5D Explorer</b>
</td>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/vietnam-34-provinces.jpg">
    <img src="./assets/screenshots/readme/vietnam-34-provinces.jpg" width="100%" alt="Interactive 34-province Vietnam map showing 2025 merged administrative boundaries and POI coverage"/>
  </a>
  <br/><b>Vietnam 34-Province Map</b>
</td>
</tr>
<tr>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/portal.jpg">
    <img src="./assets/screenshots/readme/portal.jpg" width="100%" alt="Portal workspace switcher for administrator, partner and tour operator roles"/>
  </a>
  <br/><b>Partner, Operator &amp; Admin Portal</b>
</td>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/spatial-catalog.jpg">
    <img src="./assets/screenshots/readme/spatial-catalog.jpg" width="100%" alt="H3 spatial POI management workspace showing District 1 density cells, POIs and road segments"/>
  </a>
  <br/><b>H3 Spatial POI Workspace</b>
</td>
<td align="center" width="33%" valign="top">
  <a href="./assets/screenshots/readme/admin-analytics.jpg">
    <img src="./assets/screenshots/readme/admin-analytics.jpg" width="100%" alt="Admin portal analytics overview with traffic trends, session metrics and hourly activity"/>
  </a>
  <br/><b>Admin Analytics &amp; Overview</b>
</td>
</tr>
</table>

*Select any screenshot to open the full-size image. Switch between 2D exploration, 3D landmarks, turn-by-turn directions and the 34-province Vietnam map inside the unified urban map.*

---

## 🌟 Key System Capabilities

### Spatial Experience & 3D WebGL Digital Twin

- **Saigon city guide** — Browse cultural sites, cafés, restaurants, hotels and local experiences. Filter by neighborhood and category, read editorial guides and open a place on the map.
- **Interactive landmarks** — Explore Dinh Độc Lập, Nhà thờ Đức Bà, Chợ Bến Thành, Nhà hát Thành phố, Bitexco and Landmark 81. Switch camera angles, inspect a building or return to the lighter 2D map.
- **Spatial quality control** — Compare place coordinates, entrances and building footprints against ward boundaries and H3 cells. Review duplicate imports and source evidence before publishing changes.
- **3D content management** — Calibrate position, heading, elevation and scale, edit landmark stories and submit generation jobs to Meshy when configured.

### Conversational AI Concierge & Multi-Day Travel Planning

- **Travel preferences** — Describe the trip in natural language. The assistant extracts dates, party size, group budget, travel mode and interests, then asks for missing details.
- **Streaming itinerary** — Follow the planning steps in AI Chat as the API sends Server-Sent Events (SSE). The map, daily timeline and cost summary let travelers inspect the same proposal from different views.
- **Group decisions** — Pin places, collect feedback, review proposed changes and restore earlier versions. Share a read-only itinerary or invite others to submit edits through a collaboration link.

### Street Routing & Slot-Aware Itinerary Optimization

- **Entrance selection and directions** — Select an entrance for the travel mode, compare travel times in each direction and display road geometry and maneuvers where available.
- **Nearby discovery** — Search along a route and estimate the extra distance and time required to add a stop. Goong supports motorbike and car routing. A configured Valhalla graph adds pedestrian routing.
- **Feasibility checks** — Check arrival windows, duration, available seats and per-person or group pricing against the itinerary budget. When no schedule fits, the planner returns diagnostics to help the traveler change their constraints.
- **Replanning** — Review alternatives after a delay or weather disruption. Forecasts, air quality and rain advisories depend on coverage for the chosen location and date.

### B2B Tour Operator Quoting & Pricing

- **Quote preparation** — Extract tour requirements, request missing information and calculate itemized costs using tour templates and versioned supplier rate cards.
- **Pricing review** — Inspect the break-even price, markup and margin before sharing a quote. The margin guard flags quotes below the configured floor and suggests changes to costs or pricing.
- **Reconciliation** — Compare quoted supplier costs with actual expenses and review margin and return on investment across tours.

### Partner Operations, Booking & Payments

- **Partner workspace** — Manage business profiles, place records, supporting evidence, experiences, weekly calendars and capacity. Review booking and cancellation requests, customer feedback and activity reports.
- **Seat holds** — Creating an itinerary leaves inventory unchanged. A booking request checks catalog eligibility, current prices and remaining capacity. A hold lasts up to **15 minutes** and ends no later than the start of the session.
- **Checkout and reviews** — Track booking status, cancellation decisions and payment history. VNPay and MoMo adapters handle checkout and signed callbacks when configured. Eligible travelers can review completed experiences.

### Identity, Access Control & Administration

- **Separate sessions** — Open the traveler app on port `8080` and the staff portal on port `8081` in one browser. Each local app uses its own session cookies, so signing out of one preserves the other.
- **Account protection** — Account recovery, Google sign-in when configured, device management, rotating refresh tokens and TOTP multi-factor authentication.
- **Role-based access** — Providers manage their own operations, operators work within their organization, and administrators manage users, permissions, partner approvals, integrations, moderation and audit logs.
- **Traveler interface** — Vietnamese and English language options, light and dark themes, reduced motion, public catalog caching and opt-in push notifications.

---

## 🏛️ System Architecture

[![Architecture diagram of nguyentribaothang/urbannexaai](https://gitdiagram.com/nguyentribaothang/urbannexaai/diagram.png)](https://gitdiagram.com/nguyentribaothang/urbannexaai?utm_source=readme&utm_medium=picture)

*Select the diagram to explore the repository on GitDiagram. The [architecture specification](./ARCHITECTURE.md) documents data relationships, service boundaries and request flows alongside the code.*

| Application | Access | Purpose |
| --- | --- | --- |
| [Traveler Web](./apps/web/README.md) | [8080](http://localhost:8080/) | City guide, AI Chat, maps, trip history, comparisons and booking |
| [Partner, Operator & Admin Portal](./apps/portal/README.md) | [8081](http://localhost:8081/) | Provider schedules, quotes, spatial review and platform operations |
| [FastAPI Backend](./apps/api/README.md) | [8000](http://localhost:8000/docs) | API contracts, permissions, planning, inventory and external adapters |
| [Shared Contracts](./packages/shared/README.md) | Library | JSON Schemas, TypeScript types and contract tests |
| [Documentation Site](./docs-site/README.md) | [GitHub Pages](https://nguyentribaothang.github.io/UrbanNexaAI/) | Static guides, diagrams and API documentation |

A trip message reaches `POST /api/assistant/messages`. The API streams each step while it reads the request, finds places, checks them and sets the times. The traveler then picks an itinerary, and `POST /api/assistant/trips` saves it. See the [assistant guide](./docs/product/M3-tro-ly.md). The slot-aware planner exposes separate preview and confirmation endpoints. A separate booking action, such as `POST /api/bookings`, starts the seat-hold workflow.

---

## 💻 Technology Stack

| Layer | Technology | Primary Function |
| --- | --- | --- |
| **Web** | React 18.3, TypeScript, Vite 6 | City guide, AI Chat and itinerary editing |
| **Maps & 3D** | Three.js, WebGL, GLB, Goong JS, Leaflet, H3 | Landmark rendering, 2D maps and spatial indexing |
| **Partner & Admin Portal** | React, Tailwind CSS, Lucide | Staff views, forms, calendars and maps |
| **Backend API** | Python, FastAPI, Uvicorn, Pydantic | API requests, SSE and WebSockets |
| **Data & ORM** | PostgreSQL 16, PostGIS 3.4, SQLAlchemy, Alembic | Spatial data, capacity, history and migrations |
| **Local data** | SQLite | Local API storage and test fixtures |
| **Identity** | PyJWT, Argon2id, PyOTP, Fernet | Session tokens, password hashes, TOTP and key storage |
| **AI & ML** | Local Qwen3-1.7B, Gemini, OpenAI, XGBoost, multilingual E5 | Intent parsing, ranking and semantic search |
| **Routes & Weather** | Goong, Valhalla, Open-Meteo | Road and pedestrian routes, forecasts and air quality |
| **Checkout & assets** | VNPay, MoMo, Meshy | Payment callbacks and 3D asset generation |
| **DevOps** | Docker Compose, Nginx, Redis, GitHub Actions | Container setup, reverse proxy, rate limits and CI |

---

## 🤖 AI & Machine Learning Pipeline

The assistant interprets the request. The planner checks route, time, price and capacity constraints. The experience ranker orders eligible candidates using the available evidence.

```mermaid
flowchart TB
    Req["Trip request"] --> Input["Extract group size, budget, dates and interests"]
    Input --> Search["Find places, entrances and available slots"]
    Search --> Check{"Can the group attend?"}
    Check -- No --> Explain["Explain the constraint and ask for a change"]
    Check -- Yes --> Score["Compare cost, time, interests and weather"]
    Score --> Rules["Default · Rule-based ranking"]
    Score -. Opt-in evaluation .-> Pilot["Experimental · XGBoost"]
    Rules --> Plan["Review the itinerary, route and group cost"]
    Pilot -.-> Report["Compare against the baseline"]
    classDef main fill:#123d35,stroke:#477a6b,color:#fff
    classDef review fill:#e5f3eb,stroke:#477a6b,color:#123d35
    classDef experiment fill:#f7efdf,stroke:#ac8856,color:#523d1f
    class Req,Plan main
    class Check,Rules review
    class Pilot,Report experiment
```

### Model Governance & Real Status

| Model | Status | Evidence and use |
| --- | --- | --- |
| **Rule-based ranking** | Default | `rule-baseline-v1` scores candidates using declared preferences and trip constraints. |
| **XGBoost ranking** | Opt-in experiment | The [bootstrap model](./models/ai-ranker/) uses [15 features](./models/ai-ranker/feature_schema.json) and weakly labeled scenarios. It requires explicit opt-in. |
| **Quote acceptance** | Experimental | The [quote model](./models/quote-win/) uses synthetic records. Operators can compare pricing scenarios against actual margins. |
| **Semantic search** | Optional | The [E5 setup script](./apps/api/scripts/download_e5_model.py) downloads external model weights for dense retrieval. |
| **Flood risk** | Research | Weather-based advisories provide context. The [research artifacts](./models/dataset-17-experiment/MODEL_CARD.md) do not establish real-time street conditions. |

See the [model versioning policy](./MODEL_VERSIONING.md) for feature definitions, evaluation datasets and promotion criteria. The [prompt catalog](./apps/api/app/prompts/v3_3_0/) covers travel assistance, replanning and tour quotations.

---

## 🚦 Verified System Status & Progress

The local verification run passed **447 checks** across 406 selected API tests, 35 traveler Web tests and 6 shared contract tests. The [CI workflow](./.github/workflows/ci.yml) defines the broader repository checks.

| Area | Coverage | Pass | Tests |
| --- | --- | ---: | --- |
| **Multi-day trips** | Parsing, group budgets, route changes, feedback and version history | 288 | [Trip suite](./apps/api/tests/trip/) |
| **Sign-in** | Login, refresh, revocation and separate Web and Portal sessions | 27 | [Sessions](./apps/api/tests/test_auth_sessions.py) · [Local](./apps/api/tests/test_local_auth.py) |
| **Quotes** | Quote requests, missing fields, templates and pricing | 20 | [Operator quotes](./apps/api/tests/test_operator_quotes.py) |
| **Portal** | Provider tools and admin controls | 17 | [Partner](./apps/api/tests/test_partner_portal.py) · [Platform](./apps/api/tests/test_portal_platform.py) |
| **AI and ranking** | Prompt workflows, feasibility filters and model eligibility | 17 | [Prompts](./apps/api/tests/test_ai_workflows.py) · [Models](./apps/api/tests/test_ml_models.py) |
| **Routes** | Routing, road geometry and provider error handling | 16 | [Routing](./apps/api/tests/test_routing.py) · [Roads](./apps/api/tests/test_trip_road_routes.py) |
| **Planner** | Time windows, party size, available seats and cost limits | 11 | [Planner](./apps/api/tests/test_planner.py) |
| **Booking** | Seat holds and MoMo callbacks | 10 | [Bookings](./apps/api/tests/test_bookings.py) · [MoMo](./apps/api/tests/test_momo.py) |
| **Traveler Web** | Trip UI logic, map state and 3D asset loading | 35 | [Trip tests](./apps/web/scripts/test-trip.mjs) · [3D tests](./apps/web/scripts/test-digital-twin.mjs) |
| **Schemas** | Schema checks and shared formats | 6 | [Schemas](./packages/shared/scripts/test-module-contracts.mjs) |

<details>
<summary><strong>Reproduce the selected checks</strong></summary>

After completing the Quick Start Guide, open a new PowerShell terminal at the repository root. These commands use a test process and an isolated SQLite database.

```powershell
npm --prefix apps/web test
npm run test:contract:modules
Set-Location apps/api
$env:APP_ENV = "test"
$env:DATABASE_URL = "sqlite://"
$env:ROUTING_PROVIDER = "mock"
$env:RATE_LIMIT_ENABLED = "false"
$checks = @(
    "tests/test_planner.py", "tests/test_ai_workflows.py", "tests/test_ml_models.py",
    "tests/test_operator_quotes.py", "tests/test_local_auth.py", "tests/test_auth_sessions.py",
    "tests/test_routing.py", "tests/test_bookings.py", "tests/test_portal_platform.py",
    "tests/test_momo.py", "tests/test_partner_portal.py", "tests/test_trip_road_routes.py"
)
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q @checks
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/trip/
```

</details>

The API tests used isolated SQLite databases and test providers. Live payment settlement and commercial routing coverage require separate verification. See the [visual QA report](./VISUAL_QA_REPORT.md), [accessibility report](./ACCESSIBILITY_REPORT.md) and [performance report](./PERFORMANCE_REPORT.md) for browser evidence.

---

## 🚀 Quick Start Guide

### Prerequisites

- **Git and Git LFS** for the GLB landmark assets.
- **Python 3.12** for the API and local signing-key setup.
- **Node.js 22 and npm 10+** for local frontend development.
- **Docker and Docker Compose v2** for the containerized setup.

### Clone and configure the repository

The following PowerShell commands prepare a new checkout for either setup option.

```powershell
git lfs install
git clone https://github.com/NguyenTriBaoThang/UrbanNexaAI.git
Set-Location UrbanNexaAI
git lfs pull
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

Set-Location apps/api
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.generate_auth_keys
Set-Location ../..
```

For a new installation, copy the generated `AUTH_JWT_KEY_ID` and `AUTH_JWT_PRIVATE_KEY_B64` values into their existing entries in the root `.env`. The generator prints the values to your terminal. Keep existing working keys in place. If `apps/api/.env` also exists, check it for overrides before starting a local API.

### Option A — Docker Compose

Check `POSTGRES_PASSWORD` and `COMPOSE_DATABASE_URL` in the root `.env`. The API container connects to the PostgreSQL service named `db`. Run the following commands from the repository root.

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs --tail 50 api
```

Compose starts PostgreSQL/PostGIS, Redis, the API, the background worker, Web and Portal. The API startup command applies migrations and synchronizes role permissions. With `REAL_DATA_ONLY=true`, a fresh database starts without the simulated catalog.

Open [Traveler Web](http://localhost:8080/), [Staff Portal](http://localhost:8081/) or [Swagger UI](http://localhost:8000/docs). Check [API health](http://localhost:8000/health) and [database readiness](http://localhost:8000/ready) if a page fails to load.

### Option B — Manual Local Development

#### Backend API

For a new local database, set `APP_ENV=development` and `DATABASE_URL=sqlite:///./urban_local.sqlite3` in the root `.env`. The relative database path starts in `apps/api`. Keep your existing connection string if the database is already configured.

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.sync_rbac
```

**Choose a catalog for a fresh database.** Skip this step if you already have local data. Run the selected commands in `apps/api` before starting the API.

<details>
<summary><strong>Ho Chi Minh City catalog</strong> · Restore 1,087 POIs, ward boundaries, H3 cells and experience schedules</summary>

Use a fresh development database. The [city snapshot](./data/portable/city-catalog.json) includes 1,076 public places and 11 hidden records. To explore it locally, set the following variables in the API terminal before starting the server.

```powershell
$env:REAL_DATA_ONLY = "false"
.\.venv\Scripts\python.exe -m scripts.city_catalog import ../../data/portable/city-catalog.json --demo
```

The demo displays public records as simulated and keeps hidden records hidden. For a review-only import, keep `REAL_DATA_ONLY=true` and omit `--demo`. Neither mode grants account access or makes seats bookable. See the [setup and data inventory](./data/portable/README.md) before importing.

</details>

<details>
<summary><strong>Legacy reference catalog</strong> · Inspect place, experience and historical schedule records</summary>

Keep `REAL_DATA_ONLY=true`.

```powershell
.\.venv\Scripts\python.exe -m scripts.portable_catalog import ../../data/portable/catalog.json
```

The [portable catalog](./data/portable/README.md) contains no user accounts or active booking inventory. Historical slots have zero bookable seats. Public views can remain empty until the records have passed verification.

</details>

<details>
<summary><strong>Local demo</strong> · Explore simulated experiences and test role-specific sign-in</summary>

Use a separate, freshly migrated development database and set `REAL_DATA_ONLY=false`. Supply unique passwords for the accounts you need in the ignored root `.env` file.

- **Traveler** — `DEMO_TRAVELER_EMAIL` and `DEMO_TRAVELER_PASSWORD`
- **Partner** — `DEMO_PROVIDER_EMAIL` and `DEMO_PROVIDER_PASSWORD`
- **Administrator** — `DEMO_ADMIN_EMAIL` and `DEMO_ADMIN_PASSWORD`

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_db
.\.venv\Scripts\python.exe -m scripts.create_demo_provider
```

The first command creates simulated experiences and the configured traveler and admin accounts. The second creates a partner login with a separate business profile. To add only a partner in development, run the second command alone with a 12–128 character password. It also works with `REAL_DATA_ONLY=true`.

Keep the portable catalog and demo seed in separate databases. They can contain the same provider slug.

</details>

Start the API in the same terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log --ws-max-size 65536
```

#### Traveler Web App

Open a new terminal at the repository root.

```powershell
Set-Location apps/web
npm ci
npm test
npm run dev
```

Visit [AI Chat](http://localhost:8080/chat), [Places](http://localhost:8080/places), [3D Map](http://localhost:8080/map-3d) or [Directions](http://localhost:8080/directions).

#### Partner, Operator & Admin Portal

Open another terminal at the repository root.

```powershell
Set-Location apps/portal
npm ci
npm run dev
```

Use an account with the appropriate permissions for the [partner](http://localhost:8081/partner), [operator](http://localhost:8081/operator) or [administrator](http://localhost:8081/admin) workspace. Keep the same hostname across both apps when testing local session isolation.

#### Tests & Production Builds

Run the following from a fresh terminal at the repository root after installing the app dependencies.

```powershell
npm run test:contract:modules
npm --prefix apps/web test
npm --prefix apps/web run build
npm --prefix apps/portal run build

Set-Location apps/api
$env:APP_ENV = "test"
$env:DATABASE_URL = "sqlite://"
$env:ROUTING_PROVIDER = "mock"
.\.venv\Scripts\python.exe -m ruff check app/ tests/ --select E9,F63,F7,F82
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q
```

The last command runs the full API suite. For the optional ranking experiments in CI, install [the training dependencies](./apps/api/requirements-ranking-training.txt) in the test environment.

---

## 📁 Repository Directory Structure

```text
UrbanNexaAI/
├── .github/workflows/          # CI, releases and documentation deployment
├── apps/
│   ├── api/
│   │   ├── app/
│   │   │   ├── adapters/      # External service interfaces
│   │   │   ├── api/           # Routes, permission guards and dependencies
│   │   │   ├── core/          # Settings, observability and feature flags
│   │   │   ├── models/        # Database entities
│   │   │   ├── prompts/       # Versioned AI workflows
│   │   │   ├── schemas/       # Request and response validation
│   │   │   └── services/      # Planning, routing, quoting and booking
│   │   ├── migrations/        # Alembic database revisions
│   │   ├── scripts/           # Catalog imports, local accounts and workers
│   │   └── tests/             # API and domain tests
│   ├── portal/                # Partner, tour operator and admin workspaces
│   └── web/                   # Traveler application and public 3D assets
├── packages/shared/           # Shared types, schemas and contract checks
├── assets/                    # Branding, screenshots and diagrams
├── data/                      # Reference catalogs, source data and datasets
├── deploy/valhalla/           # Optional pedestrian routing service
├── docs/                      # API, operations and engineering specifications
├── docs-site/                 # Technical documentation website
├── models/                    # Model cards, artifacts and evaluation results
├── models_3d/                 # Landmark calibration and model packs
├── scripts/                   # Local tooling, evaluation and database operations
├── ARCHITECTURE.md            # Architecture and service interactions
├── MODEL_VERSIONING.md        # Ranking and model governance
├── docker-compose.yml         # Local container services
└── README.md                  # Project overview and setup
```

---

## ⚠️ Known Boundaries & Current Limitations

- **Catalog coverage** — The screenshots reflect one installation in Ho Chi Minh City. Place counts, opening hours and available seats change as providers and administrators update the catalog.
- **Local AI** — For the first installation on Windows x64, run `.\scripts\start-qwen.ps1` from the repository root to download the CPU runtime and quantized weights. Select Qwen3-1.7B in [Admin integrations](http://127.0.0.1:8081/admin/integrations), save and test the connection. The Windows development API starts the installed runtime on demand. To manage the process manually, set `QWEN_AUTOSTART=false`. See the [assistant guide](./docs/product/M3-tro-ly.md#qwen3-17b-cục-bộ).
- **Cloud AI** — Select Gemini or OpenAI and configure the corresponding key. The saved provider overrides `LLM_PROVIDER`. [Chat status](http://localhost:8000/api/chat/status) reports configuration, not a live inference check.
- **Voice in Chat** — In the API environment under `apps/api`, run `python -m pip install -r requirements-voice.txt` and `python -m scripts.setup_voice`. Open [Chat](http://127.0.0.1:8080/chat), press **Talk to AI** and allow microphone access. Pause or press **Send now**. The API transcribes speech locally, then the selected chat model processes the text. Use **Voice settings** to switch microphones or dictate into a draft. See [voice commands and privacy](./docs/product/M3-tro-ly.md#trò-chuyện-bằng-giọng-nói).
- **Map coverage** — Goong directions use `GOONG_API_KEY`. A local API can read `GOONG_MAPTILES_API_KEY` for map display. Check [routing capabilities](http://localhost:8000/api/routing/capabilities) for supported modes and pedestrian graph availability. Travel times are estimates.
- **Booking** — A trip estimate does not reserve seats or guarantee a price. Booking requires a signed-in account and current inventory. Configure SMTP for password-reset and booking emails, and follow the [payment setup guide](./docs/bookings-and-payments.md) before running sandbox transactions.
- **Model evidence** — Weak and synthetic labels limit what the ranking and pricing experiments can establish. The flood research needs independently verified observations before it can support street-level routing decisions.

---

## 🗺️ Development Roadmap

### Available Today

- [x] Bilingual city guide, 2D and 3D maps, landmark stories and entrance-aware directions.
- [x] Conversational multi-day planning, group cost estimates, pinned stops and version recovery.
- [x] Slot-aware itinerary previews, seat holds, provider decisions and booking history.
- [x] Partner calendars, operator quotes, margin analysis and supplier reconciliation.
- [x] Spatial catalog review, H3 boundary checks, role permissions and audit logs.

### Validation Priorities

- [ ] Exercise end-to-end VNPay and MoMo sandbox transactions with staging credentials.
- [ ] Check provider coverage and route quality on additional city corridors.
- [ ] Evaluate recommendation quality with consented traveler feedback and pricing estimates with historical operator outcomes.

---

## 📚 Technical Documentation Index

- **[System Architecture](./ARCHITECTURE.md)** — Service boundaries, entity relationships and request sequences.
- **[API Reference](./docs/api.md)** · **[OpenAPI Snapshot](./docs/openapi.json)** — Endpoints, payloads and response contracts.
- **[Traveler Web](./apps/web/README.md)** · **[3D Experience](./docs/design/3D_EXPERIENCE.md)** — Frontend routes, map controls and landmark assets.
- **[Backend API](./apps/api/README.md)** · **[Shared Contracts](./packages/shared/README.md)** — Services, migrations, schemas and tests.
- **[Partner & Admin Portal](./apps/portal/README.md)** · **[Page Inventory](./PAGE_INVENTORY.md)** — Workspaces, permissions and navigation.
- **[Model Versioning](./MODEL_VERSIONING.md)** · **[Model Registry](./models/README.md)** — Feature definitions, training data and evaluation criteria.
- **[Data Dictionary](./docs/DATA_DICTIONARY.md)** · **[Portable Catalog](./data/portable/README.md)** — Record definitions, import rules and verification status.
- **[Deployment Guide](./docs/DEPLOYMENT.md)** · **[Operations Runbook](./docs/RUNBOOK.md)** — Container setup and service operations.
- **[Documentation Site](./docs-site/README.md)** — Local preview and GitHub Pages publishing.

---

## 🤝 Contributing, Security & License

- **Contributing** — Read the [contribution guidelines](./.github/CONTRIBUTING.md), [branching conventions](./BRANCHING.md) and [code of conduct](./.github/CODE_OF_CONDUCT.md).
- **Security** — Follow the [private reporting process](./.github/SECURITY.md). Keep credentials, signing keys and personal trip records out of version control.
- **License** — [MIT](./LICENSE) · Copyright © 2026 Nguyễn Tri Bão Thắng. See [NOTICE](./NOTICE) for third-party data, photography and 3D asset credits.
- **Project origins** — UrbanNexaAI builds on [LocalExplorerAI](https://github.com/NguyenTriBaoThang/LocalExplorerAI). The [product screenshots](./assets/screenshots/readme/) show the UrbanNexaAI application.
