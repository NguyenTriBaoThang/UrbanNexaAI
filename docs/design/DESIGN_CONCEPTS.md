# Năm hướng thử cho UrbanNexaAI

> Hồ sơ của bản trước. Từ tháng 12/2026 trang mở đầu dùng phim thật và bảng màu dịu, xem [DESIGN.md](DESIGN.md).

Cùng điểm xuất phát Sài Gòn, mỗi ảnh thử bố cục trên một màn hình máy tính. Mở tên phương án để xem ảnh gốc. Đây là mô phỏng thị giác trước triển khai. Chuyển động, chi phí GPU, khả năng đọc và thao tác trên điện thoại ở bảng này là **ước lượng thiết kế**. Kết quả kiểm tra ứng dụng ở các báo cáo riêng.

| Hướng | Đẹp /15 | Điện ảnh /15 | UX /15 | Chuyển động /10 | 3D /10 | Thương hiệu /10 | Tốc độ /10 | Đáp ứng /5 | Tiếp cận /5 | Đồng bộ /5 | Tổng /100 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [A · Cinematic Vietnam](../../assets/redesign/concepts/concept-a.webp) | 13 | 14 | 8 | 7 | 3 | 8 | 7 | 3 | 3 | 3 | 69 |
| [B · Immersive 3D GeoAI](../../assets/redesign/concepts/concept-b.webp) | 12 | 11 | 10 | 8 | 9 | 8 | 4 | 3 | 3 | 3 | 71 |
| [C · Premium Editorial Travel](../../assets/redesign/concepts/concept-c.webp) | 13 | 9 | 12 | 6 | 3 | 9 | 9 | 4 | 4 | 4 | 73 |
| [D · Futuristic AI Travel](../../assets/redesign/concepts/concept-d.webp) | 10 | 6 | 13 | 6 | 3 | 5 | 9 | 5 | 4 | 4 | 65 |
| [E · Hybrid Cinematic GeoAI](../../assets/redesign/concepts/concept-e.webp) | 13 | 13 | 12 | 8 | 8 | 9 | 7 | 4 | 3 | 4 | 81 |

## Quyết định

- A khiến người xem nhớ skyline. Tiêu đề ở giữa giành chỗ với điểm vào bản đồ và ô tìm kiếm. Dùng nhịp thay ảnh thủ công của A.
- B dẫn thẳng tới Bitexco. Bề mặt mô hình thú vị khi xoay nhưng đòi hỏi tài nguyên ngay lúc vào. Đưa công cụ này xuống cảnh 03, chỉ tải khi chọn. Tọa độ trên bảng ý tưởng minh họa vị trí chữ. Ứng dụng dùng tệp hiệu chỉnh.
- C giữ khoảng trắng và dấu tiếng Việt rất tốt trên nền giấy. Ứng dụng cho nội dung văn hóa, cẩm nang và tiêu đề quản trị.
- D giúp nhập yêu cầu nhanh nhưng khó nhận ra thành phố. Giữ câu hỏi trực tiếp và lối tắt AI.
- E đặt hành động ở nửa trái và giữ tháp bên phải. Ảnh có vùng tối cho chữ, dễ chuyển từ toàn cảnh đến một địa danh. Ở màn hình nhỏ ưu tiên ô nhập và nút xem bản đồ, đưa thao tác chọn mô hình xuống phía dưới.

Chọn **E** làm trang mở đầu, **B** cho tương tác không gian và **C** cho nội dung cần đọc lâu. Các điểm trên chỉ so sánh 5 concept nội bộ.

## Ghi công ảnh trong bảng ý tưởng

A dùng waterfront, B dùng bitexco, C dùng post, E dùng saigon. D dùng chữ trên nền màu. Xem [nguồn, tác giả và giấy phép từng ảnh](../../apps/web/public/cinema/credits.html). Các bản chỉnh cỡ và cắt ảnh giữ giấy phép tương ứng, gồm CC BY-SA cho B, C và E. Ảnh mẫu của các trang tham khảo không được đóng gói trong dự án.
