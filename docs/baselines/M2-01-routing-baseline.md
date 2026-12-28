# M2-01 · Khảo sát router cũ

**Trạng thái Review** · P0 · 17/12/2026 · `main` tại `48a0a82b31981e5d11be79123577cdab9c367bd3`

**Kết luận.** Dịch vụ hiện tại nhận hai chế độ công khai là `motorcycle` và `car`. **Chưa có chỉ đường đi bộ theo mạng đường thật.** Thời gian di chuyển là ước tính. Đợt kiểm tra này phát lại dữ liệu đã lưu và mẫu công khai, không dùng khóa thật, không tiêu hao hạn mức Goong. M2-02 chưa bắt đầu.

## Dữ liệu đối chiếu

| Tuyến và nguồn | Chế độ của ứng dụng | Khoảng cách | ETA của ứng dụng | Số điểm trên đường |
|---|---|---:|---:|---:|
| [Bưu điện Trung tâm Sài Gòn → Chợ Bến Thành](artifacts/m2-01-hcmc.geojson) · bản lưu 20/10/2026 | `motorcycle` | 1.437 m | 7 phút | 39 |
| [Trần Cung → Xuân Tảo, Hà Nội](artifacts/m2-01-goong-example.geojson) · mẫu [Directions v2](https://help.goong.io/kb/rest-api-v2/directions-rest-api-v2/directions-v2/) | `car` | 2.828 m | 9 phút từ 502 giây | 43 |

- **TP.HCM.** Đọc SQLite cục bộ ở chế độ chỉ đọc. Trong chín chặng có nhãn `goong_directions_v2`, năm chặng nối hai trải nghiệm tại địa điểm đã xác minh. Chọn một chặng giữa hai địa danh công cộng. Chỉ lưu thông tin tuyến, không kèm người dùng, mã chuyến, giờ đi hay vị trí cá nhân. Chuỗi polyline được mã hóa lại từ hình học đã lưu. Bản lưu chỉ có số phút nên `provider_duration_s` để trống. Khi thử phát lại, dùng 420 giây làm đầu vào kiểm thử cho mốc 7 phút. Không suy ra thời gian đi thực tế từ giá trị này.
- **Ô tô.** Dùng số liệu và polyline từ phần phản hồi mẫu trong tài liệu Goong. Kiểm thử dùng hai đầu của đường mẫu. Dữ liệu này kiểm tra cách đọc phản hồi ô tô, chưa đo được một chuyến ô tô tại TP.HCM.
- **Kiểm tra hình học.** Giải mã polyline E5, so từng điểm với GeoJSON rồi cộng khoảng cách cung tròn giữa các cặp điểm liên tiếp. Kết quả lần lượt xấp xỉ 1.437,54 m và 2.827,53 m. Đầu và cuối đường TP.HCM cách tọa độ danh mục khoảng 45,26 m và 56,09 m. Chưa xác minh đó là các cổng vào chính xác. Hai mẫu không đủ để kết luận độ chính xác ETA.

## Hành vi của mã hiện tại

| Đầu vào | API `POST /api/routing/road` | Adapter Directions |
|---|---|---|
| `motorcycle` | Nhận | Gửi `vehicle=bike` |
| `car` | Nhận | Gửi `vehicle=car` |
| `driving` | 422 | Dùng như bí danh của `car` khi gọi trực tiếp từ bộ lập lịch |
| `walking`, `bicycling`, `transit`, `bike` | 422 | Từ chối trước khi gửi HTTP |

[Goong Directions v2](https://help.goong.io/kb/rest-api-v2/directions-rest-api-v2/directions-v2/) ghi `bike` là xe đạp trong bảng tham số, còn nội dung giới thiệu nhắc đến xe máy và đi bộ. [Goong Distance Matrix v2](https://help.goong.io/kb/rest-api-v2/distance-matrix-rest-api-v2/distance-matrix-v2/) liệt kê riêng `motorcycle`. Bảng trên mô tả mã đang chạy. Cần xác nhận ý nghĩa của `bike` với nhà cung cấp trước khi khẳng định tuyến tuân theo quy tắc đường dành cho xe máy. Không thay đổi tham số gửi đến Goong trong task này.

### Hai đường tính ETA đang tồn tại

1. [Bộ lập lịch và API tuyến đường](../../apps/api/app/api/routes/routing.py) dùng [dịch vụ routing](../../apps/api/app/services/routing_service.py) và [adapter Directions](../../apps/api/app/adapters/routing/goong.py). Cấu hình tích hợp đã mã hóa được ưu tiên trước biến môi trường. `GET /api/routing/capabilities` công khai các chế độ và tình trạng cấu hình. `POST /api/routing/road` yêu cầu quyền `trip:use`. Kiểm tra cấu hình có khóa chưa chứng minh khóa còn hạn mức.
2. [Bộ tính chặng của Chat](../../apps/api/app/services/trip/rules.py) gọi [DistanceMatrix cũ](../../apps/api/app/services/trip/distance.py) qua `/DistanceMatrix`, đọc cấu hình trực tiếp và lưu từng cặp có hướng trong bộ nhớ tiến trình. Thời gian làm tròn đến phút gần nhất. Khi thiếu kết quả, Chat ước tính khoảng cách cung tròn nhân 1,3 rồi dùng vận tốc quy ước. Chặng dưới 0,8 km có thể được gắn `walk` với vận tốc 4,5 km/h. Đây chỉ là ước tính. [Mẫu M0](../contracts/fixtures/m0_contracts.json) có ô walking 620 m và 480 giây cũng là dữ liệu mô phỏng.

Directions dùng `GET /v2/direction`, `alternatives=false`, đọc chặng đầu của tuyến đầu, làm tròn mét và làm tròn lên phút, tối thiểu một phút. Hai đầu trùng nhau sau khi làm tròn năm chữ số thập phân trả 0 m, 0 phút và một điểm ngay tại máy. Adapter lưu cặp vĩ độ, kinh độ. API đảo thành kinh độ, vĩ độ cho GeoJSON.

### Hạn mức và bộ nhớ đệm

- Theo [bảng giá Goong](https://goong.io/bang-gia/), gói Lite có mức tham khảo 30.000 yêu cầu/tháng, 240 yêu cầu/phút. [Hướng dẫn lỗi 429](https://help.goong.io/kb/qa/question/nhung-cau-hoi-thuong-gap-trong-qua-trinh-tich-hop-goong-map-api/) nêu giới hạn thay đổi theo gói và thời gian. Chưa có số liệu xác thực về gói, lượng đã dùng hoặc còn lại của tài khoản dự án.
- [Cấu hình API](../../apps/api/app/core/config.py) mặc định đặt timeout Directions 8 giây, TTL 300 giây, tối thiểu 30 giây. Khóa lưu theo chiều đi, tọa độ làm tròn sáu chữ số và phương tiện. Cùng một đối tượng adapter có thể tái sử dụng kết quả. API tạo đối tượng mới mỗi lần gọi tuyến. Chưa thấy bộ đếm hạn mức Goong chung. Hạn mức yêu cầu đến API của dự án là cơ chế riêng.
- Chat gọi ma trận cho tập điểm đi nhân tập điểm đến, timeout 3 giây khi dùng HTTP mặc định, tạm nghỉ 60 giây sau lỗi HTTP hoặc lỗi dữ liệu được bắt. Bộ nhớ đệm này chưa có TTL. [Bản đồ Chat](../../apps/web/src/components/trip/TripMap.tsx) giữ riêng hình tuyến tối đa 24 giờ trong vòng đời thành phần và chạy tối đa ba yêu cầu cùng lúc.

### Lỗi đã đối chiếu

| Điều kiện | Kết quả trong adapter | Kết quả tại API tuyến đường |
|---|---|---|
| Chưa đăng nhập | Chưa gọi adapter | 401 |
| Chế độ không hợp lệ hoặc tọa độ ngoài miền | Chặn ở bước xác thực | 422 |
| Thiếu khóa khi cần gọi ra ngoài | `RoutingConfigurationError` | 503 |
| Hết hạn mức, HTTP 403/429, timeout, số liệu âm | `RoutingProviderError`, không tự thử lại | 503 |
| `ZERO_RESULTS` hoặc danh sách tuyến trống | `NoRouteFound` | 503 |
| Thiếu polyline hoặc chuỗi bị cắt | Có thể còn ETA, hình học rỗng | 503, không vẽ đoạn thẳng thay thế |

[API lập lịch](../../apps/api/app/api/routes/planner.py) phân biệt phương tiện không hỗ trợ (422), lỗi cấu hình (503) và lỗi nhà cung cấp (502). Bộ lập lịch có thể bỏ qua ứng viên không có tuyến. API tuyến đường hiện vẫn gộp nhiều nguyên nhân thành 503. Chưa thay đổi các mã lỗi này.

## Lỗi đã sửa trong phạm vi khảo sát

[TripMap](../../apps/web/src/components/trip/TripMap.tsx) từng gửi `bike` vào API nội bộ, gây 422. Hàm chọn chặng (`roadRoutes.ts`, đã thay bằng [journey.ts](../../apps/web/src/components/trip/journey.ts) ngày 28/12/2026) giờ dùng phương tiện của từng chặng. Xe máy gửi `motorcycle`, ô tô và Grab/taxi gửi `car` theo quy ước hiện có của Chat. Lịch cũ thiếu thông tin từng chặng dùng chế độ đã biết của chuyến. Bỏ qua chặng đi bộ, chế độ chưa biết và điểm trung chuyển thiếu tọa độ. Khi đổi lịch, bản đồ xóa hình tuyến cũ trước khi đợi kết quả mới.

## Kiểm tra lại

- [Kiểm thử backend M2-01](../../apps/api/tests/test_m2_01_routing_baseline.py) và các bộ kiểm thử routing liên quan đạt 40/40. Ruff đạt. Hai cảnh báo thư viện liên quan đến OpenTelemetry và TestClient.
- Kiểm thử chọn tuyến (`roadRoutes.test.ts`, đã bỏ ngày 28/12/2026) nằm trong 22/22 ca Web đạt. Kiểm tra giao diện đạt 4/4. TypeScript và Vite build thành công, vẫn có cảnh báo về kích thước tệp JavaScript.
- Thử riêng thành phần React trên Chrome với SDK bản đồ và HTTP mô phỏng. Với chặng đi bộ xen xe máy, ghi nhận một yêu cầu xe máy và 39 điểm hiển thị. Chuyển sang ô tô gửi đúng `car`. Khi đổi sang chỉ đi bộ, trước sửa còn một đường cũ, sau sửa còn 0 đường và không có yêu cầu mới. Khi yêu cầu tiếp theo thất bại, bản đồ cũng trở về 0 đường.

Chạy tại thư mục gốc bằng PowerShell với các thư viện của dự án đã cài.

```powershell
Push-Location apps/api
$env:APP_ENV = 'test'
$env:DATABASE_URL = 'sqlite://'
$env:ROUTING_PROVIDER = 'mock'
$env:GOONG_API_KEY = ''
$cases = @(
    'tests/test_m2_01_routing_baseline.py'
    'tests/test_routing.py'
    'tests/test_trip_road_routes.py'
    'tests/trip/test_distance.py'
    'tests/test_integrations.py::test_admin_routing_connection_test_checks_geocoding_and_directions'
    'tests/test_baseline_e2e_regression.py::test_e2e_map_catalog_routing_and_3d_flow'
    'tests/test_sourced_catalog.py'
)
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider @cases
Pop-Location
Push-Location apps/web
npm.cmd test
node scripts/test-ui-foundation.mjs
npm.cmd run build
Pop-Location
```

Các lệnh trên chạy kiểm thử tự động và build. Phép thử Chrome dùng môi trường tạm riêng. Báo cáo và minh chứng đang lưu trong workspace, chờ duyệt trước khi chuyển task.
