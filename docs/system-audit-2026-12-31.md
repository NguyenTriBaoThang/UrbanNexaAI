# Kiểm tra UrbanNexaAI ngày 31/12/2026

Đợt này kiểm tra API, ứng dụng du khách, Portal, trang tài liệu và cấu hình dùng chung. Dữ liệu kiểm thử trình duyệt nằm trong bản sao SQLite tạm, dùng tài khoản thử riêng cho bốn vai trò. Các số tiền dưới đây là kết quả của một lần chạy trên dữ liệu đó.

## Những lỗi đã sửa

| Khu vực | Cách tái hiện và kết quả sau khi sửa |
| --- | --- |
| Bản đồ 2D | Mở `/map` và bật mật độ H3. Các lớp công trình và H3 đọc cùng phản hồi `/api/digital-twin/scene`. Trong vùng thử tại trung tâm TP.HCM, Leaflet vẽ được 6 công trình và 183 ô. Thời tiết tải độc lập. |
| Bản đồ 3D | Tắt WebGL, mở `/map-3d` và dùng bàn phím để vào bản đồ 2D. Trang vẫn có lối vào Planner. Chỉ quản trị viên thấy công cụ hiệu chỉnh mô hình. |
| Chỉ đường | Chọn GPS, tìm tuyến, tính chi phí ghé thêm, tìm điểm dọc đường và so sánh giờ đi. Bốn yêu cầu dùng cùng điểm đi. Đổi phương tiện khi kết quả trước chưa về hoặc bỏ chọn GPS sẽ loại kết quả cũ. |
| Chuyển sang Planner | Tại `/directions`, chọn hai địa điểm khác nhau, ô tô và 08 giờ 45 ngày 12/02/2027. Chuyển sang `/planner` và đối chiếu mã địa điểm, phương tiện, ngày và giờ. GPS tạm không đi vào URL. Lịch từ Chat được giữ cho đến khi người dùng chọn rời lịch. |
| Cấu hình bản đồ | Web và Portal ưu tiên khóa hiển thị của `/api/site-config`, sau đó dùng `VITE_GOONG_MAPTILES_KEY` nếu có. Docker Compose nhận `GOONG_MAPTILES_API_KEY` riêng với khóa chỉ đường. |
| Tài liệu | Năm đường dẫn phát sự kiện ghi rõ `text/event-stream`. Đã cập nhật ví dụ API, thông tin Qwen, đổi chỗ ở và 15 mô tả tiếng Việt. CI kiểm tra trang tài liệu trước khi dựng. |

## Kết quả kiểm thử

- API dùng Python 3.13, SQLite và định tuyến mô phỏng trong pytest. Lượt kiểm tra toàn bộ API có 3.246 bài đạt và 2 bài Valhalla bị bỏ qua. Sau khi sửa hợp đồng API, đã chạy lại 541 bài thuộc `tests/test_api_contract.py`, `tests/assistant` và `tests/trip`. Không cộng lượt chạy lại vào tổng số bài.
- Web chạy `npm test` với 95 bài về chuyến đi, 4 bài về bản sao số và kiểm tra nhãn. Portal chạy 4 bài H3. Trang tài liệu chạy 9 bài kiểm tra. TypeScript và bản dựng sản phẩm được kiểm tra trên Web, Portal và trang tài liệu.
- Chrome mở 16 trang Web, 17 trang Portal và 4 trang tài liệu. Kiểm tra độ rộng 390 px cho trang công khai, 768 px cho tài liệu và 1.366 px cho các trang có đăng nhập. Kiểm tra bổ sung bản đồ ở 360 px, tiếng Việt và tiếng Anh, giao diện sáng và tối, giảm chuyển động và điều hướng bằng phím Enter. Không thấy tràn ngang ở các mẫu đã đo.
- Bật WebGL 2 bằng SwiftShader trên Chrome 1.024 px với nền thử cục bộ. Mở trực tiếp `/map-3d?landmark=bitexco` chỉ tải GLB Bitexco. Chuyển sang Landmark 81 tải thêm đúng một GLB, cập nhật URL và ghi nhận thêm lệnh vẽ WebGL. Khi WebGL bị tắt, ba trang quản trị địa giới, H3 và bản sao số mở được ở 390 px, giao diện tối.
- Đăng nhập đồng thời tài khoản du khách và quản trị trên hai cổng local, đăng xuất du khách rồi kiểm tra quyền quản trị vẫn còn. Đã mở các màn hình đặt chỗ, lịch ca, trải nghiệm, báo giá và bảng giá bằng tài khoản đối tác và điều hành.
- Quét 2.111 tệp Git, kiểm tra mẫu cấu hình triển khai, cú pháp Compose, phụ thuộc Python, Ruff và lịch sử Alembic. Phiên bản cơ sở dữ liệu mới nhất là `0039_place_references`.

## Chat với Qwen3-1.7B trên máy

Gửi yêu cầu “Sài Gòn 2 ngày, 3 triệu, 2 người, thích cafe và lịch sử” qua `POST /api/assistant/messages`. Mô hình chạy trên CPU, nhận 217 token và sinh 48 token. Luồng SSE đầu tiên hoàn tất trong 27,91 giây. Đây là một lần đo tại máy phát triển.

| Lượt | Số người | Số ngày | Ngân sách cả nhóm | Chi phí lịch được đề xuất |
| --- | --- | --- | --- | --- |
| Yêu cầu đầu | 2 | 2 | 3.000.000 đ | 2.804.700 đ |
| Xác nhận “Thêm 1 người” và lập lại | 3 | 2 | 3.000.000 đ | 2.090.120 đ |

Thay đổi số người dùng bộ quy tắc, không gọi lại mô hình. Chat tạo một lịch tổng hợp cho chuyến nhiều ngày. Chi phí giữa hai lượt thuộc hai phương án được tính lại. Tính năng xếp hạng tối đa năm phương án có luồng kiểm tra riêng trong Planner một ngày.

## Giới hạn

Không kết nối được Docker Desktop Linux và chưa có máy chủ Valhalla trong phiên kiểm thử. Chưa kiểm chứng PostGIS hoặc tuyến ngoài thực địa. Kiểm thử GPS dùng tọa độ giả lập của Chrome và phản hồi định tuyến kiểm soát được để kiểm tra thứ tự yêu cầu. Chưa xác nhận độ chính xác ETA của Goong qua mạng. Các lượt mở trang chỉ kiểm tra khả năng tải và hiển thị, chưa bao phủ mọi giao dịch đặt chỗ, thanh toán hoặc thay đổi quyền. Vite còn cảnh báo về kích thước gói JavaScript, pytest còn hai cảnh báo tương thích thư viện.
