# Báo cáo hoàn thiện Work Package M2 (32 Task) — Tìm đường, Geo Routing & ETA

**Ngày cập nhật:** 19/12/2026 · **Phạm vi:** `M2-01` → `M2-32`

Tài liệu này tổng hợp trạng thái thực tế của toàn bộ 32 task M2. Các hạng mục cần dữ liệu thực địa GPS (`M2-28`), mô hình ML phụ thuộc GPS (`M2-19`, `M2-20`) hoặc mở rộng có điều kiện P2 (`M2-22`, `M2-23`) được giữ đúng trạng thái trung thực (`PENDING` / `Conditional`) và **không tạo dữ liệu giả**.

## 1. Bảng đối chiếu 32 Task M2

| Mã | Ưu tiên | Trạng thái | Thành phần triển khai & minh chứng |
|---|---|---|---|
| M2-01 | P0 | Đạt (đã có) | `docs/baselines/M2-01-routing-baseline.md`, `tests/test_m2_01_routing_baseline.py` |
| M2-02 | P0 | Đạt (đã có) | `apps/api/app/schemas/routing.py`, `packages/shared/src/routing.ts`, `docs/contracts/m2_routing.schema.json` |
| M2-03 | P0 | Đạt (mở rộng maneuver) | `apps/api/app/adapters/routing/goong.py`, `tests/test_m2_03_goong.py` (trích xuất bước rẽ `steps`, stripping HTML & chặn lộ API key) |
| M2-04 | P0 | Đạt (mở rộng matrix/maneuver) | `deploy/valhalla/service.py`, `apps/api/app/adapters/routing/valhalla.py`, `tests/test_m2_04_valhalla.py` (giữ nguyên `pilot.osm.pbf` & `source.json`) |
| M2-05 | P0 | Đạt | `apps/api/app/services/routing_registry.py` — capability registry, circuit breaker, retry có giới hạn chỉ cho lỗi tạm thời, cấm fallback đi bộ sang ô tô/xe máy |
| M2-06 | P0 | Đạt | `apps/api/app/services/routing_entrances.py`, `POST /api/routing/entrances/select` — chọn cổng theo mode/giờ/xe lăn, gắn cờ `POI_CENTER_FALLBACK_*` khi rơi về tâm POI |
| M2-07 | P0 | Đạt | `POST /api/routing/route/detailed` — geometry, distance_m, duration_sec, maneuvers, `EndpointCheck` sai số đầu/cuối polyline |
| M2-08 | P0 | Đạt | `apps/api/app/services/routing_matrix.py`, `POST /api/routing/matrix` — ma trận có hướng bất đối xứng (`i→j ≠ j→i`), giữ thứ tự ID trục, phân biệt `unreachable` vs `unavailable` |
| M2-09 | P0 | Đạt | `apps/api/app/services/routing_cache.py` — cache key theo cổng/mode/departure bucket/provider/network_version/entrance_version, Redis + LRU fallback, đo hit/miss |
| M2-10 | P0 | Đạt | `POST /api/routing/invalidation/events` (quyền `admin:system`) — xử lý idempotent `PoiPublished`, `EntranceChanged`, `GraphVersionUpdated`, gắn cờ `routing_stale` lên `Itinerary.constraints` |
| M2-11 | P0 | Đạt | `apps/api/app/services/routing_corridor.py`, `POST /api/routing/corridor/search` — buffer mét theo polyline + H3 cover (hoặc `approx_grid_fallback` khi thiếu wheel `h3`), loại POI không tiếp cận được/đóng cửa/vượt ngân sách |
| M2-12 | P0 | Đạt | `POST /api/routing/insertion-cost` — tính `Δτ = τ(i,p)+τ(p,j)−τ(i,j)` theo giờ đi thực, tách riêng `wait_sec`, `visit_duration_sec`, `downstream_shift_sec`, kiểm tra deadline |
| M2-13 | P0 | Đạt | `POST /api/routing/position/simulate` — nội suy geodesic trên polyline, phân biệt `before_start`, `travelling`, `waiting`, `visiting`, `completed`, gắn `is_estimated=true` |
| M2-14 | P0 | Đạt | `POST /api/routing/departure-windows` — thử lưới giờ xuất phát có giới hạn, đánh giá giờ mở cửa/ngân sách/deadline, ghi rõ `is_guarantee=false` |
| M2-15 | P0 | Đạt | `POST /api/routing/replan/gps-delay` — bắt buộc `consent_granted=true` cho nguồn `gps` (403 nếu từ chối), giữ nguyên `completed_stop_ids`, tính `delay_sec` & payload bàn giao M5 |
| M2-16 | P0 | Đạt | `apps/web/src/pages/DirectionsPage.tsx` (`/directions`, `/routing`), `apps/web/src/components/trip/directions.ts`, menu **Thêm → Chỉ đường (M2)**, liên kết sang `/planner`, chỉ hiển thị dữ liệu backend |
| M2-17 | P0 | Đạt (chờ dữ liệu) | `data/gps_eval/manifest.json`, `GET /api/routing/gps-dataset/manifest`, `POST/DELETE /api/routing/gps-dataset/records`, băm `trip_hash`, `consent_granted`, tự hết hạn `retention_days=30` |
| M2-18 | P0 | Đạt (chờ GPS thực) | `evaluate_eta_baselines` trong `routing_gps_eval.py` — MAE, median error, p95 error theo `(mode, time_bucket)` (trả `pending_insufficient_gps` khi `n=0`) |
| M2-19 | P1 | Gate sẵn sàng (`blocked_insufficient_gps`) | `residual_learning_gate` — yêu cầu tối thiểu 200 mẫu, 30 trip, 5 ngày, split theo `(trip_hash, date)`, không đẩy model yếu vào production |
| M2-20 | P1 | Gate sẵn sàng (uncalibrated fallback) | `compute_eta_interval` — split conformal P10–P90 khi `n >= 50`; khi thiếu dữ liệu trả point ETA + ghi rõ chưa hiệu chỉnh & kịch bản mưa/tắc minh họa |
| M2-21 | P0 | Đạt | `apps/api/app/services/routing_context.py`, `GET /api/routing/context` — weather/AQI từ Open-Meteo có timestamp/expiry, `is_realtime=false`, traffic trả `unknown` (`NO_LICENSED_TRAFFIC_FEED`) |
| M2-22 | P2 | Scaffold có điều kiện | `GET /api/routing/extensions/road-trip` — khung corridor TP.HCM–Đà Lạt (QL20/CT01) có chainage km, `pilot_accepted=false`, `enabled_for_production=false` |
| M2-23 | P2 | Scaffold có điều kiện | `POST /api/routing/extensions/ev-estimate` — ước lượng năng lượng minh họa, `data_sufficient=false`, `live_charger_status_supported=false`, `stations=[]` |
| M2-24 | P0 | Đạt | `GET /api/routing/telemetry` (`ops:read`), giới hạn `routing_max_matrix_size`, `routing_max_candidates`, `routing_max_concurrency`, p50/p95 latency, lỗi & cost unit theo provider |
| M2-25 | P0 | Đạt | `apps/api/tests/test_m2_25_to_30_qa_privacy.py` — đường một chiều/qua sông/đường cụt (`NO_ROUTE`), ngoài vùng (`OUTSIDE_PILOT`), cổng đóng (`ENTRANCE_UNAVAILABLE`), không vẽ đường giả |
| M2-26 | P0 | Đạt | Validate tọa độ/mode/time, matrix shape, `X-Request-ID`, timeout/quota/error codes (`test_m2_03_goong.py`, `test_m2_25_to_30_qa_privacy.py`, `test_api_contract.py`) |
| M2-27 | P0 | Đạt | Kiểm thử đổi departure bucket, chèn điểm tăng wait, cập nhật cổng invalidate cache & gắn cờ stale (`test_m2_05_to_10_core_cache.py`, `test_m2_11_to_15_corridor_time.py`) |
| M2-28 | P0 | `PENDING` (thực địa) | `docs/baselines/M2-field-test-protocol.md` — quy trình thu thập thực tế đi bộ/xe máy/ô tô; chưa có chuyến thực địa, không tạo GPS giả |
| M2-29 | P0 | Đạt | Kiểm tra consent GPS (403), ẩn log raw GPS (`sanitize_log_payload`, `redact_sensitive_text`), retention/xóa (`DELETE .../records/{trip_hash}`), RBAC 401/403 |
| M2-30 | P0 | Đạt | Hợp đồng liên module M1–M5, shared package checks (10/10), Directions UI unit tests + matrix/route consistency test |
| M2-31 | P0 | Đạt (`gps pending`) | `scripts/export_m2_report.py` xuất `m2_routes.csv` (6 dòng), `m2_eta_metrics.csv` (`pending_insufficient_gps`, `n=0`), `m2_latency.json`, `m2_routes_comparison.geojson` |
| M2-32 | P0 | Đạt | `docs/openapi.json` (247 paths), `docs/contracts/m2_routing.schema.json`, `apps/web/src/types/routing.d.ts`, tài liệu & runbook này |

## 2. Kết quả kiểm chứng

| Hạng mục | Kết quả |
|---|---|
| Backend pytest (M2-01..M2-30, contract, boundaries, RBAC) | **123 passed, 2 skipped** (2 ca live Docker Valhalla khi chưa đặt `M2_TEST_VALHALLA_URL`), 0 failed |
| Ruff lint (toàn bộ file Python M2 mới & sửa đổi) | `All checks passed!` |
| Shared contracts (`test-client`, `test-store-mocks`, `test-module-contracts`) | **10/10 passed** + TypeScript strict pass |
| Web (`npm test` + `tsc --noEmit` + `vite build`) | **30/30 passed** (gồm 4 test `directions.test.ts`), build thành công |
| Secret scan (`scripts/secret_scan.py`) | **1,320 file**, 0 file nhạy cảm, 0 pattern bí mật |
| OpenAPI & M2 artifacts | `docs/openapi.json` (247 paths), `m2_routes.csv` (6 tuyến), `m2_eta_metrics.csv` (`sample_size=0, pending_insufficient_gps`) |

## 3. Runbook tái lập nhanh

```powershell
# 1) Cập nhật JSON Schema & TypeScript declarations của M2
Set-Location apps/api
.\.venv\Scripts\python.exe -m scripts.export_routing_contract

# 2) Xuất lại bộ báo cáo đo lường M2-31
Set-Location ..\..
.\apps\api\.venv\Scripts\python.exe scripts/export_m2_report.py

# 3) Khởi chạy Valhalla walking pilot (tùy chọn, chỉ loopback :8002)
docker compose -p urbannexa-m204 -f docker-compose.yml -f docker-compose.walking.yml up --build --no-deps -d --wait --wait-timeout 135 valhalla
```

## 4. Ghi chú lưu ý
- Trong `compute_directed_matrix`, khi có `db: Session`, backend chạy tuần tự để không chia sẻ SQLAlchemy `Session` không thread-safe giữa các luồng; riêng đi bộ nhiều cặp không gắn `entrance_id` ưu tiên gọi `/sources_to_targets` trực tiếp trên Valhalla.
- `data/gps_eval/records.jsonl` đã được thêm vào `.gitignore` để không vô tình commit dữ liệu GPS thực địa.
- Để mở khóa `M2-19`, `M2-20`, `M2-28`, cần thu thập mẫu GPS có đồng ý theo [M2-field-test-protocol.md](M2-field-test-protocol.md) rồi chạy lại `scripts/export_m2_report.py`.
