# M0-30 Continuous Integration, Shared Staging & Feature Flags Report

- **Task:** `M0-30` (`P0`) — Tích hợp liên tục
- **Requirement:** Tạo staging dùng seed chung, PR nhỏ, kiểm integration hằng milestone; cờ tính năng cho module chưa ổn định; có demo xuyên suốt không cần chờ cả 5 nhóm hoàn tất.
- **Verification Date:** `2026-12-10`

---

## 1. Delivered Components

| Capability | Artifact / Implementation | Purpose |
|---|---|---|
| **Shared Idempotent Staging Seed** | [seed_staging_shared.py](../../apps/api/scripts/seed_staging_shared.py), [docker-compose.staging.yml](../../docker-compose.staging.yml) | Populates all 5 Pilot HCMC POIs, `poi_entrances`, verified `Provider`, `Experience`, future `ExperienceSlot`s, `Evidence`, `LandmarkStory`, `OperatorOrg`, and role accounts idempotently from `m0_contracts.json` (strictly blocked when `APP_ENV=production`) |
| **Feature Flags for Unstable Modules** | [feature_flags.py](../../apps/api/app/core/feature_flags.py), [config.py](../../apps/api/app/core/config.py), [ops.py](../../apps/api/app/api/routes/ops.py), [features.ts](../../packages/shared/src/features.ts) | Centralized `FEATURE_M1..M5_ENABLED`, `FEATURE_M1_H3_EXPERIMENTAL`, `FEATURE_M2_MATRIX_V2`, `FEATURE_M3_RAG_STREAMING`, `FEATURE_M4_GEOVIZ_3D_TILES`, `FEATURE_M5_B2B_QUOTES_LIVE`; `require_feature()` returns `503 FEATURE_DISABLED`; exposed on `GET /` and `GET /api/ops/features` (`P.OPS_READ`) |
| **End-to-End Demo Runner (`M1`–`M5`)** | [run_milestone_demo.py](../../scripts/run_milestone_demo.py), [package.json](../../package.json) | Supports `--mode mock` (zero-DB mock contracts) and `--mode hybrid-smoke` (FastAPI + shared seed + offline fallback even when experimental modules are off) |
| **Milestone CI & Small-PR Governance** | [.github/workflows/milestone-integration.yml](../../.github/workflows/milestone-integration.yml), [CONTINUOUS_INTEGRATION.md](../CONTINUOUS_INTEGRATION.md), [BRANCHING.md](../../BRANCHING.md) | PR size advisory (`<=40` non-lockfile files), live PostgreSQL+PostGIS+Redis staging migration + idempotent double-seed check + cross-module E2E demo + contract suite |
| **OpenAPI Sync & Backlog** | [openapi.json](../openapi.json), [API_CONTRACT.md](../API_CONTRACT.md) | Synchronized `230` paths (`269` operations, `146` schemas) |

---

## 2. Verification Scope (`M0-30`)

- **Backend Integration, RBAC & Contract Suites:** [test_milestone_integration.py](../../apps/api/tests/test_milestone_integration.py), [test_cross_module_contracts.py](../../apps/api/tests/test_cross_module_contracts.py), [test_api_contract.py](../../apps/api/tests/test_api_contract.py), [test_module_boundaries.py](../../apps/api/tests/test_module_boundaries.py), [test_rbac.py](../../apps/api/tests/test_rbac.py)
- **Standalone Milestone Demo CLI:** `python scripts/run_milestone_demo.py --mode mock` and `APP_ENV=test ROUTING_PROVIDER=mock python scripts/run_milestone_demo.py --mode hybrid-smoke`
- **Shared Contracts & Typechecks:** `tsc -p packages/shared/tsconfig.json --noEmit`, `test-client.mjs`, `test-store-mocks.mjs`, `test-module-contracts.mjs`
- **Hygiene & Strict Lint/Format:** [secret_scan.py](../../scripts/secret_scan.py), YAML/link checks, `ruff check app/ tests/`, strict `ruff check --select E,F,I,B` & `ruff format --check` across all `25` M0 Python files + `scripts/run_milestone_demo.py` + `apps/api/scripts/seed_staging_shared.py`.
