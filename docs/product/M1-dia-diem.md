# M1: địa điểm

M1 giữ danh mục địa điểm chung cho cả nền tảng: tên, tọa độ, loại, giờ mở cửa, nguồn, mức tin cậy và lời kể của người đã đi. Chỉ đường (M2), chat (M3), bản đồ 3D (M4) và lịch trình (M5) đều đọc từ đây.

Tài liệu này thay bản kế hoạch M1 ban đầu, vốn chỉ là danh sách 32 việc cần làm. Bảng 32 việc ghi theo code ngày 25/12/2026. Phần mức tin cậy, giá và việc tiếp theo cập nhật ngày 27/12/2026:

- 1 việc xong, 30 việc xong một phần, 1 việc chưa có. Chi tiết ở [bảng 32 việc](#32-việc-của-kế-hoạch-ban-đầu).
- Luồng nhập và hiện lời kể đã có code và test.
- Địa điểm có người kể đã vào lịch trình Top 5 và chat, xếp theo gu của khách.
- Còn mở: cảnh 3D vẫn hiện hình nền của địa điểm bị ẩn. Xem [lỗi còn mở](#lỗi-còn-mở).

## Ai cần M1

| Người dùng | Cần gì ở M1 |
|---|---|
| Khách du lịch | Biết chỗ nào đáng đi, hợp với ai, cần tránh gì, và thông tin đó đã được kiểm chứng chưa |
| Người mới tới và người ở Sài Gòn lâu | Tìm chỗ theo người đi cùng và theo gu, gồm cả quán trong hẻm mà danh mục du lịch thường thiếu |
| Đối tác | Địa điểm của mình hiện đúng; được đề xuất sửa, kèm nguồn |
| Quản trị viên | Biết địa điểm nào thiếu gì, sửa, xác minh, ẩn, gộp trùng và nhập dữ liệu mới |

## Dữ liệu đến từ đâu

- **Danh mục có nguồn**: OpenStreetMap, trang chính thức, thông tin do đối tác gửi. Quản trị viên đối chiếu nguồn rồi mới xác minh.
- **Gói lời kể**: một file JSON theo định dạng `saigon-insights-v1`. Mỗi điểm có tóm tắt đã viết lại, mẹo, điều cần lưu ý, nhãn, số người kể và tháng gần nhất. Vị trí lấy từ OpenStreetMap hoặc Overture Maps.
- **Trang chính thức**: `data/official/places.json` giữ địa chỉ, giá vé, giờ mở cửa đọc từ trang chính thức, kèm URL và ngày xem. Tệp chỉ vào hàng chờ duyệt. Xem [duyệt nguồn chính thức](#duyệt-nguồn-chính-thức).
- **Dữ liệu mô phỏng**: dùng để thử và trình diễn.

Trong gói lời kể, mỗi nhãn có một trong hai mức. `ke` nghĩa là có người kể điều đó. `suy` nghĩa là suy ra từ loại địa điểm hoặc món ăn. Bộ lọc và trang địa điểm chỉ dùng `ke`.

Thiếu thì ghi là thiếu. Giờ mở cửa chỉ có khi OpenStreetMap có. Không có địa chỉ thì ghi tên khu vực, không đặt ra số nhà.

Chủ dự án đã đồng ý (25/12/2026) cho dùng công khai lời kể đã viết lại, gồm cả trên bản chạy công khai. Gói gốc vẫn chỉ nằm trong `data/private/` (git bỏ qua thư mục này) và không bao giờ commit.

## Ba mức tin cậy

Mức tin cậy nằm ở cột `pois.verification_status`.

| | Đã xác minh (`verified`) | Có người kể (`community`) | Mô phỏng (`simulated`) |
|---|---|---|---|
| Nghĩa là | Quản trị viên đã đối chiếu với một nguồn | Có người đi thật kể lại, chưa ai đối chiếu | Dữ liệu thử |
| Trang địa điểm, danh sách | Có | Có, kèm nhãn "Có người đi thật kể" | Chỉ khi `REAL_DATA_ONLY=false` |
| Bộ lọc theo lời kể | Có, nếu địa điểm có lời kể | Có | Như dòng trên, nếu có lời kể |
| Chỉ đường | Có | Có | Chỉ khi `REAL_DATA_ONLY=false` |
| Lịch trình Top 5 | Có | Có, là điểm ghé tự do | Chỉ khi `REAL_DATA_ONLY=false` |
| Chat tìm địa điểm và lập lịch (`/api/chat/concierge`) | Có | Có, kèm số người kể | Chỉ khi `REAL_DATA_ONLY=false` |
| Bộ xếp lịch cũ: nhiều ngày, sửa lịch đã lưu | Có, khi có ca | Không thêm mới | Chỉ khi `REAL_DATA_ONLY=false` |
| Đặt chỗ | Có, khi trải nghiệm đã xác minh và còn ca | Không | Không |
| Bộ sưu tập trang chủ | Có, khi quản trị viên chọn | Có, khi quản trị viên chọn. Không có gì tự thêm | Chỉ khi `REAL_DATA_ONLY=false` |

Địa điểm nháp, chờ duyệt, bị ẩn hoặc bị từ chối không vào chỗ nào trong bảng. Danh mục bản đồ công khai (`/api/catalog/pois`, hành lang, ô lưới) còn hiện thêm địa điểm chưa xác minh (`unverified`) và đang chờ xem lại (`pending_review`), kèm đúng mức đó. Các điều kiện này khai báo một lần ở `apps/api/app/services/place_insights.py`.

Trong lịch trình và chat, mỗi điểm mang một nhãn `trust`:

| Nhãn | Khi nào | Khách thấy |
|---|---|---|
| `verified` | Đã xác minh và nguồn còn hạn | Đã xác minh |
| `recheck` | Đã xác minh nhưng nguồn đã hết hạn hoặc thiếu, hoặc lời kể đã rút | Cần kiểm lại |
| `community` | Có người kể, chưa ai đối chiếu | Có N người kể |
| `simulated` | Dữ liệu thử | Dữ liệu mẫu |

Giá đi kèm cách biết giá (`cost_basis`), và giá thiếu không bao giờ thành 0 đồng:

| `cost_basis` | Giá lấy từ đâu | Trong tổng tiền |
|---|---|---|
| `listed` | Giá vé đã duyệt, hoặc giá của ca | Cộng đúng số |
| `free` | Nguồn ghi miễn phí | 0 đồng |
| `level` | Mức giá trong lời kể: bình dân, vừa phải, thoải mái | Cộng số ước tính, tổng ghi "ước tính" |
| `unknown` | Không ai biết | Không cộng, ghi rõ còn bao nhiêu điểm chưa rõ giá |

Giá vé và giờ mở cửa từ nguồn chính thức hết hạn cùng với nguồn. Khi đó chúng trở lại "chưa rõ".

Một địa điểm đã xác minh vẫn có thể kèm lời kể. Lời kể không làm đổi mức tin cậy.

Trang Địa điểm lọc theo ba nhóm: "Đi với ai", "Gu" và "Bạn là". Chọn nhiều nhãn trong một nhóm là "hoặc", giữa các nhóm là "và". Các nhãn khai báo ở `packages/shared/src/insight-labels.json`. API giữ một bản giống hệt ở `apps/api/app/core/insight_labels.json`; sửa một file thì phải sửa cả hai.

Lời kể hiện chỉ có tiếng Việt. Bản tiếng Anh dịch tên nhãn và báo rằng phần tóm tắt chỉ có tiếng Việt.

## Nhập và rút gói lời kể

Chạy từ `apps/api`:

```bash
# Xem trước, không ghi gì
python -m scripts.import_insights ../../data/private/goi.json --dry-run

# Nhập thật
python -m scripts.import_insights ../../data/private/goi.json
```

Thay tên file bằng `-` để đọc từ stdin, dùng khi API chạy trong container không thấy `data/private/`.

Lệnh in số điểm thêm, đổi, giữ nguyên, rút và bỏ qua, kèm lý do của từng điểm bị bỏ qua.

**Kiểm trước khi ghi.** Một điểm sai là dừng cả gói. Gói bị từ chối khi có trường lạ, tọa độ ngoài TP.HCM, số điện thoại, link, email, tên nền tảng, số sao, nhãn lạ, hoặc nhãn ăn kiêng thiếu câu "Hỏi lại quán trước khi gọi món." Thông báo lỗi không in lại câu bị từ chối.

**Ghép với địa điểm có sẵn.** Lệnh tìm theo mã của điểm trước. Không thấy thì tìm trong bán kính 150 m, theo tên.

- Khớp một địa điểm: địa điểm đó giữ nguyên thông tin và mức tin cậy, chỉ thêm lời kể.
- Khớp nhiều địa điểm: bỏ qua và báo ra.
- Không khớp: tạo địa điểm mới ở mức "có người kể".

**Rút.** Mỗi gói là danh sách đầy đủ, không phải phần bổ sung.

- Muốn rút một điểm, nhập gói mới không có điểm đó. Lời kể ngừng hiện. Địa điểm do gói tạo ra được lưu trữ, không bị xóa, và mở lại khi điểm quay về.
- Gói làm mất hơn 20% số điểm đang hiện sẽ bị dừng. Nếu cố ý thì thêm `--allow-shrink`.
- Muốn rút hết, nhập gói có `points` rỗng kèm `--allow-shrink`.
- Gói tạo trước gói đã nhập gần nhất bị từ chối, để không mở lại điểm đã rút. Nếu cố ý thì thêm `--allow-older`. Ngày này lấy từ lần nhập gần nhất có thay đổi.
- Lùi migration `0035_place_insights` sẽ lưu trữ mọi địa điểm do gói tạo ra, trừ địa điểm đã xác minh. Nâng cấp lại rồi nhập gói thì chúng mở lại, trừ địa điểm quản trị viên đã ẩn. Sau khi nâng cấp lại, nhập gói dùng gần nhất trước rồi mới nhập gói mới hơn. Nhập thẳng gói mới thì mô tả cũ bị coi là quản trị viên đã sửa và được giữ lại.

Gói đổi tên, địa chỉ, tọa độ hoặc loại của một địa điểm chưa xác minh thì giá vé và giờ đã duyệt của nó trở lại "chưa rõ", tới khi nguồn chính thức được nhập và duyệt lại.

Nhập lại cùng một gói thì không có gì thay đổi. Ảnh của điểm nhập riêng bằng `scripts.import_place_photos`, xem [M3-tro-ly.md](M3-tro-ly.md), mục "Dữ liệu". Code ở `apps/api/scripts/import_insights.py`, luật kiểm nội dung ở `apps/api/app/schemas/place_insights.py`.

## Duyệt nguồn chính thức

Chạy từ `apps/api`, thêm `--dry-run` để xem trước:

```bash
python -m scripts.import_official_places ../../data/official/places.json
```

Mỗi địa điểm trong file được chỉ ra bằng một trong hai cách: `poi_id`, hoặc `insight_key` là mã của điểm trong gói lời kể. Nguồn không phải trang của chính địa điểm thì ghi `"source_type": "other"`. `note` là lời nhắn cho người duyệt, ví dụ khi hai trang ghi giờ khác nhau.

Lệnh chỉ tạo nguồn chờ duyệt, không đổi dữ liệu đang hiện. Sau đó quản trị viên mở portal, vào Nội dung, tab "Kiểm duyệt", và làm hai bước:

1. Duyệt từng nguồn. Bảng hiện giá trị đang có và giá trị nguồn đề xuất. Giá trị được ghi vào địa điểm lúc này. Có thể chọn nhiều nguồn, hoặc chọn tất cả, rồi duyệt một lượt. Nguồn không duyệt được ở lại danh sách kèm lý do.
2. Duyệt địa điểm. Khi các nguồn đã duyệt chứng minh đủ thông tin bắt buộc, địa điểm hiện trong danh sách chờ. Duyệt xong nó mới thành "đã xác minh".

Dừng ở bước 1 thì địa điểm vẫn chưa được ghi là đã xác minh. Nguồn có hạn 90 ngày kể từ ngày xem trang.

## Kiểm bộ xếp lịch theo gu

Chạy từ `apps/api`, trên cơ sở dữ liệu có gói lời kể:

```bash
REAL_DATA_ONLY=true python -m scripts.check_taste_planner
```

Lệnh chỉ đọc. Nó xếp 12 yêu cầu mẫu cho thứ Bảy kế tiếp, in từng phương án và thoát mã 1 khi: dưới 10 yêu cầu có từ 2 phương án; yêu cầu không có lịch mà thiếu lý do; "cặp đôi, yên tĩnh" và "nhóm bạn, đông vui" ra cùng phương án đầu, hoặc một trong hai không có phương án để so; điểm chưa rõ giá lại có số tiền; điểm ghi "đã xác minh" mà không có nguồn còn hạn.

`--real-routes` gọi dịch vụ chỉ đường thật cho một yêu cầu và tốn lượt gọi, tối đa 30 lượt kể cả gọi lại. Chỉ dùng khi chủ dự án đồng ý.

Ngày 27/12/2026, trên dữ liệu đang có: 12/12 yêu cầu có 5 phương án, chậm nhất 0,19 giây.

## Quản trị viên xử lý thế nào

Mở portal, vào Địa điểm, tab "Có người kể".

- **Sửa**: mức tin cậy giữ nguyên. Lần nhập sau không ghi đè trường đã sửa tay. Mô tả đã sửa hiện trên trang địa điểm, thay cho tóm tắt trong gói. Địa điểm có sẵn từ trước thì hiện cả mô tả của nó và phần lời kể.
- **Xuất bản**: cần một link nguồn HTTPS. Địa điểm chuyển thành đã xác minh, bằng chứng có hạn 365 ngày.
- **Ẩn**: địa điểm rời trang địa điểm, danh sách, danh mục bản đồ, Top 5 và chat. Lần nhập sau không mở lại. Portal chưa có nút đưa địa điểm đã ẩn về mức "có người kể". Hình nền trong cảnh 3D là ngoại lệ, xem mục dưới.
- **Gộp trùng**: làm ở trang quản trị bản đồ `/admin/geo-catalog`. Lần nhập sau đi theo địa điểm được giữ lại.

Bản nháp có phiên bản, xem trước tác động, quay lui, cổng, ranh giới phường và lưới ô cũng nằm ở `/admin/geo-catalog`. Phát hành chỉ ghi những trường có trong bản nháp. Trang Địa điểm sửa thẳng vào dữ liệu và không tạo phiên bản.

## Lỗi còn mở

- **Lịch theo gu hay kết thúc sớm.** Trong 60 phương án của bộ kiểm, 40 phương án còn trống ít nhất 3 giờ cuối, 11 phương án có hai quán cà phê liền nhau. Chuyến 09:00 đến 21:00 thường không có bữa tối.
- **Sửa một lịch đã lưu vẫn dùng bộ xếp lịch cũ.** Bộ cũ chỉ xếp điểm có ca, nên với lịch toàn điểm ghé tự do, nút "Sửa thông tin chuyến đi" và "Sửa bằng chat" không ra được lịch mới. Đổi thứ tự hoặc bỏ điểm thì dùng phần cùng chỉnh sửa lịch trình.
- **Cảnh 3D còn hiện hình nền của địa điểm bị ẩn.** Danh sách điểm và ô lưới trong cảnh đã bỏ địa điểm không công khai. Riêng lớp hình nền tòa nhà (`models_3d_registry.py`) chỉ xét `catalog_status`, nên vẫn trả hình nền kèm tên của địa điểm bị ẩn, nháp hoặc bị từ chối.
- **Bản nháp lưu trước ngày 25/12/2026 còn chứa giá trị trống.** Trước ngày đó, bản nháp ở `/admin/geo-catalog` ghi trống các trường mà biểu mẫu không có, như tag, mô tả, thông tin vé, ghi công nguồn, giờ mở cửa theo ngày. Lưu lại bản nháp trước khi phát hành để không xóa nhầm.

Hai điều dễ hiểu nhầm khi đọc dữ liệu:

- Ranh giới bốn phường thí điểm là hình chữ nhật viết tay (`PILOT_4_WARDS_SPEC`), dù nguồn ghi là OpenStreetMap. Đừng dùng mã phường hiện có làm số liệu chính thức.
- Mã ô trong cột `h3_r9` do code tự tính (`catalog_h3_geometry.py`), không phải mã của thư viện H3. Đừng ghép với dữ liệu H3 bên ngoài.

## 32 việc của kế hoạch ban đầu

Cách ghi:

- **Xong**: đạt đủ tiêu chí nghiệm thu và có test chứng minh.
- **Một phần**: có code chạy được, nhưng còn thiếu ít nhất một điểm của tiêu chí hoặc của phần việc, hoặc chưa có test.
- **Chưa có**, **Bỏ**, **Chưa kiểm được**: đúng như tên. Hiện không có việc nào bị bỏ hoặc chưa kiểm được.

Đường dẫn bắt đầu bằng `tests/` và `app/` nằm trong `apps/api/`. `TG` là `tests/test_geo_catalog.py`. "Trang bản đồ" là `apps/portal/src/pages/admin/AdminGeoCatalogPage.tsx`.

| Tình trạng | Số việc |
|---|---:|
| Xong | 1 |
| Một phần | 30 |
| Chưa có | 1 |
| Bỏ | 0 |
| Chưa kiểm được | 0 |

### Danh mục và nguồn

| Mã | Việc | Tình trạng | Dẫn chứng | Còn thiếu so với tiêu chí |
|---|---|---|---|---|
| M1-01 | Chuẩn địa điểm | Một phần | TG: `test_new_draft_poi_is_invisible_until_published`, `test_draft_does_not_change_public_data_and_publish_uses_optimistic_lock`, `test_public_reads_leave_out_places_that_are_not_public` | Lớp hình nền trong cảnh 3D vẫn trả tên địa điểm bị ẩn hoặc nháp |
| M1-02 | Cổng và hình nền tòa nhà | Một phần | `app/services/catalog_mapops.py`: `create_poi_entrance`, `create_footprint_and_link`, `link_shared_footprint_to_poi`; nối theo mã, không theo tên | Chưa có test cho một địa điểm nhiều cổng và nhiều địa điểm chung một hình |
| M1-03 | Giờ hoạt động | Một phần | TG: `test_multi_window_hours_with_lunch_break_and_unknown_is_not_closed`, `test_overnight_window_and_temporary_closure`, `test_holiday_override_and_text_parser` | Trang bản đồ chỉ nhận giờ dạng chữ, chưa nhập được ngày lễ và đóng cửa tạm thời |
| M1-04 | Trải nghiệm và ca | Xong | `tests/test_frame_schema.py`: `test_experience_slot_requires_non_null_slot_and_experience`, `test_frame_fixture_roundtrip_and_legacy_bridge` | Không thiếu. Trong lịch trình, ghé tự do lưu là `poi_visit`, đặt ca là `experience_slot` |
| M1-05 | Đối chiếu mã cũ | Một phần | TG: `test_dedup_scoring_distinguishes_branches_buildings_and_duplicates`, `test_cross_ward_duplicates_are_found_and_merge_keeps_history` | `sync_legacy_trip_place_aliases` chưa có test và chỉ đếm cặp gần giống, không đưa vào hàng chờ. Chat còn nối dữ liệu cũ theo tên (`_build_legacy_trip_place_bridge`) |
| M1-06 | Nạp và làm sạch | Một phần | TG: `test_staging_import_is_idempotent_and_reports_missing_fields`; `tests/test_import_insights.py`: `test_import_twice_changes_nothing` | Địa chỉ mới chỉ cắt khoảng trắng, chưa chuẩn hóa |
| M1-07 | Xác minh dữ liệu | Một phần | TG: `test_unverified_poi_with_no_evidence_is_never_scored_as_verified`; `tests/test_sourced_catalog.py`: `test_catalog_requires_current_sources_and_hides_expired_slot` | `_poi_evidence_state` vẫn trả "verified" cho địa điểm chỉ có link nguồn, không có bằng chứng |
| M1-08 | Dữ liệu thí điểm | Một phần | `scripts/export_geo_catalog_report.py` xuất bảng tỷ lệ thiếu | Mới có công cụ. Chưa có bộ 80–120 địa điểm đã khảo sát và 15–20 trải nghiệm có ca thật; dữ liệu mẫu không được tính |

### Lưới ô, ranh giới và truy vấn

| Mã | Việc | Tình trạng | Dẫn chứng | Còn thiếu so với tiêu chí |
|---|---|---|---|---|
| M1-09 | Chỉ mục H3 | Một phần | TG: `test_lat_lon_order_is_validated`, `test_parent_children_partition_without_double_counting` | Hai phép thử của tiêu chí đạt, nhưng lưới là tự viết, mã ô không phải mã H3 |
| M1-10 | Ranh giới phường | Một phần | TG: `test_assignment_comes_from_polygon_and_flags_shared_borders`, `test_polygon_validation_quarantines_self_intersection_and_keeps_holes` | Mã phường lấy từ ranh giới, nhưng ranh giới đang có là hình chữ nhật viết tay |
| M1-11 | Chỉ mục không gian | Một phần | GiST trong `migrations/versions/0001_initial.py`; TG: `test_radius_and_corridor_cross_ward_borders_and_keep_mandatory` | Bán kính tính bằng Python. Chưa có phép so với `ST_DWithin` |
| M1-12 | Độ đủ của ứng viên | Một phần | TG: `test_hybrid_lookup_matches_full_polygon_scan_for_every_ward`; giữ điểm bắt buộc: `test_radius_and_corridor_cross_ward_borders_and_keep_mandatory` | Mới đo theo phường. Chưa đo theo bán kính và hành lang |
| M1-13 | API ô | Một phần | `app/services/catalog_hybrid_query.py`: `summarize_h3_cells`; TG: `test_public_catalog_endpoints_and_admin_routes_are_protected` | "Phiên bản danh mục" chỉ là phiên bản của địa điểm sửa gần nhất (`current_catalog_version`). |
| M1-14 | API danh mục | Một phần | `app/api/routes/catalog_geo.py`; TG: `test_search_hides_drafts_resolves_aliases_and_filters_hours`, `test_unknown_price_is_none_not_zero` | Phần chuyến đi còn đọc bảng riêng `trip_places` (`app/services/trip/places.py`) |
| M1-15 | Phân công | Một phần | `app/services/catalog_mapops.py`: `create_mapops_task`; TG: `test_overlapping_open_task_scopes_are_rejected` | Từ một ô chưa mở được danh sách việc của ô đó. Biểu mẫu thiếu người nhận và hạn |
| M1-16 | Ưu tiên khảo sát | Một phần | `app/services/catalog_mapops.py`: `compute_scope_priority` | Lượt xem luôn bằng 0 vì hàm đếm loại `place` còn web gửi `poi`. Trọng số là hằng số trong code, API không cho đổi. Chưa có test |

### Trang quản trị và phát hành

| Mã | Việc | Tình trạng | Dẫn chứng | Còn thiếu so với tiêu chí |
|---|---|---|---|---|
| M1-17 | Màn hình lưới ô | Một phần | Trang bản đồ: `resolutionFromZoom`, chú giải, lọc phường, bảng chi tiết ô | Chưa vẽ cổng, chỉ tải 120 địa điểm. Số đếm và chi tiết của ô chỉ tính địa điểm công khai, trong khi danh sách có cả địa điểm bị ẩn. Chưa có test giao diện; lần rà này chỉ đọc code |
| M1-18 | Sửa trên bản đồ | Một phần | Trang bản đồ: bản nháp hiện độ dời và ô cũ, ô mới; TG: `test_draft_does_not_change_public_data_and_publish_uses_optimistic_lock` | Chưa kéo được ghim. Thiếu giá, thời lượng, tag, ca. Thêm hoặc ẩn cổng tác động ngay dữ liệu thật |
| M1-19 | Xem trước tác động | Một phần | `app/api/routes/admin_geo_catalog.py`: `api_preview_poi_impact` | Chỉ tính từ một điểm đi. Màn hình hiện số lịch, chưa hiện danh sách. Chưa có test |
| M1-20 | Quyền duyệt | Một phần | TG: `test_provider_cannot_propose_changes_to_someone_elses_poi`, `test_draft_does_not_change_public_data_and_publish_uses_optimistic_lock` | Hai bản nháp cùng tạo từ một phiên bản vẫn phát hành nối tiếp được, bản sau đè bản trước. Chưa có nút từ chối đề xuất |
| M1-21 | Phát hành trọn gói | Một phần | `app/services/catalog_mapops.py`: `publish_poi_atomic` ghi một lần; TG: `test_rollback_creates_a_new_version_instead_of_overwriting` | Chưa có test lỗi giữa chừng và cơ chế chạy lại khi lỗi. Quay lui không khôi phục cổng |
| M1-22 | Lan truyền thay đổi | Một phần | `app/api/routes/admin_geo_catalog.py`: `process_pending_catalog_outbox`; TG: `test_outbox_marks_plans_stale_and_never_cancels_confirmed_bookings` | Chỉ chạy khi quản trị viên bấm nút. Không nơi nào phát `SlotChanged`. Booking được giữ nhưng khách không được báo |
| M1-23 | Lịch sử và gộp | Một phần | TG: `test_cross_ward_duplicates_are_found_and_merge_keeps_history`; cột `POIVersion.diff_from_prev` | Sửa ở trang Địa điểm không ghi trường nào đổi. Bản so sánh bỏ sót mô tả, nguồn, cổng và chưa hiện trên màn hình |
| M1-24 | Bảng theo dõi | Một phần | `app/services/catalog_mapops.py`: `build_catalog_dashboard`, `export_catalog_dashboard_csv` | Chỉ có số tổng, chưa có danh sách hồ sơ cần sửa. Thiếu bộ lọc, nguồn cũ và lỗi tuyến |

### Kiểm định và bàn giao

| Mã | Việc | Tình trạng | Dẫn chứng | Còn thiếu so với tiêu chí |
|---|---|---|---|---|
| M1-25 | Thử migration | Một phần | `tests/test_database_foundation.py`: `test_upgrade_empty_sqlite_to_current_schema` | Chưa có báo cáo trước và sau, chưa thử hạ cấp phần danh mục. `test_alembic_single_head_and_migration_on_db_copy` bỏ qua bước nâng cấp dữ liệu cũ khi máy không có file `local_explorer.sqlite3` |
| M1-26 | Dữ liệu biên | Một phần | TG: `test_staging_import_is_idempotent_and_reports_missing_fields`, `test_dedup_scoring_distinguishes_branches_buildings_and_duplicates` | Thiếu giá không bị gắn cờ. Cổng sai chưa có test. Test chưa kiểm hồ sơ lỗi nằm đúng hàng chờ |
| M1-27 | Thử phát hành | Một phần | TG: xung đột phiên bản và chạy lại hàng đợi trong hai test của M1-20 và M1-22 | Chưa thử dời địa điểm qua ranh ô và chạy lại sự kiện bị lỗi |
| M1-28 | Kiểm tra thực địa | Chưa có | Không có | `docs/baselines/artifacts/geo_catalog_field_audit_sample.json` là file xuất tự động, không có sai số đo được và không có ảnh |
| M1-29 | Bảo mật | Một phần | `tests/test_security_access_matrix.py`: `test_role_matrix_401_403_mfa_and_service_account_boundaries`, `test_cross_user_cross_provider_and_cross_operator_isolation` | Chưa có test SQL injection và tải file cho danh mục |
| M1-30 | Hiệu năng | Một phần | `app/services/catalog_hybrid_query.py`: `run_hybrid_spatial_benchmark_and_ablation`; `docs/baselines/artifacts/geo_catalog_hybrid_benchmark.csv` | CSV thiếu cấu hình, phiên bản và tỷ lệ lỗi, đo trên SQLite. Truy vấn qua ô không nhanh hơn: p50 là 24,07 ms so với 18,96 ms |
| M1-31 | Thử liên module | Một phần | TG: `test_outbox_marks_plans_stale_and_never_cancels_confirmed_bookings`; `tests/test_m3_m5_e2e.py`: `test_m3_m5_full_cross_module_e2e_with_request_id_and_stale_conflict` | Chưa có một lượt chạy từ sửa địa điểm tới M2, M5, M3 và M4. Chưa có ảnh trước và sau |
| M1-32 | Bàn giao | Một phần | `docs/openapi.json`, `docs/contracts/geo_catalog.schema.json`; `tests/test_cross_module_contracts.py`: `test_each_module_runs_contract_suite_against_mock` | Chưa thấy biên bản M0 duyệt hợp đồng và bản demo giao diện |

Phần lời kể không nằm trong 32 việc ban đầu. Test của phần này ở `tests/test_import_insights.py` và `tests/test_place_insights.py`.

Chạy lại các test M1, từ `apps/api`:

```bash
python -m pytest -q tests/test_geo_catalog.py tests/test_place_insights.py tests/test_import_insights.py
```

## Việc tiếp theo

1. Bỏ hình nền của địa điểm bị ẩn khỏi cảnh 3D. Xem [lỗi còn mở](#lỗi-còn-mở).
2. Duyệt 30 nguồn chính thức của 14 điểm trung tâm, rồi duyệt 14 điểm đó. Xem [duyệt nguồn chính thức](#duyệt-nguồn-chính-thức).
3. Cho lịch theo gu dùng hết thời gian của khách, và cho sửa lịch đã lưu bằng bộ xếp lịch mới. Xem [lỗi còn mở](#lỗi-còn-mở).
4. Làm giao diện cho nội dung mới, gồm bản tiếng Anh của lời kể.
5. Thay ranh giới phường bằng dữ liệu thật, thêm hình nền tòa nhà và mã H3 chuẩn (M2, M4).
6. Khảo sát thực địa bốn phường thí điểm: Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh. M1-08 và M1-28 chỉ xong khi có số liệu này.
