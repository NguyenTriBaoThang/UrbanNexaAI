# Quản lý POI theo ô H3

Trong Portal, mở **Nội dung → Quản lý POI theo ô H3** tại `/admin/h3-pois`. Tài khoản cần quyền `admin:places`. Trang **Bản đồ H3 & Địa giới** vẫn dùng được cho việc kiểm tra phường, rà trùng và phát hành.

## Đối chiếu dữ liệu

1. Chọn **UrbanNexaAI** để xem các bản ghi danh mục đã phát hành và POI mới ở trạng thái nháp. Đây là màn hình nội bộ, vì vậy số điểm có thể khác web du khách.
2. Chọn **Đối chiếu · Quận 1** để xem dữ liệu nguồn. Ở chế độ **Cả hai nguồn POI**, nếu danh mục có cùng URL đối tượng OpenStreetMap, bản ghi UrbanNexaAI được ưu tiên. Các điểm chỉ giống tên vẫn cần kiểm tra thực địa.
3. Tìm tên, địa chỉ, ID nguồn hoặc nhập mã H3 chuẩn rồi nhấn Enter. Chọn R7–R11, bấm ô trên bản đồ hoặc trong danh sách. Chọn vòng k từ 0 đến 5 để xem cả vùng lân cận. Diện tích và tọa độ trong bảng thuộc ô trung tâm.
4. Chọn **POI** để tra cứu, **Đường** để lọc loại đường và xem các ô giao cắt. Một đường qua nhiều ô được tính một lần trong mỗi ô. Tổng số đường là số đoạn riêng biệt. Tệp GeoJSON xuất toàn bộ kết quả của thẻ đang chọn, gồm cả những trang chưa mở. Đường được xuất nguyên đoạn.
5. Khi trình duyệt thiếu WebGL, lưới, đường, điểm và trình sửa vẫn dùng được trên bản đồ 2D. Goong là nền bản đồ tùy chọn.

## Chỉnh sửa và kiểm duyệt

- Chọn một điểm hoặc **Thêm POI**. Bấm bản đồ, kéo chốt hoặc nhập vĩ độ và kinh độ. Hoàn tác và làm lại vị trí bằng nút hoặc Ctrl+Z và Ctrl+Y khi con trỏ ở ngoài ô nhập. Có tối đa 50 bước trong phiên sửa.
- Kiểm tra tên, loại, địa chỉ và giờ trước khi lưu. Bản nháp lấy từ lớp đối chiếu có đường dẫn đối tượng nguồn và ghi công. Dữ liệu nguồn chưa được UrbanNexaAI xác minh. Điểm đã có liên kết nguồn chuyển sang trang quản trị tương ứng.
- Chọn **Lưu bản nháp**, sau đó **Mở để kiểm duyệt**. Liên kết mang ID và phiên bản của bản nháp. Với POI đã phát hành, thay đổi tọa độ chỉ có hiệu lực sau bước duyệt. Nếu bản ghi đã thay đổi, tải lại danh mục để đối chiếu.
- Dữ liệu đường dùng để xem và kiểm tra, không thay đổi đồ thị định tuyến, ETA hay giá của chuyến đi.

## Dữ liệu nguồn và chỉ mục

Bộ Quận 1 do người dùng cung cấp, trích xuất Overpass ngày 19/11/2026. © OpenStreetMap contributors, [ODbL 1.0](https://www.openstreetmap.org/copyright). Phần dữ liệu dẫn xuất nằm ở `apps/api/data/h3_q1.json`. Bản sao trong `public/DataJson` trùng với `DataJson`. Danh sách 177 địa điểm trong `src/data/places.json` đã có ở `data/sai_gon_places.json`.

| Tệp | Đã lấy | Xử lý |
| --- | ---: | --- |
| POIs/POI_Quan1.geojson | 5.037 điểm | Giữ ID, tọa độ, tên, phân loại, địa chỉ và giờ nếu có. Bỏ trường điện thoại, email và các thẻ liên hệ khác. |
| Roads/Roads_Quan1.geojson | 5.115 đoạn | Giữ LineString, loại và chiều đường. Loại một Polygon có highway=platform. |

`h3-js` tính ô trực tiếp từ vĩ độ và kinh độ. Lớp đối chiếu có 132 ô R9 chứa POI và 169 ô R9 có dữ liệu khi tính cả đường. Đoạn đường được lấy mẫu để tìm ô ứng viên, sau đó kiểm tra giao cắt cạnh đa giác trong vùng Quận 1. Mã chuẩn này khác chỉ mục nội bộ `h3_r9` của hệ thống địa giới. Không dùng lẫn hai mã khi gọi API.

## Làm mới và kiểm tra

Từ `apps/api`, chạy với thư mục nguồn chứa hai thư mục con POIs và Roads. Lệnh chỉ tạo tệp đối chiếu, không nhập hàng loạt vào bảng POI.

```powershell
python -m scripts.prepare_h3_reference "C:\path\to\goong-h3-map\DataJson"
python -m pytest -q tests/test_h3_workspace.py tests/test_geo_catalog.py tests/test_rbac.py tests/test_api_contract.py
```

Từ `apps/portal`, chạy `npm ci`, `npm run test:h3`, `npm run lint` và `npm run build`. Các kiểm thử số lượng gắn với ảnh chụp dữ liệu nêu trên, cần đối chiếu khi đổi nguồn.

API quản trị phục vụ lớp đối chiếu qua `GET /api/admin/geo-catalog/h3/reference` và các trường cần thiết của danh mục qua `GET /api/admin/geo-catalog/h3/points`. Bản nháp đi qua `POST /api/admin/geo-catalog/pois/draft` và quy trình kiểm duyệt sẵn có.
