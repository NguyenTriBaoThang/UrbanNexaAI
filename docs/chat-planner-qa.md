# Kiểm tra ràng buộc từ Chat sang Planner

## Kịch bản trước demo

Dùng tài khoản du khách thử và dữ liệu tách biệt. Chọn ngày có một lớp gốm đã xác minh, bắt đầu lúc 10 giờ theo giờ Việt Nam và còn ít nhất ba chỗ. Thay ngày trong câu mẫu nếu cần.

1. Mở `/chat` và gửi “Lập lịch 2 người ngày 21/12/2030 từ 9h đến 16h ngân sách 3 triệu đi xe máy, giữ lớp gốm lúc 10 giờ”.
2. Ghi lại mã ca, thời gian, số khách và ngân sách nhóm. Gửi “Thêm 1 người, giữ lớp gốm lúc 10 giờ”.
3. Hủy đề xuất đầu tiên và kiểm tra lịch cũ vẫn dành cho 2 người. Gửi lại, xác nhận áp dụng rồi chọn **Mở trong Planner**.
4. Đối chiếu biểu mẫu, yêu cầu gửi đi và các phương án trả về. Thử lần lượt thêm một người và bớt một người. Mỗi lần xác nhận phải tính từ số khách đã chốt gần nhất.
5. Lặp lại ở `/chat?mode=workspace` với lịch 2 ngày có lớp gốm vào ngày thứ hai. Mở phiên bản mới nhất trước khi chuyển sang Planner.

| Ràng buộc | Trước khi sửa | Sau khi chấp nhận thêm 1 người |
| --- | --- | --- |
| Số khách | 2 | 3 |
| Ngân sách cả nhóm | 3.000.000 ₫ | 3.000.000 ₫ |
| Hạn về | 16:00 | 16:00 |
| Lớp gốm | 10:00 | Cùng ngày học, địa điểm và ca 10:00 |
| Tổng chi phí | Tính cho 2 người | Tính lại cho 3 người |

Giữ giờ học trong lịch chưa tạo đơn đặt chỗ. Không bấm giữ chỗ hoặc thanh toán khi chạy kịch bản này.

## Cách đối chiếu

- **Trợ lý du lịch** dùng `structured_request.locked_slots`. So sánh `slot_id` trước và sau xác nhận với từng phương án Top 5.
- **Lịch trình nhiều ngày** lưu ngày, giờ và mã địa điểm trong `trip.fixed_visit`. Mã địa điểm ở đây thuộc danh mục riêng. Planner đối chiếu tên và tọa độ trước khi tra ca đã xác minh, đúng ngày, đủ chỗ. Nếu chưa xác định được một ca duy nhất, dừng gợi ý và kiểm tra lại dữ liệu.
- **Planner** gửi `required_slot_id` khi tìm lịch trình gợi ý và `locked_slots` khi tối ưu Top 5. Đối chiếu cả các điểm dừng trả về. Giờ 16:00 ở Việt Nam tương ứng 09:00 UTC cùng ngày.
- **Tình huống từ chối** gồm hết chỗ trước khi xác nhận, vượt ngân sách, đổi sai giờ và gửi lại đề xuất đã hủy. Kiểm tra lịch đã lưu và số khách không đổi.

## Kiểm thử tự động

Trong môi trường Python của `apps/api`, chạy từ thư mục đó.

```sh
python -m pytest -q tests/test_m3_m5_e2e.py tests/test_itinerary_suggestions.py tests/test_planner.py tests/test_api_contract.py tests/test_m3_concierge.py tests/test_ai_workflows.py tests/trip tests/test_m5_api_and_holds.py tests/test_m5_page7_fixture.py
```

Trong `apps/web`, chạy `npm test` và `npm run build`. Kiểm tra thêm bằng bàn phím trên màn hình hẹp, khi tắt WebGL và khi đổi VI/EN.

Các kiểm thử tự động dùng dữ liệu thử, mô phỏng định tuyến và phản hồi mô hình có kiểm soát. Khi kiểm tra nhà cung cấp thật, ghi riêng trạng thái phản hồi. Nếu `fallback_reason` là `llm_unavailable`, chỉ ghi nhận kết quả của chế độ dự phòng.
