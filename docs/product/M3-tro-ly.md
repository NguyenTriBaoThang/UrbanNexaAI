# M3: trợ lý lên lịch

Trợ lý ở `/chat` nhận một câu nói bình thường, gọi công cụ và trả về lịch trình theo gu để khách chọn. Màn hình hiện từng bước khi nó đang làm. Tài liệu này dành cho người sửa phần chat và lên lịch.

## Nguyên tắc

1. **AI viết đề bài, máy ghép lịch.** AI đổi lời khách thành các khung trong ngày ("ăn tối cho hai người, 70 phút"). Code chọn chỗ, xếp giờ, tính đường và tiền. AI không bao giờ đưa ra tên quán, giá, giờ hay quãng đường.
2. **AI chỉ được gạch bỏ.** Sau khi máy tìm được các chỗ hợp giờ và đường đi, AI gạch những chỗ sai ý. Nó không thêm được chỗ nào.
3. **Làm trước, hỏi sau.** Trợ lý đoán phần khách chưa nói, ghi rõ là đoán và cho sửa ngay trên màn hình. Chỉ hỏi lại khi không viết nổi khung nào, nhiều nhất 3 câu.
4. **AI hỏng thì nói là hỏng.** Không có bộ đọc từ khóa dự phòng. Khách được mời thử lại hoặc dùng bảng lên lịch.
5. **Thiếu thì ghi là thiếu.** Chưa rõ giá không thành 0đ. Chưa rõ giờ thì ghi "Chưa rõ giờ, nên hỏi quán trước".

## Màn mở đầu

`StartScreen.tsx` hiện ô nhập, năm ảnh theo kiểu đi chơi và tối đa ba chuyến gần đây. Câu dưới mỗi ảnh là đúng câu được gửi đi khi bấm. Ảnh chuyến lấy từ `cover_url` của `GET /api/trips`: ảnh của chặng đầu tiên có ảnh trong bản mới nhất, không có thì là `null`. Ghi công năm ảnh kiểu đi chơi nằm ở `public/cinema/credits.html`.

## Một lượt chạy

| Bước | Khách thấy | Code |
|---|---|---|
| `read` | Đọc yêu cầu của bạn | `reader.py` gọi AI một lần để chọn công cụ: lên lịch, tìm chỗ, xem thời tiết, trả lời hoặc hỏi lại. `brief.py` kiểm từng trường. Một điều chỉ được tính là khách đã nói khi câu trích có thật trong tin nhắn |
| `find` | Tìm chỗ hợp giờ, hợp đường | `pool.py` nạp địa điểm còn được phép xếp, `compose.py` chọn khoảng chục chỗ cho mỗi khung |
| `vet` | Gạch những chỗ không đúng ý | `vetter.py`. Khung nào trống thì tìm rộng thêm một lần |
| `build` | Xếp giờ, tính đường đi và tiền | `compose.py` ghép, `pipeline.py` tính lại bằng đường đi, giờ mở cửa và ngân sách |

Đi một ngày thì có 2 lịch để chọn. Lịch soạn tay được đưa lên trước nếu hợp yêu cầu và mọi chặng đều qua bước `vet`. Đi 2 hoặc 3 ngày thì có một chuyến trọn vẹn, đổi được từng ngày. Mỗi lần lên lịch tối đa 3 ngày.

Hai lịch chỉ dùng chung một chỗ khi chặng đó không còn chỗ nào khác. Nếu lịch thứ hai trùng hết địa điểm thì chỉ đưa một lịch và nói rõ. Khách nói một buổi hoặc một giờ của hôm nay mà đã qua ("chiều nay" lúc 23 giờ) thì lịch được dời sang ngày mai, kèm lời nhắn.

Khi đã có lịch, tin nhắn tiếp theo đi qua `services/trip/followup.py`: trả lời câu hỏi, sửa đúng chặng được nhắc, hoặc xin xác nhận trước khi lập lại cả chuyến.

## API

| Route | Quyền | Việc |
|---|---|---|
| `POST /api/assistant/messages` | Ai cũng gọi được, khách có giới hạn | Một lượt, trả về SSE. `action` là `message`, `replan`, `edit` hoặc `redo_day` |
| `POST /api/assistant/trips` | `trip:use` | Lưu lịch đã chọn. Máy chủ tính lại toàn bộ, không tin giá và giờ do trình duyệt gửi |
| `GET /api/assistant/runs`, `/runs/{id}` | `admin:ai_tools` | Xem lại các lượt đã chạy |

Các sự kiện SSE: `run`, `step`, `understood`, `options`, `itinerary`, `answer`, `places`, `ask`, `confirm_replan`, `error`, `done`. Mỗi `step` gửi hai lần, lúc bắt đầu và lúc xong, kèm `ms`. Chữ hiện cho khách luôn có cả `vi` và `en`.

`POST /api/trips`, `/api/trips/{id}/plan` và `/api/trips/{id}/replan` là đường cũ. Web không còn gọi tới, OpenAPI đánh dấu `deprecated`. Chúng còn lại vì trợ lý mới chưa giữ được một lớp học ở đúng giờ khi sửa lịch.

## Khách chưa đăng nhập

Khách chat, nhận lịch và sửa lịch được. Lịch nằm trong thẻ trình duyệt tới khi đăng nhập, lúc đó nó được lưu thành chuyến đi. Mỗi địa chỉ IP có 5 lần lên lịch mỗi ngày. Máy chủ chỉ lưu mã băm có khóa của địa chỉ để đếm. Đường thật trên bản đồ cũng có cho khách, 200 lượt tính mới mỗi ngày cho mỗi địa chỉ.

## Xem lịch toàn màn hình

"Xem lịch" (`PlanView.tsx`) dùng chính bản đồ của trang: danh sách chặng bên trái, ảnh và thông tin bên phải, thanh giờ ở dưới, bản đồ bay tới chặng đang chọn. Chặng đang chọn là `selected` của trang nên khi đóng lại, danh sách lịch vẫn ở đúng chặng đó. Mở được cho lịch chưa lưu, đã lưu, bản cũ và lịch đang so. Bản đồ hỏng thì danh sách và ảnh vẫn dùng được. Khung toàn màn hình và phím bấm (`useStage.ts`) dùng chung với "Xem hành trình".

## Đường thật và "Xem hành trình"

`GET /api/trips/road` trả về đường đi thật của một chặng bằng xe máy, ô tô hoặc đi bộ, tính bằng Goong Directions và nhớ lại 24 giờ. Không lấy được đường thì bản đồ vẽ nét đứt và nói rõ, không vẽ đường thẳng như thể là đường thật. Khi dịch vụ đường đi bộ không chạy, quãng đi bộ được đo theo đường xe máy và có ghi chú.

"Xem hành trình" chiếu cả chuyến lên toàn màn hình (`JourneyFilm.tsx`): xe 3D chạy trên đường thật, đồng hồ theo giờ trong lịch, mọi thứ khác được ẩn, chỉ còn thẻ của điểm đang tới. Phím cách để dừng, mũi tên để chuyển điểm, Esc để đóng. Người chọn giảm chuyển động thì xem từng điểm, xe không chạy. Mô hình xe được ghi công ở `apps/web/public/cinema/credits.html`.

## Xem lại một lượt

Mỗi lượt là một dòng trong `assistant_runs`, ghi từ trước khi gọi AI nên lượt bị sập vẫn còn dấu vết. Quản trị viên xem ở `/admin/assistant-runs`: trợ lý hiểu gì, làm bước nào, mất bao lâu, dùng bao nhiêu token. Nội dung tin nhắn được giữ 30 ngày rồi xóa.

## Cấu hình

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `ASSISTANT_MODEL` | trống | Model riêng cho trợ lý. Trống thì dùng model của `LLM_PROVIDER` |
| `ASSISTANT_GUEST_PLANS_PER_DAY` | 5 | Số lần lên lịch mỗi ngày cho khách chưa đăng nhập |
| `ASSISTANT_TRACE_DAYS` | 30 | Số ngày giữ các lượt đã chạy |

## Dữ liệu

Trợ lý chỉ xếp những địa điểm có nhãn trong `place_insights`. Gói dữ liệu được nhập từ `apps/api`, chạy thử trước bằng `--dry-run`:

```bash
python -m scripts.import_insights <file> --dry-run
python -m scripts.import_itineraries <file> --dry-run
python -m scripts.import_place_photos <file> --dry-run
```

Nhập địa điểm trước rồi mới nhập lịch soạn tay. Một lịch soạn tay chỉ được dùng khi mọi địa điểm của nó còn trong kho. Các gói này không được đưa vào git.

Gói ảnh gắn tối đa 3 ảnh cho mỗi địa điểm, theo mã của điểm. Mỗi gói là danh sách đầy đủ, điểm vắng mặt sẽ mất ảnh. Mỗi ảnh phải có link `https` (hoặc ảnh sẵn trong `/images/places/`), trang gốc và tên người được ghi công, giấy phép thì ghi khi biết. Ảnh có giấy phép mở nên đứng trước. Web chỉ dẫn link tới ảnh, không chép về, và ảnh nào không tải được thì tự ẩn. Thẻ địa điểm còn hiện mẹo, điều cần lưu ý và món hay được nhắc, lấy từ gói địa điểm.

Bộ ghép ưu tiên chỗ đã rõ giờ mở cửa. Chỗ chưa rõ giờ vẫn được xếp theo giờ gợi ý, và màn hình nhắc hỏi quán trước. Giờ được bổ sung bằng `scripts.import_official_places`, rồi quản trị viên duyệt ở portal. Nguồn hết hạn sau 90 ngày, khi đó giờ trở lại "chưa rõ". Cách làm ở [M1-dia-diem.md](M1-dia-diem.md), mục "Duyệt nguồn chính thức".

Chỗ chỉ có nhãn mức giá thì tiền được ước theo người, trong `app/services/place_facts.py`: bình dân, vừa, thoải mái là 50, 150, 400 nghìn. Quán ăn vặt, và quán cà phê không bán bữa trưa hay tối, được ước 30, 60, 100 nghìn. Đây là số ước, không phải giá quán niêm yết. Muốn đổi thì hỏi chủ dự án.

## Chỗ để thử

- `apps/api/tests/assistant/` dùng AI có kịch bản, không gọi ra ngoài.
- `apps/web/src/components/trip/assistant.test.ts` kiểm cách trang ghép các sự kiện SSE thành trạng thái màn hình.
