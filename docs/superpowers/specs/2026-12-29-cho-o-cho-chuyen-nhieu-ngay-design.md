# Chỗ ở cho chuyến nhiều ngày

Ngày 29/12/2026. Đã duyệt.

## Mục đích

Khách đi từ hai ngày trở lên nhận luôn một chỗ ở hợp lịch, đổi được bằng một nút. Không đặt phòng, không cam kết giá.

## Đã cân nhắc

1. **Máy chọn khách sạn sau khi ghép xong các ngày (đã chọn).** Không tốn lượt AI, không bịa ra tên, dùng lại phần chỗ ở có sẵn trong `services/trip`.
2. AI chọn từ danh sách. Tốn thêm lượt AI trong khi gói miễn phí chỉ có 15 lượt mỗi phút, và trái nguyên tắc "AI chỉ gạch bỏ".
3. Chỉ hiện danh sách khách sạn bên cạnh lịch. Tiền và đường đi trong lịch vẫn thiếu phần lớn nhất.

## Quy tắc

- Mỗi chuyến một chỗ ở, 2 người một phòng, số đêm là số ngày trừ một. Tối đa vẫn 3 ngày.
- Mặc định có chỗ ở khi đi từ 2 ngày. Khách nói đã có chỗ ở, hoặc là người ở Sài Gòn lâu, thì không xếp.
- Xếp hạng theo quãng từ khách sạn tới điểm đầu và điểm cuối mỗi ngày, cộng phần lệch hạng phòng. Khách nêu khu muốn ở thì khu đó đứng trước. Đưa ra tối đa 3 chỗ, mọi chỗ đều đã tính lại cả chuyến và nằm dưới ngân sách.
- Ngân sách: để dành tiền phòng trước khi ghép các ngày. Không đủ cho phòng nào thì vẫn đưa lịch và nói rõ là chưa gồm chỗ ở.
- Giá là giá tham khảo mỗi phòng mỗi đêm. Giá lấy từ trang của khách sạn thì là `listed`, ước theo hạng thì là `level`, không biết thì `price` là 0 và `price_basis` là `unknown`, màn hình ghi "Chưa rõ giá".
- Đổi một ngày, sửa thông tin hay nhắn thêm thì giữ khách sạn đang chọn nếu nó còn vừa tiền.
- Chưa làm: phim "Xem hành trình" chưa chạy đoạn từ và về khách sạn.

## Hợp đồng API

- `options[].stays` và `itinerary.stays`: danh sách `Place`, chỗ đang chọn đứng đầu, sau đó là các chỗ đổi được. Vắng mặt nghĩa là API không tính lại: web giữ danh sách cũ, trừ khi lịch mới đắt hơn thì bỏ các chỗ để đổi.
- `itinerary.brief`: có khi đề bài thay đổi (khách nói đã có chỗ ở). Vắng mặt nghĩa là API không tính lại: web giữ danh sách cũ, trừ khi lịch mới đắt hơn thì bỏ các chỗ để đổi.
- `itinerary.itinerary.stay_place_id` trỏ vào `places`, có `kind` là `cho-o`, `price` là giá mỗi phòng mỗi đêm. `details` có thể có `stars`, `price_source`, `price_seen_on`, `website`, `near` (danh sách tên), `photos`.
- `POST /api/assistant/messages` với `{"action": "stay", "stay": <id> | "other" | "none"}`: đổi sang chỗ nêu mã, sang chỗ hợp kế tiếp, hoặc bỏ chỗ ở. Trả sự kiện `itinerary`, không gọi AI.
- `brief.stay` là `need`, `have` hoặc `null`.
