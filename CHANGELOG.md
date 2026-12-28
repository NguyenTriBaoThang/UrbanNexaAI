# Changelog

All notable changes to **UrbanNexaAI** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Conventional Commits (`commitlint.config.js`).

---

## [Unreleased]

### Added
- **Community places (`M1`):**
  - Place status `community` for places known from visitor stories, and the `place_insights` table (migration `0035_place_insights`).
  - Insight bundle importer (`apps/api/scripts/import_insights.py`) with `--dry-run`, `--allow-shrink` and `--allow-older`. It validates the whole bundle, matches existing places, keeps administrator edits, follows merged places, and withdraws points missing from the latest bundle.
  - `insight` on `GET /api/pois` and `GET /api/pois/{poi_id}`, and the repeatable `label` filter on `GET /api/pois`.
  - Traveler web: visitor summary, tips, cautions and a status badge on place pages; filters by company, interest and visitor type on the Places page.
  - Portal: a tab for `community` places in the admin place list.
- `GET /api/admin/geo-catalog/pois`: catalog search for administrators, hidden and draft places included.
- [M1 product document](./docs/product/M1-dia-diem.md): status rules, import and withdrawal, the state of the 32 planned items, and known defects.
- Agent settings, and a commit check that rejects AI attribution lines.

### Changed
- Design documents moved to `docs/design/` and pitch documents to `docs/pitch/`.
- `apps/web` styles split by screen, with the same CSS output.

### Removed
- Email verification: the message sent at sign-up, `POST /api/auth/email/verify`, `POST /api/auth/email/verify/resend`, the `/verify-email` pages, `email_verified_at` in API responses, and `AUTO_VERIFY_EMAIL`. Booking and payment need only a signed-in account. The database column stays.
- Duplicate datasets, one-off place scripts and an unused ported reference project.

### Fixed
- Places that are hidden, draft, rejected or pending, and simulated ones when `REAL_DATA_ONLY=true`, no longer appear in Top 5 plans, chat, the public geo catalog, corridor search or H3 cells. A plan that contains one can no longer be saved.
- Archived places are no longer suggested along a route or as a replacement stop.
- The geo catalog returns no price, instead of 0, for a place whose price is unknown.
- Place pages show the place's own description next to the visitor summary, and an administrator's edit of a community place replaces the summary.
- Publishing a geo catalog draft keeps the tags, description, ticket information and source credit that the draft does not contain. The new-place form no longer suggests opening hours.
- The planner says so when a linked place cannot be scheduled.
- One malformed visitor story no longer breaks the whole place list.
- The portable catalog export leaves out places known only from visitor stories.
- Rolling back migration `0035_place_insights` archives the places the importer created; importing the bundle again restores them.
- Archived places no longer appear in home collections.
- Routing quota pause no longer gains a second from float rounding.

---

## [1.0.0-m0-rc] — 2026-12-10 (Release Acceptance Gate — `M0-32`)

### Added
- Automated `50` feasible / `10` infeasible E2E workload corpus ([m032_e2e_workload_60.json](./docs/baselines/m032_e2e_workload_60.json)), acceptance runner ([run_release_acceptance.py](./scripts/run_release_acceptance.py)), pytest gate ([test_release_acceptance.py](./apps/api/tests/test_release_acceptance.py)), and release workflow ([release.yml](./.github/workflows/release.yml)).
- Generated acceptance artifact ([m032_release_acceptance_artifact.json](./docs/baselines/artifacts/m032_release_acceptance_artifact.json)), [M0-32 Release Acceptance Report](./docs/baselines/M0-32-release-acceptance-report.md), and [Release Notes v1.0.0](./docs/RELEASE_NOTES_v1.0.0.md) (final tag `v1.0.0` pending `M1`–`M5` merge).

---

## [foundation-ready] — 2026-12-10 (Work Package M0 — `M0-01`–`M0-31`)

### Added
- **Baseline & Governance (`M0-01`–`M0-08`):**
  - Baseline verification report ([M0-01-baseline.md](./docs/baselines/M0-01-baseline.md)) and local `legacy` tag on `70c5409`.
  - Complete codebase & asset inventory ([M0-02-inventory.md](./docs/baselines/M0-02-inventory.md)) and 8-domain smoke report ([M0-03-smoke-report.md](./docs/baselines/M0-03-smoke-report.md)).
  - `CODEOWNERS`, updated `PULL_REQUEST_TEMPLATE.md`, `ISSUE_TEMPLATE/` (`task.yml`, `bug.yml`, `config.yml`), backlog board ([M0-07-backlog.md](./docs/baselines/M0-07-backlog.md)), and `scripts/bootstrap_github_backlog.py`.
  - Third-party attribution [NOTICE](./NOTICE), source manifest ([M0-08-asset-manifest.md](./docs/baselines/M0-08-asset-manifest.md)), and `scripts/secret_scan.py`; removed accidentally tracked `apps/api/local_explorer.sqlite3.old` from Git index.
- **Technical & Operational Documentation (`M0-09`–`M0-16`):**
  - Rewritten [README.md](./README.md) with UrbanNexaAI logo, banner, and 7 pipeline/architecture diagrams.
  - Versioned [TECHNICAL_DOCUMENT.md](./docs/TECHNICAL_DOCUMENT.md) (`1.0.0-m0`), [API_CONTRACT.md](./docs/API_CONTRACT.md), exported [openapi.json](./docs/openapi.json) (`230` paths / `269` ops / `146` schemas), M1–M5 fixtures ([m0_contracts.json](./docs/contracts/fixtures/m0_contracts.json)), `scripts/mock_api_server.py`, and contract tests.
  - Canonical [DATA_DICTIONARY.md](./docs/DATA_DICTIONARY.md), [PRODUCT_DESIGN.md](./docs/PRODUCT_DESIGN.md), [design-tokens.json](./docs/design-tokens.json), and 7 Architecture Decision Records ([docs/adr/ADR-001..007](./docs/adr/README.md)).
  - Operational suite: [SETUP.md](./docs/SETUP.md), [DEPLOYMENT.md](./docs/DEPLOYMENT.md), [RUNBOOK.md](./docs/RUNBOOK.md), [CONTRIBUTING.md](./CONTRIBUTING.md), [SECURITY.md](./SECURITY.md), [OBSERVABILITY.md](./docs/OBSERVABILITY.md), and [CONTINUOUS_INTEGRATION.md](./docs/CONTINUOUS_INTEGRATION.md).
- **Code, Schema, UI & Security Foundation (`M0-17`–`M0-31`):**
  - Spatial WGS84/PostGIS helpers (`apps/api/app/db/spatial.py`), `Asia/Ho_Chi_Minh` timezone helpers, `0031_m0_frame_schema` Alembic migration, modular `M0`–`M5` routers (`app/api/router.py`), JSON/PII-safe logging, `MetricsRegistry` (`p50`/`p95`/`p99` & error rate), `X-Trace-ID` cross-module tracing, and `feature_flags.py`.
  - Redesigned Tourism + AI Web/Portal UI shells (`apps/web`, `apps/portal`) + shared `@urbannexa/shared` store (`selectedPOIId`/`selectedEntranceId`/`selectedPlanId`/`planVersion`/`selectedLegId`), mock fetch, and feature flags.
  - Hardened staging/prod separation (`.env.staging.example`, `.env.production.example`, `docker-compose.staging.yml`, `deploy/nginx/urbannexa.https.conf`), `PAYMENT_LIVE_APPROVED=false` sandbox lock, shared idempotent staging seed (`seed_staging_shared.py`), milestone E2E demo runner (`run_milestone_demo.py`), CI/Security/Milestone workflows, and P0 handoff report ([M0-31-foundation-ready-handoff.md](./docs/baselines/M0-31-foundation-ready-handoff.md)).

### Changed
- **Project Identity (`M0-04`–`M0-05`):** Rebranded packages (`urbannexa-ai-*`), OpenAPI title (`UrbanNexaAI API`), UI display names, favicons/PWA icons, GitHub Pages links (`https://nguyentribaothang.github.io/UrbanNexaAI/`), and repository metadata from `LocalExplorerAI` to `UrbanNexaAI`.
- **Architecture & Governance (`M0-06`, `M0-11`, `M0-15`):** Updated [ARCHITECTURE.md](./ARCHITECTURE.md) with explicit module dependency matrix, entity-accurate ERD, and booking/POI-publish sequence diagrams; updated [BRANCHING.md](./BRANCHING.md) and [MODEL_VERSIONING.md](./MODEL_VERSIONING.md).

---

## [0.1.0-legacy] — 2026-12-10 (Baseline Tag `legacy`, Commit `70c5409`)

### Preserved Baseline Capabilities
- Imported `LocalExplorerAI` baseline (upstream `9be79d0`): FastAPI backend (33 routers, 30 Alembic migrations up to `0030_quote_channel_msg`, 766 passing pytest tests), Traveler Web SPA (`apps/web`, 18 passing unit tests), Partner/Operator/Admin Portal (`apps/portal`), and `docs-site`.
