# M0-05 Repository Migration & Remote Verification

- **Task:** `M0-05` (P0) — Chuyển repo
- **New Repository:** `https://github.com/NguyenTriBaoThang/UrbanNexaAI`
- **Legacy Origin Repository:** `https://github.com/NguyenTriBaoThang/LocalExplorerAI` (verified `refs/heads/main` at `9be79d0592771882ffc94a5a65a3eb127588436f`)
- **Recorded Date:** `2026-12-10`

---

## 1. Remote Verification

| Check | Target | Verified Result |
|---|---|---|
| `git remote -v` | `origin` | `https://github.com/NguyenTriBaoThang/UrbanNexaAI.git` (`fetch` & `push`) |
| `git ls-remote --heads origin` | `UrbanNexaAI.git` | Reachable; `refs/heads/main` -> `796df835127154bfdc6c4cf8db31bb540e19471f` |
| `git ls-remote --heads .../LocalExplorerAI.git` | `LocalExplorerAI.git` | Reachable; `refs/heads/main` -> `9be79d0592771882ffc94a5a65a3eb127588436f` |

**Migration Mode:** Separate mirrored/imported repository created by the project owner (`UrbanNexaAI`), preserving origin attribution to `LocalExplorerAI` (`9be79d0`) and local baseline tag `legacy` (`70c5409`). No unauthorized repository was created.

---

## 2. Updated URLs, Badges & Deployment Targets

| Surface | Legacy Link | UrbanNexaAI Target | Status |
|---|---|---|---|
| **GitHub Repo** | `https://github.com/NguyenTriBaoThang/LocalExplorerAI` | `https://github.com/NguyenTriBaoThang/UrbanNexaAI` | Updated in `README.md`, `ARCHITECTURE.md`, `MODEL_VERSIONING.md`, `docs/PROJECT_STATUS.md`, `docs-site` |
| **CI Badge** | `.../LocalExplorerAI/actions/workflows/ci.yml` | `https://github.com/NguyenTriBaoThang/UrbanNexaAI/actions/workflows/ci.yml` | Updated in `README.md` |
| **GitHub Pages** | `https://nguyentribaothang.github.io/LocalExplorerAI/` | `https://nguyentribaothang.github.io/UrbanNexaAI/` | Updated in `README.md`, `docs-site/README.md`; workflow uses `base: './'` |
| **Traveler Web URL** | `https://www.localexplorerai.site` | `https://www.urbannexa.ai` | Updated in `README.md`, `docs/meshy-integration.md`, `apps/web/src/portalUrl.ts`, `apps/portal/src/lib/webOrigin.ts` (legacy hostname fallback retained) |
| **Portal URL** | `https://portal.localexplorerai.site` | `https://portal.urbannexa.ai` | Updated in `docs/meshy-integration.md`, `apps/web/src/portalUrl.ts` |
| **API Base URL** | `https://api.localexplorerai.site` | `https://api.urbannexa.ai` | Updated in `docs/api.md` |

---

## 3. Legacy Contributor Guidance

Contributors with an existing local clone of `LocalExplorerAI` should switch their remote and fetch the updated branches/tags without creating a separate clone:

```bash
git remote set-url origin https://github.com/NguyenTriBaoThang/UrbanNexaAI.git
git remote add legacy-upstream https://github.com/NguyenTriBaoThang/LocalExplorerAI.git
git fetch origin
```

In the legacy repository `NguyenTriBaoThang/LocalExplorerAI`, pin a migration notice at the top of its `README.md` (and archive/mark read-only once cutover is finalized) pointing to `https://github.com/NguyenTriBaoThang/UrbanNexaAI`.

---

## 4. GitHub Repository Settings Checklist (Web UI / Admin)

> `gh` CLI is not installed in the local environment; apply the repository metadata settings below in GitHub **Settings** for `NguyenTriBaoThang/UrbanNexaAI`:

1. **Description:** `UrbanNexaAI: An Intelligent GeoAI Platform for Urban Discovery, Context-Aware Recommendations, and Slot-Aware Itinerary Optimization.`
2. **Website:** `https://nguyentribaothang.github.io/UrbanNexaAI/` (or `https://www.urbannexa.ai` once DNS is active).
3. **Recommended Topics:**
   `geoai`, `smart-city`, `tourism-ai`, `itinerary-optimization`, `h3`, `fastapi`, `postgis`, `react`, `threejs`, `digital-twin`, `ho-chi-minh-city`, `llm-concierge`
4. **GitHub Pages:** Go to **Settings → Pages → Build and deployment → Source: `GitHub Actions`** so `.github/workflows/deploy-pages.yml` publishes `docs-site/dist` to `https://nguyentribaothang.github.io/UrbanNexaAI/`.
5. **Legacy Repo Notice:** Add a deprecation banner in `NguyenTriBaoThang/LocalExplorerAI` redirecting users to `NguyenTriBaoThang/UrbanNexaAI`.
