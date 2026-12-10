# UrbanNexaAI — Monorepo & Module Code Architecture

- **Task:** `M0-17` (P0) — Kiến trúc mã
- **Registry Source:** `apps/api/app/modules.py` · `apps/api/tests/test_module_boundaries.py` · `packages/shared/`

---

## 1. Monorepo Layout & Responsibility Boundaries

| Path | Role | Owner | Build / Isolation Rule |
|---|---|---|---|
| `apps/api/` | FastAPI modular monolith (`core`, `catalog`, `routing`, `chat`, `geoviz`, `planner`, `admin_ops`) | `M0` + `M1`–`M5` | Enforced by AST boundary test (`test_module_boundaries.py`) |
| `apps/web/` | Traveler SPA (`:8080`, Three.js, Leaflet, AI Chat, Planner) | `M0` shell + `M3`–`M5` | Self-contained `package.json` for `apps/web/Dockerfile` |
| `apps/portal/` | Partner, Operator & Admin Portal (`:8081`) | `M0` shell + `M1`, `M5` | Self-contained `package.json` for `apps/portal/Dockerfile` |
| `docs-site/` | Static technical docs site (GitHub Pages) | `M0` | Independent Vite build (`base: './'`) |
| `packages/shared/` | `@urbannexa/shared-contracts` (`contracts.ts`) | `M0` | Framework-free shared TS contracts synchronized into frontends (`M0-24`) |
| `models_3d/` | Canonical 3D landmark calibration (`calibration.json`) | `M4` | Canonical source (legacy `apps/models_3d/calibration.json` retained only as fallback) |

---

## 2. Backend Module Dependency Rules (`apps/api/app/`)

```text
core (M0)  <──  catalog (M1)  <──  geoviz (M4)
  ^               ^
  |               +───────────────  routing (M2)
  |               ^                     ^
  +───────────────┴── planner (M5) <──> chat (M3)
                          ^
                          |
                     admin_ops (M0)
```

- **`core` (`M0`):** `core/`, `db/`, `auth/`, `models/`, `schemas/`, `notifications`, `rate_limit`, `health`, `main.py` (must NOT depend on `M1`–`M5`).
- **`catalog` (`M1`):** `catalog.py`, `places_admin.py`, `place_import_*`, `evidence_service`, `pilot_area`, `experience_repository`.
- **`routing` (`M2`):** `adapters/routing/`, `routing.py`, `routing_service.py`, `open_meteo_service.py`, `flood_model_service.py` (depends ONLY on `core`).
- **`chat` (`M3`):** `chat.py`, `ai.py`, `ml.py`, `recommendations.py`, `prompts/`, `ranker_*`, `e5_search_service`, `adapters/llm/`.
- **`geoviz` (`M4`):** `models_3d.py`, `meshy.py`, `landmark_stories.py`, `journey.py` (depends ONLY on `core` & `catalog`).
- **`planner` (`M5`):** `planner.py`, `trips.py`, `bookings.py`, `provider.py`, `operator*.py`, `public_quotes.py`, `services/trip/`, `services/quote/`, `vnpay.py`, `momo.py`.
- **`admin_ops` (`M0`):** `admin.py`, `ops.py`, `analytics.py`, `site_content.py` (orchestrates cross-module admin diagnostics).

### Documented Legacy Exceptions (No Breaking Refactor Before M1–M5 Tests)
1. `dependencies.py` → `llm.provider`, `planner_service` (`core` → `chat`/`planner`): DI composition factories; split per-module dependencies in `M0-21`.
2. `rbac.py` → `admin._audit` (`core` → `admin_ops`): To be extracted into `app/services/audit_service.py` in `M0-21`.
3. `auth.py` → `ticket_service.is_shadow_email` (`core` → `planner`): Legacy shadow-account check; candidate to extract into `core` / `auth` helper in `M0-21`.
4. `catalog.py` → `e5_search_service` / `review_common`: Semantic search and review projection helpers.
5. `place_reviews.py` → `review_common`, `admin_bot.py` → `quote.bot_intake`: Preserved cleanly until `M1`/`M5` dedicated interfaces land.
