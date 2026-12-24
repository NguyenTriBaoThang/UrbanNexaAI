# Kiểm tra giao diện bằng trình duyệt

> Ảnh và số liệu trong tài liệu này thuộc bản cinematic trước. Bản tháng 12/2026 đã chạy lại `scripts/check-cinematic.mjs` trên bản build: 12 tổ hợp (6 kích thước, sáng tiếng Việt và tối tiếng Anh giảm chuyển động) đều đạt, không lỗi trang, không tràn ngang, CLS tối đa 0,005. Chưa chụp lại bộ ảnh theo vai trò với dữ liệu thật.

## Môi trường và phạm vi

Đã chạy Chrome headless qua Playwright trên Windows với Web, Portal và FastAPI thật. Trước khi kiểm thử, tạo bản sao SQLite của dữ liệu phát triển và tài khoản thử riêng theo vai trò. Dữ liệu đối tác, quản trị và phiên đăng nhập dùng môi trường cục bộ. Các ô dữ liệu và phần nhập nhạy cảm trên ảnh Portal được che. Một số màn hình cũ được chụp trong lúc chờ dữ liệu. Hai ảnh điều khiển bản đồ và hai ảnh chat được kiểm tra lại trên Vite dev. Một ảnh desktop đang tải mô hình nặng, có thể xem bản tải xong ở mục bản đồ bên dưới. Ảnh thể hiện trạng thái quan sát, không đảm bảo mọi cặp có cùng dữ liệu và cùng thời điểm.

- [85 ảnh trước](assets/redesign/before) và [110 ảnh sau](assets/redesign/after) gồm 80 trường hợp ở 1440 px và các mẫu bổ sung ở 390 px. Route chuyển tiếp và bí danh nằm trong [kiểm kê](PAGE_INVENTORY.md). Tên tệp dùng vai trò, đường dẫn rút gọn, chiều rộng, theme.
- [108 ảnh responsive](assets/redesign/responsive) và [ma trận](assets/redesign/responsive/matrix.json) gồm 9 màn hình × 6 chiều rộng × 2 giao diện. Trang chủ, địa điểm, đăng nhập, trợ lý, lập lịch nhiều ngày, planner, trang quản trị, đặt chỗ đối tác và báo giá. Kích thước CSS 360×800, 390×844, 768×1024, 1024×768, 1440×900, 1920×1080. Tái sử dụng tab khi resize trong nhóm. Có kiểm tra riêng khi mở mới ở từng độ rộng trên trang chủ.
- Kết quả từng lượt có trong [checks.json](assets/redesign/after/checks.json). Trang có /qa-invalid kiểm tra mã không hợp lệ. HTTP 404 có chủ đích với token và mã sai. Tại auth công khai trên Portal, /auth/me có thể trả 401 và link xác thực thiếu token trả 422. Không xem đây là bằng chứng link hợp lệ hoạt động.
- Trong đợt hàng loạt, chặn tài nguyên ngoài localhost để tránh gửi thông tin và hạn chế tải nền. Kiểm tra bản đồ riêng cho phép các host Goong của ứng dụng. Các ảnh bản đồ trống trong ma trận cần đối chiếu với lượt [tìm đường trực tuyến](assets/redesign/after/traveler-directions-1440-light.webp) và [bản đồ AI](assets/redesign/flows/trip-map.webp).

## Ba vòng quan sát và chỉnh sửa

| Vòng | Bằng chứng và sửa đổi |
|---|---|
| 1 · Cấu trúc trang chủ | [Trước](assets/redesign/before/guest-home-1440-light.webp) và [sau](assets/redesign/after/guest-home-1440-light.webp). Chuyển thông báo khỏi ảnh bìa, sửa độ sáng header, khoảng cách tiêu đề, điểm mở Bitexco và thu gọn điều hướng. Đối chiếu cách đặt tên địa danh của Mostar và ô nhập của Wandor với bản E. |
| 2 · Nhiều vai trò | Phát hiện chân trang khó đọc, 168 nhãn trên biểu đồ không hợp lệ, vùng bảng không nhận focus và tên link bị ẩn trên mobile. Sửa nhãn, màu, focus và phân cấp tab. [Portal tối](assets/redesign/after/admin-admin-390-dark.webp) · [Danh mục](assets/redesign/after/guest-places-1440-light.webp). |
| 3 · Dữ liệu và tương tác | Rà lại sau khi tải API. Sửa 422 ở bản đồ, tránh hiển thị thời tiết mặc định, hiển thị rõ nguồn mô phỏng, xử lý tranh chấp ghi SQLite. Sửa trang đối tác quá lớn và vị trí MapBot gần nút gửi, thử lại các tuyến có phát hiện. [Slot](assets/redesign/after/provider-partner-experiences-1440-light.webp) · [Trợ lý](assets/redesign/after/traveler-chat-390-dark.webp). |

## Kiểm thử có thao tác

- [Khung trưng bày](assets/redesign/studio) tải 6 GLB và bờ biển đều HTTP 200. Đã đổi mô hình, xoay trái, đổi sáng tối, xem địa cầu, đóng khung và kiểm tra còn 0 canvas trong Exhibit. Tắt WebGL trong trình duyệt thử để kiểm tra [ảnh tĩnh](assets/redesign/studio/static-fallback-390.webp). Cảnh 06 tải được ba liên kết trải nghiệm từ API.
- [Bản đồ](assets/redesign/flows/guest-map-3d-1440-light.webp) chuyển được 2D rồi 3D. /api/routing/context trả 200. Chọn Chợ Bến Thành và Dinh Độc Lập, bấm tìm đường, gặp hai phản hồi chọn cổng 200 và route/detailed 200, quan sát một đường Leaflet. Thời gian và khoảng cách là kết quả tại thời điểm thử.
- [Concierge](assets/redesign/flows/traveler-chat-1440-light.webp) gửi câu hỏi về cà phê gần Dinh Độc Lập. Endpoint /api/chat/concierge trả JSON 200. [Lịch trình nhiều ngày](assets/redesign/flows/trip-3m.webp) nhận nguyên văn câu nhập từ ảnh bìa, trả qua hai phản hồi SSE 200. Khi giữ khóa ghi trên SQLite thử 7,5 giây, lần gửi đầu vẫn sang bước hỏi phương tiện sau khoảng 8,8 giây. Chọn thuê xe máy cho Sài Gòn 2 ngày, 2 người, cà phê và lịch sử. Tổng dự kiến 2.860.720 trên 3.000.000 đồng, còn 139.280 đồng, chưa gồm vé đến và rời thành phố. Đây là một ca kiểm tra, không đảm bảo mọi lịch đều khả thi.
- Trang đối tác có 177 trải nghiệm. Trước sửa, việc dựng cùng lúc toàn bộ slot gây treo tab khi chụp. Sau sửa, ghi nhận 48 hàng trên trang đầu, đổi dải 1–6 thành 7–12 và quay lại, đổi trang khung giờ, tìm Dinh Độc Lập còn một kết quả. Thành công tại 1440 và 390 px. Không thay giá hay số chỗ.
- Đã mở trang chi tiết trải nghiệm, trang quản lý đặt chỗ, khung giờ, lịch sử và các trạng thái lỗi. Test nghiệp vụ đặt chỗ qua API thử nghiệm. Chưa đi hết luồng trả tiền, xác nhận nhà cung cấp, đăng nhập OAuth, MFA thực, vận hành PostGIS hoặc báo giá hợp lệ trên trình duyệt.

## Cách kiểm tra lại

Chạy app theo README. Với Chrome và playwright-core trên máy, đặt PLAYWRIGHT_PATH trỏ tới thư mục package khi chưa có trong node_modules. WEB_URL mặc định là http://127.0.0.1:8080/. QA_OUT trỏ tới thư mục lưu kết quả. Lệnh bên dưới kiểm tra riêng trang chủ, cả hai ngôn ngữ, phim nền và nút dừng, ô nhập, chuyển sang chat, theme, GLB và overflow. Bộ ảnh các vai trò được thu bằng phiên QA cách ly, không đính kèm thông tin phiên.

```sh
node scripts/check-cinematic.mjs
```

Web và Portal đều qua TypeScript và Vite build. Web dùng npm run build --ignore-scripts để bỏ qua bước đồng bộ lại các GLB gốc đã có. 35 test Node của Web và 65 test pytest chọn lọc qua, có hai cảnh báo Python. Các lệnh cho test chạy từ thư mục tương ứng.

```sh
# apps/web
npm test

# apps/api với môi trường test
python -m pytest -q tests/test_bookings.py tests/test_planner.py tests/test_m3_concierge.py tests/test_m3_m5_e2e.py tests/test_m2_02_routing_contract.py tests/test_routing.py tests/test_trip_road_routes.py tests/test_operator_tenancy.py
```

Xem [trợ năng](ACCESSIBILITY_REPORT.md) và [hiệu năng](PERFORMANCE_REPORT.md) cho sai số, phạm vi đo và phần chưa đạt.
