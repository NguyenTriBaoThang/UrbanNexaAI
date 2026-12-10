# Changelog

All notable changes to **UrbanNexaAI** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Conventional Commits (`commitlint.config.js`).

---

## [Unreleased] — Work Package M0 (Shared Core Foundation)

### Added
- **Baseline & Governance (`M0-01`–`M0-08`):**
  - Baseline verification report ([M0-01-baseline.md](./docs/baselines/M0-01-baseline.md)) and local `legacy` tag on `70c5409`.
  - Complete codebase & asset inventory ([M0-02-inventory.md](./docs/baselines/M0-02-inventory.md)) and 8-domain smoke report ([M0-03-smoke-report.md](./docs/baselines/M0-03-smoke-report.md)).
  - `CODEOWNERS`, updated `PULL_REQUEST_TEMPLATE.md`, `ISSUE_TEMPLATE/` (`task.yml`, `bug.yml`, `config.yml`), backlog board ([M0-07-backlog.md](./docs/baselines/M0-07-backlog.md)), and `scripts/bootstrap_github_backlog.py`.
  - Third-party attribution [NOTICE](./NOTICE), source manifest ([M0-08-asset-manifest.md](./docs/baselines/M0-08-asset-manifest.md)), and `scripts/secret_scan.py`; removed accidentally tracked `apps/api/local_explorer.sqlite3.old` from Git index.
- **Technical & Operational Documentation (`M0-09`–`M0-15`):**
  - Rewritten [README.md](./README.md) with new UrbanNexaAI logo, banner, and 7 pipeline/architecture diagrams.
  - Versioned [TECHNICAL_DOCUMENT.md](./docs/TECHNICAL_DOCUMENT.md) (`1.0.0-m0`), [API_CONTRACT.md](./docs/API_CONTRACT.md), exported [openapi.json](./docs/openapi.json) (226 paths / 265 ops), M1–M5 fixtures ([m0_contracts.json](./docs/contracts/fixtures/m0_contracts.json)), `scripts/mock_api_server.py`, and `apps/api/tests/test_api_contract.py`.
  - Canonical [DATA_DICTIONARY.md](./docs/DATA_DICTIONARY.md) and 7 Architecture Decision Records ([docs/adr/ADR-001..007](./docs/adr/README.md)).
  - Operational suite: [SETUP.md](./docs/SETUP.md), [DEPLOYMENT.md](./docs/DEPLOYMENT.md), [RUNBOOK.md](./docs/RUNBOOK.md), [CONTRIBUTING.md](./CONTRIBUTING.md), [SECURITY.md](./SECURITY.md), and this `CHANGELOG.md`.

### Changed
- **Project Identity (`M0-04`–`M0-05`):** Rebranded packages (`urbannexa-ai-*`), OpenAPI title (`UrbanNexaAI API`), UI display names, favicons/PWA icons, GitHub Pages links (`https://nguyentribaothang.github.io/UrbanNexaAI/`), and repository metadata from `LocalExplorerAI` to `UrbanNexaAI`.
- **Architecture & Governance (`M0-06`, `M0-11`, `M0-15`):** Updated [ARCHITECTURE.md](./ARCHITECTURE.md) with explicit module dependency matrix, entity-accurate ERD, and booking/POI-publish sequence diagrams; updated [BRANCHING.md](./BRANCHING.md) and [MODEL_VERSIONING.md](./MODEL_VERSIONING.md).

---

## [0.1.0-legacy] — 2026-12-10 (Baseline Tag `legacy`, Commit `70c5409`)

### Preserved Baseline Capabilities
- Imported `LocalExplorerAI` baseline (upstream `9be79d0`): FastAPI backend (33 routers, 30 Alembic migrations up to `0030_quote_channel_msg`, 766 passing pytest tests), Traveler Web SPA (`apps/web`, 18 passing unit tests), Partner/Operator/Admin Portal (`apps/portal`), and `docs-site`.
