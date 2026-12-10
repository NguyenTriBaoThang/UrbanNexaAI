# M0-06 Git Governance, Branch Protection & Merge Queue

- **Task:** `M0-06` (P0) — Quy tắc Git
- **Repository:** `https://github.com/NguyenTriBaoThang/UrbanNexaAI`
- **Recorded Date:** `2026-12-10`

---

## 1. Repository Artifacts Configured

| Artifact | Path | Purpose |
|---|---|---|
| **Branching & Merge Order Policy** | `BRANCHING.md` | Defines `main`, `foundation/m0`, `feature/m1`–`m5`, review rules, and M0→M5 merge sequence |
| **PR Template** | `.github/PULL_REQUEST_TEMPLATE.md` | Enforces Task ID (`M0-XX`..`M5-XX`), module owner, contract impact check, test evidence, and reviewer checklist |
| **Code Owners** | `.github/CODEOWNERS` | Assigns ownership across M0–M5 paths (`@NguyenTriBaoThang` baseline; ready for per-module team handles) |
| **Contributing Guide** | `.github/CONTRIBUTING.md` | Updated to UrbanNexaAI branching, Conventional Commits, and local verification commands |
| **Workflow Branch Triggers** | `.github/workflows/ci.yml`, `commitlint.yml`, `labeler.yml` | Extended triggers to `foundation/m0` and `feature/**` |
| **Module PR Auto-Labels** | `.github/labeler.yml` | Added `module/m0-foundation` .. `module/m5-planner-b2b` path rules |
| **Local Foundation Branch** | `foundation/m0` | Created locally from `main` (`70c5409`) |

---

## 2. GitHub Branch Protection & Merge Queue Setup (Admin UI)

Because remote repository administration (`gh` CLI / GitHub Web Settings) requires repository admin privileges on GitHub, configure the following **Ruleset** on `main` at **Settings → Rules → Rulesets → New branch ruleset**:

1. **Target Branch:** `main`
2. **Protection Rules:**
   - **Restrict deletions:** Enabled
   - **Block force pushes:** Enabled
   - **Require a pull request before merging:** Enabled (prevents direct pushes to `main`, including administrators via bypass list disabled)
     - Required approvals: `1`
     - Dismiss stale pull request approvals when new commits are pushed: Enabled
     - Require review from Code Owners (`.github/CODEOWNERS`): Enabled
     - Require conversation resolution before merging: Enabled
   - **Require status checks to pass before merging:** Enabled
     - Require branches to be up to date before merging: Enabled
     - Required checks:
       - `Frontend Lint & Build`
       - `Frontend Build (Windows)`
       - `Backend Lint & Tests`
       - `Validate PR Title (Conventional Commits)`
       - `Validate Commit Messages`
   - **Require merge queue** (if enabled on repository plan) or enforce **Squash and merge** with linear history (`Require linear history`: Enabled) following the merge order in `BRANCHING.md` (`M0` → `M1` → `M2` → `M3`/`M4` → `M5`).

---

## 3. Feature Branch Rollout (`M1`–`M5`)

Per Work Package M0 Section 02, `foundation/m0` lands schema, API contracts, fixtures, and layout shell first (`M0-31`, tag `foundation-ready`). Immediately upon `foundation-ready`, open the 5 module integration branches from `main`:

```bash
git checkout main && git pull origin main
git branch feature/m1
git branch feature/m2
git branch feature/m3
git branch feature/m4
git branch feature/m5
```
