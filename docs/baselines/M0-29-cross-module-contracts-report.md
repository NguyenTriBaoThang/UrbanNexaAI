# M0-29 Cross-Module Contracts & Mock Verification Report

- **Task:** `M0-29` (`P0`, `contract`) — Hợp đồng liên module
- **Requirement:** Chốt owner, API và fixture `M1`–`M5`; thay đổi breaking phải có ADR, review, version và migration; 5 module chạy test hợp đồng với mock.
- **Verification Date:** `2026-12-10`

---

## 1. Locked Cross-Module Artifacts

| Artifact | Purpose |
|---|---|
| [module_contracts.json](../contracts/module_contracts.json) | Canonical machine-readable registry locking `M1`–`M5` owners, tables, allowed dependencies, live/mock endpoints, fixtures, and 4 breaking-change gates |
| [GOVERNANCE.md](../contracts/GOVERNANCE.md) | Developer contract matrix and step-by-step breaking-change workflow (`ADR` + `@CODEOWNERS` review + version bump + expand/contract migration) |
| [m0_contracts.json](../contracts/fixtures/m0_contracts.json) | Shared `M1`–`M5` JSON fixtures synchronized with [contracts.ts](../../packages/shared/src/contracts.ts) and [mocks.ts](../../packages/shared/src/mocks.ts) |
| [mock_api_server.py](../../scripts/mock_api_server.py) | Standalone Python HTTP contract dispatcher with `X-Request-ID`, `X-Trace-ID`, and idempotent mock booking holds |
| [.github/CODEOWNERS](../../.github/CODEOWNERS) & [.github/PULL_REQUEST_TEMPLATE.md](../../.github/PULL_REQUEST_TEMPLATE.md) | Requires `@CODEOWNERS` sign-off and PR template confirmation of ADR, review, version bump, and migration on shared contract edits |

---

## 2. Independent 5-Module Mock Contract Suites

1. **Backend (`M1`–`M5` Parameterized Mock + Governance Suite):** [test_cross_module_contracts.py](../../apps/api/tests/test_cross_module_contracts.py), [test_api_contract.py](../../apps/api/tests/test_api_contract.py), [test_module_boundaries.py](../../apps/api/tests/test_module_boundaries.py)
2. **TypeScript / Frontend (`M1`–`M5` Mock Fetch & Shared Store Suite):** [test-module-contracts.mjs](../../packages/shared/scripts/test-module-contracts.mjs) (`npm run test:contract:modules`)
