# Lịch trình và chat theo gu

Ngày: 25/12/2026. Trạng thái: chủ dự án đã duyệt ngày 25/12/2026. Phạm vi: M3 (chat), M5 (Top 5), một phần M1 (điểm đã xác minh).

## Mục tiêu

Một người ở Sài Gòn, khách hay dân địa phương, nói mình đi với ai, thích gì, rảnh lúc nào. Họ nhận được vài lịch đi được thật, biết vì sao từng điểm hợp với mình, và biết rõ điều gì còn chưa chắc.

Kết quả cần đạt:

1. Trang lập lịch và chat trả về lịch trên bản chạy thật, nơi hiện chưa có điểm nào để xếp.
2. Hai người có gu khác nhau, cùng ngày giờ, nhận lịch khác nhau và thấy lý do.
3. Không chỗ nào hiện 0đ khi chưa biết giá, và không điểm nào mang nhãn "đã xác minh" khi chưa có người duyệt.

Không được để xảy ra: lịch trông chắc chắn nhưng dựa trên giá hoặc giờ đoán mà không nói ra.

## Hiện trạng (đo ngày 25/12/2026, DB ở máy)

| Việc | Hiện tại |
| --- | --- |
| Điểm đã xác minh | 0 |
| Điểm "có người kể" | 118, trong đó 112 có mức giá, 1 có giờ mở cửa |
| Top 5 với dữ liệu demo | 0 phương án, vì 183/186 điểm thiếu giờ mở cửa và bộ máy loại hết |
| Top 5 nếu chỉ mở cổng cho điểm có người kể | 1 phương án, gồm đúng một quán |
| Top 5 khi thêm chấm theo gu và khung giờ gợi ý (chạy thử) | 2 đến 5 phương án cho mỗi kiểu chuyến đi, dưới 1 giây, chưa tính đường đi thật |
| Nút chính trên trang lập lịch | Gọi bộ xếp lịch cũ, chỉ dùng ca đặt chỗ. Không còn ca nào trong tương lai |
| Lịch Top 5 đã lưu | Hàm đọc lịch đòi mọi điểm phải có trải nghiệm và ca, nên điểm ghé tự do sẽ gây lỗi |
| Đường đi khi tính Top 5 | Hỏi dịch vụ chỉ đường cho từng cặp điểm, tới 676 cặp mỗi lần bấm |

## Các hướng đã cân nhắc

| Hướng | Được | Mất |
| --- | --- | --- |
| **A. Nâng cấp Top 5 (đã chọn)** | Đã có ngân sách, giá chưa biết, giữ chỗ. Kết quả kiểm tra được | Lịch nhiều ngày vẫn chạy riêng |
| B. Dựa vào bộ nhiều ngày dùng AI | Trò chuyện tự nhiên, có lịch nhiều ngày | Phụ thuộc hạn mức AI, khó kiểm tra, không giữ chỗ được |
| C. Gộp cả ba bộ ngay | Sạch nhất về lâu dài | Sửa lịch đã lưu, đặt chỗ và chat cùng lúc |

Chủ dự án chọn A ngày 25/12/2026, và đồng ý giữ hai tệp Excel tới khi lấy xong dữ liệu.

## Thiết kế

### 1. Điểm nào được vào lịch

- `schedulable_statuses()` nhận thêm `community`. Gợi ý dọc đường (`routing_corridor.py`) dùng chung luật này. Trải nghiệm có thu tiền vẫn phải `verified`. Trạng thái của địa điểm và của trải nghiệm được xét riêng ở mọi nơi, nên một trải nghiệm đã duyệt tại điểm có người kể vẫn hiện và đặt được.
- Mỗi điểm trong lịch và trong chat mang một nhãn: "Đã xác minh", "Có N người kể" hoặc "Dữ liệu mẫu". "Đã xác minh" đòi nguồn đã duyệt còn hạn. Hết hạn thì ghi "Cần kiểm lại", hoặc "Có N người kể" nếu điểm có lời kể.
- Nơi có trải nghiệm trả tiền đang chờ duyệt không bị coi là vào cửa miễn phí. Giá của nơi đó là chưa rõ.
- Mở lại hai nút "Thêm vào chuyến đi" và "Hỏi AI" ở trang địa điểm có người kể.
- `require_verified=true` vẫn chỉ lấy điểm đã xác minh.

### 2. Giá

Mỗi điểm dừng có `cost_basis`:

| Giá trị | Khi nào | Hiện ra |
| --- | --- | --- |
| `listed` | Có giá, nguồn đã duyệt và còn hạn | 80.000đ/người |
| `free` | Nguồn đã duyệt ghi miễn phí, hoặc `ticket_info` ghi miễn phí | Miễn phí |
| `level` | Chỉ có mức giá từ lời kể | Vừa phải, khoảng 60 đến 300 nghìn/người |
| `unknown` | Còn lại | Chưa rõ giá |

- Ba mức theo định nghĩa đã dùng khi gắn nhãn: bình dân dưới 60 nghìn, vừa phải 60 đến 300 nghìn, thoải mái trên 300 nghìn mỗi người.
- Để so với ngân sách, máy dự trù 50, 150 và 400 nghìn mỗi người. Ba số này nằm một chỗ trong code và luôn được gọi là ước tính.
- Tổng tiền ghi "ước tính" khi có điểm `level`, và ghi thêm "chưa gồm N điểm chưa rõ giá" khi có điểm `unknown`.
- Ngân sách 0 đồng chỉ nhận điểm `free`.
- Phương án có điểm chưa rõ giá không được khen là "tiết kiệm nhất".

### 3. Giờ

- Có giờ mở cửa thì giữ luật cứng như hiện nay.
- Chưa có giờ thì dùng khung giờ gợi ý suy từ vai trò và nhãn khung giờ của lời kể, ví dụ ăn trưa 10:30 đến 14:00, ăn tối 17:00 đến 21:30, bar từ 18:00. Lịch ghi "Chưa rõ giờ mở cửa, nên gọi trước".
- Không có cả vai trò thì xếp được mọi lúc trong 8:00 đến 21:00, với cùng lời nhắc.
- Khung giờ gợi ý không bao giờ hiện như giờ mở cửa.
- Hai bữa chính cách nhau ít nhất 3 giờ.

### 4. Gu

Yêu cầu lập lịch có thêm các trường, đều không bắt buộc:

| Trường | Giá trị |
| --- | --- |
| Đi với ai | 6 nhãn nhóm `ai` |
| Thích gì | 12 nhãn nhóm `gu`, cộng "Thủ công" và "Thư giãn" đang có |
| Bạn là | lần đầu tới, mới chuyển tới, ở lâu (nhóm `la`) |
| Không khí | yên tĩnh, đông vui (nhóm `kk`) |
| Muốn tránh | 6 nhãn nhóm `ngai` |
| Món chay | có hoặc không |
| Nhịp đi | thong thả, vừa, dày |

Cách chấm một điểm:

- "Thích gì" quyết định điểm có liên quan không. Nhãn do người kể nói (`ke`) nặng hơn nhãn suy ra (`suy`). Điểm chưa có lời kể vẫn dùng loại địa điểm như hiện nay.
- Các trường còn lại cộng hoặc trừ điểm. Có nhãn trùng thì cộng, có nhãn muốn tránh thì trừ.
- **Không có nhãn nghĩa là chưa biết, không phải là không hợp.** Dữ liệu còn thưa: chỉ 9/118 điểm có nhãn cặp đôi và 2/118 có nhãn lần đầu tới.
- "Lần đầu tới" cộng điểm cho địa danh, vì nhãn riêng còn quá ít.
- Món chay là điều kiện cứng cho các bữa ăn. Không đủ quán thì nói rõ. Luôn kèm câu "Hỏi lại quán trước khi gọi món."
- Không làm bộ lọc dị ứng: dữ liệu không đủ để hứa an toàn.
- Không chọn gu thì điểm số giữ như công thức cũ. Có gu thì công thức ghi phiên bản `m5-utility-v2`.

Mỗi điểm dừng có tối đa hai lý do và một lưu ý, lấy từ nhãn thật, ví dụ "Người kể hay đi cặp đôi". Nhãn `suy` không được viết như lời người kể.

### 5. Xếp lịch

- Chọn ứng viên chia đều theo từng sở thích. Hiện 24 chỗ có thể bị một loại, như cà phê, chiếm hết.
- Nhịp đi quyết định số điểm tối thiểu: khoảng 3 giờ, 2 giờ hoặc 1,5 giờ một điểm, từ 1 đến 6 điểm. Không xếp đủ thì giảm dần và nói rõ.
- Khi so các ứng viên, thời gian đi tính theo khoảng cách ước lượng ngay trên máy chủ. Chỉ các phương án cuối cùng mới hỏi dịch vụ chỉ đường. Cách này giảm từ hàng trăm lượt hỏi xuống khoảng 25 lượt.
- Dịch vụ chỉ đường lỗi thì vẫn trả lịch, ghi "Thời gian đi là ước tính".

### 6. Trang lập lịch

```
Đi với ai?     (Một mình) (Cặp đôi) (Nhóm bạn) (Gia đình có bé) ...
Thích gì?      (Ăn uống) (Cà phê) (Lịch sử) (Bar, nhạc sống) ...
Khi nào?       26/12   17:00 đến 22:00     2 người
Ngân sách      1.000.000đ cả nhóm
▸ Thêm tùy chọn: nhịp đi, không khí, muốn tránh, món chay, bạn là
                [ Gợi ý lịch cho tôi ]

Phương án 1                       ước tính 600.000đ cả nhóm
18:00  Quán A     Vừa phải, 60 đến 300 nghìn/người · Có 11 người kể
       Hợp vì: người kể hay đi cặp đôi, không gian yên tĩnh
       Lưu ý: chưa rõ giờ mở cửa, nên gọi trước
19:40  Quán B     ...
                [ Lưu lịch ]  [ Xem trên bản đồ ]
```

- Chuyến trong ngày: nút chính gọi Top 5. Khối "Năm lịch trình khác nhau" ở cuối trang được bỏ vì trùng.
- Chuyến nhiều ngày, sửa lịch đã lưu, hoặc đi từ chat nhiều ngày sang: giữ bộ xếp lịch cũ.
- Điểm xuất phát không bắt buộc. Không chọn thì dùng trung tâm Quận 1 và ghi rõ.
- Danh sách điểm muốn ghé gồm cả điểm có người kể, trên toàn thành phố.
- Gu được nhớ trong trình duyệt cùng chuyến đi đang soạn, như các trường hiện có.
- Dòng "Danh mục đã xác minh" ở mỗi phương án đổi thành số điểm theo từng nhãn.

### 7. Chat

- "Tối nay đi cà phê với người yêu, ngại ồn" được hiểu thành ngày, giờ, 2 người, cặp đôi, cà phê, tránh ồn. Hiểu được cả tiếng Việt không dấu và tiếng Anh. Việc này chạy bằng luật, không tốn lượt gọi AI.
- Thiếu ngân sách thì tạm tính 300 nghìn/người và nói ra, kèm nút sửa. Thiếu ngày hoặc giờ thì hỏi, mỗi lần một câu.
- Chat gọi đúng bộ Top 5 của trang lập lịch, nên cùng yêu cầu thì ra cùng kết quả.
- Khi tìm quán, chat cũng xếp theo gu và kèm lý do.
- Câu chữ chỉ nói "đã xác minh" với điểm đã xác minh. Phần kiểm tra câu trả lời chặn câu nói khác đi.

### 8. Lịch đã lưu

- Lưu, mở lại, chia sẻ, cộng tác, so sánh và xếp lại đều dùng được với điểm ghé tự do: `experience_id` và `slot_id` có thể trống, giao diện nhận diện điểm dừng theo `id` của điểm dừng.
- Các chỗ khác đang đọc thẳng `stop.experience` (gợi ý khi trời mưa, tóm tắt AI, bảng so sánh trong `ai.py` và `planner.py`) cũng phải chịu được điểm ghé tự do. Đổi ca chỉ hiện với điểm có ca.
- Thêm cột `itinerary_stops.cost_basis`. API trả giá trống khi chưa rõ giá.
- Máy chủ tự tính lại giá khi lưu, không tin số tiền do trình duyệt gửi.

### 9. Điểm có nguồn chính thức

Hai tệp Excel không khớp nhau: vé Bảo tàng Lịch sử và Bảo tàng Mỹ thuật là 60.000đ ở tệp này, 30.000đ ở tệp kia. Hạn dữ liệu của 15 điểm là 31/12/2026. Vì vậy không nhập thẳng số cũ.

1. Mở lại từng trang chính thức, ghi giá, giờ, địa chỉ, ngày xem. Trang không ghi thì để trống.
2. Lưu thành một tệp JSON nhỏ trong `data/official/`, mỗi thông tin kèm URL nguồn. Hạn kiểm lại là 90 ngày.
3. Nhập vào hàng chờ đang có ở trang quản trị. **Chủ dự án hoặc quản trị viên bấm duyệt**, máy không tự duyệt.
4. Điểm đã có trong danh mục thì nâng cấp chính điểm đó và giữ lời kể, không tạo bản sao. Lần nhập gói lời kể sau không được hạ hoặc ẩn điểm đã xác minh.
5. Xoá hai tệp Excel, cập nhật tài liệu nhắc tới chúng.

Thêm cột `pois.ticket_price_vnd` (trống là chưa biết, 0 là miễn phí). Nguồn được phép chứng minh thêm giá vé và giờ mở cửa. Hết hạn thì giá và giờ trở lại "chưa rõ".

### 10. Lịch nhiều ngày

Chỉ sửa cách hiện giá: ghi "giá tham khảo, chưa kiểm", và điểm tham quan có giá 0 thì hiện "Chưa rõ giá vé" thay cho "Miễn phí". Áp dụng cho màn hình, bản in và tổng tiền.

## Ràng buộc

- Không thêm thư viện, không thêm lượt gọi AI.
- Test dùng dữ liệu tự đặt, không chép nội dung lời kể vào repo.
- Tệp trong repo không nói lời kể được lấy từ đâu.
- Giao diện kiểm tra tiếng Việt và tiếng Anh, sáng và tối, bàn phím, màn hình hẹp, giảm chuyển động.
- Lời kể chưa có bản tiếng Anh: giao diện tiếng Anh dịch nhãn và lý do, phần lời kể để dự án 3.

## Nghiệm thu

1. Bộ 12 yêu cầu mẫu chạy trên DB có gói lời kể, chế độ dữ liệu thật: một mình, cặp đôi, nhóm bạn, gia đình có bé, cùng ba mẹ, người ở lâu, lần đầu tới, ăn chay, trời mưa, ăn khuya, ngân sách thấp, không chọn gu. Ít nhất 10 yêu cầu có từ 2 phương án trở lên. Yêu cầu không có lịch phải nói được lý do.
2. Cùng ngày giờ, "cặp đôi, yên tĩnh" và "nhóm bạn, đông vui" cho phương án đầu khác nhau.
3. Quét toàn bộ kết quả trên: không có giá 0đ cho điểm chưa rõ giá, không có nhãn "đã xác minh" sai.
4. Lưu một lịch toàn điểm ghé tự do rồi mở lại, chia sẻ và xếp lại đều chạy.
5. Một lần gợi ý dưới 5 giây, tính cả hỏi đường thật.
6. Test, lint và build của API, web, portal đều qua.

## Để sau

- Gộp lịch nhiều ngày vào cùng danh mục và cùng bộ máy.
- Đồng bộ gu theo tài khoản, học gu từ hành vi.
- Lời kể tiếng Anh (dự án 3). Đường đi và ranh giới thật (dự án 4).
- Bộ lọc dị ứng, khi có nguồn đủ tin.

## Phần người làm tự quyết

Tên trường và tên hàm, trọng số chấm điểm trong khoảng 0 đến 1, bảng khung giờ gợi ý đầy đủ, từ khóa nhận diện trong chat, cách chia task. Đổi mức giá, câu chữ về độ tin cậy, hoặc ai được duyệt nguồn thì phải hỏi lại.
