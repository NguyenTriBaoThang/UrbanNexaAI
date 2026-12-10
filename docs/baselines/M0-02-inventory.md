# M0-02 Codebase & Asset Inventory

- **Task:** `M0-02` (P0) — Kiểm kê mã nguồn
- **Baseline Commit:** `70c54097a60722c09ff9ed0c269be58114336712` (tag `legacy`)
- **Recorded Date:** `2026-12-10`

---

## Legend

- **Quyết định (Decision):**
  - `Giữ`: Keep in place as-is (core logic/assets already valid).
  - `Sửa`: Keep in place and update/standardize (rename `LocalExplorerAI` → `UrbanNexaAI`, refactor contracts, redesign UI, update docs).
  - `Di chuyển`: Relocate, consolidate, or deduplicate into a canonical path.
  - `Lưu trữ`: Archive, externalize (LFS/object storage/release), or exclude from active runtime path.
- **Chủ sở hữu (Owner):** `M0` (Foundation), `M1` (POI/QA/H3), `M2` (Routing/Matrix), `M3` (AI Concierge/ML Ranker), `M4` (3D GeoViz/Map Shell), `M5` (Planner/Booking/B2B Quotes).

---

## 1. Summary Table by Top-Level Directory

> Sizes and file counts below exclude generated caches (`node_modules`, `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `dist`).

| Đường dẫn | Số file | Dung lượng | Chủ sở hữu | Quyết định | Ghi chú tóm tắt |
|---|---:|---:|---|---|---|
| `apps/api/` | 374 | ~29.9 MB | `M0` (core), `M1–M5` (domain) | `Sửa` | FastAPI backend, Alembic (head `0030`), 766 tests; chứa file SQLite local & `.local-secrets` cần dọn |
| `apps/web/` | 201 | ~832.6 MB | `M0` (shell), `M3–M5` (pages) | `Sửa` | Traveler SPA; cần rebrand, thiết kế lại giao diện du lịch + AI, tách/tối ưu bundle & 807.91 MB `.glb` |
| `apps/portal/` | 95 | ~1.11 MB | `M0` (shell), `M1`, `M5` | `Sửa` | Partner/Operator/Admin Portal; cần rebrand, chuẩn hóa shell & QA POI/H3 cho M1 |
| `apps/models_3d/` | 1 | 0.6 KB | `M4` | `Di chuyển` | Chỉ có 1 `calibration.json` (1 entry `nhathoducba`), trùng/lệch với `models_3d/calibration.json` |
| `docs/` | 39 | ~0.56 MB | `M0` (chính), `M1–M5` | `Sửa` | 28+ tài liệu md + `baselines/`, `notion/`, `pitch/`, `superpowers/`; cần chuẩn hóa tài liệu M0 |
| `docs-site/` | 39 | ~0.44 MB | `M0` | `Sửa` | React/Vite static docs portal cho GitHub Pages; đổi tên `local-explorer-ai-docs` → `urbannexa-ai-docs` |
| `data/` | 52 | ~26.80 MB | `M1`, `M2`, `M3`, `M5` | `Di chuyển` / `Sửa` | Chứa dataset ranking, flood, catalog JSON/XLSX; có nhiều bản trùng giữa `datasets/`, `portable/`, `raw/` |
| `scripts/` | 31 | ~0.40 MB | `M0`, `M1`, `M2`, `M3` | `Sửa` | Script vận hành DB/smoke (`backup-*`, `restore-*`, `run-dev.ps1`) + crawler/ML training scripts |
| `models/` | 39 | ~1.22 MB | `M2`, `M3`, `M5` | `Giữ` / `Lưu trữ` | Artifact ML thử nghiệm (`ai-ranker`, `quote-win`, `dataset-17-experiment`, placeholder `e5/`, `flood-risk/`) |
| `models_3d/` | 1 | 4.4 KB | `M4` | `Sửa` | `calibration.json` (8 landmarks); cần hợp nhất với `apps/models_3d/calibration.json` |
| `notebooks/` | 8 | ~0.09 MB | `M2`, `M3` | `Lưu trữ` / `Sửa` | 8 Colab `.ipynb` mang tiền tố `LocalExplorerAI_*` (3 file tracked trong `.gitignore` exception) |
| `Places/` | 2 | ~0.08 MB | `M1` | `Di chuyển` / `Sửa` | `Sai_Gon_Places.xlsx` (trùng với `data/raw/Sai_Gon_Places.xlsx`) + `Places/README.md` |
| `assets/` | 13 | ~6.04 MB | `M0` | `Sửa` | Logo, banner, screenshots cũ & 3 file diagram placeholder (~3.6 KB); cần thay bằng bộ ảnh UrbanNexaAI mới |
| `outputs/` | 2 | ~0.21 MB | `M1` | `Lưu trữ` | Chứa `outputs/sai-gon-places-20261004/*.xlsx` (bản export tạm ngày 2026-10-04) |
| `references/` | 161 | ~2.20 MB | `M0` | `Lưu trữ` | `references/TravilityV2/` (code tham khảo cũ, 161 files); tách/archive ngoài luồng chính |
| `.github/` | 11 | ~0.01 MB | `M0` | `Sửa` | CI/CD workflows (`ci.yml`, `commitlint.yml`, `deploy-pages.yml`, `labeler.yml`), templates |
| Root files | 21 | — | `M0` | `Sửa` | `README.md`, `ARCHITECTURE.md`, `package.json`, `Makefile`, `docker-compose*.yml`, `.env.example`, `BRANCHING.md`, ... |

---

## 2. Detailed Inventory & Ownership

### 2.1 `apps/` — Applications

| Đường dẫn chi tiết | Thành phần / Nội dung | Chủ sở hữu | Quyết định | Lý do & Hành động chuẩn hóa |
|---|---|---|---|---|
| `apps/api/app/main.py`, `core/`, `db/`, `repositories/`, `schemas/` | FastAPI entrypoint, config, DB session, base schemas | `M0` | `Sửa` | Chuẩn hóa error envelope, `request_id`, pagination, health/readiness, tên app `UrbanNexaAI` (`M0-21`) |
| `apps/api/app/auth/`, `api/auth_cookies.py`, `api/authn.py`, `api/guards.py`, `api/permissions.py`, `api/routes/auth.py`, `mfa.py` | RS256 JWT, refresh cookies, Argon2id, TOTP MFA, RBAC | `M0` | `Giữ` / `Sửa` | Giữ lõi auth đang pass 72+ tests; kiểm tra permission matrix cho User/Partner/Admin (`M0-22`) |
| `apps/api/app/api/routes/catalog.py`, `places_admin.py`, `place_reviews.py`, `admin.py` | POI catalog, staging import, admin CRUD | `M1` | `Sửa` | Đồng bộ schema `poi_id`, `entrance_id`, H3 resolution 9, versioning & audit trail (`M0-20`, `M1`) |
| `apps/api/app/adapters/routing/`, `api/routes/planner.py` (phần routing) | Goong Maps adapter, routing provider abstraction | `M2` | `Sửa` | Chuẩn hóa `RouteRequest`/`MatrixResult` đơn vị mét/giây & trạng thái `unavailable` (`M0-03`, `M2`) |
| `apps/api/app/api/routes/ai.py`, `chat.py`, `ml.py`, `app/prompts/`, `services/offline_chat_fallback.py`, `services/e5_search_service.py`, `services/ranking_service.py` | AI Concierge, Prompt Catalog v3.2.0, Fallback parser, ML Ranker | `M3` | `Sửa` | Chuẩn hóa `StructuredTripRequest`, tool response, session revision (`M3`) |
| `apps/api/app/api/routes/models_3d.py`, `meshy.py`, `landmark_stories.py`, `app/data/landmark_stories/` | 3D landmark calibration, Meshy 3D jobs, landmark stories | `M4` | `Giữ` / `Sửa` | Hợp nhất registry GLB & shared selection store (`M4`) |
| `apps/api/app/api/routes/bookings.py`, `provider.py`, `collaboration.py`, `journey.py`, `operator*.py`, `public_quotes.py` | Feasibility planner, replanning, 15m seat holds, VNPay/MoMo, B2B quotes | `M5` | `Sửa` | Giữ endpoint cũ tương thích, chốt contract `PlanPreview` & hold/replan (`M5`) |
| `apps/api/app/api/routes/admin_bot.py`, `analytics.py`, `ops.py`, `health.py`, `push_notifications.py` | Bot admin, analytics, ops, healthcheck | `M0` | `Sửa` | Chuẩn hóa metrics, trace ID & logging policy (`M0-21`, `M0-28`) |
| `apps/api/migrations/` (42 files, head `0030`) | Alembic migration history | `M0` (nền), `M1–M5` | `Giữ` / `Sửa` | Giữ chain `0030`; bổ sung schema khung M0 (`M0-19`, `M0-20`), M1 sở hữu migration nghiệp vụ |
| `apps/api/tests/` (86 files) | Pytest suite (766 tests passing) | `M0` (baseline), `M1–M5` | `Giữ` / `Sửa` | Bảo toàn làm baseline regression; thêm contract tests `M1–M5` (`M0-26`, `M0-29`) |
| `apps/api/local_explorer.sqlite3`, `local_explorer.sqlite3.old`, `.local-secrets/`, `.env` | Runtime SQLite & local secret files | `M0` | `Lưu trữ` / Dọn | Không đưa vào Git/môi trường sạch; xác minh `.gitignore` & secret scan (`M0-08`, `M0-18`) |
| `apps/web/src/` (108 files) | Traveler SPA: `HomePage`, `ExplorePage`, `PlannerPage`, `ItineraryPage`, `ComparePage`, `ChatPage`, `TripChatPage`, `Map3DPage`, `PlacesPage`, `QuotePage`, `ProfilePage`, `AuthPage`, ... | `M0` (shell), `M3–M5` | `Sửa` | Đổi tên package (`local-explorer-ai-web` → `urbannexa-ai-web`), thiết kế lại UI du lịch + AI, thêm shared store & placeholder `M1–M5` (`M0-23`, `M0-24`) |
| `apps/web/public/models_3d/*.glb` (9 files, 807.91 MB) | `Ben_Thanh_Market.glb`, `Bitexco_Tower.glb`, `Independence_Palace.glb`, `Landmark_81.glb`, `NhaThoDucBa2_...glb`, `Saigon_Opera_House.glb` + 3 model ngoài pilot (`HoiAn_ChuaCau_web.glb`, `VungTauChristDiorama3_web.glb`, `gyeongbokgung_palace.glb`) | `M4` | `Lưu trữ` / Tối ưu | Đã cấu hình Git LFS trong `.gitattributes`; cân nhắc tách 3 model ngoài pilot / nén LOD để nhẹ repo (`M0-08`, `M4`) |
| `apps/web/public/images/` (54 files, 22.82 MB), `favicon*`, `logo*`, `manifest.webmanifest` | Ảnh địa điểm, `skyline.jpg`, logo/favicon cũ, PWA manifest | `M0` (logo/manifest), `M1` (ảnh POI) | `Sửa` | Thay `logo*`, `favicon*`, `manifest.webmanifest` sang UrbanNexaAI; kiểm tra bản quyền ảnh `images/places` (`M0-04`, `M0-08`) |
| `apps/web/public/test_goong_3d.html`, `test_overlay.html`, `mapbot-widget.js` | File HTML test thủ công & widget nhúng | `M4` / `M3` | `Di chuyển` / `Lưu trữ` | Đánh giá nếu chỉ dùng debug thì chuyển khỏi `public/` production build |
| `apps/portal/src/` (75 files), `apps/portal/public/` (7 files) | Partner / Operator / Admin Portal + logo/favicon cũ | `M0` (shell), `M1` (QA/H3), `M5` (B2B) | `Sửa` | Đổi tên `local-explorer-ai-portal` → `urbannexa-ai-portal`, thay logo/theme mới, gắn placeholder `M1–M5` (`M0-23`) |
| `apps/models_3d/calibration.json` | 1 entry calibration (`nhathoducba`) | `M4` | `Di chuyển` | Hợp nhất về một nguồn chuẩn (`models_3d/calibration.json` hoặc DB/API registry) (`M0-17`, `M4`) |

---

### 2.2 `docs/` & `docs-site/` — Documentation

| Đường dẫn chi tiết | Nội dung | Chủ sở hữu | Quyết định | Lý do & Hành động chuẩn hóa |
|---|---|---|---|---|
| `docs/baselines/` (`M0-01-baseline.md`, `M0-02-inventory.md`) | Minh chứng khảo sát M0 | `M0` | `Giữ` | Tài liệu nghiệm thu giai đoạn M0 |
| `docs/PROJECT_STATUS.md`, `api.md`, `architecture.md`, `data-model.md`, `auth-design.md`, `operations.md`, `PORTAL_WEB_CLIENT.md` | Tài liệu kỹ thuật kế thừa từ `LocalExplorerAI` | `M0` | `Sửa` | Chuẩn hóa thành `docs/TECHNICAL_DOCUMENT.md`, `docs/API_CONTRACT.md`, `docs/DATA_DICTIONARY.md`, `docs/adr/`, cập nhật `ARCHITECTURE.md` (`M0-10` – `M0-15`) |
| `docs/ai-prompt-catalog.md`, `behavior-recommendations-training.md`, `experience-ranker-benchmark.md`, `ml-training-and-data.md`, `mlai-da-integration.md` | Tài liệu AI/ML | `M3` | `Sửa` | Rà lại số liệu thực tế, đánh dấu rõ `experimental` vs `verified` (`M0-10`) |
| `docs/district1-place-catalog.md`, `hcmc-place-catalog.md`, `place-import-staging.md`, `sourced-catalog.md` | Tài liệu dữ liệu POI | `M1` | `Sửa` | Cập nhật phạm vi pilot (Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh) và quy trình H3/QA (`M1`) |
| `docs/bookings-and-payments.md`, `quote-pricing-ground-truth.md`, `heritage-journey-pilot.md` | Tài liệu nghiệp vụ booking, B2B quote | `M5` | `Giữ` / `Sửa` | Cập nhật thương hiệu UrbanNexaAI & contract `PlanPreview`/hold (`M5`) |
| `docs/meshy-integration.md`, `landmark-stories.md` | Tài liệu 3D & storytelling | `M4` | `Giữ` / `Sửa` | Đồng bộ tên dự án UrbanNexaAI (`M4`) |
| `docs/auth-and-search-setup.md`, `auth-phase4-handoff.md`, `end-to-end-rollout.md`, `integration-settings.md`, `main-integration-20261017.md`, `uat-integration-20261017.md` | Tài liệu rollout/handoff cũ theo ngày 10/2026 | `M0` | `Lưu trữ` | Di chuyển vào `docs/archive/` sau khi trích lọc thông tin còn hiệu lực vào `SETUP`/`RUNBOOK` |
| `docs/notion/`, `docs/pitch/`, `docs/superpowers/` | CSV Notion, slide pitch PDF/HTML, specs/plans cũ ngày 17/10 | `M0` | `Lưu trữ` | Lưu trữ trong `docs/archive/` để giữ lịch sử tham khảo, không lẫn với đặc tả hiện hành |
| `docs-site/` (39 files) | Cổng tài liệu web (`Overview`, `Platform`, `Architecture`, `ApiExplorer`, ...) | `M0` | `Sửa` | Đổi tên package `local-explorer-ai-docs` → `urbannexa-ai-docs`, cập nhật logo, banner & URL GitHub Pages (`M0-04`, `M0-15`) |

---

### 2.3 `data/`, `Places/`, `models/`, `models_3d/`, `notebooks/`, `scripts/`, `outputs/`

| Đường dẫn chi tiết | Nội dung | Chủ sở hữu | Quyết định | Lý do & Hành động chuẩn hóa |
|---|---|---|---|---|
| `Places/Sai_Gon_Places.xlsx` + `Places/README.md` | File Excel khảo sát thực địa 177 dòng + hướng dẫn | `M1` | `Di chuyển` / `Sửa` | Trùng byte với `data/raw/Sai_Gon_Places.xlsx`; giữ 1 bản nguồn duy nhất cho M1 staging (`M0-08`, `M1`) |
| `data/raw/` (9 files, ~7.9 MB) | `Sai_Gon_Places.xlsx`, `Sai_Gon_Places_v2.xlsx`, `district1_osm_places*.json`, `hcmc_flood_reports_2002_2026.csv`, `flood_training.csv`, manifests | `M1`, `M2` | `Sửa` / `Di chuyển` | Khử trùng lặp `flood_training.csv` (= `hcmc_flood_reports_2002_2026.csv`) và bản copy trong `data/datasets/` |
| `data/datasets/` (6 files, ~9.4 MB) & `data/portable/` (4 files, ~1.65 MB) | `catalog.json` (1.71 MB), `district1_osm_places*.json`, `sai_gon_places.json`, manifests | `M1` | `Di chuyển` | `catalog.json` và `district1_osm_*` bị nhân bản giữa `datasets/`, `portable/`, `raw/`; quy về `data/catalog/` chuẩn + manifest nguồn (`M0-08`) |
| `data/sai_gon_places.json`, `data/sai_gon_places.json.bak` | JSON cũ ở root `data/` | `M1` | `Di chuyển` / `Lưu trữ` | `sai_gon_places.json` trùng với `data/datasets/sai_gon_places.json`; xóa/archive `.bak` |
| `data/dataset/` (8 files) & `data/experimental/` (14 files) | Bộ dữ liệu thử nghiệm ranking & flood weak-label | `M2`, `M3` | `Giữ` / `Lưu trữ` | Ghi nhãn rõ trạng thái `experimental` trong `data/README.md` và `DATA_DICTIONARY.md` |
| `data/training/` (3 files) & `data/dataset_ranking_tphcm.{csv,jsonl}` | Template ground-truth & `quote_win_synthetic.csv` | `M3`, `M5` | `Giữ` | Làm đầu vào chuẩn cho pipeline training đã kiểm soát |
| `data/demo/` (3 files) | Bảng giá & hóa đơn nhà xe demo B2B | `M5` | `Giữ` | Fixture test cho module báo giá B2B (`M5`) |
| `models/` (7 thư mục con, 39 files) | `ai-ranker/`, `behavior-ranker-experiment/`, `dataset-17-experiment/`, `flood-report-experiment/`, `quote-win/`, placeholder `e5/`, `flood-risk/` | `M2`, `M3`, `M5` | `Giữ` / `Lưu trữ` | Giữ `ai-ranker` & `quote-win` có model card; các thư mục `*-experiment` giữ rõ nhãn không dùng production (`MODEL_VERSIONING.md`) |
| `models_3d/calibration.json` (4.4 KB) | 8 bản ghi tọa độ/góc xoay 3D landmark | `M4` | `Sửa` | Hợp nhất với `apps/models_3d/calibration.json`, đồng bộ `poi_id` chuẩn của `M0-20` / `M1` |
| `notebooks/` (8 `.ipynb`) | 8 notebook Colab mang tên `LocalExplorerAI_*` | `M2`, `M3` | `Lưu trữ` / `Sửa` | Đổi tiền tố hoặc cập nhật header sang `UrbanNexaAI`, cập nhật `.gitignore` |
| `scripts/` (31 files) | `backup-postgres.*`, `restore-postgres.*`, `production-smoke.ps1`, `run-dev.ps1` (`M0`); crawler/photo/excel (`M1`); flood (`M2`); ranker training (`M3`) | `M0`, `M1`, `M2`, `M3` | `Sửa` | Chuẩn hóa scripts vận hành ở `M0-18`, rà hardcode tên DB/URL `localexplorer` |
| `outputs/sai-gon-places-20261004/` (2 `.xlsx`) | File Excel kết quả chạy script ngày 04/10/2026 | `M1` | `Lưu trữ` | Không giữ file output sinh ra trong Git repo chính; archive hoặc ignore |

---

### 2.4 `assets/`, `references/`, `.github/` & Root Configs

| Đường dẫn chi tiết | Nội dung | Chủ sở hữu | Quyết định | Lý do & Hành động chuẩn hóa |
|---|---|---|---|---|
| `assets/images/` (4 files: `logo.png`, `logo-icon.png`, `banner.png`, `btn-technical-document.svg`) | Bộ nhận diện thương hiệu cũ `Local Explorer AI` | `M0` | `Sửa` | Thay thế bằng bộ logo, banner và sơ đồ kiến trúc `UrbanNexaAI` mới do user cung cấp (`M0-04`, `M0-09`, `M0-23`) |
| `assets/diagrams/` (3 files `localexplorer_*.png`, ~3.6 KB mỗi file) | Placeholder diagram cũ | `M0` | `Sửa` | Thay bằng các ảnh pipeline & kiến trúc `UrbanNexaAI` mới (System Architecture, End-to-End, Admin QA, Smart Routing, AI Concierge, 3D City Viz, Baselines) |
| `assets/screenshots/` (6 files `.png`) | Ảnh chụp màn hình giao diện `Local Explorer AI` cũ | `M0` | `Sửa` | Giữ làm ảnh tham chiếu baseline cũ nếu cần, cập nhật screenshot giao diện `UrbanNexaAI` mới sau khi redesign (`M0-23`) |
| `references/TravilityV2/` (161 files, 2.20 MB) | Mã nguồn tham khảo cũ (`client`, `server`, `thamkhao`, `docker`) | `M0` | `Lưu trữ` | Đề xuất archive (hoặc chuyển khỏi nhánh làm việc chính) để không nhầm lẫn với codebase `apps/` |
| `.github/` (workflows + templates) | `ci.yml`, `commitlint.yml`, `deploy-pages.yml`, `labeler.yml`, `PULL_REQUEST_TEMPLATE.md`, `SECURITY.md`, `CONTRIBUTING.md`, `dependabot.yml` | `M0` | `Sửa` | Cập nhật `CODEOWNERS`, PR template liên kết mã task M0–M5, mở rộng CI cho `portal`, `docs-site`, test & security scan (`M0-06`, `M0-25`) |
| Root files (`package.json`, `README.md`, `ARCHITECTURE.md`, `BRANCHING.md`, `MODEL_VERSIONING.md`, `Makefile`, `docker-compose*.yml`, `.env.example`, `COMPETITION_SUBMISSION.md`, `DEMO_SCRIPT.md`, `KICH_BAN_THUYET_TRINH_TOAN_DU_AN.md`, `RELEASE_TEMPLATE.md`, `SETUP_COMMITLINT.md`, `LICENSE`, `commitlint.config.js`) | Cấu hình monorepo, Docker, tài liệu gốc | `M0` | `Sửa` | Giữ `LICENSE` (MIT); cập nhật toàn bộ tên `LocalExplorerAI` → `UrbanNexaAI`, viết `README.md` mới + gắn bộ ảnh mới, chuẩn hóa Docker/Makefile/Branching (`M0-04` – `M0-18`) |

---

## 3. Key Findings & Cleanup Priorities for Next Tasks

1. **Tài sản trùng lặp cần hợp nhất (`M0-08` / `M0-17` / `M1`):**
   - `Places/Sai_Gon_Places.xlsx` = `data/raw/Sai_Gon_Places.xlsx` = `outputs/sai-gon-places-20261004/Sai_Gon_Places.xlsx` (84,802 bytes).
   - `data/datasets/catalog.json` = `data/portable/catalog.json` (1,710,860 bytes).
   - `data/datasets/district1_osm_places*.json` = `data/raw/district1_osm_places*.json`.
   - `data/sai_gon_places.json` = `data/datasets/sai_gon_places.json` (+ `.bak`).
   - `data/raw/flood_training.csv` = `data/raw/hcmc_flood_reports_2002_2026.csv` (82,697 bytes).
   - `apps/models_3d/calibration.json` (1 model) tách rời với `models_3d/calibration.json` (8 models).
2. **Tài sản dung lượng lớn & phạm vi Pilot (`M0-08` / `M4`):**
   - `apps/web/public/models_3d/` chiếm **807.91 MB** (9 file `.glb`, gồm 3 model ngoài phạm vi pilot nội đô TP.HCM: `gyeongbokgung_palace.glb`, `HoiAn_ChuaCau_web.glb`, `VungTauChristDiorama3_web.glb`). Cần kiểm tra attribution/license và cơ chế lưu trữ LFS/CDN.
3. **File runtime local & mã tham khảo (`M0-08` / `M0-18`):**
   - `apps/api/local_explorer.sqlite3` (~27.7 MB), `.sqlite3.old`, `.local-secrets/`, `references/TravilityV2/` (161 files), và `outputs/` cần được rà soát để tách khỏi kho mã nguồn sạch.
4. **Thương hiệu & giao diện (`M0-04` / `M0-09` / `M0-23`):**
   - Toàn bộ `assets/images/`, `assets/diagrams/`, `README.md`, `package.json`, `apps/web`, `apps/portal`, `docs-site` đang mang nhận diện `Local Explorer AI` cũ và sẽ được chuẩn hóa sang `UrbanNexaAI` cùng bộ ảnh mới.
