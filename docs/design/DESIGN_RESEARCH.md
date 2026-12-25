# Nghiên cứu trước khi triển khai

## Phạm vi

Kiểm kê nhánh feature/cinematic-3d-redesign từ a8366d5. Quét danh mục 1.447 tệp Git, lập chỉ mục cấu trúc cho 1.239 tệp văn bản đọc được, đối chiếu 339 khai báo route FastAPI và đọc metadata của 9 GLB. Đọc chọn lọc README, ARCHITECTURE, hai router, các màn hình chính, cấu hình build, shared contracts, luồng phiên, SSE, đặt chỗ, định tuyến và mô hình. Đây là kiểm kê tự động kết hợp đọc mã trọng điểm. Các tệp nhị phân, nội dung từng dòng của mọi module và hành vi mọi endpoint chưa được kiểm toán thủ công.

Xem [danh mục trang](../../PAGE_INVENTORY.md), [12 nguồn có ảnh xem trước](DESIGN_REFERENCES.md) và [5 concept được dựng trước khi chọn](DESIGN_CONCEPTS.md). Đối chiếu ảnh trang gốc trong [before](../../assets/redesign/before) với ảnh sau thay đổi trong [after](../../assets/redesign/after). Ảnh sử dụng dữ liệu QA, kích thước, thời gian chụp và tình trạng tải dữ liệu có thể khác nhau.

## Những gì cần thay đổi

| Khi quan sát | Câu hỏi kiểm chứng | Quyết định |
|---|---|---|
| Màn mở đầu cũ dùng nhiều thành phần cạnh tranh ánh nhìn. | Người mới thấy tên nơi đến và biết cách lập lịch ngay không? | Toàn cảnh thành phố, một ô nhập và hai lối vào trực tiếp. Học cách đóng khung kiến trúc ở [Mostar](https://motionsites.ai/design/mostar-guide), cách ưu tiên ô nhập ở [Wandor](https://motionsites.ai/design/ai-trip-planner). |
| Trang địa điểm và cẩm nang dùng tiêu đề nặng và nhiều khung. | Chữ tiếng Việt có giữ đủ dấu khi thu hẹp không? | Cho tiêu đề xuống dòng tự nhiên. Kết hợp chữ serif với sans cho giá, số và hành động. Chừa đường kẻ giữa công cụ và bài. |
| Ảnh trên [Halvøy](https://motionsites.ai/design/halvoy-fjord-hero) có nhiều lớp sáng. | Với điện thoại không có WebGL, còn đường vào địa danh không? | Lớp phủ riêng và ảnh WebP ở màn mở đầu. Tải Three.js sau tương tác. Dùng nút để xoay mô hình. |
| Tìm một người hướng dẫn và xây lịch nhiều ngày là hai ý định khác nhau. | Yêu cầu ở trang đầu có đi đến đúng ô soạn không? | Tách hai tab trò chuyện, để người dùng kiểm tra câu hỏi trước khi gửi. Đưa tổng nhóm và giới hạn vào cùng vùng đọc. |
| Portal cần nhiều số liệu và quyền khác nhau. | Khi thay vai trò, điều hướng và bảng còn dùng được không? | Giữ quyền và URL của từng module. Khung trái xanh rừng, hàng số căn thẳng, không dùng màn mở đầu điện ảnh. |

## Chọn công nghệ

Đánh giá các phương án theo chi phí tải, khả năng dùng lại mã và giới hạn thao tác. Dùng Three.js và OrbitControls đang có. React Three Fiber và Drei sẽ tạo thêm lớp quản lý scene cạnh bộ quản lý hiện tại. WebGPU, shader hậu kỳ và depth of field cần thêm đối chứng thiết bị, nên chưa bật. Theo dõi phần tử bằng IntersectionObserver và ResizeObserver. CSS, requestAnimationFrame và sự kiện camera đáp ứng những chuyển động đã chọn. Chưa cần thêm GSAP, ScrollTrigger hay Motion. Dữ liệu địa hình chưa đủ để công bố cao độ. Không dùng ảnh bản đồ tự dựng thay thế nền địa lý.

Bằng chứng tham khảo là bố cục và hình xem trước truy cập được. Chưa đo chất lượng chuyển động, tốc độ hoặc WCAG của các trang bên ngoài. Mọi số liệu runtime trong báo cáo là của bản chạy cục bộ.
