# UrbanNexaAI · Sài Gòn thật, giao diện lặng

Màu mạnh đến từ phim và ảnh chụp thành phố. Phần giao diện quanh nó giữ nền sương sông và bảy tông dịu, để mắt nghỉ khi đọc giá, giờ và bản đồ.

## Trang chủ

| Phần | Vai trò | Chuyển động |
|---|---|---|
| Phim mở đầu | Hoàng hôn trên sông Sài Gòn, ô nhập yêu cầu nằm trên mặt nước | Phim lặp có nút dừng, máy quay tiến gần khi cuộn |
| Sáu chủ đề | Lối vào danh mục và bản đồ 3D | Khung ảnh được trỏ tới mở rộng |
| Sáu mặt tiền | Công trình có mã địa điểm thật | Ảnh nhích nhẹ khi trỏ tới |
| Giờ rảnh | Chọn khung giờ, giữ lại cho Khám phá và Lập lịch | Cùng một góc nhìn chuyển từ ngày sang đêm theo giờ đang kéo |
| Mô hình 3D | Xoay công trình, xem thành phố, địa cầu | Chỉ tải khi bấm |
| Một câu là đủ | Cho thấy trợ lý đọc được ngày, tiền, số người, sở thích | Mưa trên kính |
| Món ăn | Bốn ảnh chụp thật, dẫn tới trang Ẩm thực | Ảnh thu về khung khi cuộn tới |

## Hệ thống

- **Token.** [DESIGN_TOKENS.json](../../DESIGN_TOKENS.json) và docs/design-tokens.json là bản sao của packages/shared/src/design.css. `node apps/web/scripts/test-ui-foundation.mjs` báo lỗi khi ba nơi lệch nhau.
- **Bảy tông.** Đặt `data-hue="cobalt|orange|pink|green|teal|plum|gold"` lên một vùng, mọi thành phần bên trong lấy màu từ `--nx-plate`, `--nx-soft`, `--nx-accent`. Các tông có cùng độ sáng OKLCH nên đứng cạnh nhau không cái nào lấn. Tông chỉ loại thông tin hoặc khu vực, không dùng để trang trí.
- **Mảng lớn dùng tông nhạt** (`--nx-soft`). Màu đặc chỉ dành cho nút, số thứ tự và bảng tên đang chọn. Vàng đèn `--nx-mark` dành cho hành động chính.
- **Chữ.** Archivo cho cả tiêu đề (bản hẹp) và nội dung, tệp WOFF2 Latin và tiếng Việt nằm trong public/fonts của từng app, giấy phép OFL.
- **Bo góc.** Nút và ô nhập 10 px, bảng và ảnh 18 px.
- **Ảnh.** Giữ màu tự nhiên, đặt lớp phủ đêm `rgb(17 26 36)` phía sau chữ. Không đặt nhãn lên ảnh. Ảnh và phim mới phải có dòng trong [ghi công](../../apps/web/public/cinema/credits.html).
- **Bản đồ.** Tọa độ theo hợp đồng API, mô hình GLB chỉ minh họa hình dáng. Xem [ghi chú 3D](3D_EXPERIENCE.md).

Xem thêm [chuyển động](MOTION_SYSTEM.md), [quy ước UI](UI_UX_GUIDELINES.md), [thành phần](COMPONENT_GUIDELINES.md), [kiểm tra hình ảnh](../../VISUAL_QA_REPORT.md), [trợ năng](../../ACCESSIBILITY_REPORT.md), [hiệu năng](../../PERFORMANCE_REPORT.md), [nhật ký](REDESIGN_CHANGELOG.md). [Nghiên cứu](DESIGN_RESEARCH.md) và [năm hướng thử](DESIGN_CONCEPTS.md) là hồ sơ của bản trước.
