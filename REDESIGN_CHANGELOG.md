# Nhật ký thiết kế UrbanNexaAI

## Tháng 12/2026 · Sài Gòn thật, giao diện lặng

- Bảng màu mới: nền sương sông, bảy tông dịu cùng độ sáng, vàng đèn cho hành động chính. Web và Portal dùng chung token.
- Trang chủ: phim hoàng hôn làm nền mở đầu, kéo giờ để thấy thành phố chuyển từ ngày sang đêm, mưa trên kính, ảnh món ăn chụp thật.
- Đầu trang bên trong dùng ảnh thành phố. Đăng nhập nhìn ra sông. Trang 404 và cổng đăng nhập của trợ lý là khung cửa đêm mưa.
- Trợ lý: tô các chi tiết đọc được trong câu nhập, hiện các bước đã làm, cho duyệt từng đề xuất trước khi áp dụng.
- Bản đồ 3D dùng nền Goong thật ở góc nghiêng thay cho khối nhà giả.
- Danh mục Địa điểm không còn ghi "đã xác thực" cho dữ liệu mô phỏng.

## Bản cinematic trước đó

Nhánh feature/cinematic-3d-redesign · Mốc kiểm kê a8366d5. Thay đổi đã chia theo module thành commit cục bộ, không merge, không triển khai production.

| Giai đoạn | Kết quả |
|---|---|
| 01 · Kiểm kê | Quét cấu trúc repo, đọc tài liệu, kiểm kê router, hợp đồng API và 9 GLB. Xem PAGE_INVENTORY.md. |
| 02 · Nghiên cứu | Mở và xem 12 preview MotionSites. Ghi khả năng áp dụng cùng giới hạn truy cập ở DESIGN_REFERENCES.md. |
| 03 · Đối chiếu | Lưu ảnh baseline theo đường dẫn, vai trò, so sánh phần mở đầu, mật độ chữ, khoảng trống, CTA, bảng và biểu đồ. |
| 04 · Khám phá | Dựng 5 phương án khác bố cục và mục tiêu hành động, lưu ảnh trong assets/redesign/concepts. |
| 05 · Chọn hướng | Kết hợp E, B và C. Trọng tâm là danh tính Sài Gòn, tìm chuyến bằng ngôn ngữ tự nhiên và khả năng kiểm tra trên bản đồ. |
| 06 · Hệ thống | Bộ token, font nội bộ, light/dark, quy tắc focus, chuyển động, cấu trúc trang và hướng dẫn component. |
| 07 · Trang chủ | Bảy cảnh, ảnh địa phương, điều hướng, mẫu yêu cầu có thể sửa, CMS và danh mục thật. |
| 08 · Không gian | Sáu GLB nhẹ, bờ biển Natural Earth, ánh sáng, xoay, góc theo cuộn, ảnh dự phòng, mở bản đồ theo ID. |
| 09 · Du khách | Đổi khung, đăng nhập, nội dung biên tập, tìm kiếm, danh mục, nhóm công cụ và cách hiển thị thiết bị hẹp. |
| 10 · AI | Tách hai tab theo mục đích, giữ bản nháp khi đăng nhập, thêm trạng thái ngân sách. SQLite cục bộ chờ khóa ghi tối đa 25 giây theo mặc định. Không đổi kết nối PostgreSQL. |
| 11 · Bản đồ và hành trình | Sửa tham số API context và đọc dữ liệu lồng. Bỏ câu mặc định về thời tiết. Gắn nhãn các tuyến mẫu. Kiểm tra tuyến thật và đánh dấu trạng thái thiếu nền Goong. |
| 12 · Portal | Lazy route, điều hướng và chế độ tối, nhãn VI/EN, bảng và quyền, accessibility cho biểu đồ. Phân trang trải nghiệm và slot phía client. |
| 13 · Responsive | Chạy sáu chiều rộng, hai theme, rà menu, tên nút, vùng cuộn, tương phản, focus và ảnh dự phòng. |
| 14 · Tốc độ | Đo LCP, dịch chuyển, thời gian tương tác, số byte, kích thước model và các chunk. |
| 15 · QA | Chụp, rà, sửa và chạy lại theo nhóm màn hình. Xem VISUAL_QA_REPORT.md, PERFORMANCE_REPORT.md, ACCESSIBILITY_REPORT.md. |
| 16 · Tài liệu | Lưu ảnh, ma trận, báo cáo, hướng dẫn phát triển và nguồn tài sản. |

## Phần còn mở

- Nhóm công cụ nghiệp vụ kế thừa khung, font, màu, bảng, nút và logic cũ. Portal dịch phần điều hướng. Một số form, thông báo, thông tin bản đồ và nội dung từ CMS/API vẫn bằng tiếng Việt.
- Còn giới hạn về GPU thật, kích thước chunk, tốc độ khi tải đồng thời và kiểm thử trợ năng thủ công. Chưa xác nhận mọi chuyển động trên thiết bị thật hoặc toàn bộ màn hình sau khi giao dịch thành công.
- Cần dữ liệu hợp lệ mới kiểm tra được các liên kết chia sẻ, cộng tác và báo giá cụ thể ở trạng thái thành công. Phạm vi kiểm thử dùng bản sao dữ liệu và fixture, không tạo thanh toán hoặc gửi yêu cầu đến nhà cung cấp thật.
- Giữ nguyên API, phân quyền, hợp đồng SSE và thuật toán chọn lịch. Hệ thống hiện có nhóm tuyến mẫu trong DigitalTwinWorkspace. Không dùng chúng làm bằng chứng về tính khả thi hoặc giá kỳ vọng trong lập lịch.
