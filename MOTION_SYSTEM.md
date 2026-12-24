# Chuyển động

Chuyển động lấy từ thành phố: phim, mặt nước, đèn, mưa. Chữ, số tiền, bảng, ô nhập và biểu đồ đứng yên.

| Cấp | Thời gian | Dùng cho |
|---|---|---|
| Phản hồi | 140 ms (`--nx-micro`) | Đổi màu nút, gạch chân, trạng thái chọn. Focus hiện ngay |
| Bảng và thẻ | 260 ms (`--nx-panel`) | Mở menu, đổi thẻ, chuyển trang bằng View Transitions |
| Theo cuộn | Theo vị trí cuộn | CSS `animation-timeline: view()`, không có trình nghe sự kiện cuộn. Trình duyệt chưa hỗ trợ thì nội dung hiện sẵn |
| Khung cảnh | Liên tục | Phim và ảnh sống, chỉ chạy khi nằm trong màn hình |

## Thành phần

- `Film` (apps/web/src/components/cinema/Film.tsx) phát phim nền không tiếng, luôn có nút dừng. Màn hình tối đa 600 px nhận tệp `-sm.mp4` nhẹ hơn, nên mỗi phim nền cần cả hai tệp và một ảnh `.webp`.
- `CityAtHour` dời phim ngày/đêm tới giờ đang chọn. Đổi phim thì chỉnh bảng `moments` cho khớp.
- `LivingPhoto` thêm gợn nước, đèn nhấp nháy hoặc mưa trên kính cho một ảnh thật bằng WebGL2. Hàm vẽ dùng chung ở packages/shared/src/livingPhoto.ts. Không có WebGL2 thì ảnh gốc vẫn hiển thị.
- `Exhibit` chỉ vẽ lại khi camera, kích thước hoặc ánh sáng đổi, và giải phóng WebGL khi đóng.

## Khi người dùng muốn ít hơn

- `prefers-reduced-motion`: phim không tự phát, ảnh sống không vẽ, hiệu ứng cuộn tắt, thời gian CSS gần 0. Kéo giờ vẫn đổi cảnh, nhưng nhảy thẳng tới khung hình.
- Chế độ tiết kiệm dữ liệu: phim không tự phát, chỉ tải ảnh tĩnh.
- Chỉ dùng transform và opacity. Không chặn thao tác để chờ hiệu ứng.
