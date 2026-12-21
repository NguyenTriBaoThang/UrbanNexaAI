# M2-02 · Hợp đồng dữ liệu định tuyến

**Chờ duyệt** · P0 · 17/12/2026 · Mốc trước khi sửa `cc8a8e9`

M2 cung cấp hai cặp kiểu dữ liệu cho M3–M5. Một chặng dùng `RouteRequest` và `RouteResult`. Nhiều cặp điểm dùng `MatrixRequest` và `MatrixResult`. Mỗi kết quả ghi khoảng cách theo mét và thời gian di chuyển ước tính theo giây. [JSON Schema](../contracts/m2_routing.schema.json) mô tả cả bốn kiểu. [OpenAPI](../openapi.json) mô tả các API đang chạy.

## Thử một chặng

Gửi `POST /api/routing/route` khi đăng nhập với quyền `TRIP_USE`. Ví dụ dưới đây dùng tọa độ công cộng tại TP.HCM.

```json
{
  "origin": { "id": "A", "latitude": 10.7799, "longitude": 106.6999 },
  "destination": { "id": "B", "latitude": 10.7725, "longitude": 106.698 },
  "mode": "motorcycle",
  "departure_at": "2026-12-17T09:00:00+07:00"
}
```

- Mỗi điểm cần một cặp `latitude`, `longitude` hoặc một `entrance_id`. Trường `id` là mã đối chiếu của phía gọi. Nếu gửi cả cổng và tọa độ thì tọa độ phải khớp cổng. Cổng cần đang hoạt động và thuộc địa điểm được phép hiển thị. Khi không tìm được cổng, dịch vụ trả `ENTRANCE_UNAVAILABLE`. Việc tự chọn cổng nằm ngoài M2-02.
- `mode` hỗ trợ khai báo `motorcycle`, `car`, `driving`, `walking`, `bicycling` và `transit`. Kiểm tra khả năng của nhà cung cấp tại `GET /api/routing/capabilities`. Adapter Goong hiện chọn xe máy hoặc ô tô, nhận thêm `driving` cho ô tô. Đi bộ qua adapter này trả `UNSUPPORTED_TRAVEL_MODE`.
- `departure_at` bắt buộc có múi giờ. Kết quả giữ giờ yêu cầu. Adapter hiện tại trả `departure_applied=false` và `is_realtime=false`. ETA chưa phản ánh giao thông trực tiếp hoặc giao thông dự báo theo giờ đi.
- Có thể yêu cầu một `network_version` cụ thể. Dịch vụ trả `NETWORK_VERSION_UNAVAILABLE` nếu không xác nhận được phiên bản đó. Kết quả ghi phiên bản thực tế khi biết, còn lại ghi `null`.

## Đọc kết quả

Với HTTP 200, đọc `status` trước khi dùng số liệu. `source` cho biết nguồn và `reason_code` giải thích trường hợp thất bại. Yêu cầu sai cấu trúc nhận HTTP 422. Yêu cầu chưa đăng nhập nhận 401. Khi M2 bị tắt, API trả 503.

| `status` | Ý nghĩa | `distance_m` và `duration_sec` | `geometry` của chặng |
|---|---|---|---|
| `ok` | Tìm được chặng | Hai số nguyên không âm, có thể cùng bằng 0 khi hai điểm trùng nhau | GeoJSON `LineString` theo thứ tự `[longitude, latitude]` hoặc `null` nếu thiếu hình học |
| `fallback_haversine` | Ước lượng mô phỏng từ khoảng cách đường chim bay | Hai số nguyên không âm | `null` |
| `unreachable` | Nhà cung cấp báo không có đường đi | Cả hai là `null` | `null` |
| `unavailable` | Thiếu dữ liệu, không hỗ trợ hoặc không gọi được dịch vụ | Cả hai là `null` | `null` |

`duration_precision` là `second` nếu có số giây gốc, `minute` nếu chỉ có số phút để quy đổi, hoặc `null` khi thiếu ETA. Ví dụ [mẫu ô tô M2-01](artifacts/m2-01-goong-example.geojson) giữ 502 giây. Bộ lập lịch vẫn dành 9 phút để kiểm tra hạn về.

## Ma trận và tích hợp

- `MatrixRequest` dùng `origins` và `destinations` thay cho hai điểm đơn. Mỗi danh sách cần ít nhất một điểm, có `id` duy nhất trong danh sách. Mỗi ô kết quả mang `origin_id`, `destination_id`, `status`, `distance_m` và `duration_sec`. Chiều A → B độc lập với B → A.
- **Ma trận mới có hợp đồng và dữ liệu mẫu.** `POST /api/routing/matrix` chỉ có ở máy chủ mô phỏng và client mô phỏng. Với yêu cầu mới, hai bên chỉ trả kết quả đã biết cho cặp mẫu đi bộ Bưu điện Trung tâm → Dinh Độc Lập tại giờ và phiên bản trong [mẫu M0](../contracts/fixtures/m0_contracts.json). Các cặp thiếu dữ liệu nhận `unavailable`.
- [Python](../../apps/api/app/schemas/routing.py) và [TypeScript](../../packages/shared/src/routing.ts) dùng cùng tên trường. Qua gói shared, dùng `Routing.RouteRequest`, `Routing.RouteResult`, `Routing.MatrixRequest` và `Routing.MatrixResult`. Client có `computeRoute` và `computeRouteMatrix`. Tên `RouteRequest` cũ ở cấp gốc của gói vẫn dành cho ma trận M0. Trình đọc Python nhận thêm `travel_mode` và `duration_s` để đọc dữ liệu cũ.
- M3 kiểm tra đơn vị trước khi đổi sang km và phút cho Chat. Bản đồ chuyến đi lấy giờ kết thúc từng lần ghé theo giờ Việt Nam, dùng thời điểm xem khi thiếu lịch và chỉ vẽ tuyến `ok` có đường hợp lệ. API `POST /api/routing/road` cũ vẫn hoạt động.
- M5 giữ `duration_min`, trường `provider` và danh sách tọa độ cũ theo thứ tự `[latitude, longitude]` trong lịch trình. Tổng thời gian của phiên bản được cộng theo giây trước khi làm tròn. Hai chặng 570 giây lưu thành 1.140 giây. Bản lưu cũ thiếu trường mới vẫn đọc được. Sau chỉnh sửa, M5 tính lại các chặng khi mở lịch trình vì bản lưu tuyến ban đầu chỉ thuộc phiên bản 1.

## Kiểm tra

- [Kiểm thử hợp đồng](../../apps/api/tests/test_m2_02_routing_contract.py) dùng SQLite và phản hồi mô phỏng, kiểm tra cổng, tọa độ, múi giờ, quyền, trạng thái, đơn vị, thứ tự tọa độ, phiên bản mạng và khả năng đọc mẫu M0.
- [Kiểm thử bản đồ](../../apps/web/src/components/trip/roadRoutes.test.ts) bao gồm ghé lại cùng điểm và đổi ngày khi quy đổi sang UTC. Trên Chrome dùng SDK và HTTP mô phỏng, bản đồ vẽ đúng 39 điểm của [tuyến TP.HCM](artifacts/m2-01-hcmc.geojson), đổi xe máy sang ô tô và xóa tuyến cũ khi chỉ đi bộ hoặc gặp lỗi. Chưa gọi Goong thật.
- Từ thư mục `apps/api`, chạy `python -m scripts.export_routing_contract` để cập nhật JSON Schema và bản khai báo kiểu dữ liệu của Web. Kiểm thử phát hiện nếu hai tệp này khác nguồn.

### Kết quả ngày 17/12/2026

| Phạm vi | Kết quả |
|---|---|
| Backend | Lượt toàn bộ `pytest -q` qua 861/861. Trong lúc chạy, bổ sung một ca về số thập phân và ô lỗi. Sau đó xác nhận có 862 ca, chạy lại nhóm liên quan qua 117/117 và `pytest tests/trip -q` qua 253/253, gồm ca mới. Các nhóm có phần trùng nhau. |
| Web | `npm test` qua 25/25, `node scripts/test-ui-foundation.mjs` qua 4/4, kiểm tra kiểu và build thành công. |
| Shared | TypeScript strict và 10/10 ca của client, store và hợp đồng đều qua. Đã đối chiếu sáu mẫu Python xuất ra với kiểu TypeScript, gồm cả thành công, lỗi và mô phỏng. |
| Tài liệu và mã nguồn | Build trang tài liệu thành công. OpenAPI có 231 đường dẫn, 271 thao tác, 150 kiểu dữ liệu. Đã kiểm tra liên kết trong báo cáo, tham chiếu JSON, Ruff và `git diff --check`. |

Còn hai cảnh báo thư viện Python về OpenTelemetry và Starlette TestClient. Vite cảnh báo một số gói Web sau khi rút gọn lớn hơn 500 kB. Các cảnh báo này không làm thất bại kiểm thử hay build.
