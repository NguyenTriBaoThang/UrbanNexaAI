# M0-03 Legacy Functional Smoke Report

- **Task:** `M0-03` (P0) — Kiểm tra chức năng cũ
- **Baseline Commit:** `70c54097a60722c09ff9ed0c269be58114336712` (tag `legacy`)
- **Report Date:** `2026-12-10`
- **Scope:** Chat, Planner, Map/3D/Catalog, Admin, Partner, Booking, B2B Operator Quotes, Sandbox Payments (VNPay/MoMo), plus Frontend Web & Portal builds.

---

## 1. Automated Verification Summary

| Suite / Target | Command / Method | Result | Scope & Notes |
|---|---|---|---|
| **Domain Pytest Subset (10 files)** | `APP_ENV=test pytest -p no:cacheprovider -q` on `test_ai_workflows.py`, `test_planner.py`, `test_routing.py`, `test_models_3d.py`, `test_portal_platform.py`, `test_partner_portal.py`, `test_bookings.py`, `test_operator_quotes.py`, `test_momo.py`, `trip/test_trips_api.py` | **127 passed, 0 failed** (`79.19s`) | Executed outside Windows sandbox for `TestClient` loopback socket access; 1 `StarletteDeprecationWarning` |
| **Traveler Web (`apps/web`)** | `npm run test` (`test-trip.mjs`) + `npm run build` + HTTP `GET /` on `dist/` | **18 passed**, build exit `0`, HTTP `200` | Production bundle builds and serves cleanly |
| **Portal (`apps/portal`)** | `npm run lint` + `npm run build` + HTTP `GET /` on `dist/` | Lint/build exit `0`, HTTP `200` | Production bundle builds and serves cleanly |
| **Live API Smoke (Temp Copy of `local_explorer.sqlite3`)** | `TestClient(app)` against copied DB after `alembic upgrade head` (`0024` → `0030`) | **Mixed (see Section 2)** | Revealed pre-existing DB/env/integration configuration issues on local dev snapshot |

---

## 2. Functional Matrix Across All 8 Required Areas

| # | Phân hệ | Kết quả test tự động (Mock/Fixture) | Kết quả smoke thực tế trên bản sao `local_explorer.sqlite3` | Trạng thái | Phân loại lỗi |
|---|---|---|---|---|---|
| 1 | **Chat & AI Concierge** | `test_ai_workflows.py` + `trip/test_trips_api.py` **PASS** | `GET /api/ai/prompts` → `200` (`v3.2.0`); `GET /api/chat/status` → `200`; `POST /api/chat/message` → `200` (`local_fallback`) khi `LLM_FALLBACK_ENABLED=true`, hoặc `503 LLM_NOT_CONFIGURED` khi `false`; `GET /api/trips` → `200`; `POST /api/trips` (SSE) → `200` (trả event `error` do chưa có LLM key hợp lệ) | **Chạy được (có fallback)** | Lỗi sẵn có (cấu hình `.env`) |
| 2 | **Planner (Lịch trình)** | `test_planner.py` + `trip/test_trips_api.py` **PASS** | `GET /api/me/itineraries` → `200` (có dữ liệu lịch trình `feasible` cũ); `POST /api/itineraries/preview` & `/plan` → `503 ROUTING_NOT_CONFIGURED` trên DB copy khi chưa có `INTEGRATION_SECRETS_KEY` / Goong key trong vault | **Core PASS; phụ thuộc Routing config** | Lỗi sẵn có (vault/routing config) |
| 3 | **Bản đồ / Catalog / 3D** | `test_routing.py` + `test_models_3d.py` **PASS** | `GET /api/pois` → `200` (124 POIs); `GET /api/experiences` → `200` (124); `GET /api/partners` → `200` (1); `GET /api/models-3d/calibration` → `200` (8 landmarks); `GET /api/experience-search?q=coffee` → `200` (2 items) | **PASS** | Không có lỗi mới |
| 4 | **Admin Portal & API** | `test_portal_platform.py` **PASS** | `GET /api/admin/dashboard` → `200` (`users=6`, `providers=4`, `pending_partner_applications=1`, `expired_evidence=19029`); `GET /api/admin/providers/counts` → `200`; `GET /api/admin/place-imports` → `200`; `GET /api/admin/integrations` → `503 INTEGRATION_SECRETS_NOT_CONFIGURED` khi thiếu Fernet key | **Core PASS; thiếu secrets key ở env test** | Lỗi sẵn có (môi trường/dữ liệu) |
| 5 | **Partner Portal & API** | `test_partner_portal.py` **PASS** | User `thangntb@gmail.com` gắn provider `inactive` trả `403 PROVIDER_PROFILE_REQUIRED`; user `xuongmaymac@gmail.com` (provider `active`) trả `200` cho `/api/provider/me`, `/api/provider/pois`, `/api/provider/experiences` | **PASS với provider `active`** | Lỗi sẵn có (dữ liệu seed/trạng thái) |
| 6 | **Booking & Seat Hold** | `test_bookings.py` **PASS** | `GET /api/bookings` → `200` (2 booking mẫu); `POST /api/bookings` yêu cầu đầy đủ `itinerary_id` + `itinerary_stop_id` + `slot_id` (trả `422 VALIDATION_ERROR` nếu thiếu stop context) | **PASS** | Không có lỗi mới |
| 7 | **Báo giá B2B (Operator)** | `test_operator_quotes.py` **PASS** | DB `local_explorer.sqlite3` ban đầu thiếu bảng `operator_orgs` (ở revision `0024`) và có `0` user `operator` (`admin` bị `403 ROLE_FORBIDDEN`). Sau khi `alembic upgrade head` (`0030`) và tạo user `operator` tạm: `GET /api/operator/quotes` → `200`, `GET /api/operator/rate-cards` → `200` | **PASS sau migrate & seed operator** | Lỗi sẵn có (DB chưa migrate + thiếu seed) |
| 8 | **Thanh toán Sandbox (VNPay/MoMo)** | `test_momo.py` + `test_bookings.py` **PASS** | `GET /api/payments/status` → `200` (`provider="vnpay"`, `environment="sandbox"`, `checkout_enabled=false`, `available_providers={"vnpay":false,"momo":false}`) do chưa cấu hình merchant credentials & Return/IPN URL HTTPS | **Adapter PASS; chưa bật merchant sandbox** | Lỗi sẵn có (chưa cấu hình merchant) |

---

## 3. Phân biệt Lỗi Sẵn Có vs Lỗi Mới

### A. Lỗi / tồn đọng sẵn có từ baseline (`70c5409`)
1. **Sai đường dẫn `DATABASE_URL` trong `.env` và `apps/api/.env`:** Cả hai file đang trỏ tới `sqlite:///G:/GITHUB/LoaclExplorerAI/apps/api/local_explorer.sqlite3` (sai tên thư mục + sai chính tả `LoaclExplorerAI`), gây lỗi nếu chạy API trực tiếp từ repo `UrbanNexaAI`.
2. **File SQLite `apps/api/local_explorer.sqlite3` lệch schema:** File DB trong repo đang dừng ở Alembic revision `0024_itinerary_completion` trong khi code yêu cầu head `0030_quote_channel_msg`, gây crash `sqlite3.OperationalError: no such column: users.operator_org_id` khi xác thực user.
3. **Thiếu dữ liệu seed B2B Operator:** Trong `local_explorer.sqlite3`, `operator_orgs = 0`, `quotes = 0` và không có tài khoản role `operator`.
4. **Cấu hình tích hợp ngoài chưa sẵn sàng để chạy live không mock:**
   - `LLM_FALLBACK_ENABLED=false` ở `.env` gốc và thiếu `OPENAI_API_KEY` hợp lệ khiến chat/trip SSE báo chưa cấu hình AI.
   - `Routing` và `Integration Vault` báo `503` khi thiếu `INTEGRATION_SECRETS_KEY` hoặc Goong credentials hợp lệ.
   - `VNPay` / `MoMo` sandbox adapters đã kiểm chứng chữ ký HMAC qua test tự động, nhưng `checkout_enabled=false` ở runtime vì chưa có merchant sandbox credentials + Return/IPN URL HTTPS.
5. **Dữ liệu dev cũ:** `19,029` slot/evidence báo `expired_evidence` trên dashboard Admin; tài khoản `thangntb@gmail.com` đang gắn provider `inactive` (`SIMULATED`).

### B. Lỗi mới phát sinh trong giai đoạn M0
- **0 lỗi mới** (M0-01 đến M0-03 chưa sửa mã nguồn ứng dụng; toàn bộ 127 test phân hệ backend, 18 test web, và 3 build frontend đều pass như baseline).

---

## 4. Khuyến nghị chuyển tiếp sang các Task sau

- **M0-04 / M0-18:** Sửa `DATABASE_URL`, `DEMO_ADMIN_EMAIL`, xóa hardcode `LoaclExplorerAI` khỏi `.env` / `.env.example`, bổ sung bước chạy `alembic upgrade head` và seed user `operator` mẫu cho dev/staging.
- **M0-26 / M0-27:** Giữ bộ 127 test phân hệ + script smoke 8 phân hệ làm cổng regression CI; không bật thanh toán thật trước khi nghiệm thu sandbox VNPay/MoMo có URL HTTPS.
