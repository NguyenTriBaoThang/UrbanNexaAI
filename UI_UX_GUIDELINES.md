# Hướng dẫn UI và UX

## Du khách

1. Mở đầu bằng địa điểm và việc du khách làm được. Chỉ dùng ảnh đúng địa điểm. Nêu nguồn ảnh, mô hình và dữ liệu. Mô hình mô phỏng có nhãn riêng.
2. Giữ tên có dấu, giá theo nhóm, đơn vị tiền, phạm vi thời gian, thời lượng ghé và phương tiện cạnh thông tin liên quan. Không biến trạng thái thiếu giá, tuyến, thời tiết hoặc sức chứa thành kết quả khẳng định.
3. Câu nhập ở trang đầu là bản nháp trong workspace. Người dùng có thể sửa trước khi gửi. Khi cần đăng nhập, giữ đường quay lại. Trạng thái hỏi thêm phải cho chọn phương tiện và trả lời theo hợp đồng hiện có.
4. Mức chi dự kiến phải đọc được bằng chữ ngay cạnh thanh ngân sách. Khi vượt giới hạn, giữ số thực và thao tác lập lại. Không che con số gốc bằng cách chặn giá ở biên của thanh.
5. Lịch và bản đồ dùng chung mã điểm. Khi thiếu nền bản đồ vẫn cho mở danh sách, lịch trình và tìm đường. Khi không có khung giờ, cần thông báo và giữ quyền chọn ngày khác. Đặt chỗ diễn ra từ lịch trình có slot phù hợp.
6. Tiếng Việt là ngôn ngữ mặc định. Dùng văn bản song ngữ hoặc từ điển hiện có cho điều khiển. Nội dung CMS, tên riêng và văn bản API có thể chỉ có tiếng Việt. Không tự dịch tên địa danh thành địa điểm khác.

## Khi màn hình hẹp

- Ưu tiên một hàng điều hướng chính, menu phụ và CTA ngắn có tên hỗ trợ. Ở độ rộng 360–390 px, phần nhập có thể dùng Enter và biểu tượng gửi. Ảnh có vị trí cắt riêng.
- Không thu thông tin giá và khung giờ xuống cỡ khó đọc để nhét thêm cột. Cho cuộn nội bộ bảng dữ liệu khi cần, hỗ trợ tab và phím mũi tên. Mục tiêu thao tác chính 44 px, tránh mục tiêu dưới 24 px.
- Tôn trọng zoom, thiết lập giảm chuyển động, tiêu điểm thấy được và thứ tự tài liệu. Bài dài ưu tiên dòng ngắn, tiêu đề không tách riêng dấu. Tránh tự chuyển cảnh khi đang nhập.

## Vận hành

Portal giữ điều hướng theo quyền và tổ chức. Tách hành động cập nhật khỏi xem dữ liệu. Luôn dùng quyền từ API cho ghi, xuất, hủy và báo giá. Kiểm tra cả trạng thái trống, lỗi, chờ duyệt và đã hết phiên. Không gắn chi phí 3D lên bảng phân quyền, log hoặc lịch.
