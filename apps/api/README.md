# UrbanNexaAI: Intelligent GeoAI Platform — Backend API (`apps/api`)

> **Core GeoAI, Street-Network Routing, AI Concierge & Slot-Aware Planning Engine**  
> **Stack:** FastAPI 0.142+ · Python 3.12+ · SQLAlchemy 2.0 · GeoAlchemy2 · PostgreSQL 16 + PostGIS 3.4 / SQLite · Alembic  
> **Default Port:** `8000` · **Interactive OpenAPI Docs:** `http://localhost:8000/docs`

---

## 1. End-to-End Platform & Functional Pipelines

`apps/api` powers the geospatial catalog, network-aware routing, conversational AI constraint extraction, deterministic itinerary optimization, booking holds, and RBAC security for **UrbanNexaAI**.

<p align="center">
  <img src="../../assets/diagrams/end-to-end-pipeline.jpg" alt="UrbanNexaAI End-to-End Project Pipeline" width="100%"/>
</p>

<p align="center">
  <img src="../../assets/diagrams/baselines-functional-modules.jpg" alt="UrbanNexaAI Baselines & Major Functional Modules" width="100%"/>
</p>

### Smart Routing & Slot-Aware Itinerary Pipeline
<p align="center">
  <img src="../../assets/diagrams/smart-routing-itinerary-pipeline.jpg" alt="UrbanNexaAI Smart Routing and Slot-Aware Itinerary Pipeline" width="100%"/>
</p>

### AI Concierge & Multi-Turn Chatbot Pipeline
<p align="center">
  <img src="../../assets/diagrams/ai-concierge-chatbot-pipeline.jpg" alt="UrbanNexaAI AI Concierge and Chatbot Pipeline" width="100%"/>
</p>

---

## 2. Core Service Boundaries

1. **Verified Catalog & Spatial Frame (`catalog.py`, `places_admin.py`):**
   - Canonical POI schema with stable keys, H3 Resolution 9 cell indexing (`h3_r9`), multi-gate entrances (`poi_entrances`), building footprints (`poi_footprints`), and field-scoped expiring `Evidence`.
2. **Intelligent Street-Network Routing Engine (`routing.py`, `services/routing_*.py`):**
   - Capability registry with circuit breaker, bounded retries, and per-provider telemetry (`Goong` for driving/motorcycle + optional local `Valhalla` pedestrian graph; walking never silently falls back to vehicle routing).
   - Mode-, hours-, and wheelchair-aware entrance selection (`/api/routing/entrances/select`) with explicit `POI_CENTER_FALLBACK_*` warnings.
   - Directed asymmetric travel-time matrices (`/api/routing/matrix`), polyline buffer corridor POI search (`/api/routing/corridor`), detour insertion cost $\Delta\tau$ (`/api/routing/insertion-cost`), departure window probing (`/api/routing/departure-windows`), consent-gated delay replanning (`/api/routing/replan`), and Open-Meteo weather/AQI context (`/api/routing/context`).
3. **Trip Assistant & Heuristic/ML Ranking (`assistant.py`, `trips.py`, `chat.py`, `ml.py`):**
   - Trip assistant over Server-Sent Events (`/api/assistant/messages`) with a versioned prompt catalog (`v3.3.0`). See the [assistant guide](../../docs/product/M3-tro-ly.md).
   - Active production ranker defaults to explainable `rule-baseline-v1`; experimental XGBoost rankers and E5 semantic search remain behind explicit governance flags (`MODEL_VERSIONING.md`).
4. **Slot-Aware Planner, Two-Phase Bookings & B2B Quotes (`planner.py`, `bookings.py`, `operator_*.py`):**
   - Deterministic feasibility verification across opening hours, seat capacity, budget, and directed travel legs (`itinerary_legs`, `itinerary_versions`).
   - 15-minute optimistic seat holds, VNPay/MoMo HMAC-verified payment callbacks, and B2B tour operator quote & margin guardrails.
5. **Hardened Authentication & RBAC (`auth.py`, `mfa.py`, `rbac.py`):**
   - RS256 JWT access cookies + rotating opaque refresh cookies with replay detection, Argon2id password hashing, RFC 6238 TOTP MFA, database-backed role-permission matrix (`traveler`, `provider`, `operator`, `admin`), and Fernet-encrypted integration secrets.

---

## 3. Modular API Router Summary

| Domain | Prefix | Key Responsibilities | Source |
|---|---|---|---|
| **Auth, MFA & RBAC** | `/api/auth`, `/api/admin/rbac` | Login, register, Google OAuth PKCE, TOTP MFA, session rotation, permission matrix | `routes/auth.py`, `mfa.py`, `rbac.py` |
| **Catalog & Reviews** | `/api/pois`, `/api/experiences` | Verified POIs, dated slots, partner profiles, traveler place & booking reviews | `routes/catalog.py`, `place_reviews.py`, `reviews.py` |
| **Smart Routing & Geo** | `/api/routing`, `/api/geocoding` | Detailed route & maneuvers, matrix, corridor search, detour cost, departures, context | `routes/routing.py` |
| **Planner & Trips SSE** | `/api/itineraries`, `/api/trips` | Slot-aware itinerary preview/plan, SSE conversational planner, collaboration links | `routes/planner.py`, `trips.py`, `collaboration.py` |
| **Trip Assistant** | `/api/assistant` | Itineraries from a message, saving the chosen one, trace of past turns | `routes/assistant.py` |
| **AI & ML Inference** | `/api/chat`, `/api/ai`, `/api/ml` | Prompt workflows, context ranking, flood-risk advisory, location context | `routes/chat.py`, `ai.py`, `ml.py` |
| **3D Landmarks & Content** | `/models-3d`, `/api/content` | 3D GLB calibration, landmark stories, Meshy 3D jobs, Saigon travel guides, site config | `routes/models_3d.py`, `site_content.py`, `meshy.py` |
| **Bookings & B2B Quotes** | `/api/bookings`, `/api/operator` | Seat holds, VNPay/MoMo callbacks, B2B operator rate cards, quotes & reconciliation | `routes/bookings.py`, `operator_*.py` |
| **Admin & Operations** | `/api/admin`, `/health`, `/ready` | POI staging imports, partner approvals, metrics, audit logs, notification outbox | `routes/admin.py`, `places_admin.py`, `ops.py` |

---

## 4. Database Migrations (`0001` → `0031_m0_frame_schema`)

Schema revisions live in `apps/api/migrations/versions/` and run cleanly on **PostgreSQL 16 + PostGIS 3.4** as well as **SQLite** for local development and CI tests:
- `0001`–`0012`: Core entities, sourced catalog `Evidence`, booking ledger, notification outbox, encrypted secrets, staging imports, UTC slot normalization.
- `0011_auth`–`0016`: Auth sessions, RBAC matrix, account recovery, TOTP MFA, partner onboarding, portal content & analytics.
- `0017`–`0024`: Consent-gated personalization, 3D landmark stories, Meshy jobs, web push, itinerary collaboration, AI trip planner, place reviews.
- `0025`–`0030`: B2B Tour Operator tenancy, rate cards, quotes, deposit payments, cost actuals, idempotent bot channel messages.
- `0031_m0_frame_schema`: Canonical spatial frame (`pois.stable_key`, `pois.h3_r9`, `poi_entrances`, `poi_footprints`, `itinerary_legs`, `data_version` & `network_version`).

---

## 5. Local Setup & Verification

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Configure environment & generate RS256 signing keys
Copy-Item ..\..\.env.example .env
python -m scripts.generate_auth_keys

# Apply migrations & sync RBAC permissions
alembic upgrade head
python -m scripts.sync_rbac

# Start development server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --ws-max-size 65536
```

### Local Web and Portal sessions

Open Web at [localhost:8080](http://localhost:8080/login) and the [partner dashboard](http://localhost:8081/partner) in the same browser. You can also use `127.0.0.1` for both. Stick to one hostname so reloads use the same cookies. In development the API uses the port in `PORTAL_APP_URL` (default `8081`) to select separate Portal cookies. Local proxies must preserve the original Host header including the port. Signing out of one app leaves the other session active. Signing out of **all devices** still revokes all sessions for that account.

To provision a local partner, set `DEMO_PROVIDER_EMAIL` and a unique `DEMO_PROVIDER_PASSWORD` (12–128 characters) in your ignored local `.env`. After migrations and RBAC sync, run `python -m scripts.create_demo_provider` from `apps/api` with the API environment active. This development-only command creates a standalone demo profile and login. It leaves existing accounts and travel data untouched. Running it again with matching credentials is safe.

### Running Lint & Tests
```powershell
cd apps/api
.\.venv\Scripts\python.exe -m ruff check app/ tests/ --select E9,F63,F7,F82
$env:APP_ENV = "test"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q
```
