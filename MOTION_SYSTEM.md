# Chuyển động và điều khiển

| Cấp | Mốc thời gian | Việc cần làm | Khi dừng |
|---|---|---|---|
| 1 · Phản hồi | 160 ms | Đổi màu nút, gạch chân liên kết, báo vị trí focus và trạng thái được chọn | Khi rời điều khiển. Focus phải hiện ngay |
| 2 · Chuyển vùng | 320 ms | Chuyển nền thanh điều hướng khi rời ảnh bìa. Làm rõ trạng thái mở bảng và đổi thẻ | Khi bảng đóng hoặc điều hướng |
| 3 · Khung cảnh | 950 ms | Giới thiệu tên thành phố, chuyển khung ảnh, xuất hiện tuần tự và điều chỉnh góc nhìn mô hình theo cuộn | Khi ra khỏi vùng xem, chuyển tab, tự xoay mô hình hoặc bật giảm chuyển động |

Các mốc trong [token](DESIGN_TOKENS.json) là chuẩn tham chiếu cho thành phần mới. Một số chuyển cảnh trong CSS và animation cũ có thời gian riêng. Cảnh nội dung vào trong 780 ms, lệch 90 ms giữa các mục. Không chờ animation để cho phép thao tác. Ảnh đổi thủ công. Các điều khiển luôn ở trong luồng tab.

## Kỹ thuật

- AppLayout theo dõi điều hướng. HomePage dùng một requestAnimationFrame cho mỗi nhịp cuộn, đặt biến CSS cho khung ảnh và đánh dấu phần tử đã vào vùng nhìn bằng IntersectionObserver. Không chặn wheel, phím hay thao tác kéo dọc của trang.
- Exhibit chỉ yêu cầu vẽ lại khi camera, kích thước hoặc ánh sáng thay đổi. Sau thao tác xoay chủ động, cuộn dọc không giành lại quyền điều khiển camera. Khi đóng, hủy tác vụ còn chờ và giải phóng WebGL.
- Ưu tiên transform và opacity cho cảnh. Không gắn chuyển động liên tục lên chữ, số tiền, bảng, ô nhập hoặc biểu đồ quản trị. Điểm, đường và camera bản đồ do các thành phần bản đồ điều khiển.
- prefers-reduced-motion rút thời gian CSS về gần 0, bỏ hiệu ứng cuộn tự động và góc xoay theo cuộn. Ảnh tĩnh và điều khiển chủ động vẫn có thể dùng. Không cần WebGL để đi tới danh mục.
- Chưa triển khai đổi trang bằng shared elements, hiệu ứng hút con trỏ, làm mờ theo tiêu cự hay animation dựa trên chuyển động thiết bị. Cần kiểm tra riêng các camera và biểu đồ thư viện bên thứ ba trước khi cam kết giảm chuyển động trên toàn hệ thống.
