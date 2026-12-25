# Danh mục địa điểm TP. Hồ Chí Minh

Bản xuất ngày **23/12/2026** nằm trong [city-catalog.json](./city-catalog.json). Tải tệp bằng nút **Raw** nếu GitHub giới hạn phần xem trước. [Bảng thống kê](./city-inventory.json) ghi số dòng theo từng bảng và SHA-256 của tệp.

| Nhóm dữ liệu | Số lượng |
| --- | ---: |
| POI công khai tại thời điểm xuất | 1.076 |
| POI ẩn đã có trong bộ dữ liệu tham khảo cũ | 11 |
| Đơn vị hành chính / ánh xạ địa giới / ranh giới | 16 / 12 / 4 |
| Liên kết giữa ô H3 và đơn vị hành chính | 1.905 |
| Lối vào / mặt bằng công trình / liên kết công trình | 9 / 6 / 6 |
| Mô hình địa danh / bản hiệu chỉnh | 8 / 8 |
| Hồ sơ cơ sở tham khảo / trải nghiệm | 2 / 187 |
| Khung giờ tham khảo | 19.929 |
| Điểm đến / địa điểm cho AI Chat | 1 / 177 |
| Bài cẩm nang / bộ sưu tập | 6 / 2 |

Danh mục lưu mã định danh, tọa độ, mã H3 ở hai độ phân giải, mã phường nếu có, thông tin địa điểm, nguồn và ảnh. Một địa điểm có thể xuất hiện ở cả danh mục POI và dữ liệu AI Chat. Các nhóm này có phần giao nhau.

## Xem đầy đủ danh mục trên máy mới

Sau khi [cài API và tạo khóa đăng nhập](../../README.md), mở PowerShell ở thư mục gốc. Các biến dưới đây chỉ áp dụng cho terminal hiện tại. Lệnh dùng một tệp SQLite mới để tách dữ liệu demo khỏi cơ sở dữ liệu đang vận hành.

```powershell
Set-Location apps/api
$env:APP_ENV = "development"
$env:DATABASE_URL = "sqlite:///./urban_city_demo.sqlite3"
$env:REAL_DATA_ONLY = "false"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.sync_rbac
.\.venv\Scripts\python.exe -m scripts.city_catalog import ../../data/portable/city-catalog.json --demo
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Kiểm tra [danh sách toàn thành phố](http://127.0.0.1:8000/api/pois?scope=citywide) hoặc truy cập [trang địa điểm](http://127.0.0.1:8080/places) sau khi khởi động Web. Trong chế độ demo, 1.076 POI hiển thị với nhãn mô phỏng, 11 mục vẫn ẩn. Các địa điểm cần được xác minh tại nơi triển khai trước khi sử dụng thực tế.

## Nhập để rà soát

Dùng một cơ sở dữ liệu phát triển trống đã chạy migration và đồng bộ quyền. Giữ `REAL_DATA_ONLY=true` và bỏ cờ `--demo` khi chạy lệnh nhập.

```powershell
.\.venv\Scripts\python.exe -m scripts.city_catalog import ../../data/portable/city-catalog.json
```

- Bản nhập mặc định giữ POI và trải nghiệm ở trạng thái chờ xác minh hoặc ẩn. Cơ sở chưa kích hoạt, bài viết và mô hình cần duyệt lại.
- Cả hai chế độ đều giữ ngày giờ và sức chứa thiết kế. Tất cả các suất nhập vào đều ở trạng thái `tentative`, có 0 chỗ được phép bán và không có xác nhận hiệu lực.
- Nhập lại trên cùng bộ khóa không ghi đè dữ liệu. Để chuyển chế độ, dùng một cơ sở dữ liệu mới. Không trộn bản này với `seed_db` hoặc tệp lịch sử bên dưới.
- Không có tài khoản, thông tin đăng nhập, dữ liệu thanh toán, lịch trình cá nhân, hồ sơ xét duyệt, bằng chứng xác minh, nhật ký hay bảng tạm của hệ thống nhập liệu.
- Ảnh và mô hình dùng đường dẫn đến tệp trong Git hoặc URL nguồn. Chạy `git lfs pull` cho GLB. Xem [NOTICE](../../NOTICE) về OpenStreetMap, Wikimedia và điều kiện sử dụng tài sản.

## Xuất lại

Từ `apps/api`, trỏ `DATABASE_URL` về nguồn cần xuất và chọn tên tệp mới. Lệnh đọc theo danh sách bảng và trường cho phép. Rà soát nội dung tự do, giấy phép ảnh và quét toàn bộ tệp trước khi công bố.

```powershell
.\.venv\Scripts\python.exe -m scripts.city_catalog export ../../data/portable/city-review.json
```

---

## Bản lưu lịch sử tháng 10/2026

Phần dưới mô tả tệp [catalog.json](./catalog.json) và trình nhập phiên bản cũ. Dùng tệp này khi cần tái hiện bộ dữ liệu lịch sử.

Snapshot ngày 20/10/2026: 202 địa điểm, 202 trải nghiệm, 1.296 khung giờ lịch sử,
177 địa điểm AI Chat, 1 điểm đến, 5 hồ sơ cơ sở (đã loại thông tin liên hệ/quản trị)
và 4 câu chuyện landmark đã xuất bản.

## Cài trên database mới

1. Cài dependencies theo README của API, cấu hình DATABASE_URL cho PostgreSQL + PostGIS.
2. Từ `apps/api`:

   ```powershell
   alembic upgrade head
   python -m scripts.portable_catalog import ../../data/portable/catalog.json
   ```

3. Tạo tài khoản của máy mới bằng quy trình quản trị của dự án. Cấu hình API key riêng
   cho Goong, Gemini, Meshy và các tích hợp muốn sử dụng.
4. Chạy API, web và Portal theo README.

Lệnh import chạy trong một transaction, bỏ qua khóa đã tồn tại và không ghi đè
dữ liệu máy đích. Muốn giống snapshot, sử dụng database mới.
Không gọi `seed_db` cũ để ghi đè hoặc tự xác minh dữ liệu.

## Phạm vi và giới hạn

- Đây là dữ liệu tham khảo, không phải dữ liệu đã xác minh để bán dịch vụ.
  Giữ nguyên nhãn simulated/unverified của địa điểm và trải nghiệm.
- Các khung giờ giữ ngày gốc, chuyển tentative với 0 chỗ và bỏ xác nhận.
  Hồ sơ cơ sở nhập vào ở trạng thái pending/inactive, không có quyền Portal.
  Máy mới không có slot hoạt động để đặt chỗ thật cho đến khi được cập nhật/xác minh.
- Không chứa users, password hash, token, phiên đăng nhập, integration_secrets,
  hội thoại/lịch trình cá nhân, nhật ký, thanh toán, dữ liệu xét duyệt hoặc bằng chứng
  xác minh. Không chuyển quyền xác minh của máy cũ sang máy mới.
- Không chứa tác vụ Meshy: cả 5 mô hình tại thời điểm snapshot là bản nháp riêng tư.
  Chuyển bằng gói riêng nếu chủ dữ liệu cần giữ cả bản nháp.
- Ảnh/3D là file độc lập với database. Xem `assets-manifest.json` để biết các file cần
  chuyển và SHA-256; một số file đã có trong repo, số khác phải chuyển riêng.
  Không thay link ảnh ngoài bằng ảnh minh họa và giữ nguồn/giấy phép gốc.
- Clone + import chỉ khôi phục danh mục. Để có đủ file 3D, bản nháp và dữ liệu vận hành,
  cần gói chuyển riêng; không đẩy SQL dump hay `.env` thật lên Git.

## Xuất lại danh mục

```powershell
python -m scripts.portable_catalog export ../../data/portable/catalog-new.json
```

Exporter chỉ chọn các bảng/trường được liệt kê rõ trong code và từ chối mẫu API key
phổ biến. Địa điểm do gói lời kể tạo ra, cùng trải nghiệm và ca gắn với chúng, không được xuất. Luôn rà soát nội dung tự do trước khi chia sẻ. Đây không phải công cụ sao lưu
toàn bộ database.
