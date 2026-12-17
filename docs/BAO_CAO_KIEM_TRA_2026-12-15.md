# Kiểm tra UrbanNexaAI ngày 15/12/2026 và kết quả sửa ngày 17/12/2026

## Kết quả sau khi sửa

**Hai lỗi làm gián đoạn giao dịch đã qua kiểm thử hồi quy với cổng thanh toán mô phỏng.** Chưa đủ dữ liệu và hạ tầng để xác nhận đặt chỗ, thanh toán thật. Ngày 17/12, kiểm tra lại SQLite ở chế độ chỉ đọc cho kết quả toàn vẹn `ok` và không có lỗi khóa ngoại. Cả 19.029 ca đang ghi `open` đều đã qua. Một đối tác quản lý 177 trải nghiệm đã xác minh vẫn thiếu tài khoản đối tác đang hoạt động.

| Phần hệ thống | Đã thay đổi và kiểm tra |
|---|---|
| Giữ chỗ và thanh toán | Phân biệt thông báo theo giao dịch và loại sự kiện. Thử hai giao dịch bị từ chối liên tiếp, mỗi giao dịch nhận thông báo lặp, cho cả MoMo và VNPay. Giữ chỗ không phát sinh lỗi khi thiếu người nhận. Danh mục và bộ lập lịch trừ các chỗ còn được giữ, trả lại chỗ khi hết hạn. |
| Dữ liệu và API | Khởi tạo SQLite mới bằng `alembic upgrade head`, chạy lại lần hai thành công. `/ready` kiểm tra sự hiện diện của ba bảng chính. Đã nối cờ M1–M5 vào API và giữ các đường dẫn đối soát thanh toán. Trang vận hành cảnh báo thiếu ca tương lai và thiếu tài khoản đối tác. |
| Web | Khôi phục câu hỏi sau đăng nhập, dùng đúng hành trình khi sửa bằng Chat, giữ ngày và giờ Việt Nam, chuyển địa điểm được chọn sang yêu cầu lập lịch. Các điểm không khớp duy nhất cần người dùng bỏ chọn. Đã kiểm tra cả ca địa điểm ghim xếp sau năm gợi ý khác. Khi Google tạm lỗi, giao diện ghi rõ điểm đánh giá đang hiển thị là bản đã lưu. |
| Portal | Tìm kiếm và phân trang trên máy chủ. Thao tác ẩn chỉ đổi trạng thái. Lưu nội dung trong Portal kiểm tra thời điểm cập nhật và trả `409 PLACE_CHANGED` khi biểu mẫu đã cũ. Sửa thông tin tổ chức của tài khoản điều hành, quyền quyết định yêu cầu đặt chỗ và xử lý lỗi đăng xuất mọi phiên. |
| Triển khai và tài liệu | Thu hẹp nội dung image API, điều chỉnh Compose, proxy, thư mục 3D và tệp mẫu staging. Thêm cấu hình Gyeongbokgung. Đối chiếu 122 mục của trang tài liệu với OpenAPI, hiện có 230 đường dẫn và 270 thao tác. Đã nâng `certifi` lên 2026.11.20 và `opentelemetry-api` lên 1.46.1 trong môi trường Python của dự án. |

### Bằng chứng kiểm tra lại

- Backend qua 828/828 ca trên Python 3.13.15, SQLite thử và dịch vụ giả lập. Phần giao diện dùng Node.js 24.20. Cấu hình dự án chỉ định Python 3.12 và Node.js 22. Hai cảnh báo về API thư viện sắp ngừng hỗ trợ liên quan đến OpenTelemetry và TestClient. Ruff, định dạng 26 tệp M0 và kiểm tra tương thích 81 gói Python đều đạt.
- Web qua 20/20 ca và 4/4 ca kiểm tra nền tảng giao diện. Thư viện dùng chung qua 9/9 ca. Đã build Web, Portal và trang tài liệu. Vite vẫn cảnh báo dung lượng JavaScript của Web và Portal.
- Chrome chạy bản build với FastAPI và SQLite tạm. Đã thử nhập câu hỏi trước đăng nhập, xem giờ địa điểm khi trình duyệt dùng UTC, sửa hành trình ba ngày, mở đúng hành trình trong Chat, tìm địa điểm thứ 501, lưu từ biểu mẫu cũ, ẩn sau khi tab khác đổi tên, đổi trạng thái tài khoản điều hành và hiển thị cảnh báo vận hành.
- Cấu hình Compose cho phát triển, staging và production đều hợp lệ. Kiểm tra với `FEATURE_M5_ENABLED=false` cho thấy cả ba cấu hình chuyển đúng giá trị vào API. Kiểm tra tệp mẫu triển khai và quét bí mật của dự án đều đạt. Một lần chạy gộp mang khóa JWT giả từ bước đọc Compose sang pytest gây lỗi khởi tạo. Khi tách môi trường để pytest tạo khóa thử hợp lệ, 13/13 ca triển khai, hợp đồng API và tích hợp đều đạt.
- Xem [kiểm thử hồi quy API](../apps/api/tests/test_system_regression.py), [kiểm tra hợp đồng API](../apps/api/tests/test_api_contract.py), [khởi tạo SQLite](../apps/api/tests/test_database_foundation.py) và [chuyển gợi ý từ Chat](../apps/web/src/components/trip/plannerTransfer.test.ts).

### Điều kiện còn thiếu trước khi thử giao dịch thật

1. Đối tác cần xác nhận lịch mới, sức chứa, bằng chứng còn hiệu lực và tài khoản xử lý yêu cầu. Không tự dời ca đã hết hạn hoặc cấp tài khoản trên dữ liệu hiện hữu. Chỉ số ca tương lai chỉ đếm ca mở và chưa kiểm tra mọi điều kiện đặt chỗ.
2. Docker Engine chưa chạy trên máy này. Cần chạy image với PostgreSQL/PostGIS, Redis, worker và proxy HTTPS, thử nhiều khách giữ cùng ca và kiểm tra lưu trữ 3D qua lần thay container. Cấu hình `TRUSTED_PROXY_IPS` theo mạng proxy thật.
3. Chưa kết nối thật đến MoMo, VNPay, SMTP, Web Push, định tuyến, OAuth, Meshy hoặc LLM. Chưa triển khai lên máy chủ.

---

## Ghi nhận ban đầu ngày 15/12/2026

Các mục 1–8 dưới đây mô tả mã nguồn và kết quả kiểm tra **trước khi sửa**. Tham chiếu số dòng được tính theo commit ban đầu.

Phạm vi gồm API FastAPI, cơ sở dữ liệu và quy trình nhập địa điểm, đặt chỗ, thanh toán, thông báo, Web, Portal, thư viện dùng chung, mô hình 3D, tài liệu API, CI và cấu hình triển khai. Mốc đối chiếu là nhánh `main`, commit `42787a3`.

**Khuyến nghị tạm hoãn phát hành chức năng đặt chỗ và thanh toán.** Có hai lỗi làm hỏng giao dịch trong các tình huống đã tái hiện ở môi trường thử. Riêng máy phát triển hiện không có khung giờ tương lai để thử trọn luồng giữ chỗ. Không suy rộng dữ liệu trên máy này ra hệ thống đang phục vụ người dùng.

## 1. Việc cần ưu tiên

| Mức | Phát hiện | Ảnh hưởng và hành động trước khi phát hành |
|---|---|---|
| Cao | Thông báo trùng khóa khi thanh toán lại | Có thể mất kết quả xử lý lần thất bại thứ hai. Sửa khóa theo giao dịch, thử lại cả thông báo mới và thông báo gửi lặp. |
| Cao | Giữ chỗ lỗi khi thiếu tài khoản nhận thông báo | Yêu cầu bị hủy trước khi ghi nhận. Quy định cách xử lý nhà cung cấp không có tài khoản đang hoạt động. |
| Cao | Docker có thể đóng gói cấu hình và cơ sở dữ liệu cục bộ | Loại dữ liệu ngoài mã nguồn trước khi build hoặc chia sẻ image từ máy phát triển. |
| Cao | Hệ thống báo sẵn sàng khi chưa có bảng dữ liệu | Bổ sung kiểm tra phiên bản lược đồ trước khi chuyển lưu lượng vào API. |
| Cao | Tắt mô-đun vẫn gọi được API | Không thể dựa vào các cờ M1–M5 để tạm ngừng chức năng khi vận hành. |
| Cao | Portal có thể ghi đè nội dung khi chỉ muốn ẩn địa điểm | Tách cập nhật trạng thái khỏi thao tác lưu nội dung. |
| Chặn thử nghiệm cục bộ | Hết khung giờ hợp lệ, khởi tạo SQLite trống lỗi | Cấp dữ liệu thử có thời hạn phù hợp và kiểm tra lại cách dựng môi trường mới. |

## 2. Dữ liệu hiện có trên máy

Đọc `apps/api/local_explorer.sqlite3` bằng SQLite ở chế độ chỉ đọc. Cấu hình ở thư mục gốc và `apps/api` đều trỏ tới tệp này khi khởi động từ thư mục API. Không chạy migration, seed hay ghi thử lên dữ liệu này.

| Hạng mục | Kết quả kiểm tra |
|---|---|
| Cấu trúc | 65 bảng, Alembic `0031_m0_frame_schema`. `quick_check` trả `ok`, `foreign_key_check` không trả dòng lỗi. |
| Địa điểm | 1.087 POI, gồm 1.076 đã xác minh và 11 đã ẩn. 99 POI dùng ảnh cục bộ, không thiếu tệp nào trong các đường dẫn đã kiểm tra. |
| Trải nghiệm | 187 trải nghiệm, gồm 177 đã xác minh và 10 đã ẩn. Cả 177 thuộc một nhà cung cấp đang hoạt động nhưng thiếu tài khoản có vai trò `provider` đang hoạt động. |
| Khung giờ | 19.929 dòng, gồm 900 đã hủy và 19.029 còn ghi `open`. Giờ kết thúc muộn nhất rơi vào 08/11/2026. Không có khung giờ nào còn hiệu lực ngày 15/12/2026. Có 19.029 bản ghi bằng chứng cho khung giờ đã hết hạn. |
| Dữ liệu nhập | 21.741 bản ghi ứng viên trong DB. Riêng tệp [GeoJSON đã làm giàu](../data/raw/hcmc_geojson_enriched_places.json) có 9.619 mã ngoài khác nhau, đủ 110/110 đường dẫn ảnh cục bộ trong Git. |

**Khung giờ đã hết hạn.** [API đặt chỗ](../apps/api/app/api/routes/bookings.py#L518) từ chối ca đã bắt đầu bằng `409 SLOT_NOT_BOOKABLE` và kiểm tra bằng chứng sức chứa. Trạng thái `open` không đủ để xác nhận có chỗ. Nên cảnh báo khi số ca có thể đặt trong các ngày tới bằng 0, cập nhật ca thật từ đối tác và dùng môi trường thử riêng cho dữ liệu mô phỏng. Chỉ thay đổi ngày hoặc trạng thái của ca cũ sẽ bỏ sót điều kiện xác minh.

## 3. Backend và giao dịch

### 3.1. Lần thanh toán thất bại tiếp theo có thể bị rollback

Đã tái hiện bằng FastAPI TestClient, SQLite tạm và cổng thanh toán giả lập. Khi bật cấu hình email trong thử nghiệm, tạo một lần thanh toán VNPay bị từ chối, mở lại thanh toán cho cùng đơn và nhận kết quả từ chối lần hai. Lần mở lại trả 200. Lúc xử lý kết quả tiếp theo, SQLAlchemy báo `IntegrityError` do khóa duy nhất của hàng đợi thông báo.

[Hàm xếp thông báo](../apps/api/app/services/notifications.py#L103) tạo khóa theo đơn và loại sự kiện. [Ràng buộc dữ liệu](../apps/api/app/models/entities.py#L546) không cho phép trùng khóa. Hai giao dịch riêng biệt đều tạo `payment_failed` trong [nhánh VNPay](../apps/api/app/api/routes/bookings.py#L294). [Nhánh MoMo](../apps/api/app/api/routes/bookings.py#L435) dùng cùng cơ chế và cần kiểm thử riêng.

**Tiêu chí sửa** — Hai giao dịch khác nhau phải lưu được kết quả riêng. Gửi lại cùng một thông báo từ cổng thanh toán chỉ làm phát sinh tối đa một lần gửi cho mỗi kênh. Nên dùng mã giao dịch hoặc mã sự kiện bất biến trong khóa, cho cả email và Web Push.

### 3.2. Giữ chỗ lỗi khi không có người nhận phía đối tác

Đã dùng dữ liệu thử trong [test_bookings.py](../apps/api/tests/test_bookings.py), giữ nhà cung cấp hoạt động và tắt tài khoản nhân viên duy nhất. `POST /api/bookings` gặp `AttributeError` khi đọc `destination.role`, ngay cả khi tắt Web Push. [Hàm tìm người nhận](../apps/api/app/services/notifications.py#L79) có thể trả về `None`. [Tham số URL](../apps/api/app/services/notifications.py#L113) được tính trước khi hàm gửi kiểm tra người nhận, ngay trước [lệnh commit đơn giữ chỗ](../apps/api/app/api/routes/bookings.py#L548).

**Tiêu chí sửa** — Nếu nghiệp vụ cho phép dùng email của cơ sở, bỏ qua push khi thiếu người nhận. Nếu bắt buộc có nhân viên trực, trả lỗi nghiệp vụ rõ ràng trước khi tạo đơn. Thử cả hai trường hợp bật và tắt thông báo. Với dữ liệu cục bộ, lỗi này có thể xuất hiện sau khi bổ sung các ca hợp lệ.

### 3.3. Các cờ tắt mô-đun chưa chặn API

Đặt cả năm cờ `FEATURE_M1_ENABLED` đến `FEATURE_M5_ENABLED` về `false` trên ứng dụng thử. Trang gốc phản ánh đúng giá trị, nhưng `/api/pois`, `/api/chat/status`, `/api/models-3d/calibration` và `/api/payments/status` vẫn trả 200. [Tài liệu](CONTINUOUS_INTEGRATION.md#L39) quy định trả `503 FEATURE_DISABLED`. [Hàm gắn router](../apps/api/app/api/router.py#L96) chưa gắn điều kiện vào các nhóm API. [Bài test hiện tại](../apps/api/tests/test_milestone_integration.py#L86) kiểm tra ứng dụng thu nhỏ.

**Tiêu chí sửa** — Gắn kiểm tra tại router và chạy thử trên ứng dụng chính cho từng cờ. Xác định riêng cách xử lý các giao dịch đang chờ đối soát trước khi tắt luồng thanh toán.

### 3.4. SQLite mới không chạy được hướng dẫn khởi tạo

Đã tái hiện với `APP_ENV=test`, `DATABASE_URL=sqlite://` và `python -m alembic upgrade head`. [Migration đầu tiên](../apps/api/migrations/versions/0001_initial.py#L132) thực thi `CREATE EXTENSION IF NOT EXISTS postgis`, làm SQLite báo lỗi tại `EXTENSION`. [README gốc](../README.md#L200) và [README API](../apps/api/README.md#L129) hướng dẫn dùng SQLite rồi chạy Alembic. Test nâng cấp [bản sao SQLite](../apps/api/tests/test_database_foundation.py#L158) không bao phủ khởi tạo từ số 0.

**Tiêu chí sửa** — Cung cấp quy trình khởi tạo SQLite riêng nếu tiếp tục hỗ trợ, hoặc hướng dẫn rõ việc dùng PostGIS khi dựng mới. Kiểm thử từ DB trống trong CI và cập nhật đầu migration từ 0030 thành 0031 trong hướng dẫn.

Với cấu hình PostgreSQL, lệnh xuất SQL ngoại tuyến `alembic upgrade head --sql` dừng ở [migration 0002](../apps/api/migrations/versions/0002_team_database_architecture.py#L69) do cần truy vấn cấu trúc DB đang chạy. Chưa kiểm tra được nâng cấp trực tiếp trên PostGIS.

### 3.5. Danh sách hiển thị số chỗ cao hơn số có thể giữ

Trên ca thử có hai chỗ, giữ cả hai thành công rồi truy vấn ở phiên khác. Danh sách vẫn gợi ý ca đó cho nhóm hai người và API khung giờ vẫn trả `available_reported=2`. [Bộ lọc danh sách](../apps/api/app/services/experience_service.py#L75) và [API khung giờ](../apps/api/app/api/routes/catalog.py#L223) không trừ số đang giữ. [Trang trải nghiệm](../apps/web/src/pages/ExperiencePage.tsx#L66) dùng số này làm số còn trống. [Luồng tạo đơn](../apps/api/app/api/routes/bookings.py#L529) có trừ số đang giữ, nên khách có thể thấy còn chỗ nhưng bước xác nhận bị từ chối. Chưa ghi nhận đặt vượt sức chứa trong ca thử này.

**Tiêu chí sửa** — Trả thêm số chỗ thực còn lại, dùng cùng quy tắc cho danh sách, gợi ý và tạo đơn. Sau khi giữ cả hai chỗ, ca không xuất hiện khi lọc theo nhóm hai người. Sau khi hủy hoặc hết hạn, số chỗ được cập nhật trở lại.

### 3.6. Bộ lọc thời gian chưa xử lý nhất quán múi giờ

Đã tái hiện lỗi so sánh thời gian có và không có múi giờ khi gọi `GET /api/experiences` với `start_at` hoặc `end_at` thiếu độ lệch UTC, khi có ca phù hợp. [Tham số đầu vào](../apps/api/app/api/routes/catalog.py#L85) dùng `datetime`, [bộ lọc](../apps/api/app/services/experience_service.py#L81) so sánh trực tiếp. Nên thống nhất đầu vào có múi giờ và trả 422 nếu thiếu, hoặc quy định múi giờ mặc định rồi chuẩn hóa trước khi lọc.

### 3.7. Điểm đánh giá biến mất khi dịch vụ ngoài tạm thời lỗi

Giả lập một địa điểm có điểm 4,6 đã hết hạn bộ nhớ đệm. Lần làm mới gặp lỗi vẫn trả 4,6, nhưng truy vấn lại sau một phút trả về trống. [Mã xử lý lỗi](../apps/api/app/services/external_ratings.py#L130) chuyển trạng thái thành `error` trong khi [hàm đọc lại](../apps/api/app/services/external_ratings.py#L75) chỉ nhận `ok`. Nên lưu thời điểm lấy thành công riêng với lần thử gần nhất và quy định rõ khoảng thời gian được phép hiển thị điểm cũ.

## 4. Web và Portal

| Phát hiện | Bằng chứng và cách kiểm lại | Hướng sửa |
|---|---|---|
| Mất câu hỏi sau đăng nhập | Trên Chrome, nhập câu hỏi tại trang chủ khi chưa đăng nhập. URL trước khi đăng nhập có `/chat?prompt=…`, sau đăng nhập chỉ còn `/chat` và bản nháp trống. [Trang chủ](../apps/web/src/pages/HomePage.tsx#L151), [liên kết đăng nhập](../apps/web/src/pages/TripChatPage.tsx#L403), [điểm chuyển hướng](../apps/web/src/pages/AuthPage.tsx#L35). | Giữ bản nháp qua bước đăng nhập, khôi phục một lần và thử cả tài khoản đã có lịch sử. |
| Chọn giữ điểm từ Chat nhưng yêu cầu lập lịch không đổi | Theo mã, [nút chọn](../apps/web/src/pages/PlannerPage.tsx#L830) đổi [selectedRouteStopIds](../apps/web/src/journey.tsx#L218). [Yêu cầu gợi ý](../apps/web/src/pages/PlannerPage.tsx#L389) lấy `trip.selected` và `lockedPois`. Thử chọn rồi bỏ cùng một điểm và so sánh hai yêu cầu. | Ánh xạ mã điểm của Chat sang POI hoặc trải nghiệm mà API nhận. Báo rõ khi không thể ánh xạ. |
| Sửa hành trình bằng Chat có thể mở nhầm chuyến | [Nút sửa](../apps/web/src/pages/ItineraryPage.tsx#L596) gửi `editItinerary`. [Trang Chat đang được dùng](../apps/web/src/router.tsx#L17) đọc `prompt` và [tự mở chuyến gần nhất](../apps/web/src/pages/TripChatPage.tsx#L77). | Ưu tiên mã chuyến cần sửa và kiểm thử tài khoản có từ hai chuyến. |
| Ngày lịch trình có thể lùi một ngày | [Web](../apps/web/src/pages/PlannerPage.tsx#L367) đổi 06 giờ 30 ngày 20/12 tại Việt Nam thành 23 giờ 30 ngày 19/12 UTC. [Backend](../apps/api/app/services/planner_service.py#L602) lấy ngày trực tiếp từ thời gian UTC. | Lấy ngày sau khi chuyển về múi giờ địa phương. Thử ranh giới 00 giờ, 06 giờ 59 và 07 giờ. |
| Portal chỉ tìm trong 500 địa điểm | Chrome với 506 POI thử nhận `X-Total-Count=506`, giao diện không thấy điểm ở cuối danh sách dù truy vấn trực tiếp theo tên trả một kết quả. Với DB cục bộ có 587 dòng nằm ngoài lượt tải đầu. [Client](../apps/portal/src/lib/api.ts#L136), [trang quản trị](../apps/portal/src/pages/admin/AdminPlacesPage.tsx#L26), [API](../apps/api/app/api/routes/places_admin.py#L63). | Chuyển tìm kiếm, bộ lọc và phân trang sang API, dùng `offset`, `limit`, `q` và tổng từ header. |
| Ẩn địa điểm ghi đè dữ liệu vừa sửa | Đã mở biểu mẫu trên Chrome, đổi tên thành `UpdatedOtherTab` bằng một yêu cầu riêng được xác nhận 200 rồi bấm [Ẩn](../apps/portal/src/pages/admin/AdminPlaceEditorPage.tsx#L52) trên biểu mẫu cũ. Đọc lại thấy trạng thái `hidden` nhưng tên quay về `Example 1`. API [lưu nội dung](../apps/api/app/api/routes/places_admin.py#L132) và [lưu trạng thái](../apps/api/app/api/routes/places_admin.py#L150) trong hai giao dịch. | Gọi riêng lệnh ẩn. Kiểm tra phiên bản dữ liệu trước khi lưu chỉnh sửa và thử bằng hai tab. |
| Không khóa hoặc mở khóa được tài khoản điều hành | [Portal](../apps/portal/src/pages/admin/AdminUsersPage.tsx#L132) thiếu `operator_org_id`. Trên Chrome, quản trị viên tắt trạng thái hoạt động của tài khoản điều hành thử rồi bấm Lưu thay đổi. [API](../apps/api/app/api/routes/admin.py#L571) trả `422 OPERATOR_ORG_REQUIRED`. | Giữ mã tổ chức hiện tại khi chỉ đổi trạng thái. Cho phép chọn tổ chức khi đổi vai trò. |
| Đăng xuất mọi thiết bị có thể thất bại âm thầm | [Trang tài khoản](../apps/portal/src/pages/AccountPage.tsx#L102) bỏ qua lỗi `logoutAll` rồi đăng xuất cục bộ. [Đăng xuất một phiên](../apps/api/app/api/routes/auth.py#L229) và [thu hồi mọi phiên](../apps/api/app/api/routes/auth.py#L339) có tác dụng khác nhau. | Báo rõ nếu chưa thu hồi được các phiên khác và cho phép thử lại. |
| Ảnh địa điểm không hiển thị qua máy chủ Portal | [Vite](../apps/portal/vite.config.ts#L13) chuyển `/images/places/` sang Web, [Nginx Portal](../apps/portal/nginx.conf#L8) thiếu quy tắc này. Khi mô phỏng cách phục vụ SPA, URL ảnh trả 200 với `text/html`. | Dùng chung nguồn ảnh hoặc thêm proxy đúng đường dẫn. Kiểm tra cả mã HTTP và kiểu nội dung ảnh. |
| Lịch nhiều ngày bị đặt lại thành một ngày khi sửa | [Trang sửa](../apps/web/src/pages/PlannerPage.tsx#L147) gán cả hai giá trị thời lượng về 1. | Suy ra số ngày từ ngày đi và hạn về theo múi giờ địa phương. |
| Giao diện đối tác hiện nút vượt quyền | [Trang đặt chỗ](../apps/portal/src/pages/partner/PartnerBookingsPage.tsx#L102) hiển thị thao tác quyết định cho người có quyền đọc. [API](../apps/api/app/api/routes/bookings.py#L750) kiểm tra quyền quyết định. | Chỉ hiện nút nếu có `provider:booking_decide` và duy trì kiểm tra phía máy chủ. |

## 5. Đóng gói, triển khai và vận hành

Các phát hiện dưới đây dựa trên tệp cấu hình trong Git và cấu trúc thư mục cục bộ. Docker Compose đã kiểm tra được cấu hình, Docker Engine trên máy chưa chạy. Chưa có kết luận về image đã phát hành hoặc máy chủ đang phục vụ người dùng.

1. **Loại dữ liệu riêng trước khi build API.** [Dockerfile](../apps/api/Dockerfile#L13) dùng `COPY . .` trong thư mục `apps/api`. [Danh sách loại trừ](../apps/api/.dockerignore#L1) chỉ bỏ môi trường ảo và một số tệp bộ nhớ đệm. Máy này có `.env`, `.local-secrets/`, SQLite và các bản sao trong cùng thư mục. Quét Git không bao phủ các tệp này. Nên loại `.env*`, `.local-secrets/`, `*.sqlite*`, `*.db` và các tệp sao lưu, đồng thời chỉ sao chép thư mục cần chạy. Kiểm tra danh sách tệp trong image trước khi đưa lên registry. Xem [cách Docker xác định tập tệp đầu vào](https://docs.docker.com/build/concepts/context/#dockerignore-files) và [quy tắc COPY](https://docs.docker.com/reference/dockerfile/#copy).
2. **Khởi tạo staging thiếu tệp và sai độ sâu đường dẫn.** [Dịch vụ staging-seed](../docker-compose.staging.yml#L104) chỉ build từ `apps/api`. Trong image, đường dẫn `/app/scripts/seed_staging_shared.py` chỉ có ba phần tử cha, chỉ số từ 0 đến 2. [Mã khởi tạo](../apps/api/scripts/seed_staging_shared.py#L35) truy cập `parents[3]` và đọc tệp mẫu ngoài thư mục build. Cần truyền đường dẫn tường minh, đóng gói hoặc mount tệp mẫu và thử chạy khởi tạo hai lần trên staging trống.
3. **Cộng tác thời gian thực qua HTTPS.** [Web](../apps/web/src/hooks/useItineraryCollaboration.ts#L51) dùng WebSocket. [Nginx của Web](../apps/web/nginx.conf#L7) chuyển tiếp kết nối, còn [proxy HTTPS bên ngoài](../deploy/nginx/urbannexa.https.conf#L52) thiếu hai header nâng cấp kết nối. Cần kiểm tra phản hồi 101 và đồng bộ hai trình duyệt qua toàn bộ chuỗi proxy. Xem [hướng dẫn WebSocket của Nginx](https://nginx.org/en/docs/http/websocket.html).
4. **Hạn mức có thể bị gộp cho nhiều khách.** [API](../apps/api/app/core/client_ip.py#L20) dùng địa chỉ kết nối hoặc chuỗi `X-Forwarded-For` từ proxy tin cậy. [Cấu hình Web](../apps/web/nginx.conf#L19) và [Portal](../apps/portal/nginx.conf#L8) đặt `X-Real-IP` nhưng không tạo chuỗi này. Với đường đi qua Web hoặc Portal trong cấu hình mẫu và không có tầng khác cung cấp địa chỉ khách, nhiều người có thể dùng chung hạn mức đăng nhập [10 yêu cầu/phút](../docker-compose.prod.yml#L43). Chuẩn hóa cách chuyển tiếp địa chỉ và kiểm thử bằng hai máy khách độc lập.
5. **Thông báo nền.** [Worker](../apps/api/scripts/worker.py#L95) cần PostgreSQL để xử lý hàng đợi. Cấu hình staging không truyền SMTP cho worker, cả staging lẫn production chưa truyền bộ biến `WEB_PUSH_VAPID_*` cho API và worker. [API đăng ký](../apps/api/app/api/routes/push_notifications.py#L41) kiểm tra cấu hình trước khi nhận đăng ký. Nếu đưa các kênh này vào sử dụng, cần cấp cấu hình riêng và thử gửi bằng dịch vụ giả lập. Kiểm tra được `/ready` chưa chứng minh worker gửi được thông báo.
6. **Mô hình 3D và dữ liệu hiệu chỉnh.** [Mã hiệu chỉnh](../apps/api/app/api/routes/models_3d.py#L265) và [Meshy](../apps/api/app/services/meshy.py#L23) ghi dữ liệu ra các thư mục riêng. [Compose production](../docker-compose.prod.yml#L106) chỉ gắn `/models` ở chế độ đọc. Cần nơi lưu bền vững cho dữ liệu được cập nhật. [Job Docker trong CI](../.github/workflows/ci.yml#L266) không tải Git LFS như [job Web](../.github/workflows/ci.yml#L98), nên build có thể qua dù chỉ có tệp con trỏ 133–134 byte. Nên xác nhận định dạng GLB trong image.
7. **Cấu hình Docker trên máy đang chọn SQLite.** Đã kiểm tra cấu hình sau khi Compose áp dụng các biến cục bộ. Cả [API](../docker-compose.yml#L36) và [worker](../docker-compose.yml#L138) đều nhận URL SQLite dù Compose khởi tạo dịch vụ PostgreSQL. [Worker](../apps/api/scripts/worker.py#L24) từ chối chạy từng lượt khi DB không phải PostgreSQL. Nên tách cấu hình chạy trực tiếp khỏi cấu hình Compose, bảo đảm API và worker dùng chung PostgreSQL, rồi thử xử lý một hàng trong hàng đợi. Không chuyển DB hay thay đổi tệp môi trường trong lần rà soát này.
8. **Kiểm tra sẵn sàng không phát hiện thiếu bảng.** Đã thử FastAPI trên SQLite tạm có 0 bảng, tắt Redis. Cả `/health` và `/ready` trả 200, nhưng `/api/pois`, `/api/experiences` và `/api/content/home` cùng trả 500. [Mã kiểm tra](../apps/api/app/api/routes/health.py#L24) chỉ chạy `SELECT 1` để xác nhận kết nối DB. Nên giữ `/health` đơn giản và yêu cầu `/ready` kiểm tra thêm phiên bản migration tương thích hoặc sự tồn tại của các bảng bắt buộc.

## 6. Mô hình, tài liệu và thư viện

**Mô hình AI.** Trong cấu hình thử mặc định, bộ xếp hạng trả `rule_baseline`, mô hình ngập dùng cho vận hành chưa được cấu hình. Bộ thử nghiệm [DATA_ngay17](../models/dataset-17-experiment/MODEL_CARD.md) dùng dữ liệu mô phỏng. Với scikit-learn 1.9.1, kiểm tra dừng khi nạp mô hình ngập với lỗi thiếu `_loss`. Chạy lại trong thư mục tạm bằng scikit-learn 1.8.0 theo [tệp phụ thuộc của thử nghiệm](../apps/api/requirements-dataset17-training.txt#L4) và LightGBM 4.7.0 đã đạt 8 mẫu xếp hạng và 8 mẫu ngập. API từ chối triển khai cả hai mô hình đúng mục đích. Nên duy trì môi trường riêng cho thí nghiệm này.

**Mô hình 3D.** Cả 9 tệp GLB cục bộ có phần đầu glTF 2 và độ dài đúng, tổng 847.153.728 byte. API trả 404 cho `/api/models-3d/calibration/gyeongbokgung`, dù [Web có cấu hình dự phòng](../apps/web/src/components/3d/landmark/types.ts#L129). Muốn lưu hiệu chỉnh dùng chung cần đăng ký mã này với [API](../apps/api/app/api/routes/models_3d.py#L271).

**Hợp đồng API.** OpenAPI sinh từ ứng dụng và [bản lưu trong Git](openapi.json) khớp 230 đường dẫn, 269 cặp phương thức và đường dẫn. Kiểm tra tĩnh 144 cặp trích xuất từ Portal không thấy lệch đường dẫn hoặc phương thức. Việc kiểm tra này không bao phủ cấu trúc dữ liệu gửi kèm hoặc quyền của từng tài khoản. [Trang tài liệu](../docs-site/src/data/api.ts#L135) có 17 trong 122 mục lệch, thuộc các nhóm khôi phục tài khoản, chuyến đi, điều hành tour, Meshy, câu chuyện địa danh, đánh giá và Web Push. Ví dụ trang này ghi `/api/auth/recover/request` và `/api/auth/recover/confirm`, còn [API](../apps/api/app/api/routes/auth.py#L236) dùng `/api/auth/password/forgot` và `/api/auth/password/reset`. Nên sinh danh mục từ OpenAPI hoặc kiểm tra chéo khi build tài liệu.

**Thư viện Python trên máy.** Kiểm tra `pip-audit` đối với 66 gói đã cài thuộc danh sách API, huấn luyện xếp hạng và phụ thuộc mặc định tìm thấy 3 mã cảnh báo riêng biệt trên 2 gói. Kết quả thô có 4 dòng do một mã lặp. Cần đối chiếu phiên bản thực tế trong image khi triển khai.

| Gói cục bộ | Phiên bản đã có bản vá theo cảnh báo | Nguồn |
|---|---|---|
| `certifi 2026.7.22` | 2026.10.18 | [PYSEC-2026-4320](https://osv.dev/vulnerability/PYSEC-2026-4320) |
| `opentelemetry-api 1.45.0` | 1.45.2 cho cả hai cảnh báo | [CVE-2026-114603](https://osv.dev/vulnerability/CVE-2026-114603), [CVE-2026-126360](https://osv.dev/vulnerability/CVE-2026-126360) |

Khi cài mới `requirements.txt` và `requirements-dev.txt` vào môi trường Python 3.12.15 độc lập, hai gói trên được chọn ở phiên bản `2026.11.20` và `1.46.1`. Do đó các cảnh báo trên gắn với phiên bản cũ trên máy. Nên cập nhật môi trường cục bộ sau khi kiểm tra tương thích và lưu danh sách phiên bản thực tế cho mỗi lần phát hành.

**Hiệu năng tải trang.** Vite cảnh báo tệp JavaScript chính của Web khoảng 2.433 kB sau khi rút gọn, khoảng 680 kB gzip. Portal có hai tệp khoảng 839 và 649 kB. Nên tách phần xem 3D và các trang lớn theo đường dẫn, đo lại lần tải đầu trên điện thoại trước khi quyết định ngưỡng dung lượng.

## 7. Bằng chứng kiểm thử

| Hạng mục | Kết quả |
|---|---|
| Web | TypeScript đạt, 18/18 bài kiểm thử đạt, Vite build thành công. |
| Portal và trang tài liệu | Portal qua TypeScript, cả hai build thành công. Hai ứng dụng chưa khai báo lệnh `test` riêng. |
| Giao diện dùng chung | 4/4 bài kiểm tra cấu trúc, thương hiệu, route và mã thiết kế đạt. |
| Thư viện dùng chung | TypeScript đạt. 9/9 bài kiểm thử client, trạng thái và hợp đồng mô-đun đạt. |
| Kiểm tra tĩnh API | `pip check` và Ruff đạt. Kiểm tra nghiêm ngặt, định dạng 26 tệp theo danh sách M0 của CI đạt. Alembic có một đầu migration. |
| Kiểm thử backend | 814 bài pytest đạt, 3 cảnh báo trong 20 phút 43 giây. Chạy với `APP_ENV=test`, `DATABASE_URL=sqlite://` và `ROUTING_PROVIDER=mock`. |
| Cài mới Python 3.12.15 | 66 gói tương thích. Chạy lại 8 bài trong `test_health.py`, `test_api_contract.py` và `test_milestone_integration.py` đạt 8/8. Một cảnh báo về việc Starlette sắp ngừng hỗ trợ dùng `httpx` với TestClient. Đây là tập con của bộ kiểm thử backend. |
| [Bộ kiểm thử chấp nhận](../scripts/run_release_acceptance.py) | Đúng 50/50 trường hợp khả thi và 10/10 trường hợp bất khả thi. 62 yêu cầu được đo, không có 5xx. p50 122,03 ms, p95 248,45 ms, p99 1.331,9 ms. Thử sao lưu và khôi phục SQLite mẫu giữ nguyên số dòng của bốn nhóm dữ liệu được kiểm đếm. |
| Trình duyệt | Chrome chạy các bản build mới với FastAPI trên loopback, DB SQLite tạm, khóa và tài khoản thử. Đăng nhập thành công cho khách du lịch, quản trị viên, đối tác và điều hành tour. Đã mở trang tổng quan từng vai trò của Portal và trang tài liệu. Trang chủ, khám phá, lập lịch không tràn ngang ở khung nhìn 390 × 844. |
| Trạng thái hệ thống | `/health` trả `ok`, `/ready` trả `ready` với DB thử và `redis=not_required`. Lần chạy này không xác nhận được Redis. |
| Kiểm tra Git và cấu hình | Script của dự án liệt kê 1.288 tệp Git, không báo tên tệp nhạy cảm hoặc chuỗi trùng mẫu. [Script](../scripts/secret_scan.py#L44) bỏ qua tệp lớn hơn 2 MiB và tệp không đọc được dạng văn bản. Các mẫu triển khai, tệp JSON/YAML được CI quy định và ba cấu hình Docker Compose chính đều qua kiểm tra cú pháp với giá trị thử. |
| Thư viện JavaScript | `npm audit --omit=dev` trả 0 cảnh báo cho Web, Portal và trang tài liệu. |

Các phép đo dùng máy phát triển Windows, Node.js 24.20.0, npm 11.19.0 và Python 3.13.15 trong môi trường API có sẵn. Dự án chỉ định Node 22 và Python 3.12. Độ trễ trên đây chỉ có ý nghĩa tham khảo cho lần chạy ở máy này. Các tình huống lỗi kiểm tra bổ sung nằm ngoài 60 tình huống chấp nhận.

**Giới hạn kiểm chứng.** Chưa chạy container, PostgreSQL/PostGIS, Redis, worker nền, Nginx HTTPS hoặc kiểm thử tải đồng thời trên hạ tầng thật. Các luồng trình duyệt sử dụng tệp build và cơ chế trả trang SPA cục bộ. Đã chặn truy cập dịch vụ bên ngoài trong luồng này. Chưa xác minh kết quả định tuyến, LLM, gửi thư, Web Push, OAuth, Meshy hoặc thanh toán trực tiếp với nhà cung cấp. Không thay đổi mã chạy, cấu hình hay dữ liệu nghiệp vụ.

## 8. Thứ tự kiểm tra lại sau khi sửa

1. Dựng DB thử trống, chạy migration và nạp dữ liệu hai lần. Xác nhận có ca tương lai hợp lệ và tài khoản nhận yêu cầu của đối tác.
2. Dùng hai khách thử cạnh tranh cùng số chỗ. Kiểm tra giữ, hủy, hết hạn, từ chối thanh toán, thanh toán lại và nhận trùng thông báo. Đối chiếu trạng thái đơn, giao dịch và hàng đợi.
3. Trên Portal, thử sửa ở hai tab, tìm POI ngoài 500 dòng đầu và khóa tài khoản điều hành. Trên Web, theo dõi một hành trình từ câu hỏi trước đăng nhập đến lịch nhiều ngày có điểm bắt buộc.
4. Build từ bản lấy mã mới có Git LFS. Kiểm tra danh sách tệp trong image, chạy với PostGIS và Redis, xác minh giới hạn yêu cầu độc lập giữa hai khách, đồng bộ WebSocket, thông báo nền và dữ liệu 3D sau khi thay container.

