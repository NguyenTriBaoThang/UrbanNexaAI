# Kiến trúc Dữ liệu Không gian Lai H3 – Địa giới & Danh mục Địa điểm

Tài liệu đặc tả mô hình dữ liệu chuẩn hóa, quy trình nạp & kiểm định dữ liệu (ETL), chỉ mục lục giác H3 đa độ phân giải kết hợp địa giới hành chính có phiên bản, và hướng dẫn vận hành trên Portal Quản trị.

---

## 1. Sơ đồ Quan hệ Thực thể (ERD)

```mermaid
erDiagram
    ADMINISTRATIVE_UNITS ||--o{ ADMINISTRATIVE_BOUNDARIES : "has_versions"
    ADMINISTRATIVE_UNITS ||--o{ ADMINISTRATIVE_UNIT_MAPPINGS : "merges_or_splits"
    ADMINISTRATIVE_UNITS ||--o{ ADMIN_H3_LOOKUP : "intersects_cells"
    ADMINISTRATIVE_UNITS ||--o{ POIS : "contains"
    POIS ||--o{ POI_ENTRANCES : "has_gates"
    POIS ||--o{ POI_FOOTPRINT_LINKS : "shares_buildings"
    POI_FOOTPRINTS ||--o{ POI_FOOTPRINT_LINKS : "linked_to_pois"
    POIS ||--o{ POI_ALIASES : "redirects_and_aliases"
    POIS ||--o{ POI_VERSIONS : "immutable_snapshots"
    POIS ||--o{ DUPLICATE_CANDIDATES : "compared_in_queue"
    POIS ||--o{ CATALOG_OUTBOX_EVENTS : "emits_changes"
    ADMINISTRATIVE_UNITS ||--o{ MAPOPS_TASKS : "assigned_territory"
```

---

## 2. Từ điển Dữ liệu (Data Dictionary)

| Bảng dữ liệu | Mục đích & Quy tắc toàn vẹn | Các trường khóa & ràng buộc chính |
|---|---|---|
| `administrative_units` | Cây đơn vị hành chính (Tỉnh/TP, Quận lịch sử, Phường sau sắp xếp). | `code` (`VARCHAR(32)` giữ nguyên số `0` đầu như `"07901001"`), `level` (`province`/`district`/`ward`), `status` (`active`/`historical`/`merged`), `valid_from`, `valid_to`. |
| `administrative_boundaries` | Đa giác ranh giới theo phiên bản (`EPSG:4326`). | `admin_unit_id`, `boundary_version`, `geom` (`MultiPolygon`, SRID 4326 + GiST index), `validation_status` (`valid`/`quarantined_invalid`/`overlap_warning`). Đa giác lỗi tự cắt bị cách ly, không tự sửa âm thầm. |
| `administrative_unit_mappings` | Ánh xạ nhiều–nhiều lịch sử chia tách hoặc sáp nhập phường. | `old_unit_id`, `new_unit_id`, `mapping_version`, `relation_type` (`merged_into`/`split_from`/`renamed`/`unchanged`), `overlap_ratio`. |
| `admin_h3_lookup` | Bảng tra cứu không gian lai giữa ô lục giác H3 và địa giới. | `(h3_cell, resolution, admin_unit_id, boundary_version)` duy nhất; `relation_type` (`core` nằm trọn trong đa giác / `border` cắt biên hoặc chứa lỗ thủng); `eligible_for_coverage`, `exclusion_reason` (loại trừ ô sông/kênh khỏi mẫu số độ phủ). Một ô `border` có thể giao nhiều phường. |
| `pois` | Danh mục địa điểm chuẩn hóa. | `id`, `stable_key`, `aliases`, `admin_unit_id`, `ward_code`, `h3_r9`, `h3_r8`, `boundary_version`, `boundary_ambiguous`, `structured_hours`, `catalog_status` (`draft`/`pending_review`/`published`/`archived`), `published_version`, `quality_score`, `quality_version`. Bản ghi `draft` không bao giờ lộ ra API công khai. |
| `poi_entrances` | Cổng tiếp cận & điểm đón trả tách biệt với tâm đại diện POI. | `poi_id`, `access_type` (`main`/`pedestrian`/`dropoff`/`wheelchair`/`ticket_gate`), `allowed_modes`, `opening_hours`, `priority`, `wheelchair_accessible`, `deleted_at` (ẩn mềm bảo toàn lịch trình cũ). |
| `poi_footprint_links` | Liên kết nhiều–nhiều cho phép nhiều POI dùng chung một khối nhà 3D. | `(poi_id, footprint_id)` duy nhất, `relation_role`, `floor_label` (liên kết theo mã định danh tường minh, không ghép theo tên gần giống). |
| `poi_aliases` | Đối chiếu mã cũ, mã nguồn ngoài và chuyển hướng sau khi gộp trùng. | `(alias_type, alias_value)` duy nhất; `alias_type` thuộc `name_alias`, `legacy_id`, `trip_place_id`, `merged_redirect`, `source_id`. |
| `poi_versions` | Lịch sử phiên bản bất biến & hoàn tác không ghi đè. | `(poi_id, version_number)` duy nhất; tối đa 1 phiên bản `published` hoạt động cho mỗi POI; hoàn tác tạo phiên bản mới kèm lý do bắt buộc. |
| `catalog_outbox_events` | Hàng đợi phát tán sự kiện trong cùng giao dịch phát hành. | `idempotency_key` duy nhất; sự kiện `PoiPublished`, `EntranceChanged`, `SlotChanged`, `BoundaryVersionUpdated`, `PoiMerged`; cập nhật cờ `catalog_stale`/`routing_stale` cho lịch trình nháp và tuyệt đối bảo toàn booking đã xác nhận (`confirmed`). |
| `duplicate_candidates` | Hàng đợi đối chiếu trùng lặp xuyên biên giới phường. | `(poi_a_id, poi_b_id)` (`poi_a_id < poi_b_id`), `cross_border`, `classification` (`likely_duplicate`/`distinct_branch`/`same_building_distinct`/`uncertain`), `status` (`pending`/`merged`/`kept_separate`/`split`). |
| `mapops_tasks` & `mapops_kpi_snapshots` | Phân công địa bàn chống chồng lấn và đo lường KPI chống đếm trùng. | Khóa xung đột ô H3 đang mở; công thức ưu tiên từ lưu lượng ẩn danh + số lịch trình phụ thuộc + độ cũ + trường thiếu; KPI khóa theo kỳ đo. |

---

## 3. Quy ước Đa độ phân giải H3 & Truy vấn Không gian Lai

1. **Thứ tự tọa độ bắt buộc:** Mọi hàm tính chỉ mục nhận `(latitude, longitude)` và kiểm tra miền hợp lệ `[-90..90, -180..180]`; tọa độ bị đảo `(106.7, 10.7)` bị từ chối ngay ở tầng kiểm định.
2. **Phân cấp không đếm trùng:**
   - `R9` (cạnh chuẩn ~174.4 m) là cấp chỉ mục chính cho điểm POI và độ phủ phường.
   - `R8` (cạnh ~461.4 m) và `R7` dùng để tổng hợp toàn cảnh theo quan hệ cha–con phân hoạch đúng 7-về-1 (`tổng POI trên R8 == tổng POI duy nhất trên R9`).
   - `R10` và `R11` phục vụ phóng lớn chi tiết cụm cổng vào và khối công trình.
3. **Truy vấn hai pha (Two-Stage Hybrid Query):**
   - **Pha 1 (Lọc nhanh bằng H3):** Lấy tập ô `core` và `border` của đơn vị hành chính theo đúng `boundary_version`. Mọi POI thuộc ô `core` được nhận ngay không cần tính hình học.
   - **Pha 2 (Tinh lọc chính xác trên ô `border`):** Chỉ các POI nằm trong ô `border` mới kiểm tra bao hàm điểm–đa giác (`Covers`) trên ranh giới cùng phiên bản. Khi bảng tra cứu chưa được dựng, hệ thống tự động chuyển về quét hình học đầy đủ để bảo toàn `Recall = 100%`.

---

## 4. Quy trình Nạp dữ liệu (ETL) & Vận hành trên Portal Quản trị

1. **Đồng bộ địa giới & chỉ mục H3:**
   - Chạy lệnh tạo báo cáo và đồng bộ dữ liệu:
     ```powershell
     .\.venv\Scripts\python.exe scripts/export_geo_catalog_report.py
     ```
   - Hoặc trên **Portal Quản trị** → **Bản đồ H3 & Địa giới** (`/admin/geo-catalog`), bấm **Đồng bộ Địa giới & H3**.
2. **Nạp gói khảo sát vào vùng đệm (Staging):**
   - Mở tab **Giao việc & Nhập gói dữ liệu** hoặc gọi `POST /api/admin/geo-catalog/imports/staging`.
   - Bản ghi thiếu giờ mở cửa giữ trạng thái `unknown` (`missing_opening_hours`), tuyệt đối không tự bịa giờ hoạt động. Chạy nạp lại cùng một gói dữ liệu đảm bảo idempotent (không sinh bản ghi trùng).
3. **Biên tập nháp, Xem trước tác động & Phát hành Atomic:**
   - Chỉnh sửa trên tab **Biên tập & Phát hành POI** → bấm **Lưu bản nháp** → **Xem trước tác động** để kiểm tra độ lệch mét, thay đổi ô H3, chênh lệch thời gian di chuyển (ETA) và số lịch trình/booking liên quan → bấm **Phát hành chính thức** (có kiểm soát khóa lạc quan `expected_revision`, trả mã `409` nếu có sửa đồng thời) → bấm **Phát tán thay đổi** để đồng bộ sang bộ nhớ đệm định tuyến và lịch trình.
