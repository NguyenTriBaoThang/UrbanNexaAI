# M0-25 — CI Pipeline & Verification Workflow Log

- **Task:** `M0-25` (`P0`) — CI chuẩn
- **Baseline Branch:** `main` (migration head `0031_m0_frame_schema`)
- **Authoritative Workflow:** [.github/workflows/ci.yml](../../.github/workflows/ci.yml)
- **Local Parity Runner:** [scripts/run_ci_local.ps1](../../scripts/run_ci_local.ps1)

---

## 1. CI Gates & Version Pinning Summary

| Gate / Scope | Pinning & Cache | Blocking Policy | Source |
|---|---|---|---|
| **Runtimes** | Node `22` ([.nvmrc](../../.nvmrc)), Python `3.12` ([.python-version](../../.python-version)) | Enforced via `setup-node@v4` & `setup-python@v5` | `.github/workflows/*.yml` |
| **Package Locks & Dev Pin** | `package-lock.json` (`npm ci`), `apps/api/requirements.txt`, [apps/api/requirements-dev.txt](../../apps/api/requirements-dev.txt) (`ruff==0.16.10`, `PyYAML==6.0.3`, `pytest==9.1.1`) | Cached (`npm`, `pip`) & `pip check` | [apps/api/ruff.toml](../../apps/api/ruff.toml) |
| **Hygiene & Contracts** | `scripts/secret_scan.py`, JSON/YAML syntax, `packages/shared` (`tsc --noEmit`, `test-client.mjs`, `test-store-mocks.mjs`) | Mandatory (PR fails on non-zero exit) | Job `hygiene-and-contracts` |
| **Frontend Web (Ubuntu + Windows)** | `apps/web/package-lock.json` | `tsc --noEmit`, `test-trip.mjs`, `test-ui-foundation.mjs`, `vite build` | Job `frontend-web` |
| **Portal & Docs Site** | `apps/portal/package-lock.json`, `docs-site/package-lock.json` | `tsc -b` + `vite build` for both apps | Job `frontend-portal-and-docs` |
| **Backend Lint, Format & Unit** | `ruff check app/ tests/`, strict `ruff check --select E,F,I,B` & `ruff format --check` on 17 M0 files, `alembic heads`, full `pytest` | Mandatory (`APP_ENV=test ROUTING_PROVIDER=mock`) | Job `backend-lint-format-unit` |
| **Live PostgreSQL + PostGIS Integration** | `postgis/postgis:16-3.4` service container (`pg_isready` healthcheck) | `alembic upgrade head`, `sync_rbac`, PostGIS `ST_Distance(...::geography)`, API smoke | Job `postgres-postgis-integration` |
| **Container Build Verification** | Docker Buildx GHA cache (`type=gha`) | Validates `docker compose config -q` and builds `api`, `web`, `portal` Dockerfiles | Job `docker-build-check` |

---

## 2. Observed Local CI Workflow Execution Log (2026-12-10)

Executed via [scripts/run_ci_local.ps1](../../scripts/run_ci_local.ps1) across all 7 local stages after final code/config edits:

```text
=== [CI] 1. Secret Scan & Contract/Compose Syntax ===
Tracked files scanned: 1153
Sensitive tracked filenames: 0 []
Secret pattern matches: 0
JSON+YAML OK
PASS: 1. Secret Scan & Contract/Compose Syntax

=== [CI] 2. Shared TypeScript Contracts, API Client & Mocks ===
✔ UrbanNexaApiClient sends X-Request-ID, Bearer token, query params, and Idempotency-Key
✔ UrbanNexaApiClient parses ApiErrorEnvelope into UrbanNexaApiError
tests 2 / pass 2 / fail 0
✔ SharedSelectionStore maintains POI/entrance/plan/version/leg invariants and notifies listeners
✔ Page 7 Pilot mock fetch lets typed API client run catalog, matrix, plan, and chat standalone
tests 2 / pass 2 / fail 0
PASS: 2. Shared TypeScript Contracts, API Client & Mocks

=== [CI] 3. Frontend Web Typecheck & Unit Tests ===
urbannexa-ai-web lint (`tsc --noEmit`): exit 0
urbannexa-ai-web test (`node scripts/test-trip.mjs`): tests 18 / suites 6 / pass 18 / fail 0
node scripts/test-ui-foundation.mjs: tests 4 / pass 4 / fail 0
PASS: 3. Frontend Web Typecheck & Unit Tests

=== [CI] 4. Frontend Portal Typecheck ===
urbannexa-ai-portal lint (`tsc -b --pretty`): exit 0
PASS: 4. Frontend Portal Typecheck

=== [CI] 5. Production Builds (Web, Portal, Docs) ===
apps/web build: 2116 modules transformed, built in 1m 6s (exit 0)
apps/portal build: 2089 modules transformed, built in 46.32s (exit 0)
docs-site build: 1599 modules transformed, built in 1m 10s (exit 0)
PASS: 5. Production Builds (Web, Portal, Docs)

=== [CI] 6. Backend Ruff Lint, Format & Alembic Head ===
ruff check app/ tests/: All checks passed!
ruff check --select E,F,I,B <17 M0 files>: All checks passed!
ruff format --check <17 M0 files>: 17 files already formatted
alembic heads: 0031_m0_frame_schema (head)
PASS: 6. Backend Ruff Lint, Format & Alembic Head

=== [CI] 7. Backend Pytest Suite (APP_ENV=test) ===
790 passed, 2 warnings in 422.90s (0:07:02)
PASS: 7. Backend Pytest Suite (APP_ENV=test)
```

> **Note:** On the local Windows workstation Docker Desktop daemon was not running, so `postgres-postgis-integration` and `docker-build-check` run in GitHub Actions upon push/PR and were validated structurally via YAML parsing and Alembic/PostGIS dialect compilation tests in `test_database_foundation.py` and `test_frame_schema.py`.
