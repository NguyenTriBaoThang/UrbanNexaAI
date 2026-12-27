# Thông tin đọc từ trang chính thức

`places.json` có 14 điểm ở trung tâm TP.HCM. Mỗi thông tin kèm URL và ngày xem (26/12/2026), dùng được 90 ngày kể từ ngày xem. Tệp chỉ đưa nguồn vào hàng chờ; quản trị viên xem từng nguồn rồi mới duyệt.

Từ `apps/api`:

```bash
python -m scripts.import_official_places ../../data/official/places.json --dry-run
```

Bỏ `--dry-run` để đưa vào hàng chờ. Nếu lệnh báo một điểm khớp nhiều địa điểm, ghi `poi_id` của cơ sở dữ liệu đang dùng vào bản sao của tệp, vì mã này khác nhau giữa các cơ sở dữ liệu. Khi xem lại trang, sửa giá trị và `viewed_on`; không sửa ngày nếu chưa mở lại trang.

## Cách chọn nguồn

- Ưu tiên trang của chính địa điểm hoặc đơn vị quản lý. Điểm không có trang riêng dùng được thì lấy từ cổng của Thành phố (hochiminhcity.gov.vn) hoặc trang của Trung tâm Xúc tiến Du lịch TP.HCM (visithcmc.vn).
- Trang riêng của địa điểm thắng bài giới thiệu trên visithcmc.vn, vì bài ở đó còn ghi 30.000đ cho Bảo tàng Thành phố và 40.000đ cho Bảo tàng Chứng tích Chiến tranh, trong khi hai bảo tàng công bố 60.000đ từ 01/10/2026.
- Không dùng hello.hochiminhcity.gov.vn: trang này tự ghi là tổng hợp từ Wikipedia, báo và trang bán vé.
- Tọa độ lấy từ OpenStreetMap (© OpenStreetMap contributors, ODbL): tọa độ của nút, hoặc điểm giữa khung bao của công trình.
- `category` là cách xếp loại của dự án dựa trên mô tả trong trang: `nature` cho công viên và Thảo Cầm Viên, `tham-quan` cho các điểm còn lại.
- Giờ được viết lại theo dạng máy đọc được, ví dụ "8h00 đến 17h, từ thứ 2 đến chủ nhật" thành `T2-CN 08:00-17:00`.

## Giá và giờ

| Điểm | Giá vé người lớn | Giờ mở cửa |
| --- | --- | --- |
| Dinh Độc Lập | Để trống. Trang có bốn mức giá người lớn: 40.000đ (chỉ Dinh), 65.000đ (Dinh và xe điện), 80.000đ (Dinh và Nhà trưng bày), 105.000đ (Dinh, Nhà trưng bày và xe điện) | 07:00–18:00 hằng ngày |
| Bảo tàng Lịch sử | 60.000đ từ 01/10/2026 | 08:00–11:30 và 13:00–17:00, nghỉ thứ Hai |
| Bảo tàng Thành phố | 60.000đ từ 01/10/2026 | 08:00–17:00 hằng ngày |
| Bảo tàng Mỹ thuật | Để trống. Xem ghi chú bên dưới | 08:00–17:00 hằng ngày |
| Bảo tàng Chứng tích Chiến tranh | 60.000đ từ 01/10/2026 | Để trống. Trang tham quan ghi đóng cửa 17:30, trang chính sách mua vé ghi 17:00 |
| Thảo Cầm Viên | 60.000đ, trang tính người lớn từ 1,3 m | Để trống. Cùng một trang web ghi đóng cửa 18:00 ở bài hướng dẫn và 18:30 ở mục hỏi đáp |
| Công viên Tao Đàn | Để trống. Trang ghi thường miễn phí, có thu phí khi có lễ hội hoặc triển lãm | 07:00–22:00 hằng ngày |
| Chợ Bến Thành | Không ghi | Để trống. Ba bài trên visithcmc.vn ghi ba khung giờ khác nhau |
| Bưu điện Trung tâm, Nhà thờ Đức Bà, Đường sách, Nhà hát Thành phố, Công viên Bến Bạch Đằng, Trụ sở Ủy ban nhân dân Thành phố | Không ghi | Không ghi |

Bảo tàng Mỹ thuật: trang riêng (baotangmythuattphcm.com.vn) chỉ mở được qua http vì chứng chỉ https đã hết hạn, còn lệnh nhập chỉ nhận https. Vì vậy tên, địa chỉ và giờ lấy từ visithcmc.vn, giá để trống.

- Giá: chân trang chủ và trang `/tham-quan` của bảo tàng ghi 60.000đ/lượt. Trang `/dat-ve` của chính bảo tàng vẫn ghi người lớn 30.000đ, visithcmc.vn cũng ghi 30.000đ. Nên hỏi bảo tàng trước khi ghi giá.
- Địa chỉ, cho người duyệt: trang bảo tàng ghi cả "97A Phó Đức Chính, phường Nguyễn Thái Bình" và "97 Phó Đức Chính, phường Bến Thành"; tệp ghi "97A Phó Đức Chính, Quận 1" theo visithcmc.vn.

## Điểm chưa đưa vào

Chợ Tân Định: hai trang chính thức ghi địa chỉ khác nhau, 314–336 Hai Bà Trưng (visithcmc.vn) và 314–316 Hai Bà Trưng (danh mục di tích trên cổng Thành phố). Địa chỉ là thông tin bắt buộc nên điểm này chờ xác nhận. visithcmc.vn ghi giờ 05:00–23:00 hằng ngày.

- visithcmc.vn, xem lại ngày 27/12/2026: https://visithcmc.vn/listing/shopping/the-unique-markets-in-the-city-you-should-not-miss/
- Cổng Thành phố: bản PDF danh mục di tích, tên tệp ghi ngày 14-4-2026, số quyết định để trống. Lúc đọc chỉ ghi lại tên tài liệu, chưa ghi đường dẫn, và tìm lại theo sơ đồ trang của cổng thì không thấy.
