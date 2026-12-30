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
| `read` | Đọc yêu cầu của bạn | `reader.py` gọi AI một lần để chọn công cụ: lên lịch, tìm chỗ, xem thời tiết, trả lời hoặc hỏi lại. `brief.py` kiểm từng trường. Một điều chỉ được tính là khách đã nói khi câu trích có thật trong tin nhắn. Điều cần tránh còn phải là lời từ chối ("không nhậu"), vì nó loại hẳn địa điểm. Khách nói cả ngày mà AI viết phương án vài tiếng thì đọc lại một lần. AI bỏ trống khu thì code tìm tên khu trong tin nhắn mới nhất, không tính khu khách từ chối và nơi khách xuất phát |
| `find` | Tìm chỗ hợp giờ, hợp đường | `pool.py` nạp địa điểm còn được phép xếp, `compose.py` chọn khoảng chục chỗ cho mỗi khung. Ngày có tên khu ("Chợ Lớn") thì bắt đầu ở khu đó. Nơi có nhãn `la:lan_dau` được ưu tiên, trừ khi khách sống lâu ở đây. Chỗ mà riêng nó đã hết phần tiền của một người thì không đưa vào |
| `vet` | Gạch những chỗ không đúng ý | `vetter.py`. Khung nào trống thì tìm rộng thêm một lần. Có chỗ mà bị gạch hết thì nói là không chỗ nào đúng ý và gợi ý đổi khu, không nói là kho thiếu |
| `build` | Xếp giờ, tính đường đi và tiền | `compose.py` ghép, `pipeline.py` tính lại bằng đường đi, giờ mở cửa và ngân sách |

Đi một ngày thì có 2 lịch để chọn. Lịch soạn tay được đưa lên trước nếu hợp yêu cầu, dài ít nhất hai phần ba phương án ngắn nhất AI viết và mọi chặng đều qua bước `vet`. Đi 2 hoặc 3 ngày thì có một chuyến trọn vẹn, đổi được từng ngày. Mỗi lần lên lịch tối đa 3 ngày.

Đi từ 2 ngày thì chuyến có thêm một chỗ ở (`stays.py`), trừ khi khách nói đã có chỗ ở hoặc là người ở Sài Gòn lâu. Máy để dành tiền phòng trước khi ghép các ngày, rồi chọn khách sạn gần điểm đầu và điểm cuối mỗi ngày, đúng hạng phòng và vừa ngân sách. Mỗi chuyến đưa một chỗ kèm hai chỗ để đổi, không tốn lượt AI. Không có phòng nào vừa tiền thì vẫn đưa lịch và nói rõ tổng chưa gồm tiền phòng.

Hai lịch chỉ dùng chung một chỗ khi chặng đó không còn chỗ nào khác. Nếu lịch thứ hai trùng hết địa điểm thì chỉ đưa một lịch và nói rõ. Khách nói một buổi hoặc một giờ của hôm nay mà đã qua ("chiều nay" lúc 23 giờ) thì lịch được dời sang ngày mai, kèm lời nhắn.

Dòng mô tả của một chặng lấy từ dữ liệu của chính địa điểm: việc làm ở đó và tối đa 3 món hoặc hoạt động khách hay nhắc. Câu AI viết cho khung không hiện ra, vì nó có trước khi chọn chỗ. Riêng lịch soạn tay giữ lời ghi của người soạn. Khung nào nêu tên món thì ưu tiên chỗ có món đó. Không có chỗ nào vừa giờ và vừa đường thì dùng chỗ khác, và mô tả vẫn nói đúng món của chỗ ấy. Một món như phá lấu, phở, cơm tấm không lặp trong một chuyến khi còn chỗ khác để chọn.

Khi đã có lịch, tin nhắn tiếp theo đi qua `services/trip/followup.py`: trả lời câu hỏi, sửa đúng chặng được nhắc, hoặc xin xác nhận trước khi lập lại cả chuyến.

## API

| Route | Quyền | Việc |
|---|---|---|
| `POST /api/assistant/messages` | Ai cũng gọi được, khách có giới hạn | Một lượt, trả về SSE. `action` là `message`, `replan`, `edit`, `redo_day` hoặc `stay` (đổi hay bỏ chỗ ở, không gọi AI) |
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

Mỗi lượt là một dòng trong `assistant_runs`, ghi từ trước khi gọi AI nên lượt bị sập vẫn còn dấu vết. Quản trị viên xem ở `/admin/assistant-runs`: trợ lý hiểu gì, làm bước nào, mất bao lâu, model nào trả lời, dùng bao nhiêu token. Nội dung tin nhắn được giữ 30 ngày rồi xóa.

## Cấu hình

### Qwen3-1.7B cục bộ

1. Trên Windows x64, chạy API trực tiếp trên máy. Từ thư mục gốc, mở PowerShell và chạy `powershell -ExecutionPolicy Bypass -File .\scripts\start-qwen.ps1`. Giữ cửa sổ này mở trong lúc dùng Qwen. Dừng bằng Ctrl+C. Chạy lại lệnh sau khi khởi động lại máy.
2. Lần đầu, script tải [llama.cpp cho CPU](https://github.com/ggml-org/llama.cpp/releases/tag/b13810) và [Qwen3-1.7B Q4_K_M của Unsloth](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/tree/d7f544eead698dbd1f15126ef60b45a1e1933222) vào `%LOCALAPPDATA%\UrbanNexaAI\qwen`. Script kiểm tra SHA-256 trước khi dùng. Trọng số khoảng 1,11 GB, được dùng lại ở các lần sau.
3. Trong [Tích hợp & API keys](http://127.0.0.1:8081/admin/integrations), mở **Trợ lý AI**, chọn **Qwen3-1.7B**, lưu rồi bấm **Kiểm tra kết nối**. Kiểm tra gửi một yêu cầu JSON ngắn. `GET /api/chat/status` báo `qwen_compatible` khi đã chọn, kể cả khi máy chạy mô hình đang tắt.
4. Chuyển lại **Google Gemini** bằng cùng cách. Chỉ tài khoản có quyền `admin:integrations` mới được đổi. Lựa chọn lưu trong cơ sở dữ liệu, ưu tiên hơn `LLM_PROVIDER`, áp dụng cho yêu cầu mới và giữ nguyên các khóa cũ. Các phiên đang mở có thể gửi lại lịch sử khi đổi sang dịch vụ đám mây.

Máy chạy mô hình chỉ nghe tại `127.0.0.1:11435`. Khi đổi cổng, đặt `QWEN_PORT` cho API và truyền cùng số vào `-Port` của script. Nếu chạy API trong container, địa chỉ này thuộc container. Script Windows hỗ trợ API chạy trực tiếp trên máy. Không mở cổng suy luận ra mạng.

Qwen dùng văn bản. Bước đọc lấy JSON giới hạn theo lược đồ cho ý định và loại hoạt động. Bộ đọc tiếng Việt kiểm ngày, giờ, số người và tiền. Bộ ghép lịch chọn chỗ từ kho, tính đường và chi phí. Khi có lời từ chối, Qwen có thể gạch số thứ tự trong danh sách ứng viên. Khi không có điều cần tránh, máy giữ danh sách đã lọc. Khi sửa số người hoặc tổng tiền, trợ lý hỏi xác nhận trước khi xếp lại.

Chế độ này bỏ qua `ASSISTANT_MODEL` và `ASSISTANT_FALLBACK_MODEL`, tắt truy vấn embedding Gemini và dùng tìm kiếm từ khóa. Nếu Qwen không phản hồi, trợ lý báo lỗi ở bước đọc hoặc thông báo bỏ qua bước duyệt. Không tự gọi Gemini hay OpenAI. Các tác vụ dùng chung nhà cung cấp AI cũng chuyển sang Qwen và không nhận ảnh. Goong, dự báo thời tiết, Gemini riêng của công cụ 3D và bot độc lập có cấu hình riêng.

### Biến môi trường

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `LLM_PROVIDER` | `openai` trong code | `qwen`, `gemini` hoặc `openai` khi quản trị viên chưa chọn |
| `QWEN_PORT` | 11435 | Cổng llama-server trên máy chạy API |
| `QWEN_TIMEOUT_SECONDS` | 180 | Số giây chờ mỗi lần gọi Qwen |
| `ASSISTANT_LOCAL_CATALOG` | false | Cho phép dùng danh mục Sài Gòn có sẵn ở môi trường development khi chưa có bản ghi nào trong `place_insights` |
| `ASSISTANT_MODEL` | trống | Model riêng cho trợ lý. Trống thì dùng model của `LLM_PROVIDER` |
| `ASSISTANT_FALLBACK_MODEL` | trống | Model thứ hai, cùng nhà cung cấp và cùng khóa. Được gọi ngay khi model chính quá tải hoặc hết lượt, và chạy song song khi model chính im quá 4 giây. Câu dùng được về trước thì lấy. Cả hai cùng im hoặc model thứ hai cũng hỏng thì gọi lại model chính một lần nữa. Trống thì chỉ thử lại model chính |
| `ASSISTANT_GUEST_PLANS_PER_DAY` | 5 | Số lần lên lịch mỗi ngày cho khách chưa đăng nhập |
| `ASSISTANT_TRACE_DAYS` | 30 | Số ngày giữ các lượt đã chạy |

## Tốc độ và mức suy nghĩ

Bước đọc và bước lọc đều chạy ở mức "low" (`EFFORT` trong `reader.py` và `vetter.py`). Mức này chọn bằng `python -m scripts.check_assistant`, một bộ câu tự đặt với các điều phải đúng, gọi AI thật. Đo ngày 29/12/2026 trên gói miễn phí:

| Bước | Mức | `gemini-3.5-flash-lite` | `gemini-3.1-flash-lite` |
|---|---|---|---|
| Đọc | minimal | chưa đo ở bản cuối | đúng 90%, 2,1 giây |
| Đọc | low | đúng 96%, 4,2 giây | đúng 94%, 6,1 giây |
| Đọc | medium | đúng 94%, 9,2 giây | chưa đo ở bản cuối |
| Lọc | low | đúng hết, 1,3 tới 4,5 giây | đúng hết, 1,6 giây |
| Lọc | medium | đúng hết, 6,7 giây | chưa đo |

Bộ câu cho bước lọc còn dễ: mức nào cũng đúng hết, nên nó chỉ cho biết mức thấp không làm hỏng việc rõ ràng.

Mười một lịch một ngày chạy thật với 3.1 làm model chính: số giữa 7,2 giây, chậm nhất 14,9 giây. Thời gian phụ thuộc nhiều vào lúc nhà cung cấp đông.

Gói miễn phí cho mỗi model 15 lượt mỗi phút và 500 lượt mỗi ngày. Một lịch một ngày tốn 2 tới 4 lượt, chạy hết bộ câu một mức tốn 32 lượt.

## Dữ liệu

Mặc định trợ lý chỉ xếp những địa điểm có nhãn trong `place_insights`. Khi thử trên máy phát triển chưa có gói nhãn, có thể đặt `ASSISTANT_LOCAL_CATALOG=true` trong `apps/api/.env` và khởi động lại API. Chế độ này đọc các điểm `sai-gon-*` đã nhập vào `trip_places` có nguồn HTTPS, giá dương và khớp tên, tọa độ với POI đã duyệt, đã công bố. Điểm tham quan cần thêm giờ mở cửa. Giá và giờ là dữ liệu tham khảo, cần kiểm tra trước khi đi. Không nhập lời kể giả. Sau lần nhập nhãn đầu tiên, kể cả khi các nhãn bị rút, danh mục cũ không tự bật lại.

Gói dữ liệu được nhập từ `apps/api`, chạy thử trước bằng `--dry-run`.

```bash
python -m scripts.import_insights <file> --dry-run
python -m scripts.import_itineraries <file> --dry-run
python -m scripts.import_place_photos <file> --dry-run
python -m scripts.import_place_references <file> --dry-run
```

Nhập địa điểm trước rồi mới nhập lịch soạn tay. Một lịch soạn tay chỉ được dùng khi mọi địa điểm của nó còn trong kho. Các gói này không được đưa vào git.

Gói ảnh gắn tối đa 3 ảnh cho mỗi địa điểm, theo mã của điểm. Mỗi gói là danh sách đầy đủ, điểm vắng mặt sẽ mất ảnh. Mỗi ảnh phải có link `https` (hoặc ảnh sẵn trong `/images/places/`), trang gốc và tên người được ghi công, giấy phép thì ghi khi biết. Ảnh có giấy phép mở nên đứng trước. Web chỉ dẫn link tới ảnh, không chép về, và ảnh nào không tải được thì tự ẩn. Thẻ địa điểm còn hiện mẹo, điều cần lưu ý và món hay được nhắc, lấy từ gói địa điểm.

Khi chưa có ảnh của đúng chỗ đó, gói được dùng ảnh minh họa cho món hoặc loại chỗ, với `"sample": true`. Thẻ ghi rõ "Ảnh minh họa, không chụp tại đây", và danh sách chặng không dùng ảnh này.

Gói nguồn (`saigon-references-v1`) gắn cho mỗi địa điểm một đoạn giới thiệu tự viết và 1 tới 4 trang để đối chiếu, trang làm căn cứ cho đoạn giới thiệu đứng trước. Phần này tách khỏi lời kể: thẻ địa điểm để giới thiệu ở đầu, lời kể ở mục "Lời kể của khách", rồi tới "Nguồn tham khảo". Mục nguồn gồm số người kể, trang chính thức đã được duyệt, trang đọc thêm, giá phòng kèm ngày xem, vị trí trên bản đồ mở và ảnh. Nguồn đang chờ duyệt không hiện ra.

Bộ ghép ưu tiên chỗ đã rõ giờ mở cửa. Chỗ chưa rõ giờ vẫn được xếp theo giờ gợi ý, và màn hình nhắc hỏi quán trước. Giờ được bổ sung bằng `scripts.import_official_places`, rồi quản trị viên duyệt ở portal. Nguồn hết hạn sau 90 ngày, khi đó giờ trở lại "chưa rõ". Cách làm ở [M1-dia-diem.md](M1-dia-diem.md), mục "Duyệt nguồn chính thức".

Chỗ chỉ có nhãn mức giá thì tiền được ước theo người, trong `app/services/place_facts.py`: bình dân, vừa, thoải mái là 50, 150, 400 nghìn. Quán ăn vặt, và quán cà phê không bán bữa trưa hay tối, được ước 30, 60, 100 nghìn. Chỗ vừa có nhãn bình dân vừa có nhãn thoải mái thì tính mức vừa. Đây là số ước, không phải giá quán niêm yết. Muốn đổi thì hỏi chủ dự án.

Chỗ ở nhập riêng bằng `python -m scripts.import_stays <file>`, cũng chạy thử trước bằng `--dry-run`. Mỗi gói là danh sách đầy đủ, chỗ vắng mặt không được đề xuất nữa. Giá là giá một phòng một đêm: có trang của khách sạn làm nguồn thì là giá niêm yết, chỉ biết hạng thì được ước theo `LEVEL_VND` trong script, không biết gì thì ghi "Chưa rõ giá". Màn hình luôn gọi đó là giá tham khảo.

## Chỗ để thử

- `apps/api/tests/assistant/` dùng AI có kịch bản, không gọi ra ngoài.
- `apps/web/src/components/trip/assistant.test.ts` kiểm cách trang ghép các sự kiện SSE thành trạng thái màn hình.
