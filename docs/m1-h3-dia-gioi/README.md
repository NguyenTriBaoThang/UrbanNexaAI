0# M1-Bổ sung: Quản trị dữ liệu không gian lai H3 – Địa giới (`M1-33` → `M1-64`)

> **Tài liệu nguồn:** `UrbanNexaAI_M1_Bo_sung_H3_Dia_gioi.docx` (Hybrid GeoAI Data Management & Spatial Administration)  
> **Phạm vi Pilot:** 4 phường mới (`Tân Định`, `Sài Gòn`, `Bến Thành`, `Cầu Ông Lãnh`) + fixture vùng biên  
> **Mục tiêu:** Mở rộng M1 thành trung tâm **MapOps** với địa giới hành chính có phiên bản, chỉ mục H3 đa cấp (`R7`–`R11`), truy vấn lai 2 tầng, chống trùng xuyên biên, giao việc theo ô/địa bàn, đo độ phủ/KPI và benchmark tái lập.  
> **Quy tắc làm việc:** Thực hiện theo **7 cụm**, mỗi cụm phải vượt qua **Kiểm thử chức năng (Test Gate)** và **Kiểm tra ranh giới module** trước khi chuyển cụm kế tiếp; sau mỗi cụm ghi rõ **Kiến thức cốt lõi** để đối chiếu và nghiên cứu.

---

## 1. Phân tích & Đối chiếu hiện trạng Codebase

| Hạng mục | Đã có trong dự án (Baseline M0 + M1 cũ) | Khoảng trống cần bổ sung (`M1-33` → `M1-64`) |
|---|---|---|
| **Database & Migrations** | Head migration hiện tại là `0038_m1_quality_coverage_kpi.py` (nối chuỗi `0033_m1_source_evidence` → `0038_m1_quality_coverage_kpi` sau `0032_geo_catalog_boundaries` từ `main`; tách namespace `m1_administrative_units`, `m1_administrative_boundaries`, `m1_admin_h3_lookup` và `POI.m1_admin_unit_id`, `POI.m1_boundary_version` chạy song song không xung đột bảng với `PR #39`). | Đã hoàn tất tích hợp `origin/main` (`PR #38` Routing/Web + `PR #39` GeoCatalog) và cập nhật `module_contracts.json`, `test_database_foundation.py`, `test_release_acceptance.py` lên `0038_m1_quality_coverage_kpi`. |
| **Không gian & H3** | Đã hoàn thành toàn bộ lõi không gian Cụm 1–7: địa giới versioned, H3 đa cấp (`R7`–`R11`), truy vấn lai 2 tầng, dedup xuyên biên, MapOps (`M1-49..52`), chất lượng/độ phủ H3/KPI (`M1-53..56`), đồng bộ cache/stale plan sang M2–M5 ([catalog_sync.py](../../apps/api/app/core/catalog_sync.py), [version_sync_service.py](../../apps/api/app/services/catalog/version_sync_service.py)) và benchmark/ablation ([benchmark_m1_hybrid.py](../../apps/api/scripts/benchmark_m1_hybrid.py)). | Đã nghiệm thu đầy đủ (`Đạt` trên SQLite + Shapely + H3; giữ PostGIS `ST_Covers` / `ST_DWithin` cho môi trường PostgreSQL). |
| **Truy vấn Catalog & Trùng lặp** | Đã hoàn thành truy vấn lai 2 tầng (`GET /api/pois/hybrid`), bán kính xuyên địa giới, hành lang `corridor` (`POST /api/pois/corridor`), chống trùng xuyên biên ([dedup_service.py](../../apps/api/app/services/catalog/dedup_service.py), [admin.py](../../apps/api/app/api/routes/admin.py)), staging diff theo gói MapOps và điểm chất lượng/độ phủ (`quality_kpi_service.py`). | Đã đồng bộ hợp đồng API sau merge (`docs/openapi.json` = `339` paths) và rà soát route công khai (`test_rbac.py`). |
| **Portal MapOps UI** | Đã hoàn thành 3 màn hình Portal vận hành song song với `/admin/geo-catalog` của `main`: [AdminBoundariesPage.tsx](../../apps/portal/src/pages/admin/AdminBoundariesPage.tsx), [AdminMapTasksPage.tsx](../../apps/portal/src/pages/admin/AdminMapTasksPage.tsx) và [AdminQualityDashboardPage.tsx](../../apps/portal/src/pages/admin/AdminQualityDashboardPage.tsx) (cây địa bàn, overlay H3 `core`/`border` theo zoom, khóa gói việc, staging diff, heatmap độ phủ H3, KPI leaderboard, xuất CSV UTF-8 BOM). | Hoàn tất lint & production build sau merge (`apps/portal` và `apps/web`). |
| **Kiến trúc & Tài liệu bàn giao** | Dual-backend spatial (`PostGIS` + `SQLite/Shapely`); ranh giới module sạch (`test_module_boundaries.py` pass); tài liệu kiến trúc ERD, Data Dictionary & bàn giao M0–M5 tại [HANDOVER_AND_ARCHITECTURE.md](./HANDOVER_AND_ARCHITECTURE.md). | Đã hoàn thành 32/32 task (`M1-33` → `M1-64`) và hợp nhất sạch với `origin/main`. |

---

## 2. Bảng theo dõi tổng thể 32 Task (`M1-33` → `M1-64`)

> **Trạng thái:** `Chưa làm` · `Đang làm` · `Review` · `Đạt` · `Blocked`

| Mã | Ưu tiên | Tên task (theo tài liệu M1) | Cụm | Thành phần chính dự kiến | Trạng thái |
|---|---|---|---|---|---|
| `M1-33` | P0 | Danh mục đơn vị hành chính | Cụm 1 | [admin_geo_entities.py](../../apps/api/app/models/admin_geo_entities.py), [admin_boundary_service.py](../../apps/api/app/services/catalog/admin_boundary_service.py) | `Đạt` |
| `M1-34` | P0 | Phiên bản polygon địa giới | Cụm 1 | `boundary_manifests`, `administrative_boundaries`, `boundary_validation_issues` | `Đạt` |
| `M1-35` | P0 | Lịch sử sáp nhập địa giới | Cụm 1 | `administrative_unit_history` (N–N), `poi_admin_snapshots` (giữ `POI.id`) | `Đạt` |
| `M1-36` | P0 | Gán địa bàn từ tọa độ | Cụm 2 | [spatial_join_service.py](../../apps/api/app/services/catalog/spatial_join_service.py) (`ST_Covers`/Shapely, queue duyệt) | `Đạt` |
| `M1-37` | P0 | Quy ước H3 đa cấp | Cụm 1 | [h3_service.py](../../apps/api/app/services/catalog/h3_service.py) (`R7`–`R11`, roll-up R8↔R9, text) | `Đạt` |
| `M1-38` | P0 | Ánh xạ ô H3 – địa giới | Cụm 2 | [h3_lookup_service.py](../../apps/api/app/services/catalog/h3_lookup_service.py) (`admin_h3_lookup`, đa đơn vị) | `Đạt` |
| `M1-39` | P0 | Phân loại ô lõi / ô biên | Cụm 2 | `cover_polygon_with_h3` (`core`/`border`/lỗ, chống sót mép biên) | `Đạt` |
| `M1-40` | P0 | Cập nhật chỉ mục theo phiên bản | Cụm 2 | [index_rebuild_service.py](../../apps/api/app/services/catalog/index_rebuild_service.py) (idempotent + rollback) | `Đạt` |
| `M1-41` | P0 | Truy vấn hai tầng | Cụm 3 | [hybrid_query_service.py](../../apps/api/app/services/catalog/hybrid_query_service.py) (`two_tier_h3` + `spatial_fallback`) | `Đạt` |
| `M1-42` | P0 | Bán kính xuyên địa giới | Cụm 3 | `gridDisk(k)` + `ST_DWithin`/geodesic mét | `Đạt` |
| `M1-43` | P0 | Lọc POI dọc hành lang | Cụm 3 | `POST /api/pois/corridor` (polyline + buffer + `mandatory_poi_ids`) | `Đạt` |
| `M1-44` | P0 | Ứng viên trùng xuyên biên | Cụm 4 | [dedup_service.py](../../apps/api/app/services/catalog/dedup_service.py) (`R9` + `gridDisk(k)` xuyên biên, hard-negative) | `Đạt` |
| `M1-45` | P0 | Chấm điểm nghi trùng | Cụm 4 | `score_poi_pair` + `evaluate_labeled_pairs` (tên, alias, category, địa chỉ, mét, source) | `Đạt` |
| `M1-46` | P0 | Hàng đợi xử lý trùng | Cụm 4 | `poi_duplicate_candidates`, `poi_redirects`, review merge/split/dismiss & booking | `Đạt` |
| `M1-47` | P1 | Chỉ mục và chiến lược tải | Cụm 4 | `0035_m1_duplicates_and_indexes`, [index_strategy_service.py](../../apps/api/app/services/catalog/index_strategy_service.py) | `Đạt` |
| `M1-48` | P0 | API truy vấn lai | Cụm 3 | `GET /api/pois/hybrid`, `POST /api/pois/corridor`, [catalog_hybrid.py](../../apps/api/app/schemas/catalog_hybrid.py) | `Đạt` |
| `M1-49` | P0 | Quản trị danh mục địa giới | Cụm 5 | [AdminBoundariesPage.tsx](../../apps/portal/src/pages/admin/AdminBoundariesPage.tsx), cây địa bàn, preview tác động & publish | `Đạt` |
| `M1-50` | P0 | Overlay H3 và địa giới | Cụm 5 | Leaflet overlay H3 theo zoom + màu `core`/`border` + inspector đa địa bàn | `Đạt` |
| `M1-51` | P0 | Giao việc theo ô và địa bàn | Cụm 5 | `map_work_packages`, `map_work_package_locks`, [AdminMapTasksPage.tsx](../../apps/portal/src/pages/admin/AdminMapTasksPage.tsx) | `Đạt` |
| `M1-52` | P0 | Quy trình thu thập / kiểm duyệt | Cụm 5 | `map_staging_rows` (CSV/GeoJSON staging, chống trùng lặp, diff & nghiệm thu) | `Đạt` |
| `M1-53` | P1 | Điểm chất lượng POI | Cụm 6 | Công thức `poi-q-v1` (6 thành phần, khóa `counted_as_verified` khi thiếu trường/chứng cứ) | `Đạt` |
| `M1-54` | P0 | Độ phủ không gian | Cụm 6 | Tỷ lệ ô `R9` có POI hợp lệ / ô đủ điều kiện (`h3_cell_eligibility_overrides`), roll-up không cộng trùng | `Đạt` |
| `M1-55` | P1 | KPI và bảng xếp hạng | Cụm 6 | Công thức `kpi-v1`, chốt kỳ, sổ cái `kpi_reward_claims` chống thưởng lặp, `kpi_adjustment_logs` | `Đạt` |
| `M1-56` | P1 | Dashboard và xuất báo cáo | Cụm 6 | [AdminQualityDashboardPage.tsx](../../apps/portal/src/pages/admin/AdminQualityDashboardPage.tsx), drill-down & xuất CSV UTF-8 BOM theo version | `Đạt` |
| `M1-57` | P0 | Test địa giới và migration | Cụm 7 | Diễn tập cập nhật/rollback version trong [test_m1_c7_verification_and_integration.py](../../apps/api/tests/test_m1_c7_verification_and_integration.py), giữ POI ID & booking | `Đạt` |
| `M1-58` | P0 | Test vùng biên và recall | Cụm 7 | So sánh H3 lai vs hình học chuẩn trên fixture lỗ/biên/hành lang (`100%` recall/precision) | `Đạt` |
| `M1-59` | P0 | Test duplicate và quyền | Cụm 7 | Bộ test import XSS/formula injection/GeoJSON lỗi, RBAC & cặp gán nhãn | `Đạt` |
| `M1-60` | P0 | Test KPI và độ phủ | Cụm 7 | Đối chiếu tính tay vs hệ thống, đổi kỳ/đổi địa giới, không trộn version | `Đạt` |
| `M1-61` | P0 | Benchmark kiến trúc lai | Cụm 7 | [benchmark_m1_hybrid.py](../../apps/api/scripts/benchmark_m1_hybrid.py) & [benchmark_report.md](./benchmarks/benchmark_report.md) (`p50`/`p95`, throughput, RAM, recall) | `Đạt` |
| `M1-62` | P1 | Thực nghiệm nghiên cứu (Ablation) | Cụm 7 | Bỏ lọc tinh ô biên, `R8` vs `R9`, H3 Blocking vs O(N²), tách tập Calibration/Held-out | `Đạt` |
| `M1-63` | P0 | Tích hợp liên module | Cụm 7 | [catalog_sync.py](../../apps/api/app/core/catalog_sync.py) + [version_sync_service.py](../../apps/api/app/services/catalog/version_sync_service.py): đồng bộ M2–M5 & đánh dấu `route_stale` bảo toàn booking | `Đạt` |
| `M1-64` | P0 | Bàn giao và tài liệu kỹ thuật | Cụm 7 | [HANDOVER_AND_ARCHITECTURE.md](./HANDOVER_AND_ARCHITECTURE.md), `docs/openapi.json` (`339` paths) & hướng dẫn MapOps | `Đạt` |

---

## 3. Kế hoạch chi tiết 7 Cụm & Tiêu chí kiểm thử

### Cụm 1 — Nền tảng Địa giới hành chính & H3 đa cấp (`M1-33`, `M1-34`, `M1-35`, `M1-37`)
- **Mục tiêu:** Dựng xong mô hình dữ liệu hành chính có phiên bản (hỗ trợ cả mô hình 2 cấp hiện hành và cấp huyện lịch sử), dữ liệu polygon địa giới kèm queue lỗi hình học, lịch sử sáp nhập N–N và chuẩn hóa bộ tính H3 đa cấp (`R7`–`R11`).
- **Kiểm thử chức năng (Test Gate):**
  - Import danh mục địa giới giữ nguyên số `0` đầu mã (`VARCHAR`), không bắt buộc cấp huyện cho version hiện hành.
  - Nạp polygon hợp lệ + polygon tự cắt/lỗi/chồng lấn → polygon lỗi vào hàng đợi kiểm tra, không tự sửa âm thầm.
  - Mô phỏng sáp nhập phường/xã (N–N): `POI.id` giữ nguyên, truy xuất lịch sử địa chỉ/báo cáo theo version cũ và mới đều khớp.
  - Unit test H3 `R7`–`R11`: đổi tọa độ sang ô, chuyển cấp cha/con, tổng hợp R8 khớp tập con R9 không đếm đôi.
- **Kiến thức cần nắm sau cụm:** Temporal GIS (dữ liệu địa giới theo thời gian/phiên bản), quan hệ sáp nhập N–N bảo toàn khóa chính, hệ thống lưới lục giác H3 Aperture 7 và quy tắc roll-up phân cấp.

### Cụm 2 — Ánh xạ Ô H3 – Địa giới, Core/Border & Spatial Join (`M1-36`, `M1-38`, `M1-39`, `M1-40`)
- **Mục tiêu:** Tạo bảng `admin_h3_lookup` nối ô H3 với từng đơn vị hành chính theo `boundary_version`, phân loại `core` / `border` / ngoài vùng (có xét lỗ polygon), gán địa bàn cho POI bằng `ST_Covers` (hoặc Shapely tương đương) và xây cơ chế rebuild theo version.
- **Kiểm thử chức năng (Test Gate):**
  - Test điểm nằm trong, nằm ngoài, nằm đúng cạnh đường biên, nằm trong lỗ thủng polygon, và vùng giao chồng lấn → điểm mơ hồ vào trạng thái chờ duyệt (`ambiguous`), không gán tùy tiện.
  - Fixture 1 ô R9 cắt qua 2 phường → `admin_h3_lookup` lưu đủ cả 2 bản ghi kèm `overlap_ratio`, không dùng tâm ô để suy ra địa giới POI.
  - Rebuild chỉ mục lặp lại cùng version phải **idempotent**; số liệu version cũ và mới cách ly hoàn toàn.
- **Kiến thức cần nắm sau cụm:** Khác biệt giữa `ST_Contains`, `ST_Covers`, `ST_Intersects` ở ranh giới; bài toán *Boundary Hex* (ô biên) và vì sao không được coi tâm ô H3 là vị trí thật của POI.

### Cụm 3 — Truy vấn Lai 2 tầng & API Catalog mở rộng (`M1-41`, `M1-42`, `M1-43`, `M1-48`)
- **Mục tiêu:** Triển khai truy vấn 2 tầng (H3 lọc ứng viên → xác minh nhãn địa bàn/hình học), truy vấn bán kính xuyên địa giới (`gridDisk` + `ST_DWithin`), lọc dọc hành lang (`corridor` polyline + buffer mét) và mở rộng API catalog chuẩn hóa (`admin_unit_id`, `boundary_version`, `res`, `bbox`, `radius`, `catalog_version`).
- **Kiểm thử chức năng (Test Gate):**
  - So sánh tập ID trả về của **H3 2 tầng** với **Spatial Query chuẩn** trên fixture chứa điểm sát biên, lỗ polygon, bán kính xuyên phường, tuyến đi qua nhiều phường → **Recall = 100% và Precision = 100%**.
  - Kiểm tra fallback tự động sang full spatial khi lookup của version chưa build xong.
- **Kiến thức cần nắm sau cụm:** Chiến lược *Filter-and-Refine* trong CSDL không gian, cách ước lượng bán kính vòng `gridDisk(k)` không bỏ sót mép tròn, và bài toán tìm kiếm dọc hành lang giao thông.

### Cụm 4 — Chống trùng xuyên biên, Chấm điểm & Hàng đợi Merge (`M1-44`, `M1-45`, `M1-46`, `M1-47`)
- **Mục tiêu:** Thay thế dò trùng $O(N^2)$ chỉ theo tên bằng bộ ứng viên H3 `R9 + gridDisk(1)` xuyên biên, chấm điểm đa tín hiệu (tên chuẩn hóa, alias, category, địa chỉ, khoảng cách mét, source ID), đưa vào hàng đợi duyệt/gộp/tách kèm `poi_redirects` bảo toàn `Booking`/`Experience`/`ItineraryStop`, và bổ sung index + `EXPLAIN`.
- **Kiểm thử chức năng (Test Gate):**
  - Fixture gồm: cặp trùng nằm hai bên ranh phường, cặp khác chi nhánh cùng thương hiệu, cặp 2 quán cùng tòa nhà → đo Precision/Recall/F1; **tuyệt đối không tự gộp**.
  - Merge xong: kiểm tra `poi_redirects` trỏ về POI giữ lại, booking và nguồn cũ vẫn truy vấn đầy đủ.
- **Kiến thức cần nắm sau cụm:** Spatial Blocking bằng H3 `k-ring` giảm độ phức tạp từ $O(N^2)$ xuống cận tuyến tính, phân biệt trùng lặp vs khác chi nhánh/cùng tòa nhà, cơ chế Soft-Redirect bảo toàn tham chiếu lịch sử.

### Cụm 5 — MapOps Admin UI: Địa giới, Overlay H3 & Giao việc/Staging (`M1-49`, `M1-50`, `M1-51`, `M1-52`)
- **Mục tiêu:** Bổ sung trên `apps/portal` màn hình quản trị cây địa giới + xem polygon cũ/mới + preview POI ảnh hưởng; bản đồ Leaflet overlay H3 đổi cấp theo zoom + tô màu `core`/`border` + panel thông tin đa địa bàn cho ô biên; phân công gói việc theo cụm ô/giao cắt ô–địa bàn và quy trình import staging gắn gói việc có diff trước/sau.
- **Kiểm thử chức năng (Test Gate):**
  - API tests: RBAC publish địa giới, hai nhóm không thể nhận trùng phạm vi gói việc đang mở, import CSV/GeoJSON lặp lại không tạo bản sao và trả lỗi từng dòng.
  - Frontend build `npm run build` (`tsc -b && vite build`) tại `apps/portal` pass không lỗi.
- **Kiến thức cần nắm sau cụm:** Thiết kế MapOps Spatial Tasking (khóa phạm vi không gian chồng lấn), đồng bộ Zoom ↔ H3 Resolution trên bản đồ web, luồng Staging → Diff → Promote.

### Cụm 6 — Chất lượng POI, Độ phủ, KPI & Dashboard (`M1-53`, `M1-54`, `M1-55`, `M1-56`)
- **Mục tiêu:** Cài đặt công thức điểm chất lượng có version (không cho hồ sơ thiếu trường/nguồn tự thành verified), tính độ phủ không gian trên `R9` theo mẫu số địa bàn hợp lệ (loại trừ có lý do, không đếm trùng ô biên khi roll-up), tính KPI theo kỳ chống thưởng lặp và dashboard heatmap/drill-down/xuất CSV theo version & thời gian.
- **Kiểm thử chức năng (Test Gate):**
  - So khớp số tính tay với kết quả API trên bộ dữ liệu có ô giao 2 phường, POI bị reject, đổi kỳ đo và đổi `boundary_version` → không trộn version, tổng cấp cha khớp tổng không trùng lặp cấp con.
- **Kiến thức cần nắm sau cụm:** Định nghĩa mẫu số không gian (Eligible Hex Denominator), nguyên lý *Distinct Cell Counting* khi tổng hợp xuyên biên, và thiết kế KPI chống gian lận số lượng.

### Cụm 7 — Kiểm định toàn diện, Benchmark, Tích hợp M2–M5 & Bàn giao (`M1-57` → `M1-64`)
- **Mục tiêu:** Hoàn thiện bộ kiểm định E2E (migration/rollback, vùng biên/recall, duplicate/RBAC/import độc hại, KPI), chạy benchmark & ablation script có thể tái lập (`PostGIS+GiST` vs `Admin` vs `H3` vs `Hybrid`), tích hợp sự kiện thay đổi `catalog_version`/`boundary_version` sang M2–M5 (đánh dấu stale route/plan, giữ booking), và cập nhật tài liệu ERD/Data Dictionary/OpenAPI.
- **Kiểm thử chức năng (Test Gate):**
  - Toàn bộ `pytest` + `test_module_boundaries.py` + `apps/portal` & `apps/web` build + benchmark scripts chạy thành công, xuất báo cáo số đo thực tế (`p50`, `p95`, RAM, recall).
- **Kiến thức cần nắm sau cụm:** Thiết kế benchmark & ablation công bằng trong hệ thống GeoAI, quản trị tính nhất quán theo phiên bản (`versioned cache invalidation`) trong kiến trúc module.

---

## 4. Hợp đồng phối hợp & Ràng buộc kỹ thuật

1. **Hợp đồng liên module (`M0`–`M5`)**:
   - `M0 → M1`: RBAC, schema nền, quy ước `H3 R9`, version địa giới.
   - `M1 → M2/M3/M5`: POI công bố kèm `admin_unit_id`, `h3_r9`, `catalog_version`, `boundary_version`; hỗ trợ `bbox` / `radius` / `corridor`.
   - `M1 → M4`: Boundary GeoJSON, H3 cell geometry, cờ `core`/`border`, thống kê độ phủ.
   - `M1 → tất cả`: Sự kiện đổi POI/địa giới có `version` để làm mới cache/chỉ mục bị ảnh hưởng, giữ lịch sử/booking cũ.
2. **Ranh giới code ([modules.py](../../apps/api/app/modules.py))**:
   - Mọi service/route mới thuộc domain `catalog` (`M1`) chỉ được phụ thuộc vào `core` (`M0`), không import ngược vào `routing` (`M2`), `chat` (`M3`), `geoviz` (`M4`), `planner` (`M5`).
3. **Chế độ không gian Dual-Backend**:
   - PostgreSQL/PostGIS: dùng hàm hình học SQL chuẩn (`ST_Covers`, `ST_Intersects`, `ST_DWithin`, GiST index).
   - SQLite (unit/integration test local): dùng `h3` + `shapely` với ngữ nghĩa hình học tương đương để bảo đảm kiểm thử chạy nhanh và chính xác kể cả khi không bật Docker.

---

## 5. Nhật ký thực hiện, kiểm thử & kiến thức từng cụm

> *Mục này sẽ được cập nhật ngay sau khi hoàn thành và nghiệm thu từng cụm.*

### Cụm 1 (`M1-33`, `M1-34`, `M1-35`, `M1-37`)
- **Trạng thái:** `Đạt` (trên nhánh `feature/m1-admin`)
- **File tạo/sửa:**
  - [requirements.txt](../../apps/api/requirements.txt) (`h3>=4.0,<5.0`, `shapely>=2.0,<3.0`)
  - [admin_geo_entities.py](../../apps/api/app/models/admin_geo_entities.py), [entities.py](../../apps/api/app/models/entities.py), [env.py](../../apps/api/migrations/env.py)
  - [0033_m1_admin_h3_foundation.py](../../apps/api/migrations/versions/0033_m1_admin_h3_foundation.py)
  - [h3_service.py](../../apps/api/app/services/catalog/h3_service.py), [admin_boundary_service.py](../../apps/api/app/services/catalog/admin_boundary_service.py), [pilot_boundaries_fixture.py](../../apps/api/app/services/catalog/pilot_boundaries_fixture.py)
  - [catalog_admin.py](../../apps/api/app/schemas/catalog_admin.py), [places_admin_boundaries.py](../../apps/api/app/api/routes/places_admin_boundaries.py), [router.py](../../apps/api/app/api/router.py)
  - [test_m1_c1_admin_h3_foundation.py](../../apps/api/tests/test_m1_c1_admin_h3_foundation.py)
- **Kết quả kiểm thử:**
  - `pytest -p no:cacheprovider -v tests/test_m1_c1_admin_h3_foundation.py tests/test_module_boundaries.py tests/test_frame_schema.py tests/test_place_import_staging.py` → **15 passed** (bao gồm upgrade/downgrade Alembic `0033`, biên dịch PostGIS `GEOMETRY(MULTIPOLYGON,4326)`, RBAC, module boundaries).
  - `ruff check` toàn bộ file Cụm 1 → **All checks passed**.
- **Kiến thức tóm tắt:**
  1. **Mã hành chính dạng chuỗi & mô hình 2 cấp có lịch sử (`M1-33`):** Mã đơn vị (`"079"`, `"07901"`) bắt buộc lưu dạng text (`VARCHAR`) vì kiểu số làm mất số `0` đầu. Bản đồ hiện hành nối thẳng `ward → province` (`parent_id` trỏ tới tỉnh/thành) không ép `district`; còn dữ liệu 3 cấp cũ đánh dấu `is_historical=True` để vẫn truy ngược báo cáo cũ.
  2. **Không tự sửa âm thầm polygon lỗi (`M1-34`):** Các hàm auto-fix như `buffer(0)` hay `ST_MakeValid()` có thể cắt mất phần diện tích thật hoặc đảo đỉnh sai ý nghĩa pháp lý ranh giới. Do đó polygon tự cắt (`self_intersection`), sai CRS, chồng lấn (`overlap` có diện tích > ε, phân biệt với 2 phường giáp ranh chung cạnh có diện tích giao = 0), hoặc kẽ hở (`gap` — lỗ mới sinh ra trong `unary_union` các phường) đều bị giữ nguyên `geom=None` và đẩy vào `boundary_validation_issues` chờ người duyệt.
  3. **Sáp nhập N–N & Snapshot theo version (`M1-35`):** Khi 1 phường tách thành 2 hoặc nhiều phường gộp thành 1, khóa chính `POI.id` (cũng như `booking`, `experience`) **không bao giờ đổi**. Ta tách thông tin địa giới theo thời gian sang bảng `poi_admin_snapshots(poi_id, boundary_version)` và bảng nối nhiều–nhiều `administrative_unit_history`; nếu chia tách làm 1 điểm rơi đúng ranh giới mới thì đánh dấu `ambiguous` chứ không đoán.
  4. **Tại sao phải phân biệt "ô tính trực tiếp" và "cha logic" trong H3 (`M1-37`):** Lưới H3 chia 1 lục giác cha thành 7 lục giác con có góc xoay (~19.1°), nên cạnh lục giác R8 không trùng khít cạnh của 7 ô R9 con. Một điểm sát mép ô R9 có thể có `latlng_to_cell(lat, lon, 8) != cell_to_parent(latlng_to_cell(lat, lon, 9), 8)`. Vì vậy để tổng thống kê ở R8 luôn bằng đúng tổng các ô R9 con (không đếm đôi, không trôi số), mọi phép roll-up từ R9 lên R8/R7 bắt buộc dùng **cha logic (`cell_to_parent(h3_r9, res)`)** và khử trùng theo `POI.id`.

### Cụm 2 (`M1-36`, `M1-38`, `M1-39`, `M1-40`)
- **Trạng thái:** `Đạt` (trên nhánh `feature/m1-admin`)
- **File tạo/sửa:**
  - [admin_geo_entities.py](../../apps/api/app/models/admin_geo_entities.py), [0034_m1_h3_lookup_and_rebuild.py](../../apps/api/migrations/versions/0034_m1_h3_lookup_and_rebuild.py)
  - [h3_lookup_service.py](../../apps/api/app/services/catalog/h3_lookup_service.py), [spatial_join_service.py](../../apps/api/app/services/catalog/spatial_join_service.py), [index_rebuild_service.py](../../apps/api/app/services/catalog/index_rebuild_service.py)
  - [catalog_admin.py](../../apps/api/app/schemas/catalog_admin.py), [places_admin_boundaries.py](../../apps/api/app/api/routes/places_admin_boundaries.py), [places_admin.py](../../apps/api/app/api/routes/places_admin.py)
  - [test_m1_c2_lookup_and_spatial_join.py](../../apps/api/tests/test_m1_c2_lookup_and_spatial_join.py)
- **Kết quả kiểm thử:**
  - `pytest -p no:cacheprovider -v tests/test_m1_c2_lookup_and_spatial_join.py tests/test_m1_c1_admin_h3_foundation.py tests/test_module_boundaries.py tests/test_frame_schema.py tests/test_place_import_staging.py` → **20 passed** (`ST_Covers` SQL compile, trong/ngoài/đúng biên/sát biên/lỗ/chồng lấn + review duyệt, ô H3 cắt 2 phường không dùng tâm ô, phủ core/border/lỗ không sót mép biên, rebuild idempotent + rollback + hook `/api/admin/places`, migration `0034` upgrade/downgrade).
  - `pytest -p no:cacheprovider -q tests/test_portal_platform.py tests/test_place_reviews.py tests/test_baseline_e2e_regression.py` → **28 passed** (không phá vỡ luồng `/api/admin/places` hiện có).
  - `ruff check` toàn bộ file Cụm 1 & Cụm 2 → **All checks passed**.
- **Kiến thức tóm tắt:**
  1. **`ST_Covers` vs `ST_Contains` & xử lý điểm mơ hồ (`M1-36`):** `ST_Contains(A, B)` trả về `False` nếu điểm `B` nằm ngay trên đường biên của polygon `A`, trong khi `ST_Covers(A, B)` trả về `True` cho cả phần lõi lẫn đường biên. Nhưng nếu `B` nằm trên ranh giới chung giữa Phường Tây và Phường Đông, cả hai polygon đều `ST_Covers` trả về `True` (hoặc khoảng cách tới ranh giới $\le 2\text{ m}$). Hệ thống **không bao giờ chọn đại 1 phường**, mà gán `ambiguous`, lưu danh sách ứng viên và đẩy về hàng đợi để Admin duyệt thủ công.
  2. **Vì sao không dùng tâm ô H3 làm địa giới của POI (`M1-38`):** Một ô H3 R9 có đường kính ~350 m nên rất hay nằm vắt ngang đường ranh giữa 2 phường. Nếu chỉ kiểm tra tâm ô rơi vào phường nào rồi gán cả ô cho phường đó, mọi POI nằm ở phần rìa thuộc phường bên kia sẽ bị gắn sai hộ khẩu. Bảng `admin_h3_lookup` lưu quan hệ **nhiều–nhiều** `(cell, res, unit_id, boundary_version, intersection_type, overlap_ratio)` để biết một ô biên cắt bao nhiêu đơn vị, còn việc gán địa bàn cho từng POI luôn dựa trên tọa độ thật của POI qua `ST_Covers`.
  3. **Bẫy mất mép biên của `polygon_to_cells` & phân loại `core`/`border` (`M1-39`):** Hàm chuẩn `h3.h3shape_to_cells` của thư viện H3 chỉ lấy các ô có **tâm lục giác** nằm trong polygon, nên các dải rìa hẹp (nơi phần giao $< 50\%$ ô và tâm ô nằm ngoài) sẽ bị bỏ sót hoàn toàn. Để khắc phục, thuật toán rải điểm dày dọc toàn bộ đường biên ngoài lẫn lỗ thủng + mở rộng 1 vòng `gridDisk(1)` rồi kiểm tra hình học thật: ô nằm trọn bên trong (`covers(cell)`) là **`core`**, ô cắt biên hoặc cắt lỗ thủng là **`border`**, ô nằm hẳn ngoài hay lọt giữa lỗ thủng là **`outside`**.
  4. **Rebuild Idempotent, cô lập version & Rollback (`M1-40`):** Chạy rebuild chỉ xóa/tính lại `admin_h3_lookup` của đúng `(boundary_version, res)` mục tiêu trong một savepoint giao dịch, tuyệt đối không làm lẫn dữ liệu hai phiên bản. Mỗi lần cập nhật bản đồ mới có thể tính trước ở chế độ `activate_version=False`, kiểm tra xong mới kích hoạt; và nếu phát hiện sai sót sau khi phát hành, có thể `rollback` nguyên trạng về snapshot của phiên bản trước mà không mất lịch sử.

### Cụm 3 (`M1-41`, `M1-42`, `M1-43`, `M1-48`)
- **Trạng thái:** `Đạt` (trên nhánh `feature/m1-admin`)
- **File tạo/sửa:**
  - [catalog_hybrid.py](../../apps/api/app/schemas/catalog_hybrid.py)
  - [hybrid_query_service.py](../../apps/api/app/services/catalog/hybrid_query_service.py)
  - [catalog.py](../../apps/api/app/api/routes/catalog.py)
  - [test_m1_c3_hybrid_queries.py](../../apps/api/tests/test_m1_c3_hybrid_queries.py)
- **Kết quả kiểm thử:**
  - `pytest -p no:cacheprovider -v tests/test_m1_c3_hybrid_queries.py tests/test_sourced_catalog.py tests/test_module_boundaries.py` → **9 passed**.
  - `pytest -p no:cacheprovider -q tests/test_m1_c1_admin_h3_foundation.py tests/test_m1_c2_lookup_and_spatial_join.py tests/test_m1_c3_hybrid_queries.py tests/test_module_boundaries.py tests/test_sourced_catalog.py` → **20 passed** (100% recall/precision so với ground truth trên 4 phường pilot, ô mép biên, lỗ thủng polygon, fallback R8, bán kính xuyên phường, hành lang corridor giữ mandatory POI, phân trang + `catalog_version`).
  - `ruff check` trên các file Cụm 3 → **All checks passed**.
- **Kiến thức tóm tắt:**
  1. **Chiến lược *Filter-and-Refine* trong truy vấn 2 tầng (`M1-41`):**
     - **Tầng 1 (Filter thô — cực nhanh):** dùng chỉ mục B-tree trên `h3_r9` kết hợp `admin_h3_lookup` để loại bỏ ngay >90% POI nằm ngoài địa bàn mà chưa cần chạy phép tính đa giác tốn CPU.
     - **Tầng 2 (Refine chính xác):** những POI lọt vào **ô `core` thuần** được nhận ngay theo nhãn phiên bản; chỉ những POI nằm ở **ô `border`** (cắt ranh giới hoặc lỗ thủng) mới phải kiểm tra hình học chính xác (`ST_Covers` / Shapely `covers`). Nếu lookup chưa sẵn sàng cho phiên bản hoặc độ phân giải đang hỏi, hệ thống tự động chuyển sang `spatial_fallback` để không bao giờ trả thiếu dữ liệu.
  2. **Bán kính xuyên địa giới với `gridDisk(k)` + `ST_DWithin` (`M1-42`):**
     - Khi tìm "quanh đây $500\text{ m}$", người dùng đứng sát ranh phường A vẫn cần thấy quán cách đó $100\text{ m}$ ở phường B, nên không được khóa lọc theo `admin_unit_id`.
     - Để đảm bảo không sót điểm nằm ở góc lục giác xa tâm, số vòng $k$ tính theo bước tối thiểu $\text{step} = 1.5 \times \text{cạnh ô} \times 0.85$ cộng dư $+1$ vòng (và tự hạ res sang R8/R7 nếu bán kính quá lớn), sau đó xác nhận khoảng cách thực bằng mét (`ST_DWithin` trên `geography` / geodesic) để đạt Recall = 100%.
  3. **Lọc dọc hành lang (`corridor`) từ polyline M2 (`M1-43`):**
     - Tuyến đường (polyline) thường cắt qua nhiều phường. Ta tạo vùng đệm `line.buffer()` với biên an toàn, phủ tập ô H3 lên vùng đệm để lọc ứng viên nhanh, rồi đo khoảng cách ngắn nhất từ từng POI tới đoạn thẳng tuyến đường (`nearest_points`) theo mét. Những `mandatory_poi_ids` (điểm khóa của người dùng) luôn được giữ lại dù nằm ngoài `buffer_m`, còn độ tiếp cận đường bộ thực sẽ do M2 kiểm chứng ở bước định tuyến.
  4. **Thiết kế API Catalog lai tương thích ngược (`M1-48`):**
     - Giữ nguyên cấu trúc mảng của `GET /api/pois` cho khách hàng cũ, đồng thời cung cấp `GET /api/pois/hybrid` và `POST /api/pois/corridor` trả đầy đủ phân trang, `catalog_version`, `boundary_version`, thông tin `source`/`evidence` và `quality` dùng chung một `POI.id` xuyên suốt M1–M5.

### Cụm 4 (`M1-44`, `M1-45`, `M1-46`, `M1-47`)
- **Trạng thái:** `Đạt`
- **Thành phần đã triển khai:**
  - Migration [0035_m1_duplicates_and_indexes.py](../../apps/api/migrations/versions/0035_m1_duplicates_and_indexes.py) (`alembic heads` → `0035_m1_duplicates_and_indexes`) bổ sung composite indexes `ix_pois_h3_r9_status` và `ix_pois_boundary_unit_status` trên `pois`, cùng bảng `poi_duplicate_candidates` và `poi_redirects`.
  - ORM [admin_geo_entities.py](../../apps/api/app/models/admin_geo_entities.py) (`POIDuplicateCandidate`, `POIRedirect`), [entities.py](../../apps/api/app/models/entities.py) (`POI.__table_args__`) và schema [catalog_dedup.py](../../apps/api/app/schemas/catalog_dedup.py), [common.py](../../apps/api/app/schemas/common.py) (`POIDetailRead.redirected_from_poi_id`).
  - Logic chống trùng [dedup_service.py](../../apps/api/app/services/catalog/dedup_service.py): blocking xuyên địa giới qua H3 `R9` + `gridDisk(k)`, `score_poi_pair` đa tín hiệu (tên/alias, category tương thích, địa chỉ chuẩn hóa, khoảng cách mét, source ID, tách `same_building` vs `different_branch`), `evaluate_labeled_pairs` (Precision/Recall/F1 + confusion matrix), hàng đợi kiểm duyệt & `merge_duplicate_pois_safe` giữ booking/itinerary/evidence + `resolve_poi_redirect`.
  - Chiến lược chỉ mục [index_strategy_service.py](../../apps/api/app/services/catalog/index_strategy_service.py): `inspect_index_strategy` đo `EXPLAIN QUERY PLAN` / `EXPLAIN (ANALYZE, FORMAT JSON)` cho B-tree H3, composite boundary và JOIN `admin_h3_lookup`, đối chiếu SQL PostGIS GiST (`ST_Covers`, `ST_DWithin`), đo H3 cell skew và ghi nhận chưa partition vật lý theo H3.
  - Endpoints trên [admin.py](../../apps/api/app/api/routes/admin.py) (`/api/admin/duplicates/pois*`), [places_admin_boundaries.py](../../apps/api/app/api/routes/places_admin_boundaries.py) (`GET /api/admin/boundaries/index-strategy`) và redirect công khai trên `GET /api/pois/{poi_id}` ([catalog.py](../../apps/api/app/api/routes/catalog.py)).
- **Kiểm thử chức năng đã pass:**
  - `pytest -p no:cacheprovider -v tests/test_m1_c4_dedup_and_indexes.py tests/test_m1_c1_admin_h3_foundation.py tests/test_m1_c2_lookup_and_spatial_join.py tests/test_m1_c3_hybrid_queries.py tests/test_bookings.py tests/test_module_boundaries.py tests/test_sourced_catalog.py` → **34 passed**.
  - `pytest -p no:cacheprovider -v tests/test_portal_platform.py tests/test_place_reviews.py tests/test_baseline_e2e_regression.py` → **28 passed**.
  - `ruff check app/ tests/` → **All checks passed!**
- **Kiến thức cần nắm sau Cụm 4:**
  1. **Spatial Blocking xuyên địa giới (`M1-44`):** So khớp mọi cặp POI toàn thành phố tốn $O(N^2)$; nếu chỉ gom nhóm theo `admin_unit_id` lại bỏ sót các địa điểm trùng nằm sát ranh phường. Dùng H3 `R9` + `gridDisk(k)` làm khóa gom cụm (blocking) giúp chỉ so các cặp gần nhau thực sự theo tọa độ, không phụ thuộc ranh giới hành chính.
  2. **Chấm điểm đa tín hiệu & bẫy "âm tính giả / dương tính giả" (`M1-45`):**
     - Một cặp trùng thực sự có thể khác tên Việt/Anh (`Nhà thờ Đức Bà` vs `Notre-Dame`) → cần quét cả `aliases` và `osm_id`/`google_place_id`.
     - Ngược lại, trong trung tâm thương mại (ví dụ `Uniqlo Saigon Centre Tầng 1` và `Starbucks Saigon Centre Tầng B1`), hai quán cách nhau $< 10\text{ m}$ và trùng tên tòa nhà nên dễ bị nhầm là trùng: phải đối chiếu **token thương hiệu cốt lõi** (bỏ phần tên tòa nhà/tầng), tầng (`Tầng 1` vs `Tầng B1`) và độ tương thích nhóm ngành hàng (`category`) để tách thành `same_building`; tương tự các quán cùng chuỗi nhưng khác số chi nhánh/tên đường (`Chi nhánh 1` vs `Chi nhánh 2`) là `different_branch`.
     - Tuyệt đối **không tự động gộp (auto-merge)** cặp mờ mà đẩy vào `poi_duplicate_candidates` với benchmark `Precision`/`Recall`/`F1`.
  3. **Hợp nhất an toàn & Redirect ID (`M1-46`):** Không bao giờ `DELETE` cứng `POI` bị trùng nếu đã có `experiences`, `bookings`, `itinerary_stops`, `evidence` hay người dùng lưu link cũ. Hệ thống chuyển liên kết (`relink`) an toàn (tránh đụng unique key `reviews`/`external_ratings`), ẩn POI cũ (`hidden`), ghi dấu vết `AuditLog` + `POIRedirect`, nhờ đó `GET /api/pois/{old_id}` tự phân giải về `kept_poi_id` kèm `redirected_from_poi_id` và booking của khách vẫn giữ nguyên.
  4. **Chiến lược Chỉ mục & Không lạm dụng Partition (`M1-47`):** Kết hợp B-tree ghép (`(h3_r9, verification_status)`, `(boundary_version, admin_unit_id, verification_status)`), `admin_h3_lookup` và chỉ mục hình học PostGIS `GiST`; kiểm chứng bằng `EXPLAIN` và đo độ lệch mật độ giữa các ô trung tâm vs ngoại thành (cell skew). Tránh phát biểu sai "JOIN H3 là $O(1)$" hay vội vàng partition vật lý bảng `pois` theo ô H3 khi quy mô chưa cần thiết.

### Cụm 5 (`M1-49`, `M1-50`, `M1-51`, `M1-52`)
- **Trạng thái:** `Đạt`
- **Thành phần đã triển khai:**
  - Migration [0036_m1_mapops_tasks_and_staging.py](../../apps/api/migrations/versions/0036_m1_mapops_tasks_and_staging.py) (`alembic heads` → `0036_m1_mapops_tasks_and_staging`) + ORM [admin_geo_entities.py](../../apps/api/app/models/admin_geo_entities.py) (`MapWorkPackage`, `MapWorkPackageScopeLock`, `MapWorkPackageEvent`, `MapStagingRow`) + schema [catalog_admin.py](../../apps/api/app/schemas/catalog_admin.py).
  - Backend [mapops_service.py](../../apps/api/app/services/catalog/mapops_service.py) và API trên [places_admin_boundaries.py](../../apps/api/app/api/routes/places_admin_boundaries.py): `units/tree`, `preview-impact`, `manifests/{version}/publish`, `pilot/load`, `h3/overlay`, `h3/cells/{cell}`, `work-packages*` (create/reassign/dispute/complete) và `staging*` (import CSV/GeoJSON, review từng dòng).
  - Portal UI [adminMapOps.ts](../../apps/portal/src/lib/adminMapOps.ts), [AdminBoundariesPage.tsx](../../apps/portal/src/pages/admin/AdminBoundariesPage.tsx), [AdminMapTasksPage.tsx](../../apps/portal/src/pages/admin/AdminMapTasksPage.tsx), định tuyến trong [App.tsx](../../apps/portal/src/App.tsx) và menu [AdminLayout.tsx](../../apps/portal/src/pages/admin/AdminLayout.tsx).
- **Kiểm thử chức năng đã pass:**
  - `pytest -p no:cacheprovider -v tests/test_m1_c5_mapops_tasks_and_staging.py tests/test_m1_c4_dedup_and_indexes.py tests/test_m1_c1_admin_h3_foundation.py tests/test_m1_c2_lookup_and_spatial_join.py tests/test_m1_c3_hybrid_queries.py tests/test_module_boundaries.py tests/test_portal_platform.py tests/test_place_import_staging.py` → **40 passed** (gồm RBAC, preview/publish, overlay & thanh tra ô biên, khóa trùng phạm vi gói việc, tranh chấp/tái giao, import CSV/GeoJSON lặp không trùng, lỗi từng dòng, diff trước/sau, nghiệm thu gói và Alembic `0036`).
  - `pytest -p no:cacheprovider -v tests/test_bookings.py tests/test_sourced_catalog.py tests/test_baseline_e2e_regression.py` → **15 passed**.
  - `ruff check app/ tests/` → **All checks passed!**
  - `apps/portal`: `npm run lint` (`tsc -b --pretty`) & `npm run build` (`vite build`) → **built cleanly (0 errors)**.
- **Kiến thức cần nắm sau Cụm 5:**
  1. **Quản trị danh mục & Preview trước Publish (`M1-49`):** Khi thay đổi ranh giới hành chính (hoặc chuyển 3 cấp sang 2 cấp), quản trị viên phải chạy `preview-impact` ở chế độ chỉ đọc để biết trước bao nhiêu POI bị đổi phường/rơi vào vùng mơ hồ, đồng thời hệ thống khóa nút `publish` nếu còn lỗi hình học (`OPEN_BOUNDARY_ISSUES`) để bảo vệ dữ liệu đang chạy.
  2. **Đồng bộ Zoom ↔ H3 Resolution & thanh tra Ô biên (`M1-50`):** Khi zoom bản đồ từ toàn cảnh đến chi tiết, cấp H3 chuyển dần từ `R7` → `R11`. Ô `border` được tô phân biệt với ô `core` và panel thanh tra hiển thị đồng thời **nhiều địa bàn giao ô** lẫn **địa bàn thật theo tọa độ từng POI**, tránh ngộ nhận tâm ô H3 là vị trí thật của POI.
  3. **Khóa phạm vi không gian khi giao gói việc (`M1-51`):** Một gói `cell_cluster` khóa trọn cả ô (`unit_scope='*'`) nên không thể giao thêm cho nhóm khác cùng lúc; ngược lại ở ô biên, hai nhóm có thể nhận hai phần `cell_unit_intersection` khác phường trên cùng một ô H3 nhờ `UniqueConstraint(boundary_version, cell, unit_scope)`. Khi có tranh chấp ranh giới, gói bị khóa nghiệm thu (`disputed`) và mọi bước tái giao/xử lý đều lưu vào `map_work_package_events`.
  4. **Staging gắn gói việc & Nghiệm thu an toàn (`M1-52`):** File CSV/GeoJSON thực địa không bao giờ ghi đè thẳng vào POI đang công bố: mọi cột nguồn giữ nguyên trong `raw_payload`, dòng trùng (theo `external_key` + `content_sha256`) bị bỏ qua khi import lại, dòng sai tọa độ báo lỗi riêng từng dòng, và người duyệt nhìn rõ **diff Trước/Sau** từng trường. Chỉ khi nghiệm thu gói, bản ghi đã duyệt mới được đưa vào `pois` ở trạng thái `pending` kèm `Evidence` và mở khóa phạm vi cho đợt khảo sát sau.

### Cụm 6 (`M1-53`, `M1-54`, `M1-55`, `M1-56`)
- **Trạng thái:** `Đạt`
- **Thành phần đã triển khai:**
  - Migration [0037_m1_quality_coverage_kpi.py](../../apps/api/migrations/versions/0037_m1_quality_coverage_kpi.py) và 6 bảng trong [admin_geo_entities.py](../../apps/api/app/models/admin_geo_entities.py): `poi_quality_snapshots`, `h3_cell_eligibility_overrides`, `kpi_periods`, `kpi_leaderboard_entries`, `kpi_reward_claims`, `kpi_adjustment_logs`.
  - Nghiệp vụ tại [quality_kpi_service.py](../../apps/api/app/services/catalog/quality_kpi_service.py), schema [catalog_admin.py](../../apps/api/app/schemas/catalog_admin.py), API trong [places_admin_boundaries.py](../../apps/api/app/api/routes/places_admin_boundaries.py) (`/quality/pois`, `/coverage`, `/coverage/eligibility`, `/kpi/periods`, `/dashboard`, `/reports/export.csv`).
  - Portal UI [AdminQualityDashboardPage.tsx](../../apps/portal/src/pages/admin/AdminQualityDashboardPage.tsx) + helper [adminMapOps.ts](../../apps/portal/src/lib/adminMapOps.ts) gắn vào route `/admin/quality-kpi`.
- **Kiểm thử chức năng đã pass:**
  - [test_m1_c6_quality_coverage_kpi.py](../../apps/api/tests/test_m1_c6_quality_coverage_kpi.py) (**5 passed**): kiểm tra công thức `poi-q-v1`, chặn `counted_as_verified` khi thiếu trường/chứng cứ, loại trừ mẫu số độ phủ H3 và gộp không cộng đôi, sổ cái `kpi_reward_claims` chống thưởng lặp, audit adjustment, export CSV UTF-8 BOM + RBAC, và upgrade/downgrade Alembic `0037`.
- **Kiến thức cần nắm sau Cụm 6:**
  1. **Tách `eligible_for_verified` khỏi `counted_as_verified` (`M1-53`):** Điểm số cao không được phép biến một POI thiếu trường bắt buộc (như tọa độ/địa chỉ/chứng cứ hợp lệ) thành "đã xác thực để tính độ phủ".
  2. **Mẫu số độ phủ H3 sạch & Roll-up theo tập hợp (`M1-54`):** Những ô toàn mặt nước/ngoài vùng khảo sát cần bảng `h3_cell_eligibility_overrides` để loại khỏi mẫu số; khi tổng hợp từ Phường lên Quận/Toàn hệ thống phải hợp tập ô phân biệt (`set union`), tuyệt đối không cộng số học khiến ô `border` bị đếm hai lần.
  3. **Chống thưởng lặp bằng Ràng buộc CSDL (`M1-55`):** Tạo bảng sổ cái `kpi_reward_claims` với `UniqueConstraint("claim_type", "entity_key")` đảm bảo mỗi POI hoặc ô H3 R9 mới chỉ được ghi công KPI đúng một lần xuyên suốt các kỳ đo.

### Cụm 7 (`M1-57` → `M1-64`)
- **Trạng thái:** `Đạt`
- **Thành phần đã triển khai:**
  - Tách helper đọc phiên bản an toàn theo ranh giới module tại [catalog_sync.py](../../apps/api/app/core/catalog_sync.py) và xử lý invalidation/đánh dấu lịch trình cũ tại [version_sync_service.py](../../apps/api/app/services/catalog/version_sync_service.py).
  - Gắn hook khi rebuild/rollback ([index_rebuild_service.py](../../apps/api/app/services/catalog/index_rebuild_service.py)), sửa POI ([places_admin.py](../../apps/api/app/api/routes/places_admin.py)), merge trùng ([dedup_service.py](../../apps/api/app/services/catalog/dedup_service.py)); đọc đồng bộ tại M2 ([routing.py](../../apps/api/app/api/routes/routing.py)), M3 ([chat.py](../../apps/api/app/api/routes/chat.py)), M4 ([journey_service.py](../../apps/api/app/services/journey_service.py)), M5 ([planner_service.py](../../apps/api/app/services/planner_service.py), [planner.py](../../apps/api/app/schemas/planner.py)).
  - Bộ test xác minh & đối kháng [test_m1_c7_verification_and_integration.py](../../apps/api/tests/test_m1_c7_verification_and_integration.py); bổ sung case `zoom=10.0` (`R7`) cho overlay trong [test_m1_c5_mapops_tasks_and_staging.py](../../apps/api/tests/test_m1_c5_mapops_tasks_and_staging.py); cập nhật danh sách public catalog routes đã rà soát trong [test_rbac.py](../../apps/api/tests/test_rbac.py).
  - Script benchmark & thực nghiệm ablation [benchmark_m1_hybrid.py](../../apps/api/scripts/benchmark_m1_hybrid.py) sinh ra [benchmark_report.md](./benchmarks/benchmark_report.md) và [benchmark_results.json](./benchmarks/benchmark_results.json).
  - Đồng bộ snapshot `docs/openapi.json` (**339** paths) và biên soạn tài liệu kiến trúc/bàn giao [HANDOVER_AND_ARCHITECTURE.md](./HANDOVER_AND_ARCHITECTURE.md); tích hợp sạch `origin/main` (`0032_geo_catalog_boundaries` + `PR #38`/`#39`) và nâng chuỗi migration lên `0033` → `0038_m1_quality_coverage_kpi`.
- **Kiểm thử chức năng & Build đã pass sau hợp nhất `origin/main`:**
  - `alembic heads` → `0038_m1_quality_coverage_kpi (head)`.
  - `ruff check app/ tests/ scripts/benchmark_m1_hybrid.py` → **All checks passed!**; `ruff format --check` trên 26 file `M0_PY_FILES` → **26 files already formatted**.
  - Toàn bộ regression suite API (`pytest -p no:cacheprovider -q --tb=short`, gồm M1 Cụm 1–7, `test_geo_catalog`, M2–M5 Routing/Valhalla/Planner, Portal, Contracts, RBAC, Release Acceptance) → **978 passed, 4 skipped, 1 failed** (test duy nhất failed là `test_database_foundation.py::test_alembic_single_head_and_migration_on_db_copy` tại bước copy file `local_explorer.sqlite3` untracked ở máy local do file dev SQLite này chưa có bảng `alembic_version`; `test_upgrade_empty_sqlite_to_current_schema` pass).
  - Frontend & Shared Contracts: `packages/shared` (`tsc --noEmit`, `test-client.mjs` 2/2, `test-store-mocks.mjs` 2/2, `test-module-contracts.mjs` 6/6) → **passed**; `apps/portal` (`npm run lint && npm run build`) → **built cleanly in 10.21s**; `apps/web` (`npm run lint`, `npm run test` **30/30 passed**, `npm run build`) → **built cleanly in 7.65s**.
- **Số liệu Benchmark / Ablation nổi bật (`M1-61`, `M1-62`, chạy lại sau merge):**
  - Ở quy mô 1.000 POIs (SQLite in-memory + Shapely): `hybrid_two_tier` giữ **Recall = 1.0 / Precision = 1.0** (`p50 = 132.917 ms`, `p95 = 176.663 ms`); bỏ bước lọc tinh ô biên (`h3_r9_no_refine`) làm Precision tụt còn **0.6424** (167 điểm dương tính giả xuyên ranh); lọc nhãn SQL thuần (`admin_label_only`) tụt Recall còn **0.99** khi đổi phiên bản địa giới.
  - Quét bán kính 1,5 km: H3 `R8` chỉ duyệt **37 ô** so với **169 ô** ở `R9` (**giảm 4,57x** số ô).
  - Chống trùng với 1.006 POIs: H3 Blocking giảm từ **505.515 cặp** O(N²) xuống **31.029 cặp** ứng viên (`9046.43 ms`), giữ Calibration F1 = **1.0** và Held-out F1 = **1.0**.
- **Kiến thức cần nắm sau Cụm 7:**
  1. **Kiến trúc Ranh giới Module (`M0 -> M1..M5`):** Module `routing` (M2) theo quy tắc `modules.py` chỉ được phép phụ thuộc `core`, không được import trực tiếp `catalog` (M1). Đặt hàm đọc trạng thái đồng bộ chỉ-đọc `get_catalog_sync_state` trong `app/core/catalog_sync.py` giúp cả M1 ghi lẫn M2–M5 đọc mà không phá kỷ luật kiến trúc.
  2. **Invalidation an toàn & Bảo toàn Giao dịch (`M1-63`):** Khi địa giới hoặc tọa độ POI thay đổi, hệ thống chỉ đánh dấu các `Itinerary` đang mở sang `affected` (`route_stale=true`, xóa cache `route_snapshot`) để nhắc người dùng tính lại lộ trình — **không bao giờ hủy** các `Booking` đã thanh toán/xác nhận.
  3. **Bằng chứng Thực nghiệm thay vì Dự đoán (`M1-61`, `M1-62`):** Ablation chứng minh trực tiếp rằng bước lọc tinh hình học tại **ô `border`** là bắt buộc để bảo toàn Precision (`0.6424 -> 1.0`), đồng thời chỉ rõ giới hạn giữa SQLite in-memory (< 1.000 POIs) và PostgreSQL/PostGIS thực tế.
