# Kiểm tra UrbanNexaAI ngày 21/12/2026

Nhánh `main` tại `e0c7426` cùng các thay đổi trong thư mục làm việc. Môi trường Windows, Python 3.13, Node.js 24 và Docker Desktop. Đợt kiểm tra dùng bản sao SQLite, Redis riêng, Valhalla cục bộ và PostgreSQL/PostGIS tạm. Tệp `.env`, SQLite gốc và tệp nhật ký giao dịch gốc được giữ nguyên. Các cổng thử nghiệm chỉ mở trên máy này.

## Kết quả

| Hạng mục | Bằng chứng |
|---|---|
| API | Lượt đầu có 976 ca đạt, 3 ca còn dùng mốc Alembic cũ và 2 ca thiếu biến môi trường để gọi Valhalla. Lượt cuối đạt 138/138, gồm cả 5 ca này và một ca mới cho danh mục. Tổng cộng 982 ca riêng biệt đã đạt qua các lượt chạy. |
| Web và Portal | Web đạt 35/35, giao diện dùng chung 4/4, thư viện shared 10/10. TypeScript và Vite build thành công cho Web, Portal và trang tài liệu. |
| Chrome | Thử 7 lượt gồm trang chủ, địa điểm, danh sách mô-đun, đăng nhập, đăng ký trên màn hình 390 px, chuyển hướng khi chưa đăng nhập vào trang quản trị và lập lịch. Sau khi sửa, mỗi lượt chỉ gọi kiểm tra phiên một lần. Không còn HTTP 429 trong kịch bản này. |
| API đang chạy | `/health`, `/ready`, `/docs`, API danh mục, cảnh 3D, trạng thái phiên và khả năng chỉ đường trả HTTP 200. `/ready` báo cả cơ sở dữ liệu và Redis sẵn sàng. Valhalla tính được đường đi bộ. |
| Kho dữ liệu và mô hình 3D | SQLite có 1.087 địa điểm và 187 trải nghiệm trước và sau nâng cấp. Kiểm tra `PRAGMA quick_check` đạt. API trả 348 địa điểm và 124 trải nghiệm trong vùng thí điểm. Kiểm tra phần đầu GLB, phiên bản và độ dài của 9 tệp trên đĩa, đối chiếu phần đầu do Web phục vụ. |
| PostgreSQL | Khởi tạo cơ sở dữ liệu mới trên PostgreSQL 16 với PostGIS 3.4.3, nâng cấp đến `0034_merge_twin_chat`, đồng bộ phân quyền và kiểm tra 4 bảng Chat và 3D. Truy vấn khoảng cách mẫu trả 590,79 m. Đã dừng cơ sở dữ liệu thử này. |
| Kiểm tra mã và cấu hình | Ruff, kiểm tra định dạng nhóm M0, `git diff --check`, kiểm tra mẫu cấu hình triển khai và Docker Compose đều đạt. Công cụ quét của dự án không phát hiện mẫu bí mật trong tệp được Git theo dõi. |

## Các lỗi đã sửa

1. [Hợp nhất hai nhánh Alembic](../../apps/api/migrations/versions/0034_merge_twin_chat.py) mà không tạo lại bảng. Đã kiểm tra nâng cấp hai lần từ mốc 0032, từ từng nhánh 0033 riêng lẻ và từ cơ sở dữ liệu có cả hai nhánh. Các bản ghi kiểm chứng được giữ nguyên. [Hợp đồng mô-đun](../contracts/module_contracts.json) và kiểm tra phát hành cùng dùng mốc mới.
2. [Web](../../apps/web/src/auth.tsx) và [Portal](../../apps/portal/src/auth/AuthContext.tsx) dùng chung yêu cầu kiểm tra phiên ban đầu khi React StrictMode chạy lại hiệu ứng. Các lần cập nhật phiên chủ động vẫn hoạt động độc lập. Giới hạn đăng nhập trên API giữ nguyên.
3. [Danh mục trải nghiệm](../../apps/api/app/services/experience_service.py) lọc khung giờ đã bắt đầu trước khi tải bằng chứng và chỉ tạo dữ liệu trả về một lần. Bốn lượt so sánh luân phiên trên cùng bản sao SQLite cho kết quả JSON giống nhau, kể cả thứ tự. Mỗi lượt mới tránh tải 601 khung giờ cũ và 601 bản ghi bằng chứng tương ứng. [Ca kiểm thử mới](../../apps/api/tests/test_experiences.py) bảo đảm thẻ trải nghiệm vẫn xuất hiện khi hết khung giờ.
4. Git bỏ qua ba loại tệp phụ của SQLite để tránh đưa nhật ký giao dịch vào mã nguồn. Thay đổi có sẵn trong `apps/api/app/models/entities.py` về hai lớp mô hình 3D được giữ nguyên.

## Giới hạn và cách xem

- [Web](http://127.0.0.1:8080/), [Portal](http://127.0.0.1:8081/login), [API](http://127.0.0.1:8000/docs) và [Valhalla](http://127.0.0.1:8002/status) chạy trên máy phát triển. API dùng bản sao `%TEMP%\urbannexa-check-20261221\local_test.sqlite3` và Redis tại cổng 16379. Các thao tác trong phiên thử chỉ cập nhật bản sao.
- Đã kiểm tra giao diện khi chưa đăng nhập. Chrome chặn truy cập ngoài máy và bỏ qua ảnh, phông chữ, tệp GLB. Chưa đánh giá kết xuất bản đồ trực tuyến, giao dịch thanh toán thật, gửi thư thật hay chi phí dịch vụ bên ngoài. Cấu hình staging và production chỉ được kiểm tra cú pháp và mẫu môi trường.
- Lượt cuối gọi `GET /api/experiences` qua Web mất khoảng 6,3 giây trên máy thử và nhận 10.513.257 byte. Dung lượng vẫn lớn khi tải toàn bộ khung giờ. Vite cảnh báo một số gói Web và Portal vượt 500 kB sau rút gọn. API còn cảnh báo tương thích từ OpenTelemetry và Starlette TestClient.
