# M2-03 · Adapter Goong

**Chờ duyệt** · P0 · 17/12/2026 · Nhánh `feature/routing-eta` · Mốc trước khi sửa `6d10e4c`

[Adapter Goong](../../apps/api/app/adapters/routing/goong.py) dùng chung cách gọi HTTP cho Directions v2, Geocoding v2 và yêu cầu Distance Matrix đang có của Chat. [Hợp đồng M2-02](M2-02-routing-contract.md) bổ sung ba trường tùy chọn là `attribution`, `source_uri` và `retry_after_sec`. Phiên bản này chưa bổ sung dịch vụ chỉ đường đi bộ hay API ma trận mới.

## Phương tiện và nguồn

| Chế độ của dự án | Tham số Directions v2 | Đã kiểm tra |
|---|---|---|
| `car`, bí danh `driving` | `vehicle=car` | Gửi đúng tham số, giữ giây gốc và thứ tự điểm |
| `motorcycle` | `vehicle=bike` | Giữ cách gọi trong [M2-01](M2-01-routing-baseline.md), phát lại tuyến TP.HCM gồm 39 điểm |
| `walking`, `bicycling`, `transit` | Không gửi HTTP | Trả `UNSUPPORTED_TRAVEL_MODE` |

**Giới hạn xác minh xe máy.** [Goong Directions v2](https://help.goong.io/kb/rest-api-v2/directions-rest-api-v2/directions-v2/) nhắc đến xe máy trong phần giới thiệu nhưng bảng tham số ghi `bike` là xe đạp. Kết quả phát lại chỉ xác minh ánh xạ hiện có. Cần nhà cung cấp xác nhận trước khi khẳng định tuyến tuân thủ quy tắc đường xe máy. ETA vẫn là ước tính, chưa áp dụng giờ khởi hành hay giao thông trực tiếp.

Kết quả Goong có `source=goong_directions_v2`, `attribution=Goong Directions` và `source_uri` trỏ tới tài liệu công khai. [Bản đồ chuyến đi](../../apps/web/src/components/trip/TripMap.tsx) giữ nhãn cả khi đọc tuyến từ bộ nhớ đệm. Màn hình Chat và lịch trình phân biệt nguồn mô phỏng. Bản đồ không vẽ đường thay thế khi thiếu hình học hợp lệ.

## Khóa và hạn mức

- Khóa REST nằm trên máy chủ. Directions và Geocoding ưu tiên cấu hình tích hợp đã mã hóa, kế đến là `GOONG_API_KEY`. Chat dùng khóa trong cấu hình máy chủ cho ma trận cũ. Web dùng khóa Maptiles riêng để tải bản đồ. [Goong mô tả hai loại khóa](https://help.goong.io/kb/tai-lieu-bo-sung/luu-y/mot-so-luu-y-khi-su-dung-goong/).
- Địa chỉ gốc của API phải dùng HTTPS và không chứa thông tin đăng nhập, chuỗi truy vấn hoặc phần sau dấu thăng. Trang cài đặt trả cờ đã cấu hình. Khi tạo kho cài đặt bot mới, ứng dụng không sao chép khóa REST từ môi trường vào tệp. Không sửa dữ liệu hay xoay khóa của hệ thống đang chạy.
- Không chuyển nội dung lỗi, URL kèm khóa hoặc văn bản trạng thái tùy ý từ Goong vào API. Bộ lọc nhật ký HTTPX của ứng dụng loại bản ghi có `api_key=`.
- Theo [hướng dẫn lỗi Goong](https://help.goong.io/kb/qa/question/nhung-cau-hoi-thuong-gap-trong-qua-trinh-tich-hop-goong-map-api/), 403 có thể liên quan đến quyền của khóa và 429 báo chạm giới hạn. Adapter tạm dừng yêu cầu mới theo địa chỉ gốc và dấu băm của khóa. Nếu có `Retry-After` thì đọc số giây hoặc ngày giờ HTTP. Nếu thiếu hoặc sai định dạng thì chờ 60 giây. Các yêu cầu đã gửi có thể hoàn tất. Chặng còn hạn trong bộ nhớ đệm vẫn dùng được.
- Khoảng tạm dừng có hiệu lực **trong từng tiến trình**. Mỗi tiến trình giữ tối đa 128 cặp địa chỉ và dấu băm khóa gần đây. Đây là phản ứng sau khi nhận lỗi hạn mức. Chưa đo được lượt còn lại của tài khoản hoặc đồng bộ bộ đếm giữa các máy chủ.
- Mỗi lần cần lấy dữ liệu, adapter gửi tối đa một yêu cầu HTTP. Thời gian chờ mặc định của Directions và Geocoding là 8 giây, của ma trận Chat là 3 giây. Không tự thử lại sau lỗi.

## Cách đọc lỗi

Với yêu cầu một chặng hợp lệ, `POST /api/routing/route` trả HTTP 200. Khi trạng thái là `unavailable` hoặc `unreachable` thì khoảng cách, thời gian và hình học đều là `null`.

| Tình huống | `reason_code` | Cách xử lý |
|---|---|---|
| Thiếu khóa hoặc cấu hình sai | `ROUTING_NOT_CONFIGURED` | Kiểm tra cấu hình máy chủ |
| HTTP 401, 403 hoặc mã từ chối khóa | `ROUTING_ACCESS_DENIED` | Kiểm tra loại khóa và quyền truy cập |
| HTTP 429 hoặc mã vượt hạn mức | `ROUTING_QUOTA_EXCEEDED` | Đọc `retry_after_sec` và chờ trước khi thử lại |
| Hết thời gian chờ, HTTP 408 hoặc 504 | `ROUTING_TIMEOUT` | Thông báo chặng chưa có kết quả |
| Nhà cung cấp từ chối tham số | `ROUTING_INVALID_REQUEST` | Kiểm tra dữ liệu gửi đi |
| JSON hỏng, thiếu danh sách tuyến hoặc số liệu không hợp lệ | `ROUTING_INVALID_RESPONSE` | Bỏ kết quả lỗi |
| Lỗi kết nối, lỗi nhà cung cấp chưa phân loại | `ROUTING_PROVIDER_ERROR` | Không suy ra tuyến bị chặn |
| `ZERO_RESULTS` hoặc danh sách tuyến rỗng | `NO_ROUTE` | Trạng thái `unreachable`, phân biệt với lỗi dịch vụ |

Nếu chỉ polyline bị hỏng, ETA hợp lệ vẫn dùng được với `geometry=null`. API cũ `POST /api/routing/road` giữ HTTP 503 khi thiếu đường vẽ hoặc gặp lỗi và thêm `Retry-After` khi bị giới hạn. Các API lập lịch dùng HTTP 503 khi thiếu cấu hình hoặc hết hạn mức, 504 khi quá thời gian và 502 cho các lỗi nhà cung cấp còn lại. Geocoding dùng tiền tố `GEOCODING_` cho các lỗi tương ứng.

## Kiểm chứng

[Kiểm thử hợp đồng](../../apps/api/tests/test_m2_03_goong.py) chặn ở tầng vận chuyển của HTTPX, dùng khóa giả và phản hồi dựng sẵn. Kiểm tra tham số, thời gian chờ, khóa cấu hình, HTTP 429, lỗi trong nội dung HTTP 200, việc tạm dừng và phục hồi, phân tách khóa, thứ tự tọa độ, bí mật trong phản hồi và nhật ký. Chạy từ `apps/api` bằng `python -m pytest -q tests/test_m2_03_goong.py tests/test_m2_01_routing_baseline.py tests/test_m2_02_routing_contract.py`.

Thử trên Chrome với API và SDK bản đồ mô phỏng. Khi phát lại 10 chặng, một chặng có sẵn trong bộ nhớ đệm, ba yêu cầu đã bắt đầu trước khi nhận lỗi hạn mức. Sáu chặng còn lại không phát sinh yêu cầu. Nhãn nguồn vẫn hiện cho chặng đã lưu và biến mất khi chỉ còn đi bộ. Kiểm thử không gọi Goong thật.

### Kết quả ngày 17/12/2026

| Phạm vi | Kết quả |
|---|---|
| Backend | Lượt toàn bộ qua 898/898. Sau khi bắt đầu lượt này, bổ sung một ca kiểm tra khóa mã hóa. Bộ hiện tại có 899 ca. Lượt kiểm tra tập trung sau thay đổi qua 159/159, chạy riêng M2-03 qua 37/37. Các lượt có ca trùng nhau. |
| Web và thư viện dùng chung | Web qua 25/25, giao diện 4/4, shared 10/10. Build Web và kiểm tra kiểu TypeScript đều thành công. |
| Hợp đồng | TypeScript đọc được sáu mẫu do Python xuất ra, gồm kết quả Goong và lỗi hạn mức. OpenAPI giữ nguyên các đường dẫn và trường bắt buộc. Đã kiểm tra 406 tham chiếu OpenAPI và 12 tham chiếu JSON Schema. |
| Kiểm tra mã | Ruff và `git diff --check` đều qua. Không tìm thấy tên biến khóa REST hoặc khóa giả kiểm thử trong các gói JavaScript Web vừa build. |

Còn hai cảnh báo về thư viện OpenTelemetry và Starlette TestClient. Vite cảnh báo một số gói JavaScript sau khi rút gọn lớn hơn 500 kB. Trạng thái chờ duyệt, chưa bắt đầu M2-04.
