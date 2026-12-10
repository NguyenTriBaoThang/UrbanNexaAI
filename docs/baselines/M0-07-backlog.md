# M0-07 Backlog, Milestones, Labels & Dependency Board

- **Task:** `M0-07` (P0) — Quản trị backlog
- **Repository:** `https://github.com/NguyenTriBaoThang/UrbanNexaAI`
- **Status Workflow Columns (GitHub Project):** `Chưa làm` → `Đang làm` → `Review` → `Đạt` | `Blocked`
- **Recorded Date:** `2026-12-10`

---

## 1. Milestones (`M0`–`M5` & `Release`)

| Milestone | Scope | Entry Gate | Exit Gate | Primary Owner |
|---|---|---|---|---|
| **M0 — Shared Core Foundation** | Survey, rename, Git governance, technical docs, standardized monorepo/DB/auth/shells, CI/CD & mocks | Repo baseline `70c5409` (`legacy`) | Tag `foundation-ready` (`M0-31`) | `@NguyenTriBaoThang` (M0 Coordinator) |
| **M1 — POI Data Layer & QA** | POI/entrance/slot schema, H3 Res 9 indexing, Admin QA & audit trail | `M0-31` (`foundation-ready`) | Verified pilot POI repository (Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh) | M1 Lead (`@NguyenTriBaoThang`) |
| **M2 — Smart Routing & Matrix** | `RouteRequest`/`MatrixResult` (m/s), departure-aware matrix, `unavailable` handling | `M0-31` + `M1` coords | Contract & benchmark tests pass | M2 Lead (`@NguyenTriBaoThang`) |
| **M3 — AI Concierge & ML Ranker** | `StructuredTripRequest`, tool calls, session revision, context-aware re-ranking | `M0-31` + `M1`/`M2` contracts | Prompt & ranking eval pass | M3 Lead (`@NguyenTriBaoThang`) |
| **M4 — 3D GeoViz & Map UI** | Shared selection store, GeoJSON/GLB registry, 3D city & route geometry | `M0-31` + `M1` POIs | 3D viewer & map shell pass | M4 Lead (`@NguyenTriBaoThang`) |
| **M5 — Planner, Booking & B2B Quotes** | `PlanPreview`, feasibility reason, 15m seat hold, VNPay/MoMo sandbox, B2B quote | `M0-31` + `M1`–`M4` contracts | Slot booking & quote E2E pass | M5 Lead (`@NguyenTriBaoThang`) |
| **Release — UrbanNexaAI v1.0** | 50 valid / 10 infeasible E2E, backup, security, performance, rollback, release notes | `M1`–`M5` merged to `main` | Tag `v1.0.0` (`M0-32`) | `@NguyenTriBaoThang` |

---

## 2. Label Taxonomy

| Label | Color | Description |
|---|---|---|
| `P0` | `#B60205` | Mandatory scope for urban acceptance |
| `P1` | `#FBCA04` | Post-baseline enhancement when data suffices |
| `P2` | `#0E8A16` | Inter-province or EV expansion |
| `bug` | `#D73A4A` | Something is not working as expected |
| `contract` | `#5319E7` | Touches cross-module schema, API, or shared store contract (`M1`–`M5`) |
| `blocked` | `#000000` | Blocked by external dependency, missing secret, or upstream task |
| `M0` .. `M5` | `#006B75` | Work package identifier |

---

## 3. Work Package M0 Progress Board (`M0-01` – `M0-32`)

| Mã | Ưu tiên | Tiêu đề | Nhóm | Người phụ trách | Phụ thuộc | Labels | Trạng thái hiện tại |
|---|---|---|---|---|---|---|---|
| `M0-01` | `P0` | Chụp baseline repo | 01 Khảo sát & Git | M0 Coordinator (`@NguyenTriBaoThang`) | — | `M0`, `P0` | **Đạt** (`docs/baselines/M0-01-baseline.md`, tag `legacy`) |
| `M0-02` | `P0` | Kiểm kê mã nguồn | 01 Khảo sát & Git | M0 Coordinator (`@NguyenTriBaoThang`) | `M0-01` | `M0`, `P0` | **Đạt** (`docs/baselines/M0-02-inventory.md`) |
| `M0-03` | `P0` | Kiểm tra chức năng cũ | 01 Khảo sát & Git | M0 QA (`@NguyenTriBaoThang`) | `M0-01` | `M0`, `P0` | **Đạt** (`docs/baselines/M0-03-smoke-report.md`) |
| `M0-04` | `P0` | Chốt danh tính dự án | 01 Khảo sát & Git | M0 Coordinator (`@NguyenTriBaoThang`) | `M0-02`, `M0-03` | `M0`, `P0` | **Đạt** (assets, metadata, packages, UI labels) |
| `M0-05` | `P0` | Chuyển repo | 01 Khảo sát & Git | M0 Coordinator (`@NguyenTriBaoThang`) | `M0-04` | `M0`, `P0` | **Đạt** (`docs/baselines/M0-05-repo-migration.md`) |
| `M0-06` | `P0` | Quy tắc Git | 01 Khảo sát & Git | M0 Coordinator (`@NguyenTriBaoThang`) | `M0-05` | `M0`, `P0` | **Đạt** (`BRANCHING.md`, `CODEOWNERS`, PR template) |
| `M0-07` | `P0` | Quản trị backlog | 01 Khảo sát & Git | M0 Coordinator (`@NguyenTriBaoThang`) | `M0-06` | `M0`, `P0` | **Đạt** (`docs/baselines/M0-07-backlog.md`, Issue templates & sync script) |
| `M0-08` | `P0` | Bảo toàn tài sản | 01 Khảo sát & Git | M0 SecOps (`@NguyenTriBaoThang`) | `M0-02` | `M0`, `P0` | **Đạt** (`LICENSE`, `NOTICE`, `M0-08-asset-manifest.md`, `secret_scan.py`) |
| `M0-09` | `P0` | README mới | 02 Tài liệu & Thiết kế | M0 Docs (`@NguyenTriBaoThang`) | `M0-04`, `M0-05` | `M0`, `P0` | **Đạt** (`README.md` chuẩn hóa + gắn đủ logo, banner, 7 sơ đồ, link kiểm chứng) |
| `M0-10` | `P0` | Technical Document | 02 Tài liệu & Thiết kế | M0 Architect (`@NguyenTriBaoThang`) | `M0-02`, `M0-04` | `M0`, `P0` | **Đạt** (`docs/TECHNICAL_DOCUMENT.md` v1.0.0-m0) |
| `M0-11` | `P0` | Sơ đồ kiến trúc | 02 Tài liệu & Thiết kế | M0 Architect (`@NguyenTriBaoThang`) | `M0-10` | `M0`, `P0`, `contract` | **Đạt** (`ARCHITECTURE.md` component, dependency, ERD & 2 sequences) |
| `M0-12` | `P0` | Đặc tả API | 02 Tài liệu & Thiết kế | M0 API Lead (`@NguyenTriBaoThang`) | `M0-11` | `M0`, `P0`, `contract` | **Đạt** (`docs/openapi.json`, `docs/API_CONTRACT.md`, mock server & 4 contract tests pass) |
| `M0-13` | `P0` | Đặc tả dữ liệu | 02 Tài liệu & Thiết kế | M0 Data Lead (`@NguyenTriBaoThang`) | `M0-11` | `M0`, `P0`, `contract` | **Đạt** (`docs/DATA_DICTIONARY.md` — 9 thực thể + ma trận duyệt M1–M5) |
| `M0-14` | `P0` | Quyết định kỹ thuật (ADR) | 02 Tài liệu & Thiết kế | M0 Architect (`@NguyenTriBaoThang`) | `M0-10` | `M0`, `P0`, `contract` | **Đạt** (`docs/adr/README.md` + `ADR-001`..`ADR-007`) |
| `M0-15` | `P0` | Tài liệu vận hành | 02 Tài liệu & Thiết kế | M0 DevOps (`@NguyenTriBaoThang`) | `M0-05`, `M0-08` | `M0`, `P0` | **Đạt** (`SETUP`, `DEPLOYMENT`, `RUNBOOK`, `CONTRIBUTING`, `SECURITY`, `CHANGELOG`, `docs-site`) |
| `M0-16` | `P0` | Thiết kế sản phẩm | 02 Tài liệu & Thiết kế | M0 Product/UI (`@NguyenTriBaoThang`) | `M0-04` | `M0`, `P0` | **Đạt** (`docs/PRODUCT_DESIGN.md` + `docs/design-tokens.json`) |
| `M0-17` | `P0` | Kiến trúc mã | 03 Code, Dữ liệu & UI | M0 Architect (`@NguyenTriBaoThang`) | `M0-02`, `M0-11` | `M0`, `P0` | **Đạt** (`apps/api/app/modules.py`, `packages/shared/`, `test_module_boundaries.py`) |
| `M0-18` | `P0` | Môi trường phát triển | 03 Code, Dữ liệu & UI | M0 DevOps (`@NguyenTriBaoThang`) | `M0-08`, `M0-15` | `M0`, `P0` | **Đạt** |
| `M0-19` | `P0` | Database nền | 03 Code, Dữ liệu & UI | M0 Data Lead (`@NguyenTriBaoThang`) | `M0-18` | `M0`, `P0` | **Đạt** |
| `M0-20` | `P0` | Schema khung | 03 Code, Dữ liệu & UI | M0 Data Lead (`@NguyenTriBaoThang`) | `M0-13`, `M0-19` | `M0`, `P0`, `contract` | **Đạt** |
| `M0-21` | `P0` | Backend nền | 03 Code, Dữ liệu & UI | M0 API Lead (`@NguyenTriBaoThang`) | `M0-12`, `M0-17` | `M0`, `P0`, `contract` | **Đạt** |
| `M0-22` | `P0` | Auth và quyền | 03 Code, Dữ liệu & UI | M0 Security (`@NguyenTriBaoThang`) | `M0-21` | `M0`, `P0` | **Đạt** |
| `M0-23` | `P0` | Giao diện User/Admin (Redesign Du lịch + AI) | 03 Code, Dữ liệu & UI | M0 Frontend (`@NguyenTriBaoThang`) | `M0-04`, `M0-16`, `M0-21` | `M0`, `P0` | **Đạt** |
| `M0-24` | `P0` | Shared state và mock | 03 Code, Dữ liệu & UI | M0 Frontend (`@NguyenTriBaoThang`) | `M0-12`, `M0-23` | `M0`, `P0`, `contract` | **Đạt** |
| `M0-25` | `P0` | CI chuẩn | 04 CI/CD & Bàn giao | M0 DevOps (`@NguyenTriBaoThang`) | `M0-06`, `M0-18` | `M0`, `P0` | **Đạt** |
| `M0-26` | `P0` | Test baseline | 04 CI/CD & Bàn giao | M0 QA (`@NguyenTriBaoThang`) | `M0-03`, `M0-25` | `M0`, `P0` | **Đạt** |
| `M0-27` | `P0` | An toàn triển khai | 04 CI/CD & Bàn giao | M0 SecOps (`@NguyenTriBaoThang`) | `M0-08`, `M0-22` | `M0`, `P0` | **Đạt** |
| `M0-28` | `P0` | Quan sát hệ thống | 04 CI/CD & Bàn giao | M0 DevOps (`@NguyenTriBaoThang`) | `M0-21` | `M0`, `P0` | **Đạt** |
| `M0-29` | `P0` | Hợp đồng liên module | 04 CI/CD & Bàn giao | M0 + M1–M5 Leads | `M0-12`, `M0-13`, `M0-20`, `M0-24` | `M0`, `P0`, `contract` | **Đạt** |
| `M0-30` | `P0` | Tích hợp liên tục | 04 CI/CD & Bàn giao | M0 DevOps (`@NguyenTriBaoThang`) | `M0-25`, `M0-29` | `M0`, `P0` | **Đạt** |
| `M0-31` | `P0` | Bàn giao nền P0 (`foundation-ready`) | 04 CI/CD & Bàn giao | M0 Coordinator (`@NguyenTriBaoThang`) | `M0-01`..`M0-30` | `M0`, `P0` | **Đạt** (`M0-31-foundation-ready-handoff.md`; sẵn sàng gắn tag `foundation-ready`) |
| `M0-32` | `P0` | Release cuối hệ thống | 04 CI/CD & Bàn giao | M0 Coordinator + M1–M5 | `M0-31` + `M1`–`M5` | `M0`, `P0` | **Đạt khung nghiệm thu** (`M0-32-release-acceptance-report.md`, `50/10` PASS; cắt tag `v1.0.0` sau merge `M1`–`M5`) |

---

## 4. Syncing to GitHub Issues, Milestones & Labels

Use `scripts/bootstrap_github_backlog.py` when ready to push milestones, labels, and `M0-01`–`M0-32` issues to GitHub:

```bash
# Preview payload without mutating GitHub:
python scripts/bootstrap_github_backlog.py --dry-run

# Apply to NguyenTriBaoThang/UrbanNexaAI (requires repo-scoped GITHUB_TOKEN):
$env:GITHUB_TOKEN="<your_pat>"
python scripts/bootstrap_github_backlog.py --apply
```

Then in GitHub **Projects → New project (Board)**, group by Status (`Chưa làm`, `Đang làm`, `Review`, `Đạt`, `Blocked`) and add `M0-01`..`M0-32` issues.
