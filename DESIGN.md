# UrbanNexaAI · Explore beyond the map

Ảnh mở đầu đặt người xem bên sông nhìn về trung tâm Sài Gòn. Nút trên Bitexco chuyển từ toàn cảnh sang một công trình có thể xoay. Ô nhập bên trái đưa ý định của người dùng tới trình lập lịch. Bản đồ, địa danh và trải nghiệm đều có lối vào trực tiếp.

## Bảy cảnh

| Cảnh | Vai trò | Tương tác |
|---|---|---|
| 01 · Khám phá | Đặt Sài Gòn trong bối cảnh Việt Nam | Đổi ảnh, chọn Bitexco, nhập yêu cầu, mở bản đồ hoặc danh mục |
| 02 · Di sản | Ba điểm kiến trúc của thành phố | Mở POI đúng mã |
| 03 · Góc nhìn | Khảo sát công trình, thành phố và địa cầu | Chọn mô hình, xoay, đổi ánh sáng, mở bản đồ đầy đủ |
| 04 · Trợ lý | Cho thấy cách diễn đạt nhu cầu | Chuyển câu gợi ý sang bản nháp |
| 05 · Lịch trình | Chọn công cụ lập lịch hoặc tìm đường | Vào planner và directions |
| 06 · Trải nghiệm | Liên kết dữ liệu trải nghiệm và nội dung CMS | Mở chi tiết, kiểm tra khung giờ tại nguồn |
| 07 · Cẩm nang | Trở lại toàn cảnh bờ sông | Đọc bài và xem nguồn ảnh |

## Hệ thống

- Logo mới ở thanh điều hướng web dùng nét hình khối vàng trên nền ảnh và xanh trên giấy. Giữ chữ UrbanNexaAI cùng biểu tượng, chừa khoảng trống ít nhất nửa chiều cao biểu tượng. Portal và favicon giữ biểu trưng hiện có để tránh thay đổi nhận diện tài khoản.
- [Token](DESIGN_TOKENS.json) mô tả hai bảng màu. CSS dùng chung trong packages/shared/src/design.css. Nền giấy sáng và mực xanh lá giúp đọc lâu. Vàng ấm dành cho điểm nhấn. Nền đêm tách bề mặt bản đồ khỏi bảng thao tác. Trạng thái lỗi và cảnh báo đi kèm chữ.
- Newsreader cho tên địa danh và tiêu đề, Manrope cho nội dung, số và điều khiển. Các tệp WOFF2 Latin, Latin mở rộng và tiếng Việt cùng giấy phép OFL nằm trong public/fonts của từng app. Hệ chữ tiêu đề đổi theo chiều ngang. Cỡ tham chiếu là 34–62 px cho đầu trang, 27–38 px cho nhóm và 14–16 px cho nội dung. Trang bìa có thang riêng.
- Lưới 4, 8 và 12 cột, bước khoảng cách cơ sở 4 px. Nhóm breakpoint từ 480 đến 1600 px. Đổi cách xếp theo độ rộng thực tế của khối. Trang đăng nhập ghép hình và form từ 761 px. Portal giữ sidebar ở 1024 px trở lên.
- Điều khiển gọn 6–8 px, vùng nội dung 9–12 px, nút tròn cho điều hướng ảnh và camera. Ưu tiên đường kẻ, dùng bóng nhẹ khi cần nổi trên bản đồ. Lucide dùng nét đồng nhất. Chỉ dùng icon đơn khi có tên truy cập được.
- Ảnh chụp và mô hình có ngữ nghĩa độc lập. Ảnh khung cảnh đi kèm tên địa điểm khi cần. Bản đồ dùng tọa độ theo contract, GLB minh họa hình dáng. Xem [ghi công](apps/web/public/cinema/credits.html) và [ghi chú 3D](3D_EXPERIENCE.md).

Xem thêm [nghiên cứu](DESIGN_RESEARCH.md), [hướng thiết kế](DESIGN_CONCEPTS.md), [motion](MOTION_SYSTEM.md), [quy ước UI](UI_UX_GUIDELINES.md), [component](COMPONENT_GUIDELINES.md), [kiểm tra hình ảnh](VISUAL_QA_REPORT.md), [trợ năng](ACCESSIBILITY_REPORT.md), [hiệu năng](PERFORMANCE_REPORT.md) và [nhật ký](REDESIGN_CHANGELOG.md).
