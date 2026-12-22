# Trợ năng và kiểm tra bố cục

## Phạm vi

Chạy axe-core trên Chrome trong các vòng sửa. Giới hạn rule theo nhóm wcag2a, wcag2aa, wcag21aa và wcag22aa. Mỗi mẫu là một trạng thái trang. Một số ảnh có dữ liệu khác nhau giữa các lần chạy, gồm phiên tài khoản thử. Ở cột axe trong [checks.json](assets/redesign/after/checks.json), giá trị null có nghĩa là chưa chạy bộ rule ở mẫu này. Đối tượng trống có nghĩa là công cụ chưa phát hiện vi phạm trong nhóm đã chọn.

- Tổng cộng 59 trạng thái có chạy axe trong tập 110 ảnh được lưu, 58 không ghi nhận vi phạm và 1 còn phát hiện. Đánh giá tự động không đủ để kết luận đạt WCAG 2.2 AA.
- So sánh scrollWidth của tài liệu và viewport cho 110 ảnh sau sửa cùng 108 ảnh trong [ma trận](assets/redesign/responsive/matrix.json). Không ghi nhận tràn ngang toàn tài liệu hay pageerror trong tập này. Vẫn có cuộn cục bộ trong bảng và danh mục.
- 12 lượt trang chủ VI/EN có và không giảm chuyển động, 6 độ rộng. Thử đường dẫn từ ảnh bìa vào chat. Kiểm tra ảnh fallback bằng cách ngắt WebGL trong tab, thử đổi sáng tối và nút xoay trên mô hình.
- Khởi tạo đo chỉ trên cửa sổ cấp cao. Đợt quét đầu ghi lỗi localStorage ở iframe có sandbox do script thiết lập môi trường cũng chạy trong iframe. Sau khi giới hạn script, chụp lại các trang bị ảnh hưởng. Không gỡ sandbox ứng dụng.

## Các thay đổi

- Thêm tên cho liên kết logo khi ẩn chữ, nút quay lại danh mục và các bộ lọc select. Vùng heatmap nhận focus và các ô có vai trò phù hợp với tên truy cập.
- Tăng tương phản chân trang, lựa chọn đang bật, nhãn danh mục và một số lớp công cụ trên bản đồ. Bổ sung trạng thái được chọn, focus-visible, đóng menu bằng Escape và thanh ngân sách có nhãn.
- Nút gửi chat ở 390 px không giao với nút MapBot trong hai trạng thái đã thử. Giữ phương án xoay bằng nút cho phần WebGL. Khi giảm chuyển động, giữ nội dung và điều khiển tĩnh.

## Những phát hiện còn lại

| Ảnh | Vấn đề và số phần tử |
|---|---|
| [traveler-chat-mode-workspace-1440-light.webp](assets/redesign/after/traveler-chat-mode-workspace-1440-light.webp) | target-size × 1 |

Cần kiểm tra thủ công với NVDA hoặc VoiceOver, thứ tự focus trong popup và modal, thao tác chỉ bằng bàn phím, phóng đại 200–400%, thiết bị chạm thật và tương phản của nhãn trên nền dữ liệu thay đổi. Còn rủi ro mục tiêu chạm trên bản đồ khi nhiều điểm gần nhau. Kiểm tra thêm trạng thái hover, lỗi biểu mẫu và thay đổi nội dung khi streaming. Không tuyên bố đạt chuẩn AA.

Ở lần rà cuối, bảng câu chuyện đã được đưa lên khỏi logo Goong. Kiểm tra điểm chạm trong trình duyệt tại 3 vị trí theo chiều dọc của logo cho kết quả đúng cả 390 và 1440 px. Một nút địa điểm trong bản đồ hành trình nhiều ngày vẫn bị cảnh báo kích thước vùng chạm do chồng lấn. Cần thêm cách tách các nút gần nhau mà vẫn giữ nguyên tọa độ. Người dùng vẫn có thể chọn điểm từ lịch trình.
