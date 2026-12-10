# M0-01 Baseline Report — Repository Snapshot & Verification

- **Task:** `M0-01` (P0) — Chụp baseline repo
- **Repository:** `https://github.com/NguyenTriBaoThang/UrbanNexaAI.git`
- **Branch:** `main` (tracking `origin/main`)
- **Recorded Date:** `2026-12-10`

---

## 1. Git Commit & Tag Baseline

| Item | Value | Notes |
|---|---|---|
| **Actual `HEAD` Commit** | `70c54097a60722c09ff9ed0c269be58114336712` (`70c5409`) | `Initial commit` (1,075 files imported from `LocalExplorerAI`) |
| **Root Commit** | `cf38ffbc344c2d3b9b2dda0c9f0f304dfb8815fe` (`cf38ffb`) | `Initial commit` (3 files: `.gitignore`, `LICENSE`, `README.md`) |
| **Legacy Tag** | `legacy` (annotated tag on `70c5409`) | Message: `Baseline legacy LocalExplorerAI snapshot before UrbanNexaAI M0 standardization` (created locally; not pushed to `origin` yet) |
| **Document Reference `9be79d0`** | Not found in local `.git` | `git cat-file -t 9be79d0` failed (`Not a valid object name`); upstream history was squashed into `70c5409` during repo migration |
| **`PROJECT_STATUS.md` Reference `3906c98`** | Not found in local `.git` | `git cat-file -t 3906c98` failed (`Not a valid object name`); same reason |

---

## 2. Baseline Verification Results (at `70c5409`)

| Component | Command | Result | Details / Warnings |
|---|---|---|---|
| **`apps/web` (Tests)** | `npm run test` (`node scripts/test-trip.mjs`) | **PASS** (exit `0`) | **18 passed, 0 failed, 6 suites** (`2074.43 ms`) |
| **`apps/web` (Typecheck & Build)** | `npm run build` (`tsc --noEmit` + `vite build`) | **PASS** (exit `0`) | 2,112 modules transformed; `[3D models] Prepared 0 drop-in model pack(s).`; chunk warning: `index-*.js` = `2,387.65 kB` (>500 kB) |
| **`apps/portal` (Typecheck)** | `npm run lint` (`tsc -b --pretty`) | **PASS** (exit `0`) | Clean TypeScript check |
| **`apps/portal` (Build)** | `npm run build` (`tsc -b && vite build`) | **PASS** (exit `0`) | 2,087 modules transformed; chunk warnings: `MeshyModelPreview-*.js` = `648.61 kB`, `index-*.js` = `809.83 kB` (>500 kB) |
| **`docs-site` (Build)** | `npm run build` (`tsc -b && vite build`) | **PASS** (exit `0`) | 1,599 modules transformed |
| **`apps/api` (Lint)** | `ruff check app/ tests/ --select E9,F63,F7,F82` | **PASS** (exit `0`) | `All checks passed!` |
| **`apps/api` (Migrations)** | `alembic history` | **OK** | Head: `0030_quote_channel_msg` |
| **`apps/api` (Pytest)** | `$env:APP_ENV="test"; pytest -p no:cacheprovider --tb=short -q` | **PASS** (exit `0`) | **766 passed, 0 failed** in `314.26s`; 1 warning (`StarletteDeprecationWarning` for `httpx` / `starlette.testclient`) |

---

## 3. Observed Existing Modules & Pages

- **Traveler Web (`apps/web/src/pages/`):** `HomePage`, `ExplorePage`, `PlacesPage`, `PlacePage`, `PlaceDetailPage`, `ExperiencePage`, `PlannerPage`, `ItineraryPage`, `ComparePage`, `SharedItineraryPage`, `CollaborativeItineraryPage`, `ChatPage`, `TripChatPage`, `TripHistoryPage`, `Map3DPage`, `GuidesPage`, `QuotePage`, `ProviderPage`, `ProfilePage`, `AuthPage`, `RecoveryPages`, `AboutPage`, `PortalRedirect`.
- **Partner / Operator / Admin Portal (`apps/portal/src/pages/`):** `HomePage`, `AccountPage`, `AuditLogPage`, plus `admin/`, `partner/`, `operator/`, `auth/` modules.
- **Backend API (`apps/api/app/api/routes/`):** `auth`, `mfa`, `catalog`, `planner`, `ai`, `chat`, `bookings`, `provider`, `admin`, `admin_bot`, `places_admin`, `place_reviews`, `landmark_stories`, `collaboration`, `journey`, `meshy`, `models_3d`, `ml`, `analytics`, `ops`, `health`, `operator`, `operator_quotes`, `operator_rate_cards`, `operator_reconcile`, `public_quotes`, `push_notifications`.
- **Docs Portal (`docs-site/src/pages/`):** `Overview`, `Platform`, `Architecture`, `ApiExplorer`, `Planning`, `Concierge`, `DigitalTwin`, `ML`, `Demo`, `Roadmap`.

---

## 4. Known Issues & Baseline Gaps Identified

1. **Git History Squashed:** Legacy commit hashes `9be79d0` (M0 spec) and `3906c98` (`docs/PROJECT_STATUS.md`) do not exist in this repository; `70c5409` is the squashed initial snapshot.
2. **Legacy Naming & Branding:** Package names (`local-explorer-ai-*`), docs, `README.md`, `apps/api/local_explorer.sqlite3`, and UI strings still use `Local Explorer AI` instead of `UrbanNexaAI`.
3. **Windows Sandbox `TestClient` Hang:** Running `pytest` inside a restricted Windows sandbox without loopback socket access hangs at `tests/test_account_recovery.py` (which uses `starlette.testclient.TestClient`). Running with loopback access passes all 766 tests.
4. **Deprecation Warning:** `fastapi.testclient` triggers `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`.
5. **Frontend Bundle Size Warnings:** Both `apps/web` (`~2.39 MB` main chunk) and `apps/portal` (`~810 kB` main chunk, `~649 kB` `MeshyModelPreview` chunk) exceed Vite's 500 kB chunk warning threshold.
6. **Legacy Assets:** `assets/images/` and `assets/diagrams/localexplorer_*.png` (~3.6 kB files) contain old LocalExplorerAI branding; new UrbanNexaAI logo, banner, and pipeline diagrams are pending integration in subsequent M0 tasks.
7. **Local Runtime Files Present:** `apps/api/local_explorer.sqlite3`, `apps/api/local_explorer.sqlite3.old`, and `apps/api/.local-secrets/integration-secrets.key` exist in the local workspace (require audit in `M0-08` / `M0-18`).
8. **Branching Policy Alignment:** `BRANCHING.md` currently lists `main`, `develop`, `feature/*`, `fix/*`, and lacks `foundation/m0` and `feature/m1`–`m5` conventions specified in `M0-06`.
