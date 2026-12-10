# Git Branching, Review & Merge Governance

## 1. Branch Topology

| Branch | Purpose | Protection | Target |
|---|---|---|---|
| `main` | Protected baseline & release branch | **Protected** — no direct push; requires PR, CI checks, and CODEOWNERS approval | Release / Production |
| `foundation/m0` | Work Package M0 (Shared Core Foundation: schema, API contract, fixtures, layout shell, CI) | PRs into `main` (or sub-PRs into `foundation/m0` before M0 gate) | Merges into `main` at `M0-31` (`foundation-ready`) |
| `feature/m1` (`feature/m1-*`) | M1 — POI Data Layer, Staging QA & H3 Indexing | Opened after `M0-31` (`foundation-ready`) | `main` via PR |
| `feature/m2` (`feature/m2-*`) | M2 — Smart Routing, Travel-Time Matrix & Flood Risk | Opened after `M0-31` (`foundation-ready`) | `main` via PR |
| `feature/m3` (`feature/m3-*`) | M3 — AI Concierge, Prompt Catalog & ML Ranker | Opened after `M0-31` (`foundation-ready`) | `main` via PR |
| `feature/m4` (`feature/m4-*`) | M4 — 3D GeoViz, Landmarks & Interactive Map UI | Opened after `M0-31` (`foundation-ready`) | `main` via PR |
| `feature/m5` (`feature/m5-*`) | M5 — Slot-Aware Itinerary Planner, Bookings, Payments & B2B Quotes | Opened after `M0-31` (`foundation-ready`) | `main` via PR |
| `fix/*`, `docs/*` | Defect fixes and documentation updates | PR required; follow Conventional Commits | `main` or active module branch |
| `hotfix/*` | Urgent incident rollback or critical production fix | PR required (`git revert` over force-push) | `main` (per `docs/RUNBOOK.md`) |

---

## 2. Pull Request & Review Rules

1. **No Direct Push to `main`:** All changes to `main` must arrive via Pull Request (enforce branch protection / ruleset for all contributors including admins where supported).
2. **Task Traceability:** Every PR must use `.github/PULL_REQUEST_TEMPLATE.md` and link a tracked Task ID (`M0-01`..`M5-XX`) and GitHub Issue.
3. **Required Checks (CI Gate):**
   - `Frontend Lint & Build` (`apps/web`)
   - `Frontend Build (Windows)` (`apps/web`)
   - `Backend Lint & Tests` (`apps/api` `ruff`, `pytest`, `alembic history`)
   - `Validate PR Title (Conventional Commits)` & `Validate Commit Messages` (`commitlint`)
4. **Code Review & CODEOWNERS:**
   - At least **1 approving review** is required before merging.
   - Changes touching module-owned files require review from `.github/CODEOWNERS`.
   - Any breaking change to shared schemas, API contracts, or shared frontend state requires an ADR and sign-off from affected module leads (`M1`–`M5`).

---

## 3. Merge Queue & Integration Order

To prevent cross-module conflicts and broken migrations, PRs follow GitHub **Merge Queue** (or strict sequential rebase/merge order when Queue is unavailable on the plan):

1. **Stage 0 (`M0`):** `foundation/m0` merges into `main` first (`foundation-ready` tag) before `feature/m1`–`m5` branch off `main`.
2. **Stage 1 (`M1` — Data/Schema Foundation):** `feature/m1*` lands POI/entrance/slot schema and H3 R9 migrations first.
3. **Stage 2 (`M2` — Routing/Matrix):** `feature/m2*` lands `RouteRequest`/`MatrixResult` contracts.
4. **Stage 3 (`M3` & `M4` — AI & 3D GeoViz):** `feature/m3*` and `feature/m4*` integrate against locked `M1`/`M2` contracts in parallel.
5. **Stage 4 (`M5` — Planner, Booking & B2B):** `feature/m5*` lands end-to-end slot booking, replanning, and quote flows.
6. **Stage 5 (`M0-32` — System E2E Gate):** Final integration verification (50 valid / 10 infeasible requests, backup/security/rollback checks) prior to release tag.

> **Merge Strategy:** Prefer **Squash and merge** for task PRs (keeping `main` history linear and Commitlint-clean) and require branches to be up-to-date with `main` before merging.

---

## 4. Small PRs, Shared Staging Seed & Milestone Integration (`M0-30`)

- **Small Incremental PRs:** Keep PRs focused on a single sub-task (`<= 40` non-lockfile files); `.github/workflows/milestone-integration.yml` warns on oversized PRs.
- **Shared Staging Seed & Feature Flags:** All `M1`–`M5` feature branches integrate onto staging populated via `python -m scripts.seed_staging_shared`, with unstable work gated behind `FEATURE_*` toggles (`docs/CONTINUOUS_INTEGRATION.md`).
- **Continuous End-to-End Demo:** Every PR and milestone dispatch runs `scripts/run_milestone_demo.py` (`--mode mock` + `--mode hybrid-smoke`) so the platform remains continuously demoable end-to-end even before all 5 groups finish.
