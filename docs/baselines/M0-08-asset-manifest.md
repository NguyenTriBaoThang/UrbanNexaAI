# M0-08 Asset Preservation, Source Manifest & Secret Scan Report

- **Task:** `M0-08` (P0) — Bảo toàn tài sản
- **Repository:** `https://github.com/NguyenTriBaoThang/UrbanNexaAI`
- **Audit Date:** `2026-12-10`

---

## 1. License & Attribution Compliance

| Artifact | Status | Details |
|---|---|---|
| **Root `LICENSE`** | **Verified (MIT)** | `MIT License`, Copyright (c) 2026 Nguyễn Tri Bão Thắng |
| **Root `NOTICE`** | **Created** | Documents third-party licenses & attribution (OSM ODbL 1.0, Wikimedia Commons CC0/CC-BY/CC-BY-SA, DataSuds CC BY-NC 4.0, 3D GLBs, UrbanNexaAI visuals, LocalExplorerAI upstream origin) |

---

## 2. Source Manifest (Data, Photos, 3D Models & ML Artifacts)

| Asset Group | Path(s) | Volume / Count | Source & License | Storage / Governance Decision |
|---|---|---|---|---|
| **3D Landmark GLB Models** | `apps/web/public/models_3d/*.glb` | 9 files (~770.49 MiB / 807.91 MB) | Architectural / Meshy 3D (`data/portable/assets-manifest.json`, `models_3d/calibration.json`) | Managed by **Git LFS** (`.gitattributes`); 3 non-pilot models (`gyeongbokgung_palace.glb`, `HoiAn_ChuaCau_web.glb`, `VungTauChristDiorama3_web.glb`) flagged for CDN/externalization before production |
| **District 1 OSM POIs** | `data/raw/district1_osm_places*.json`, `data/datasets/district1_osm_places*.json` | ~7.59 MB (duplicate pairs) | OpenStreetMap Overpass (**ODbL 1.0**) | Deduplicate `datasets/` vs `raw/` in M0-17/M1; preserve attribution |
| **Wikimedia Commons Photos** | `apps/web/public/images/places/{district1,hcmc}/` | 53 entries (38 District 1 + 15 HCMC) | Wikimedia Commons (`CC0`, `CC BY`, `CC BY-SA` per `data/raw/*_manifest.json`) | Keep with manifest attribution; `sai-gon-landmark-81.png` (1.40 MB) candidate for WebP compression |
| **HCMC Flood Reports** | `data/raw/hcmc_flood_reports_2002_2026.csv`, `data/raw/flood_training.csv` | 425 rows (~82.7 KB each) | DataSuds DOI `10.23708/8Y16HU` (**CC BY-NC 4.0**) | **Non-commercial only**; experimental research use only |
| **Field Survey Workbook** | `Places/Sai_Gon_Places.xlsx`, `data/raw/Sai_Gon_Places*.xlsx` | 177 rows | Internal field survey + reference URLs | Fail-closed Admin QA required before publish (`M1`) |
| **ML Model Artifacts** | `models/ai-ranker/`, `models/quote-win/`, `models/*-experiment/` | 39 files (~1.22 MB) | Internal weak/synthetic training | Governed by `MODEL_VERSIONING.md`; not production-promoted; `e5/` & `flood-risk/` contain no binary weights in Git |
| **Training & Demo Datasets** | `data/experimental/ranking/ranking_candidates_labeled.csv` (3.17 MB), `data/training/quote_win_synthetic.csv` (2.19 MB), `data/portable/catalog.json` (1.63 MB) | ~7+ MB | OSM weak labels / synthetic | Tracked in Git (< 5 MB each); deduplicate `portable/` vs `datasets/` later |
| **UrbanNexaAI Brand Assets** | `assets/images/`, `assets/diagrams/` | 12 files | Project-authored UrbanNexaAI visuals | Installed and active across Web, Portal, Docs, and README |

---

## 3. Large File Policy (Git LFS)

`git lfs ls-files` confirms all 9 `.glb` files in `apps/web/public/models_3d/` are tracked under **Git LFS (`git-lfs/3.8.0`)** per `.gitattributes`:
- `models_3d/**/*.glb filter=lfs diff=lfs merge=lfs -text`
- `apps/web/public/models_3d/*.glb filter=lfs diff=lfs merge=lfs -text`

No raw Git blob exceeds 4 MB outside Git LFS.

---

## 4. Secret Scan & Sensitive File Audit (`scripts/secret_scan.py`)

- **Pre-cleanup finding:** `apps/api/local_explorer.sqlite3.old` (15 tables, 0 users) was found in the Git index because `.gitignore` ignored `*.sqlite3` but not `*.sqlite3.*`.
- **Remediation applied:**
  1. Added `*.sqlite.*`, `*.sqlite3.*`, and `*.db.*` to `.gitignore`.
  2. Untracked `apps/api/local_explorer.sqlite3.old` from the Git index via `git rm --cached`.
- **Tracked secret scan result (post-remediation):**
  - `Sensitive tracked filenames`: **0**
  - `Secret pattern matches` (`AWS_ACCESS_KEY`, `PRIVATE_KEY_HEADER`, `GOOGLE_API_KEY`, `GITHUB_PAT`, `OPENAI_KEY`, `TELEGRAM_BOT_TOKEN` across all tracked text files): **0**
- **Local-only runtime secrets (verified gitignored):** `.env`, `apps/api/.env`, `apps/web/.env`, `apps/api/.local-secrets/integration-secrets.key`, `apps/api/local_explorer.sqlite3`, `apps/api/app/bot_store.json`.
