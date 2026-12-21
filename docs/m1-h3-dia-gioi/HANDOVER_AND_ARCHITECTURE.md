# Tài liệu Kiến trúc, Data Dictionary & Bàn giao Module M1 (Hybrid H3 – Địa giới hành chính)

> **Mã gói việc:** M1-Bổ sung (`M1-33` → `M1-64`) · **Nhánh:** `feature/m1-h3-admin` · **Alembic head:** `0037_m1_quality_coverage_kpi`  
> **Đối tượng đọc:** M0 Governance, M1 Data/MapOps, M2–M5 Engineers, QA & Reviewer nghiệm thu

---

## 1. Kiến trúc tổng thể Hybrid H3 – Địa giới hành chính

Hệ thống giải quyết bài toán phân mảnh dữ liệu không gian khi **địa giới hành chính thay đổi theo phiên bản thời gian** (ví dụ: Quận 1 lịch sử `2016.01` với Phường Bến Nghé/Đa Kao/Tân Định sang mô hình hiện hành `2025.07` Phường Sài Gòn/Tân Định/Bến Thành/Cầu Ông Lãnh) mà không làm vỡ dữ liệu lịch sử, đặt chỗ (`bookings`) hay hiệu năng truy vấn:

```mermaid
flowchart LR
    SRC["Nguồn GeoJSON / CSV / OSM"] --> VAL["Kiểm chuẩn Topology & Manifest<br/>(admin_boundary_service.py)"]
    VAL --> PUB["Publish / Rollback Versioned<br/>(BoundaryManifest)"]
    PUB --> LOOKUP["Precompute AdminH3Lookup (R8/R9)<br/>core vs border + overlap_ratio<br/>(h3_lookup_service.py)"]
    PUB --> JOIN["Spatial Join -> POIAdminSnapshot<br/>tại tọa độ thực + ambiguity review<br/>(spatial_join_service.py)"]
    LOOKUP --> QUERY["Truy vấn Hybrid Two-Tier<br/>core shortcut / border ST_Covers<br/>(hybrid_query_service.py)"]
    JOIN --> QUERY
    JOIN --> DEDUP["Chống trùng lặp H3 Blocking + Redirect<br/>same_building vs duplicate_candidate<br/>(dedup_service.py)"]
    LOOKUP --> MAPOPS["MapOps Work Package, Locks & Staging<br/>(mapops_service.py)"]
    MAPOPS --> KPI["Quality Formula (poi-q-v1),<br/>H3 Coverage & KPI Ledger (kpi-v1)<br/>(quality_kpi_service.py)"]
    PUB --> SYNC["Version Sync & Cache Invalidation<br/>(version_sync_service.py)"]
    DEDUP --> SYNC
    SYNC --> M25["M2 Routing · M3 Chat · M4 GeoViz · M5 Planner<br/>(flag route_stale=true, giữ Booking confirmed)"]
```

### Ranh giới module & phụ thuộc (`app/modules.py`)
- **M1 (`catalog`)** chỉ phụ thuộc **`core`** (`app/models/entities.py`, `app/models/admin_geo_entities.py`). Toàn bộ 12 service nằm trong `apps/api/app/services/catalog/`:
  - `admin_boundary_service.py`, `pilot_boundaries_fixture.py`, `h3_service.py`
  - `h3_lookup_service.py`, `spatial_join_service.py`, `index_rebuild_service.py`
  - `hybrid_query_service.py`, `index_strategy_service.py`, `dedup_service.py`
  - `mapops_service.py`, `quality_kpi_service.py`, `version_sync_service.py`
- **M2–M5** đọc trạng thái đồng bộ qua `get_catalog_sync_state(db)` (`routing.py`, `chat.py`, `journey_service.py`, `planner_service.py`). Khi M1 publish/rollback phiên bản địa giới, chỉnh tọa độ POI qua `/api/admin/places/{place_id}` hoặc merge POI trùng lặp, `notify_catalog_version_change(...)` tăng epoch bộ nhớ đệm và đánh dấu các `itineraries` đang mở/đã xác nhận chạm vào POI hoặc phiên bản ranh thay đổi sang `status = "affected"` + `constraints.route_stale = true` nhưng **không bao giờ hủy** `bookings` đã xác nhận.

---

## 2. Sơ đồ ERD dữ liệu mở rộng (`0033` → `0037`)

```mermaid
erDiagram
    administrative_units ||--o{ administrative_boundaries : "has polygons"
    boundary_manifests ||--o{ administrative_boundaries : "tracks version"
    administrative_units ||--o{ administrative_unit_history : "lineage old/new"
    boundary_manifests ||--o{ boundary_validation_issues : "logs QA issues"
    administrative_units ||--o{ admin_h3_lookup : "covers H3 R8/R9 cells"
    pois ||--o{ poi_admin_snapshots : "versioned admin assignment"
    administrative_units ||--o{ poi_admin_snapshots : "assigned unit"
    pois ||--o{ poi_duplicate_candidates : "poi_a / poi_b"
    pois ||--o{ poi_redirects : "merged source -> target"
    administrative_units ||--o{ map_work_packages : "unit scope"
    map_work_packages ||--o{ map_work_package_locks : "exclusive H3 locks"
    map_work_packages ||--o{ map_work_package_events : "audit trail"
    map_work_packages ||--o{ map_staging_rows : "CSV/GeoJSON staging"
    pois ||--o{ poi_quality_snapshots : "poi-q-v1 score"
    kpi_periods ||--o{ kpi_leaderboard_entries : "actor scores"
    kpi_periods ||--o{ kpi_reward_claims : "anti-double-reward"
    kpi_leaderboard_entries ||--o{ kpi_adjustment_logs : "manual deltas"
    itineraries ||--o{ itinerary_stops : "stops"
    itinerary_stops }o--|| pois : "references POI"
    itineraries ||--o{ bookings : "preserves confirmed bookings"
```

---

## 3. Data Dictionary (`migrations/versions/0033` → `0037`)

### Migration `0033_m1_admin_h3_foundation` (Cụm 1)
- Bổ sung trên `pois`: `admin_unit_id` (`VARCHAR(36)`), `boundary_version` (`VARCHAR(64)`), `admin_assignment_status` (`VARCHAR(24)`, default `'unassigned'`).
- `administrative_units`: `id`, `code`, `name`, `normalized_name`, `level`, `parent_id`, `version`, `is_historical`, `status`, `valid_from`, `valid_to`, `source_name`, `source_uri`, `metadata_json`, `created_at`, `updated_at`.
- `boundary_manifests`: `id`, `version`, `source_name`, `source_uri`, `license`, `crs`, `checksum_sha256`, `status`, `summary`, `valid_from`, `valid_to`, `published_by`, `published_at`, `created_at`.
- `administrative_boundaries`: `id`, `unit_id`, `manifest_id`, `version`, `crs`, `srid`, `geom` (`TEXT` WKT), `raw_geojson` (`JSON`), `bbox` (`JSON`), `area_sqkm`, `is_valid_geom`, `validation_status`, `source_name`, `source_uri`, `valid_from`, `valid_to`, `created_at`, `updated_at`.
- `boundary_validation_issues`: `id`, `version`, `manifest_id`, `boundary_id`, `unit_id`, `related_unit_id`, `issue_type`, `severity`, `description`, `details`, `status`, `resolved_by`, `resolved_at`, `resolution_note`, `created_at`.
- `administrative_unit_history`: `id`, `old_unit_id`, `new_unit_id`, `transition_type`, `old_version`, `new_version`, `effective_at`, `share_ratio`, `legal_ref`, `notes`, `created_at`.
- `poi_admin_snapshots`: `id`, `poi_id`, `boundary_version`, `admin_unit_id`, `admin_unit_code`, `admin_unit_name`, `parent_unit_name`, `address_snapshot`, `assignment_status`, `assignment_reason`, `candidate_units`, `reviewed_by`, `reviewed_at`, `review_note`, `is_current`, `created_at`, `updated_at`.

### Migration `0034_m1_h3_lookup_and_rebuild` (Cụm 2)
- Mở rộng `poi_admin_snapshots` thêm: `assignment_reason`, `candidate_units`, `reviewed_by`, `reviewed_at`, `review_note`.
- `admin_h3_lookup`: `id`, `cell` (`VARCHAR(15)`), `res` (`INTEGER` 8/9), `unit_id`, `boundary_version`, `intersection_type` (`'core' | 'border'`), `overlap_ratio` (`FLOAT`), `cell_geom`, `created_at`.
- `index_rebuild_jobs`: `id`, `boundary_version`, `resolutions` (`JSON`), `scope`, `status`, `lookup_rows_written`, `pois_processed`, `pois_assigned`, `pois_ambiguous`, `pois_outside`, `triggered_by`, `details`, `created_at`, `completed_at`.

### Migration `0035_m1_duplicates_and_indexes` (Cụm 4)
- `poi_duplicate_candidates`: `id`, `poi_a_id`, `poi_b_id`, `distance_m`, `score`, `classification` (`'exact_duplicate' | 'duplicate_candidate' | 'same_building' | 'distinct'`), `reasons`, `score_breakdown`, `threshold_version` (`'dedup-v1'`), `status`, `reviewed_by`, `reviewed_at`, `review_note`, `created_at`, `updated_at`.
- `poi_redirects`: `id`, `source_poi_id`, `target_poi_id`, `duplicate_candidate_id`, `reason`, `merged_by`, `relinked_counts`, `created_at`.
- Chỉ mục SQL/GiST tối ưu lọc hỗn hợp (`idx_pois_h3_r9`, `idx_pois_admin_status`, v.v.) và kiểm tra tương thích SQLite/PostgreSQL.

### Migration `0036_m1_mapops_tasks_and_staging` (Cụm 5)
- `map_work_packages`: `id`, `title`, `boundary_version`, `scope_type` (`'ward' | 'cell_cluster' | 'corridor'`), `unit_id`, `cell_ids`, `owner_team`, `owner_user_id`, `reviewer_id`, `deadline`, `status`, `dispute_note`, `reassignment_reason`, `notes`, `created_by`, `created_at`, `updated_at`, `completed_at`.
- `map_work_package_locks`: `id`, `package_id`, `boundary_version`, `cell`, `unit_scope`, `created_at` — khóa độc quyền ngăn trùng lặp giao việc cùng ô H3/địa bàn.
- `map_work_package_events`: `id`, `package_id`, `event_type`, `actor_id`, `from_owner`, `to_owner`, `note`, `details`, `created_at`.
- `map_staging_rows`: `id`, `package_id`, `import_format` (`'csv' | 'geojson'`), `source_name`, `batch_sha256`, `row_number`, `external_key`, `content_sha256`, `raw_payload` (bảo toàn 100% cột gốc), `normalized_fields`, `h3_r9`, `in_package_scope`, `matched_poi_id`, `diff_summary`, `validation_errors`, `status`, `target_poi_id`, `reviewed_by`, `reviewed_at`, `review_note`, `created_at`, `updated_at`.

### Migration `0037_m1_quality_coverage_kpi` (Cụm 6)
- `poi_quality_snapshots`: `id`, `poi_id`, `formula_version` (`'poi-q-v1'`), `boundary_version`, `total_score`, `normalized_score`, `eligible_for_verified`, `counted_as_verified`, `components`, `missing_requirements`, `computed_at`.
- `h3_cell_eligibility_overrides`: `id`, `boundary_version`, `cell`, `unit_scope`, `is_eligible`, `exclusion_reason`, `note`, `updated_by`, `created_at`, `updated_at`.
- `kpi_periods`: `id`, `period_key`, `boundary_version`, `formula_version` (`'kpi-v1'`), `new_cell_weight`, `starts_at`, `ends_at`, `status`, `closed_by`, `closed_at`, `summary`, `created_at`.
- `kpi_leaderboard_entries`: `id`, `period_id`, `actor_key`, `valid_poi_count`, `new_covered_cell_count`, `poi_points`, `cell_points`, `manual_adjustment`, `total_points`, `explanation`, `created_at`, `updated_at`.
- `kpi_reward_claims`: `id`, `claim_type` (`'poi' | 'h3_r9'`), `entity_key`, `period_id`, `boundary_version`, `actor_key`, `points_awarded`, `created_at` — UNIQUE(`claim_type`, `entity_key`) chống thưởng trùng.
- `kpi_adjustment_logs`: `id`, `period_id`, `entry_id`, `actor_id`, `delta_points`, `previous_total`, `new_total`, `reason`, `created_at`.

---

## 4. Pipeline ETL Địa giới & Quy trình Portal Admin MapOps

### 4.1. Pipeline ETL & Chuyển đổi Phiên bản Địa giới (`/admin/boundaries`)
1. **Nạp dữ liệu:** `POST /api/admin/boundaries/units/import` -> `POST /api/admin/boundaries/datasets/import` (hoặc `POST /api/admin/boundaries/pilot/load` cho dữ liệu chuẩn đối chiếu `2016.01` & `2025.07`).
2. **Xem trước tác động (`M1-49`):** `GET /api/admin/boundaries/preview-impact?version=...` trả về tổng số POI chuyển phường, số điểm mơ hồ sát ranh, phân bổ đơn vị bị ảnh hưởng trước khi kích hoạt.
3. **Publish & Rebuild (`M1-39`, `M1-49`, `M1-57`):** `POST /api/admin/boundaries/manifests/{version}/publish` hoặc `POST /api/admin/boundaries/rebuild` sinh `admin_h3_lookup` R8/R9, gán `poi_admin_snapshots` (giữ `is_current=True`), và gọi `notify_catalog_version_change(...)`.
4. **Rollback an toàn:** `POST /api/admin/boundaries/rollback` khôi phục phiên bản trước trong vài giây mà vẫn giữ toàn vẹn `bookings` đã xác nhận.
5. **Overlay H3 theo Zoom (`M1-50`):** `GET /api/admin/boundaries/h3/overlay?version=...&zoom=...` tự chọn R7 (`zoom <= 11`), R8 (`11 < zoom <= 13.5`), R9 (`zoom > 13.5`), tô tách `core` vs `border` và cho phép bấm từng ô (`/h3/cells/{cell}`) để kiểm tra tất cả đơn vị giao cắt + POI theo tọa độ thực.

### 4.2. Quy trình Gói việc & Staging MapOps (`/admin/map-tasks`)
1. Tạo gói việc theo phường / cụm H3 / hành lang (`POST /api/admin/boundaries/work-packages`) — tự động kiểm tra khóa độc quyền (`map_work_package_locks`) tránh giao trùng.
2. Hỗ trợ chuyển giao / báo tranh chấp ranh (`POST .../reassign`, `POST .../dispute`).
3. Nạp CSV hoặc GeoJSON vào Staging (`POST .../staging/import`): kiểm tra hình học, tọa độ trong phạm vi gói, trùng lặp khóa nội dung (`content_sha256`), giữ nguyên cột gốc trong `raw_payload`, tính diff so với POI hiện có.
4. Reviewer duyệt từng dòng (`POST .../staging/{row_id}/review`) -> `POST .../complete` để chốt nghiệm thu gói việc.

### 4.3. Dashboard Chất lượng, Độ phủ & KPI (`/admin/quality-kpi`)
- **Điểm chất lượng (`poi-q-v1`):** `GET /api/admin/boundaries/quality/pois` chấm 6 thành phần (tọa độ, địa chỉ, danh mục, mô tả, ảnh/giờ mở cửa, nguồn chứng cứ); thiếu trường bắt buộc hoặc nguồn bị từ chối => `counted_as_verified = false`.
- **Độ phủ H3 R9:** `GET /api/admin/boundaries/coverage?version=...` lọc được ô loại trừ mẫu số (`h3_cell_eligibility_overrides`) và gộp tập phân biệt theo cấp (`Phường -> Quận/TP -> Toàn hệ thống`) tránh cộng trùng ô biên.
- **KPI chống thưởng trùng (`kpi-v1`):** `POST /api/admin/boundaries/kpi/periods` + `POST .../adjust` + xuất báo cáo CSV UTF-8 BOM qua `GET /api/admin/boundaries/reports/export.csv`.

---

## 5. Tóm tắt Benchmark & Thực nghiệm Ablation (`M1-61`, `M1-62`)

Chi tiết số liệu đo thực tế xem tại [benchmark_report.md](file:///d:/TTrung/Project/UrbanNexaAI/docs/m1-h3-dia-gioi/benchmarks/benchmark_report.md) và JSON thô tại [benchmark_results.json](file:///d:/TTrung/Project/UrbanNexaAI/docs/m1-h3-dia-gioi/benchmarks/benchmark_results.json) (chạy bằng [benchmark_m1_hybrid.py](file:///d:/TTrung/Project/UrbanNexaAI/apps/api/scripts/benchmark_m1_hybrid.py)):

- **Ở quy mô 1.000 POIs (SQLite in-memory + Shapely):**
  - `hybrid_two_tier` đạt **Recall = `1.0`, Precision = `1.0`** (`p50 = 166.939 ms`, `p95 = 202.041 ms`).
  - `h3_r9_no_refine` (bỏ bước lọc tinh hình học ở ô biên) làm Precision tụt xuống **`0.6424`** do phát sinh **167 điểm dương tính giả** xuyên ranh giới.
  - `admin_label_only` có độ trễ SQL thấp nhất (`p50 = 1.458 ms`) nhưng Recall giảm xuống **`0.99`** khi lệch nhãn/phiên bản địa giới.
- **Đa cấp H3 bán kính 1,5 km:** H3 `R8` chỉ cần quét **37 ô** so với **169 ô** ở `R9` (giảm **4,57 lần** số ô ứng viên).
- **Chống trùng H3 Blocking vs O(N²):** Với 1.006 POIs, đối sánh toàn cục cần **505.515 cặp**; H3 Blocking cắt còn **31.029 cặp ứng viên**, đạt **Calibration F1 = `1.0`**, **Held-out Test F1 = `1.0`**.

---

## 6. Đối chiếu Hợp đồng M0–M5 & Ghi nhận Phối hợp Liên module (`M1-64`)

- **OpenAPI Snapshot (`docs/openapi.json`):** Đã đồng bộ lên **287 paths**. Bộ kiểm thử [test_api_contract.py](file:///d:/TTrung/Project/UrbanNexaAI/apps/api/tests/test_api_contract.py) và [test_cross_module_contracts.py](file:///d:/TTrung/Project/UrbanNexaAI/apps/api/tests/test_cross_module_contracts.py) **đạt 10/10**.
- **Ghi nhận phụ thuộc baseline M0 (`0031_m0_frame_schema` vs `0037_m1_quality_coverage_kpi`):**
  - Trong repository, các file baseline của M0 ([test_database_foundation.py](file:///d:/TTrung/Project/UrbanNexaAI/apps/api/tests/test_database_foundation.py#L156), [run_release_acceptance.py](file:///d:/TTrung/Project/UrbanNexaAI/apps/api/scripts/run_release_acceptance.py), [module_contracts.json](file:///d:/TTrung/Project/UrbanNexaAI/docs/contracts/module_contracts.json#L3)) vẫn đang gắn cứng chuỗi revision `0031_m0_frame_schema` (đã lệch ngay từ migration `0032_m1_source_evidence` trước đó).
  - Nhánh `feature/m1-h3-admin` **không tự ý sửa các file M0 thuộc `M0_PY_FILES`**, đồng thời bàn giao rõ để M0 Governance cập nhật `schema_head_revision` lên `0037_m1_quality_coverage_kpi` khi nghiệm thu tích hợp liên module.
