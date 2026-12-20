# M2-04 · Chỉ đường đi bộ bằng Valhalla

**Chờ duyệt** · P0 · 18/12/2026 · Nhánh `feature/routing-eta` · Mốc trước khi sửa `6f547fa`

[GeoJSON để xem trên bản đồ](artifacts/m2-04-walking.geojson) có ba tuyến và một điểm đánh dấu cổng. [Thông tin bản trích OSM](../../deploy/valhalla/source.json) ghi ngày dữ liệu, nguồn, giấy phép, phạm vi và mã SHA-256. Phiên bản mạng đã chạy thử là `hcmc-2026-12-16-6ad2875f886906f2`.

## Kết quả trên mạng thật

| Trường hợp | Khoảng cách | ETA | Kết quả kiểm tra |
|---|---:|---:|---|
| Trung tâm TP.HCM từ (10.7799, 106.6999) tới (10.772, 106.698) | 1.158 m | 840 giây | Tuyến có 37 điểm. Bộ lập lịch tính cả chiều về và lưu phiên bản mạng cho cả hai chặng. |
| Qua sông Sài Gòn trên [cầu Thủ Thiêm](https://www.openstreetmap.org/way/35470085) | 826 m | 595 giây | Cả 7 điểm của hình tuyến khớp với đường trên cầu trong bản trích khi làm tròn đến 6 chữ số thập phân. |
| Qua kênh Bến Nghé trên [cầu Mống](https://www.openstreetmap.org/way/203215339) | 93 m | 67 giây | Đường có thẻ `highway=footway` và `bridge=yes`. Hai điểm của tuyến trùng hai đầu đoạn cầu trong OSM. |
| Đi tới [cổng 1771088765](https://www.openstreetmap.org/node/1771088765) qua `entrance_id` | — | — | Cổng có thẻ `barrier=gate`, `access=no`. Valhalla trả 442. API trả `unreachable`, `NO_ROUTE` và giữ phiên bản mạng. |
| Đi ra ngoài phạm vi đến (11.01, 106.71) | — | — | API trả `unavailable` và `OUTSIDE_PILOT`. |

Các cặp số trong bảng theo thứ tự vĩ độ, kinh độ. GeoJSON dùng kinh độ, vĩ độ. Với cổng không nối, API trả `null` cho khoảng cách, thời gian và hình tuyến. Điểm trong tệp GeoJSON chỉ đánh dấu vị trí cổng để đối chiếu. Kết quả mô tả dữ liệu OSM tại ngày trích xuất. Tình trạng thực địa có thể thay đổi.

## Chạy lại từ thư mục gốc

Bản trích đã có trong dự án. Docker cần tải ảnh Python và các gói phụ thuộc cho lần build đầu. Sau khi build xong, dịch vụ tính tuyến cục bộ.

```powershell
docker compose -p urbannexa-m204 -f docker-compose.yml -f docker-compose.walking.yml up --build --no-deps -d --wait --wait-timeout 135 valhalla
Invoke-RestMethod http://127.0.0.1:8002/status
```

[Docker Compose](../../docker-compose.walking.yml) chỉ công bố cổng 8002 trên loopback. Có thể đổi cổng máy chủ bằng `VALHALLA_PORT`. Lệnh trên chỉ chạy Valhalla trong một dự án Compose riêng. [Dịch vụ](../../deploy/valhalla/service.py) chạy bằng tài khoản không đặc quyền, hệ thống tệp chỉ đọc và thư mục tạm trong RAM. Mỗi lần kiểm tra `GET /status`, dịch vụ tính lại tuyến đi bộ qua cầu Thủ Thiêm. HTTP 200 kèm `has_tiles=true`, `costing=pedestrian` và `network_version` cho biết đồ thị dùng được.

Để API chạy trực tiếp trên máy sử dụng dịch vụ này, đặt biến trong cùng phiên PowerShell trước khi khởi động API. Cấu hình tích hợp trong trang quản trị có thể ghi đè `ROUTING_PROVIDER`.

```powershell
$env:ROUTING_PROVIDER = 'goong'
$env:VALHALLA_BASE_URL = 'http://127.0.0.1:8002'
```

Nếu API cũng chạy trong Docker, dùng cả hai tệp Compose trong cùng dự án với API. Tệp bổ sung đặt `VALHALLA_BASE_URL=http://valhalla:8002`. Chỉ chạy một bản dịch vụ trên mỗi cổng máy chủ. Để dừng bản kiểm tra riêng, chạy lệnh sau.

```powershell
docker compose -p urbannexa-m204 -f docker-compose.yml -f docker-compose.walking.yml stop valhalla
```

## API và giao diện

- `GET /api/routing/capabilities` trả `walking_network_version` khi đồ thị sẵn sàng. Khi không có khóa REST Goong, API vẫn có thể trả `supported_modes=["walking"]`. Bản đồ nền Goong trên Web vẫn cần khóa Maptiles riêng. Chế độ `mock` giữ hành vi mô phỏng cũ.
- Với tài khoản có quyền sử dụng chuyến đi, gọi `POST /api/routing/route` bằng [hợp đồng M2-02](M2-02-routing-contract.md). Có thể gửi phiên bản vừa đọc để tránh trộn dữ liệu từ hai đồ thị. Nếu phiên bản khác, API trả `NETWORK_VERSION_UNAVAILABLE`.
- [Bộ chuyển đổi Valhalla](../../apps/api/app/adapters/routing/valhalla.py) đổi km sang mét, làm tròn thời gian lên giây và ghi nguồn `valhalla_pedestrian`. Bộ lập lịch làm tròn lên phút để kiểm tra khung giờ. Dịch vụ giải mã polyline6 thành GeoJSON. Web chỉ hiển thị chặng đi bộ khi nguồn và phiên bản khớp, kể cả khi đọc lại tuyến từ bộ nhớ đệm.
- ETA dựa trên hồ sơ đi bộ, không áp dụng giờ khởi hành và không có dữ liệu giao thông trực tiếp. Khi dịch vụ lỗi hoặc quá thời gian chờ, API báo `unavailable`. Web bỏ đường vẽ của chặng lỗi. Không chuyển sang tuyến xe hoặc nối thẳng hai đầu.

Ví dụ thân yêu cầu cho cầu Thủ Thiêm

```json
{
  "origin": {"latitude": 10.788806, "longitude": 106.7167359},
  "destination": {"latitude": 10.7822406, "longitude": 106.7202574},
  "mode": "walking",
  "departure_at": "2030-10-01T06:30:00+07:00",
  "network_version": "hcmc-2026-12-16-6ad2875f886906f2"
}
```

## Dữ liệu và giới hạn

Dữ liệu © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), phát hành theo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Nguồn tải từ [Geofabrik Việt Nam](https://download.geofabrik.de/asia/vietnam.html), [bản ngày 16/12/2026](https://download.geofabrik.de/asia/vietnam/vietnam-261216.osm.pbf), mốc OSM `2026-12-16T21:21:18Z`. [Bản trích dùng để dựng đồ thị](../../deploy/valhalla/pilot.osm.pbf) được cung cấp theo cùng giấy phép.

- Phạm vi thử nghiệm bao quanh Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh và các lối lên cầu. Hai đầu chặng phải nằm trong khung kinh độ 106.665–106.730, vĩ độ 10.740–10.810. Khung chữ nhật có vùng đệm và không biểu diễn ranh giới hành chính.
- [Chương trình trích xuất](../../deploy/valhalla/extract.py) xác minh SHA-256 của tệp Việt Nam, giữ nguyên các đường có thẻ `highway` với ít nhất một nút trong khung, các nút được tham chiếu cùng thẻ rào chắn và các quan hệ hạn chế rẽ cục bộ. Tệp 1.220.136 byte có 74.776 nút, 21.294 đường và 210 quan hệ. `osmium check-refs -r` báo 0 tham chiếu thiếu.
- [Chương trình dựng đồ thị](../../deploy/valhalla/graph.py) kiểm tra SHA-256 của bản trích, dùng [pyvalhalla 3.9.3](https://pypi.org/project/pyvalhalla/3.9.3/) và tạo 4 tệp `.gph` trong ảnh Docker. Phiên bản gắn ngày dữ liệu với mã băm từ bản trích, phiên bản công cụ, tùy chọn dựng đồ thị, hồ sơ đi bộ và giới hạn tìm đường.
- [Hồ sơ Valhalla](https://valhalla.github.io/valhalla/api/route/api-reference/) dùng `pedestrian`, tốc độ cơ sở 5 km/h. Đợt thử này chọn `search_cutoff=35` m và `minimum_reachability=0` để hạn chế ghép điểm vào đường ở xa. Tọa độ giữa tòa nhà có thể không tìm được đường. Cần kiểm tra đúng vị trí lối vào khi đánh giá kết quả. API hỗ trợ cổng do người gọi chỉ định, chưa tự chọn cổng khác.

Để tạo lại bản trích từ đúng bản Việt Nam, dùng Python 3.13 với `osmium==4.4.0` trong môi trường riêng. Chạy lệnh sau với thư mục đầu ra mới, sau đó đối chiếu các mã SHA-256 trong `source.json` trước khi thay bản trích.

```powershell
python deploy/valhalla/extract.py .\vietnam-261216.osm.pbf .\pilot-rebuild
```

## Kiểm chứng

Từ thư mục gốc với môi trường phát triển API đã cài sẵn, chạy [bộ kiểm thử M2-04](../../apps/api/tests/test_m2_04_valhalla.py). Biến `M2_TEST_VALHALLA_URL` bật hai ca dùng dịch vụ thật. Các ca còn lại có thể chạy ngoại tuyến. Dùng phiên PowerShell riêng cho kiểm thử để tránh ghi đè cấu hình khởi động API. Dữ liệu tài khoản, cổng trong cơ sở dữ liệu và lịch trải nghiệm được tạo trong SQLite tạm.

```powershell
Push-Location apps/api
$env:APP_ENV = 'test'
$env:DATABASE_URL = 'sqlite://'
$env:ROUTING_PROVIDER = 'mock'
$env:M2_TEST_VALHALLA_URL = 'http://127.0.0.1:8002'
.\.venv\Scripts\python.exe -m pytest -q tests/test_m2_04_valhalla.py
Pop-Location
```

| Hạng mục | Kết quả |
|---|---|
| API | 914/914 ca qua hai nhóm. 899 ca có sẵn chạy riêng. Lượt kiểm tra tập trung đạt 89/89, gồm 15 ca mới của M2-04 và 74 ca chạy lại. Hai ca tích hợp gọi Docker trực tiếp qua HTTP. |
| Web | 26 kiểm thử Web và 4 kiểm thử giao diện đều đạt. Kiểm tra TypeScript và build Vite thành công. |
| Chrome | Dùng thành phần `TripMap` thật với phản hồi API dựng từ hình tuyến đã lưu và bản đồ nền giả lập. Đã kiểm tra chặng đi bộ xen kẽ xe máy, nguồn khi dùng lại tuyến, xóa đường cũ khi mất kết nối và hành vi khi tắt Valhalla. |
| Dịch vụ | Docker Compose xác thực cấu hình, dựng ảnh và báo `healthy`. Dịch vụ từ chối chế độ ô tô với HTTP 422. Điểm (10.7725, 106.698) không tìm được đường trong ngưỡng thử, trả mã 171. Ruff và `git diff --check` đều đạt. |

Còn cảnh báo thư viện OpenTelemetry và Starlette TestClient trong API. Vite cảnh báo một số gói sau khi rút gọn lớn hơn 500 kB. Chưa chạy thử bản đồ nền Goong trực tuyến hoặc kiểm chứng tại hiện trường. Chưa bắt đầu M2-05.
