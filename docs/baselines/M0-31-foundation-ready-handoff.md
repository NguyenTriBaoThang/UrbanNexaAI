# M0-31 Foundation P0 Handoff Report (`foundation-ready`)

- **Task:** `M0-31` (`P0`) — Bàn giao nền P0 (`foundation-ready`)
- **Acceptance Target:** Kiểm tên mới, docs, CI, DB, UI shell, auth, API, fixture, smoke test; tag `foundation-ready`, ghi hạn chế và issue tiếp theo; `M1`–`M5` có thể clone, chạy và code độc lập.
- **Handoff Date:** `2026-12-10`

---

## 1. 9-Pillar P0 Readiness Audit (`M0-01` – `M0-31`)

| # | Pillar | Verified Evidence & Authoritative Artifacts | Status |
|---|---|---|---|
| 1 | **Brand & Identity (`UrbanNexaAI`)** | Packages (`urbannexa-ai-*`), OpenAPI (`UrbanNexaAI API`), UI logos/banners (`apps/web/public/`, `apps/portal/public/`), domain redirects ([portalUrl.ts](../../apps/web/src/portalUrl.ts), [webOrigin.ts](../../apps/portal/src/lib/webOrigin.ts)), docs. Only explicit origin notices (`legacy` migration) reference `LocalExplorerAI`. | **PASS** |
| 2 | **Documentation Suite** | [README.md](../../README.md), [ARCHITECTURE.md](../../ARCHITECTURE.md), [TECHNICAL_DOCUMENT.md](../TECHNICAL_DOCUMENT.md), [API_CONTRACT.md](../API_CONTRACT.md), [DATA_DICTIONARY.md](../DATA_DICTIONARY.md), [PRODUCT_DESIGN.md](../PRODUCT_DESIGN.md), [RBAC_MATRIX.md](../RBAC_MATRIX.md), [OBSERVABILITY.md](../OBSERVABILITY.md), [CONTINUOUS_INTEGRATION.md](../CONTINUOUS_INTEGRATION.md), [SETUP.md](../SETUP.md), [DEPLOYMENT.md](../DEPLOYMENT.md), [RUNBOOK.md](../RUNBOOK.md), [SECURITY.md](../../SECURITY.md), [CHANGELOG.md](../../CHANGELOG.md), and `ADR-001`..`ADR-007` ([docs/adr/README.md](../adr/README.md)). | **PASS** |
| 3 | **CI/CD & Security Hygiene** | Workflows [.github/workflows/ci.yml](../../.github/workflows/ci.yml), [security.yml](../../.github/workflows/security.yml), [milestone-integration.yml](../../.github/workflows/milestone-integration.yml), [commitlint.yml](../../.github/workflows/commitlint.yml), [labeler.yml](../../.github/workflows/labeler.yml), [deploy-pages.yml](../../.github/workflows/deploy-pages.yml); local parity script [run_ci_local.ps1](../../scripts/run_ci_local.ps1); [secret_scan.py](../../scripts/secret_scan.py); [check_deploy_safety.py](../../scripts/check_deploy_safety.py). | **PASS** |
| 4 | **Database & Migrations** | Single Alembic head `0031_m0_frame_schema` ([0031_m0_frame_schema.py](../../apps/api/migrations/versions/0031_m0_frame_schema.py)), WGS84 `SRID 4326` + PostGIS `geography` distance helpers ([spatial.py](../../apps/api/app/db/spatial.py)), `Asia/Ho_Chi_Minh` timezone types, Postgres backup/restore scripts, and idempotent staging seed ([seed_staging_shared.py](../../apps/api/scripts/seed_staging_shared.py)). | **PASS** |
| 5 | **User & Admin UI Shells** | Redesigned Tourism + AI shells across `apps/web` (`UIKit`, `MapShell`, `HomePage`, `ModulesHubPage`) and `apps/portal` (`Brand`, `PortalShell`, `HomePage`, `AdminModuleHubPage`), shared CSS tokens ([design-tokens.json](../design-tokens.json)), VI/EN i18n, preserved legacy routes + `M1`–`M5` module placeholders, builds passing for `web`, `portal`, `docs-site`. | **PASS** |
| 6 | **Auth & Access Control** | Argon2id + RS256 JWT + HTTP-only CSRF-guarded cookies + mandatory staging/prod Admin TOTP MFA + deny-by-default RBAC matching [RBAC_MATRIX.md](../RBAC_MATRIX.md) 1-to-1 + encrypted secret store + `PAYMENT_LIVE_APPROVED=false` sandbox gate. | **PASS** |
| 7 | **Backend API & Observability** | Modular router mounts (`M0`–`M5` in [router.py](../../apps/api/app/api/router.py)), boundary enforcement ([modules.py](../../apps/api/app/modules.py)), canonical `ErrorEnvelope`, `X-Request-ID` & `X-Trace-ID`, PII-safe structured logging, `p50`/`p95`/`p99` metrics (`/api/ops/metrics`), `feature_flags.py`, and synchronized [openapi.json](../openapi.json) (`230` paths / `269` operations / `146` schemas). | **PASS** |
| 8 | **Cross-Module Fixtures & Mocks** | Locked `M1`–`M5` owners/contracts ([module_contracts.json](../contracts/module_contracts.json), [GOVERNANCE.md](../contracts/GOVERNANCE.md)), Page 7 pilot fixtures ([m0_contracts.json](../contracts/fixtures/m0_contracts.json)), standalone Python mock server ([mock_api_server.py](../../scripts/mock_api_server.py)), shared `@urbannexa/shared` typed client/store/mocks/feature flags + 5-module contract tests. | **PASS** |
| 9 | **End-to-End Smoke & Demo** | Reproducible offline & hybrid demos ([run_milestone_demo.py](../../scripts/run_milestone_demo.py) `--mode mock` and `--mode hybrid-smoke`) + full pytest suite (`APP_ENV=test ROUTING_PROVIDER=mock`). | **PASS** |

---

## 2. Independent Onboarding Guide for Teams `M1` – `M5`

Every track can clone `main` (tagged `foundation-ready`), branch per [BRANCHING.md](../../BRANCHING.md) (`feature/m1`..`feature/m5`), and run independently without waiting for other groups:

```bash
# 1. Clone and install dependencies
git clone https://github.com/NguyenTriBaoThang/UrbanNexaAI.git
cd UrbanNexaAI
git checkout -b feature/m1 foundation-ready   # or feature/m2 .. feature/m5

# 2. Zero-secret mock backend + shared contract run
npm run mock:api                              # serves M1-M5 mock endpoints on :8010
node packages/shared/scripts/test-module-contracts.mjs

# 3. Full local stack (PostgreSQL + PostGIS + Redis OR local SQLite)
cd apps/api
alembic upgrade head
python -m scripts.sync_rbac
python -m scripts.seed_staging_shared         # loads 5 pilot POIs, entrances, slots, evidence, roles
APP_ENV=test ROUTING_PROVIDER=mock python ../../scripts/run_milestone_demo.py --mode hybrid-smoke
```

---

## 3. Known Limitations & Baseline Caveats (`Hạn chế đã ghi nhận`)

1. **Legacy Null-Dereference on Unowned Providers (`apps/api/app/services/notifications.py:113`):**
   - Creating a booking (`hold_requested`) for a `Provider` lacking an active linked `User(role="provider")` raises `AttributeError` when `queue_booking_status` evaluates `destination.role` prior to `enqueue_webpush`. Recorded in `M0-26`; fix assigned to `M5`.
2. **Mock Endpoints Pending Live Module Implementations:**
   - `GET /api/pois/{poi_id}/entrances`, `POST /api/routing/matrix`, and `POST /api/trips/structured` exist today as contract fixtures/mocks (`scripts/mock_api_server.py`, `packages/shared/src/mocks.ts`) while live FastAPI handlers are delivered in `M1`/`M2`/`M3`.
3. **Live External Providers & Container Services Offline by Default:**
   - Live Gemini/OpenAI, Goong Directions/Geocoding, and VNPay/MoMo checkout remain disabled (`checkout_enabled=false`, `PAYMENT_LIVE_APPROVED=false`) unless configured out-of-band; Docker PostGIS integration (`postgres-postgis-integration`), `pip-audit`, and `npm audit` execute in GitHub Actions workflows.
4. **Windows Sandbox Loopback Restriction & Framework Warnings:**
   - Running `starlette.testclient.TestClient` inside a restricted Windows sandbox without loopback socket permission stalls; running in a standard shell/CI completes cleanly. Non-blocking `StarletteDeprecationWarning` (`httpx2`) and Alembic `path_separator` warnings remain upstream defaults.
5. **Frontend Bundle Size Warning & Legacy Dev SQLite Snapshot:**
   - Vite main chunks (`apps/web` `>2 MB`, `apps/portal` `>800 kB`) trigger bundle-size advisories pending route-level code splitting in `M4`/`M5`. Checked-in dev SQLite (`apps/api/local_explorer.sqlite3` at revision `0024`) requires `alembic upgrade head` before direct reuse.

---

## 4. Next Follow-Up Issues (`M1` – `M5` & `M0-32`)

Use `scripts/bootstrap_github_backlog.py` (or create linked issues under respective milestones):

| Issue / Milestone | Priority | Title & Concrete Next Action | Owner Role |
|---|---|---|---|
| **M1-01 .. M1-04** (`M1`) | `P0` | Populate `poi_entrances`, `poi_footprints`, and backfill `h3_r9` cells across District 1 pilot wards; expose `GET /api/pois/{poi_id}/entrances` matching [module_contracts.json](../contracts/module_contracts.json); clear Admin QA backlog. | M1 Data Lead |
| **M2-01 .. M2-03** (`M2`) | `P0` | Implement `POST /api/routing/matrix` returning `distance_m` / `duration_s` and explicit `unavailable` status codes; wire departure-time & flood-risk penalties (`FEATURE_M2_MATRIX_V2`). | M2 Routing Lead |
| **M3-01 .. M3-03** (`M3`) | `P0` | Connect live LLM tool-calling + RAG retrieval behind `FEATURE_M3_RAG_STREAMING`, add `POST /api/trips/structured`, and run human-preference evaluation before promoting ranker beyond `rule-baseline-v1`. | M3 AI/ML Lead |
| **M4-01 .. M4-03** (`M4`) | `P0` | Wire interactive 2D/3D/H3 `MapShell` layers (`FEATURE_M4_GEOVIZ_3D_TILES`) to live `/api/models-3d/calibration` and shared `selectedPOIId`/`selectedEntranceId`/`selectedLegId` state; add route-level lazy chunk splitting. | M4 GeoViz Lead |
| **M5-01 .. M5-04** (`M5`) | `P0` | Guard `notifications.py:113` when `destination is None`; enforce entrance-aware planner legs (`ItineraryLeg`); complete live HTTPS VNPay/MoMo sandbox IPN sign-off before flipping `PAYMENT_LIVE_APPROVED`. | M5 Planner Lead |
| **M0-32** (`Release`) | `P0` | After `M1`–`M5` merge to `main`, execute 50 feasible + 10 infeasible E2E requests, security/backup/performance/rollback acceptance tests, and cut release tag `v1.0.0`. | M0 Coordinator |

---

## 5. Creating the `foundation-ready` Git Tag

After reviewing and committing all `M0-31` changes on `main`:

```bash
git tag -a foundation-ready -m "UrbanNexaAI P0 foundation-ready (M0-01 through M0-31 verified)"
git push origin main --tags
```
