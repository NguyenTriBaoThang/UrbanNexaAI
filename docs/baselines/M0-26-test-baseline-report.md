# M0-26 Test Baseline Report — Reproducible Legacy & E2E Verification

- **Task:** `M0-26` (`P0`) — Test baseline
- **Requirement:** Lưu dataset và kịch bản cũ, test `chat -> planner -> booking`, `admin` và `map`; ghi known failures, không xóa test để qua CI; có báo cáo baseline tái lập trên commit tag.
- **Verification Date:** `2026-12-10`

---

## 1. Pinned Commit Tags & Reproducible Snapshot Metadata

- **Manifest File:** [legacy_baseline_scenarios.json](legacy_baseline_scenarios.json)
- **E2E Regression Suite:** [test_baseline_e2e_regression.py](../../apps/api/tests/test_baseline_e2e_regression.py) (included in CI `$M0_PY_FILES` via [.github/workflows/ci.yml](../../.github/workflows/ci.yml) and [run_ci_local.ps1](../../scripts/run_ci_local.ps1))
- **Git Reference Pins:**
  - Annotated Tag `legacy`: object SHA `88ca12aee247c13a9e28aeae32cab9537719225a` -> commit `70c54097a60722c09ff9ed0c269be58114336712` (`70c5409`, `Initial commit`, imported legacy snapshot from `LocalExplorerAI` — see [M0-01-baseline.md](M0-01-baseline.md))
  - `main` Verification Base (`origin/main` before `M0-26`): `4cb4472694fdc23d74cef32ff625143e8e4afd90` (`feat: add CI/CD pipelines, API foundation modules, and M0 migration schema`)

### Reproduce Exact Legacy Tag vs Current Standardized Baseline

```bash
# 1. Inspect / verify legacy baseline snapshot on tag `legacy` (70c5409):
git checkout legacy
python -m pytest apps/api/tests/ -p no:cacheprovider -q
npm --prefix apps/web run test

# 2. Reproduce M0-26 standardized baseline on `main` (Windows PowerShell):
git checkout main
$env:APP_ENV = 'test'
$env:ROUTING_PROVIDER = 'mock'
apps/api/.venv/Scripts/python.exe -m pytest `
  apps/api/tests/test_baseline_e2e_regression.py `
  apps/api/tests/test_journey.py `
  apps/api/tests/test_ai_workflows.py `
  apps/api/tests/test_planner.py `
  apps/api/tests/test_bookings.py `
  apps/api/tests/test_routing.py `
  apps/api/tests/test_models_3d.py `
  apps/api/tests/test_portal_platform.py `
  apps/api/tests/test_partner_portal.py `
  apps/api/tests/test_operator_quotes.py `
  apps/api/tests/test_momo.py `
  apps/api/tests/test_legacy_demo_compatibility.py `
  apps/api/tests/trip/test_trips_api.py -v
apps/api/.venv/Scripts/python.exe -m pytest apps/api/tests/ -q
npm run test:web
node apps/web/scripts/test-ui-foundation.mjs
node packages/shared/scripts/test-store-mocks.mjs
```

---

## 2. Preserved Legacy Datasets & Scenarios Inventory

All 6 checked-in legacy datasets are hash-pinned inside [legacy_baseline_scenarios.json](legacy_baseline_scenarios.json) using LF-normalized bytes (`\r\n` → `\n` for Windows/Linux parity) and automatically asserted by `test_legacy_datasets_preserved_and_baseline_manifest_valid`:

| Dataset Path | Canonical LF Byte Size | SHA-256 Prefix (16 hex) | Role |
|---|---:|---|---|
| [data/portable/catalog.json](../../data/portable/catalog.json) | `1,668,232` | `c63bd0b916d7b51c` | Legacy portable POI/Experience/Slot catalog snapshot |
| [data/portable/inventory.json](../../data/portable/inventory.json) | `1,628` | `a9f722176362cffb` | Portable catalog inventory metadata |
| [data/datasets/catalog.json](../../data/datasets/catalog.json) | `1,668,232` | `c63bd0b916d7b51c` | Source catalog dataset |
| [data/sai_gon_places.json](../../data/sai_gon_places.json) | `174,711` | `3efd0bd607af340b` | Enriched Saigon places snapshot |
| [data/dataset_ranking_tphcm.csv](../../data/dataset_ranking_tphcm.csv) | `417,625` | `2d6c292ecc5672ea` | HCMC ranking experiment dataset |
| [data/datasets/district1_osm_places_with_local_photos.json](../../data/datasets/district1_osm_places_with_local_photos.json) | `3,881,531` | `db428b295913ca67` | District 1 OSM places + Wikimedia/local photo map |

Frozen reproducible E2E scenarios in [legacy_baseline_scenarios.json](legacy_baseline_scenarios.json):
- **`S1_chat_planner_booking`:** `POST /api/chat/message` -> `POST /api/itineraries/preview` -> `POST /api/itineraries/confirm` -> `POST /api/bookings` -> `GET /api/bookings` -> `GET /api/bookings/{id}/history` -> `POST /api/bookings/{id}/cancel`
- **`S2_admin_qa_governance`:** `GET /api/admin/dashboard` -> `POST /api/admin/places` -> `POST /api/admin/places/{id}/status` (`publish`) -> `GET /api/pois/{id}` -> `GET /api/admin/rbac` -> `GET /api/admin/audit`
- **`S3_map_routing_3d`:** `GET /api/pois` -> `GET /api/journey/pilot` -> `GET /api/models-3d/calibration` -> `GET /api/routing/capabilities` -> `POST /api/routing/road`
- **`S4_frontend_trip_baseline`:** `npm --prefix apps/web run test` (`test-trip.mjs` panel responsiveness, `openToday`, `kindStyle`, `tourStops`, road segment ordering, `parseSSE`, clarification/confirmation transitions)

---

## 3. Verification Results Observed (`M0-26`)

No legacy tests were deleted, skipped, or weakened to make CI pass (`0` skipped, `0` failed):

| Scope | Command | Observed Result | Notes |
|---|---|---|---|
| **Baseline Tag Reference (`70c5409`)** | Historical record in [M0-01-baseline.md](M0-01-baseline.md) & [M0-03-smoke-report.md](M0-03-smoke-report.md) | `766 passed` (full), `127 passed` (10 suites), `18 passed` (web) | Baseline before M0 additions |
| **Targeted E2E & Domain Regression (13 files)** | `APP_ENV=test ROUTING_PROVIDER=mock pytest tests/test_baseline_e2e_regression.py ... tests/trip/test_trips_api.py -v` | **`140 passed, 1 warning`** (`54.65s`, exit `0`) | Covers chat->planner->booking, admin QA/RBAC/audit, map/routing/3D, partner, operator quotes, MoMo/VNPay, legacy demo compatibility |
| **Full Backend Suite (`apps/api`)** | `APP_ENV=test ROUTING_PROVIDER=mock pytest -q` | **`794 passed, 2 warnings`** (`250.14s`, exit `0`) | Includes all 790 prior tests + 4 new `M0-26` E2E regression tests; `0` deleted or skipped |
| **Traveler Web Trip Suite** | `npm run test:web` (`apps/web/scripts/test-trip.mjs`) | **`18 passed, 0 failed`** (`6 suites`, `812.02 ms`, exit `0`) | Existing trip/chat/SSE/map panel regression tests |
| **UI Foundation Checks** | `node apps/web/scripts/test-ui-foundation.mjs` | **`4 passed, 0 failed`** (`217.01 ms`, exit `0`) | Logo/banner, design tokens, legacy + M1-M5 routes |
| **Shared Store & Mock Fetch** | `node packages/shared/scripts/test-store-mocks.mjs` | **`2 passed, 0 failed`** (`73.90 ms`, exit `0`) | Cross-module selection invariants + Page 7 mock runtime |
| **Backend Lint / Secret Hygiene** | `ruff check app/ tests/`, strict `ruff check --select E,F,I,B` & `ruff format --check` on `M0-26` test, `scripts/secret_scan.py` | **PASS** (exit `0`) | `1,157` tracked files scanned, `0` secrets, `0` Ruff errors |

---

## 4. Known Failures, Edge-Case Defects & Environment Caveats

Consistent with `M0-26` ("ghi known failures, không xóa test để qua CI"), the following pre-existing defects and runtime constraints are recorded explicitly rather than masked:

1. **Null-Dereference Defect on Bookings Without an Active Provider User (`apps/api/app/services/notifications.py:113`):**
   - **Observed Behavior:** During initial `chat -> planner -> booking` E2E execution with a verified `Provider` row that had no linked active `User(role="provider")`, `POST /api/bookings` raised `AttributeError: 'NoneType' object has no attribute 'role'` inside `queue_booking_status` when building the WebPush notification `url` *before* `enqueue_webpush` could handle `recipient=None`.
   - **Disposition:** Kept production code unmodified in `M0-26` so baseline behavior stays transparent; `test_e2e_chat_to_planner_to_booking_flow` seeds a valid `provider_user` (matching [test_bookings.py](../../apps/api/tests/test_bookings.py)) and this defect is handed forward for targeted hardening in `M1`/`M5`.
2. **`POST /api/routing/road` Contract & Goong-Only Guard (`apps/api/app/api/routes/routing.py:28-43`):**
   - Requires authenticated user (`P.TRIP_USE`, returning `401 AUTH_REQUIRED` unauthenticated), accepts `lat`/`lon` coordinates (not `latitude`/`longitude`), and raises HTTP `503` ("Không lấy được tuyến đường Goong; không thay bằng đường nối thẳng.") whenever routing resolves to `mock` instead of `goong_directions_v2`.
   - Reproducible test coverage verifies all three states (`401` unauthenticated, `503` mock safety guard, and `200` with Goong provider geometry).
3. **Restricted Windows Sandbox Loopback Block on `TestClient`:**
   - Running `pytest` inside a restricted Windows sandbox with blocked loopback sockets stalls indefinitely inside `starlette.testclient.TestClient`; running unsandboxed or on standard Linux/Windows CI runners executes all `794` tests cleanly.
4. **Non-Blocking Framework Deprecation Warnings (`2 warnings` in Full Suite):**
   - `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` (`fastapi/testclient.py:1`)
   - Alembic `DeprecationWarning: No path_separator found in configuration; falling back to legacy splitting on spaces, commas, and colons for prepend_sys_path.` (`alembic/config.py:604`)
5. **Local Workstation Container & Pre-Seeded Dev DB Notes:**
   - Docker Desktop daemon and local PostgreSQL binaries are not running on the Windows workstation, so live PostGIS `ST_Distance` and Docker Buildx verification execute via CI job `postgres-postgis-integration` (`postgis/postgis:16-3.4`) and `docker-build-check` in [.github/workflows/ci.yml](../../.github/workflows/ci.yml).
   - As documented in [M0-03-smoke-report.md](M0-03-smoke-report.md), live external providers (Gemini/Goong/VNPay/MoMo HTTPS webhooks) remain gated by real credentials/tunnel URLs, while offline baseline reproduction runs deterministically with `APP_ENV=test` and `ROUTING_PROVIDER=mock`.
