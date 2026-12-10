## Task & Module Link
<!-- Required: link the task code from M0–M5 and the GitHub Issue -->
- **Task ID:** `M0-XX` <!-- e.g., M0-06, M1-02, M2-05, M3-01, M4-04, M5-03 -->
- **Module Owner:** <!-- M0 (Foundation) / M1 (POI & QA) / M2 (Routing) / M3 (AI & ML) / M4 (3D GeoViz) / M5 (Planner & B2B) -->
- **Priority:** `P0` <!-- P0 / P1 / P2 -->
- **Linked Issue:** Closes #

## Description
<!-- Summarize what changed, why it was needed, and any limitations. -->

## Type of Change
- [ ] `feat`: New feature or capability
- [ ] `fix`: Bug fix
- [ ] `docs`: Documentation or ADR update
- [ ] `refactor`: Code restructuring without behavior change
- [ ] `style`: UI/UX or formatting improvement
- [ ] `perf`: Performance improvement
- [ ] `test`: Test coverage / contract tests
- [ ] `ci` / `build` / `chore`: CI/CD, dependencies, or tooling

## Contract & Cross-Module Impact
- [ ] No breaking change to shared schemas, API contracts (`M1`–`M5`), or shared frontend store.
- [ ] Modifies shared contract (`M1`–`M5`) — **all 4 breaking-change gates completed** ([GOVERNANCE.md](../docs/contracts/GOVERNANCE.md)):
  - [ ] Architecture Decision Record added/updated under `docs/adr/`.
  - [ ] Affected module `@CODEOWNERS` tagged for review.
  - [ ] Explicit version bumped (`contract_version`, `data_version`, `network_version`, or `version`).
  - [ ] Expand/contract Alembic migration and backward-compatible window included (`ADR-007`).
- [ ] 5-module mock contract tests pass (`test_cross_module_contracts.py` & `test-module-contracts.mjs`).

## Verification & Test Evidence
<!-- Paste exact commands run and observed results (counts, exit codes). -->
- [ ] Backend lint (`ruff check app/ tests/ --select E9,F63,F7,F82`):
- [ ] Backend tests (`APP_ENV=test pytest -p no:cacheprovider -q`):
- [ ] Frontend Web (`npm run lint && npm run test && npm run build`):
- [ ] Frontend Portal (`npm run lint && npm run build`):
- [ ] Docs Site (`npm run build`):

## Review & Merge Checklist
- [ ] Branch follows naming convention (`foundation/m0`, `feature/m1`–`m5`, `fix/*`, `docs/*`).
- [ ] Commit messages and PR title follow Conventional Commits (`commitlint`).
- [ ] No secrets, `.env` credentials, or unapproved large binaries committed.
- [ ] Assigned at least 1 reviewer / CODEOWNER before merge.
