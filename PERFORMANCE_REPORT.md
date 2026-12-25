# Hiệu năng

## Màn mở đầu

Chrome headless, production Vite preview trên localhost, không giới hạn mạng, không mô phỏng CPU, DPR 1. Mỗi hàng là một context mới với một lần mở trang. Ở nhánh tối bật giảm chuyển động và tiếng Anh. Ở nhánh sáng dùng tiếng Việt và chuyển động bình thường. Không thể suy ra tác động riêng của từng biến hoặc kết quả thiết bị thật từ phép đo này.

[JSON đo thực tế](assets/redesign/responsive/measurements.json) · [mã kiểm tra](scripts/check-cinematic.mjs)

| Rộng × cao | Theme | LCP, ms | Tổng dịch chuyển | Tương tác dài nhất, ms | Byte tài nguyên |
|---|---|---:|---:|---:|---:|
| 360 × 800 | light | 1224 | 0.0017 | 72 | 1071098 |
| 360 × 800 | dark | 660 | 0.0011 | 64 | 1058718 |
| 390 × 844 | light | 648 | 0.0014 | 112 | 1071098 |
| 390 × 844 | dark | 1008 | 0.0118 | 96 | 1058718 |
| 768 × 1024 | light | 1440 | 0.0039 | 48 | 1400078 |
| 768 × 1024 | dark | 1524 | 0.0030 | 72 | 1387698 |
| 1024 × 768 | light | 1236 | 0.0040 | 56 | 1400078 |
| 1024 × 768 | dark | 1232 | 0.0031 | 24 | 1387698 |
| 1440 × 900 | light | 856 | 0.0024 | 56 | 1400078 |
| 1440 × 900 | dark | 788 | 0.0018 | 24 | 1387698 |
| 1920 × 1080 | light | 932 | 0.0014 | 72 | 1400078 |
| 1920 × 1080 | dark | 924 | 0.0030 | 24 | 1387698 |

- LCP 648–1.524 ms, p75 của 12 mẫu là 1232 ms. Cả 12 ở dưới mục tiêu 2.500 ms trong điều kiện trên.
- Tổng layout shift không có thao tác gần nhất cao nhất 0,0119 sau khi làm tròn lên. Đây là tổng thô từ PerformanceObserver. Các mẫu đều dưới 0,1. Không có yêu cầu GLB khi tải đầu.
- Event Timing ghi nhận 24–112 ms cho tương tác dài nhất ở mỗi lần thử đổi ảnh và nhập văn bản. INP thực địa chưa được đo. Trong lượt thử 3D dưới tải đồng thời từng ghi nhận 376 ms, vượt 200 ms.
- Với Chrome bật SwiftShader, 38 khung requestAnimationFrame khi bấm quay liên tiếp cho kết quả xấp xỉ 60 lần/giây. Đây là tần suất callback trên một máy. Chưa xác nhận số khung GPU thực xuất hoặc độ ổn định trên điện thoại.

## Các màn hình khác

Khi chụp hàng loạt với tối đa hai tab chạy đồng thời trong mỗi đợt và có lúc chạy cùng build, 44/110 ảnh có mẫu LCP dương vượt 2.500 ms, 6 mẫu trong nhóm đó có tổng dịch chuyển vượt 0,1. Điều kiện tải khác phép đo riêng trang chủ. Tập này có cả preview và bốn mẫu dev, được phân biệt qua trường server. Dữ liệu từng URL có trong [checks.json](assets/redesign/after/checks.json). Một số ảnh chụp sau cuộn và thao tác. Các phép đo này dùng để tìm chỗ cần tối ưu, không dùng chứng nhận Core Web Vitals.

| Màn hình tải lâu trong lượt QA | px | LCP, ms | Dịch chuyển |
|---|---:|---:|---:|
| /partner | 390 | 13732 | 0.000 |
| /partner/experiences | 1440 | 9792 | 0.000 |
| /partner | 1440 | 8976 | 0.000 |
| /admin/geo-catalog | 1440 | 7072 | 0.000 |
| /admin/account | 1440 | 6416 | 0.001 |
| /operator/quotes/new | 1440 | 5576 | 0.000 |
| /admin/ai-tools | 1440 | 5444 | 0.161 |
| /experiences/exp-sai-gon-dinh-doc-lap | 390 | 5388 | 0.133 |

## Công việc đã làm và giới hạn

- Tách mã theo route, tải mô hình khi chọn, nén ảnh và dùng kích thước ảnh theo màn hình. Tự lưu font giúp bỏ phụ thuộc tải font từ nơi khác.
- Từ 36,65–100,63 MB mỗi GLB xuống 1,62–2,51 MB cho bản trưng bày. Xem [quy trình và số mặt](docs/design/3D_EXPERIENCE.md). Bản đồ chi tiết vẫn có thể tải tệp hiệu chỉnh lớn.
- Màn đối tác trước đây có thể tạo hàng nghìn dòng slot cùng lúc, làm treo lượt chụp. Mỗi trang hiện dựng tối đa 6 trải nghiệm × 8 khung giờ. Phản hồi API vẫn trả toàn bộ dữ liệu, cần cân nhắc phân trang server khi quy mô tăng.
- Vite còn cảnh báo chunk. Bản build Web đã đo có index 501,59 kB, module types chứa mã 3D dùng chung 581,14 kB và Goong 749,55 kB trước gzip. Không tăng ngưỡng cảnh báo. Chưa kiểm tra thiết bị vật lý, mạng di động chậm hoặc pin và nhiệt.
