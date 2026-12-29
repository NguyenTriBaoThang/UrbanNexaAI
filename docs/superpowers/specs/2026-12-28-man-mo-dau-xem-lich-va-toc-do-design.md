# Trợ lý /chat: màn mở đầu, xem lịch toàn màn hình, trả lời nhanh hơn

Ngày 28/12/2026. Trạng thái: chờ duyệt.

## Vì sao làm

1. Màn mở đầu trống. Nửa phải là một tấm ảnh không bấm được, nửa trái chỉ có chữ.
2. Lịch hiện là danh sách chữ. Người xem muốn thấy ảnh từng chỗ và thấy bản đồ bay tới chỗ đó.
3. Đợi lâu. Số giữa của các lượt đã ghi trong `assistant_runs`:

| Bước | Số lượt | Giữa | Nhanh nhất | Lâu nhất |
|---|---|---|---|---|
| Đọc yêu cầu (AI) | 15 | 12,4 giây | 5,6 | 23,9 |
| Tìm chỗ (máy) | 13 | 0,9 giây | 0,8 | 6,8 |
| Lọc chỗ (AI) | 13 | 10,4 giây | 0,8 | 25,7 |
| Ghép lịch (máy) | 9 | 0,8 giây | 0,0 | 5,1 |

Thứ tự làm: màn mở đầu, xem lịch, tốc độ. Mỗi phần chạy và kiểm được riêng.

## Không làm

- Không đổi nguyên tắc: AI viết đề bài và gạch chỗ, máy quyết định chỗ, giờ, đường, tiền.
- Không bỏ bước lọc chỗ để lấy tốc độ.
- Không viết lại phim hành trình 3D, bảng lên lịch `/planner` hay trang chủ.
- Không thêm thư viện mới.
- Không dùng ảnh Google chưa rõ giấy phép làm ảnh trang trí ở màn mở đầu.

## Phần 1. Màn mở đầu

### Các hướng đã xét

| Hướng | Được | Mất |
|---|---|---|
| **A. Cụm ảnh theo kiểu đi chơi (đã chọn)** | Lấp chỗ trống bằng thứ bấm được, ảnh có sẵn và có ghi công | Vẫn phải chờ AI sau khi bấm |
| B. Lịch soạn sẵn mở ngay | Không chờ AI | Chỉ 9 trên 100 lịch dùng được và đủ ảnh, phần lớn ảnh chưa rõ giấy phép |
| C. Bản đồ 3D làm nền | Ấn tượng | Tải nặng ngay khi vào trang, tốn lượt bản đồ |

### Khách thấy gì

```
Hôm nay bạn muốn            ┌──────────────┬─────────┐
đi chơi kiểu gì?            │              │ phin    │
Cứ nói theo ý bạn...        │  hoàng hôn   ├─────────┤
┌────────────────────────┐  │  trên sông   │ bếp     │
│ Đi với ai, lúc nào...  │  ├─────────┬────┴─────────┤
└────────────────────────┘  │ công    │ bưu điện     │
Chuyến gần đây              │ viên    │              │
[ảnh] tên  [ảnh] tên        └─────────┴──────────────┘
```

Năm ảnh, cỡ khác nhau. Tên và câu mẫu nằm dưới ảnh, không đè lên ảnh. Bấm là gửi đúng câu đang hiện.

| Ảnh trong `public/cinema` | Tên | Câu gửi đi |
|---|---|---|
| `hoang-hon` | Tối hẹn hò | Tối nay hai đứa hẹn hò, quán yên tĩnh, dưới 800k |
| `phin` | Cà phê thong thả | Chiều mai đi cà phê yên tĩnh một mình, ngồi lâu được |
| `bep` | Ăn đồ địa phương | Một ngày ăn đồ địa phương với nhóm bạn, đi xe máy |
| `taodan` | Cả nhà cùng đi | Cuối tuần cả nhà 4 người, có bé nhỏ, tránh leo cầu thang |
| `post` | Phố cũ, nhà xưa | 2 ngày xem kiến trúc cũ, đi xe máy |

- Cụm ảnh thay ba nút câu mẫu và tấm ảnh thành phố hiện tại. Có đủ bản tiếng Anh.
- "Chuyến gần đây" hiện tối đa ba chuyến, mỗi chuyến một ảnh nhỏ. `GET /api/trips` trả thêm `cover_url`: ảnh của chặng đầu tiên có ảnh trong bản mới nhất, hoặc `null`. Không có ảnh thì chỉ hiện tên.
- Chuyển động: ảnh hiện lần lượt một lần khi vào trang, phóng nhẹ khi rê chuột. Người chọn giảm chuyển động thì ảnh đứng yên.
- Mọi thứ của nửa trái và cụm ảnh nằm gọn trong màn 1440x900. Màn hẹp: ô nhập ở trên, ảnh xếp hai cột ở dưới.

## Phần 2. Xem lịch toàn màn hình

### Các hướng đã xét

| Hướng | Được | Mất |
|---|---|---|
| **A. Thêm một chế độ cho bản đồ đang có (chọn)** | Dùng lại bản đồ, đường thật, khung toàn màn hình của phim | `TripMap.tsx` thêm một trạng thái |
| B. Trang riêng có bản đồ riêng | Có đường dẫn riêng | Tải thêm một bản đồ, phải chuyển lịch chưa lưu qua trang khác |
| C. Chỉ phóng to khung bản đồ | Nhanh nhất | Không có ảnh lớn, không đạt yêu cầu |

### Khách thấy gì

```
[Đóng]  Ngày 1 | Ngày 2                 [Toàn cảnh] [Phát hành trình]
┌───────────────────┐                     ┌──────────────────┐
│ 16:45 Tên chỗ [ảnh]│                    │   ảnh lớn        │
│   4,2 km, 13 phút │      bản đồ         │ [nhỏ] [nhỏ]      │
│ 18:15 Tên chỗ [ảnh]│       (2)          │ Tên, giờ, giá    │
│   ...             │                     │ Địa chỉ, mẹo     │
│                   │                     │ [Ghim] [Đổi chỗ] │
└───────────────────┘  (1)──(2)──(3)──(4) └──────────────────┘
```

- **Mở:** nút "Xem lịch" ở đầu lịch và cạnh nút phát phim trên bản đồ. Dùng được cho lịch chưa lưu, đã lưu và bản cũ. Màn hẹp thì chuyển sang bản đồ rồi mở.
- **Lúc mở:** bản đồ cho thấy cả ngày trong khoảng một giây rồi bay tới chặng đầu.
- **Đổi chặng:** bấm trong danh sách, trên ghim, trên thanh giờ, hoặc phím mũi tên. Bản đồ bay tới trong 1,6 giây, zoom sát, nghiêng, đổi góc xen kẽ. Ảnh lớn đổi mờ dần và thu nhẹ từ gần ra. Ghim nằm giữa khoảng trống giữa hai bảng, không bị che.
- **Thanh giờ:** mỗi chặng một nấc, đặt theo giờ thật trong ngày.
- **Ảnh:** bấm ảnh nhỏ để xem lớn. Giữ dòng ghi nguồn ảnh. Chỗ chưa có ảnh thì ghi "Chưa có ảnh", bố cục không xô lệch.
- **Thông tin:** dùng lại `PlaceCard`, gồm cả câu "Chưa rõ giờ, nên hỏi quán trước".
- **Ghim** làm tại chỗ. **Đổi chỗ này** đóng khung xem và chạy luồng đổi đang có. Các nút khác (trễ giờ, đóng cửa, trời mưa) vẫn ở danh sách lịch.
- **Phát hành trình** mở phim 3D đang có. Đóng phim thì quay về khung xem, đúng chặng đang chọn.
- **Phím:** mũi tên đổi chặng, Esc đóng và trả con trỏ về nút đã mở.
- **Giảm chuyển động:** bản đồ nhảy thẳng tới chỗ, ảnh đổi ngay.
- **Không có bản đồ (WebGL, mạng, khóa):** danh sách, ảnh và thông tin vẫn dùng được.
- **Màn hẹp:** bản đồ ở trên, thông tin ở dưới, danh sách thu vào thanh giờ. Desktop là ưu tiên.

### Code

- `TripMap.tsx` thêm trạng thái xem cạnh trạng thái phim. Phần mở khung toàn màn hình của `JourneyFilm.tsx` được tách ra để hai bên dùng chung.
- `PlanView.tsx` mới chứa danh sách, thẻ ảnh, thanh giờ.
- `selected` hiện có là nguồn duy nhất cho chặng đang xem, nên khung xem và danh sách lịch luôn khớp nhau.

### Sửa kèm

Tiêu đề bị lặp "Ngày 1: Ngày 1: ...". Bỏ phần "Ngày N:" hoặc "Day N:" ở đầu tên phương án khi đọc đề bài, nên chuyến đã lưu cũng hết lặp.

## Phần 3. Tốc độ

### Đã đo gì

Model `gemini-3.5-flash-lite`, gói miễn phí, tối 28/12/2026. Mẫu nhỏ, chỉ đủ để chọn hướng.

- Google để mặc định mức suy nghĩ "minimal" cho model này. Code đang ép "medium" cho mọi lượt gọi.
- Đọc yêu cầu ở "minimal": năm lượt, từ 2,4 đến 6,0 giây. Ở "low": một lượt, 3,8 giây.
- Bốn lượt đọc ở "medium" đều bị báo quá tải (503), nên chưa có so sánh trực tiếp cùng lúc.
- Lọc chỗ ở "medium" dùng 916 token suy nghĩ cho 74 token trả lời, mất 9,7 giây. "low" mất 1,5 giây. "minimal" không suy nghĩ gì mà vẫn mất 9,4 giây, nên phần này là chờ Google.
- `gemini-3.1-flash-lite` đọc được cả ba câu thử: 2,9, 3,8 và 9,5 giây.
- Câu trả lời dạng gọi công cụ về một cục, không về dần. Hiện lịch dần trong lúc AI viết không giúp được gì.
- Mức thấp có rủi ro: cùng câu "cà phê yên tĩnh", lượt "low" và cả hai lượt "minimal" không gắn nhãn yên tĩnh vào chặng cà phê, có lượt chỉ ghi nó cho cả buổi.

### Các hướng đã xét

| Hướng | Được | Mất |
|---|---|---|
| **A. Giữ hai lượt gọi, làm mỗi lượt nhẹ hơn, có model dự phòng (chọn)** | Giữ chất lượng lọc, sửa ít | Lúc Google nghẽn vẫn có thể chậm |
| B. Bỏ lọc, hoặc lọc sau khi đã hiện lịch | Bớt hẳn một lần chờ | Lịch sai ý, hoặc lịch tự đổi trước mắt khách |
| C. Thay AI lọc bằng so khớp vector | Dưới một giây | Không hiểu được "tránh leo cầu thang". Một đội đã làm thật ghi nhận chất lượng thấp hơn AI |

### Làm gì

1. **Mức suy nghĩ chọn riêng cho từng bước.** `Model.call` nhận mức từ nơi gọi, thay cho "medium" chung.
2. **Bộ câu kiểm tra.** Một script chạy khoảng 20 câu Việt và Anh, mỗi câu có điều phải đúng: số người, ngày, tiền, nhãn cần có, điều phải tránh. Chạy "minimal", "low", "medium", chọn mức thấp nhất không thua "medium". Nếu không mức nào đạt thì sửa lời dặn, chưa đạt nữa thì giữ "medium" ở bước đó và báo lại.
3. **Bắt nhãn khách nói rõ.** Nhãn trong `uu_tien` mà khách nói thẳng cho một chặng phải tới được chặng đó, để mức thấp không làm rơi "yên tĩnh".
4. **Model dự phòng.** Biến mới `ASSISTANT_FALLBACK_MODEL`, mặc định trống và khi trống thì chạy như bây giờ. Gặp 503 hoặc hết lượt thì gọi ngay model dự phòng, không ngủ chờ. Quá 6 giây chưa có trả lời thì gọi thêm model dự phòng song song, lấy câu trả lời đúng khuôn về trước. Cả hai hỏng thì báo lỗi như hiện nay.
5. **Bỏ trường thừa.** Trường nào của đề bài mà code và màn hình không dùng thì thôi bắt AI viết.
6. **Bước tìm chỗ** thường 0,9 giây nhưng có lần 6,8. Tìm nguyên nhân, sửa nếu do gọi dự báo thời tiết.

Mỗi lượt chạy ghi thêm model nào trả lời, để trang quản trị cho thấy model dự phòng được dùng bao nhiêu.

### Đạt là khi

- Mười lịch một ngày chạy thật, không tính lượt mà cả hai model đều quá tải: số giữa từ 12 giây trở xuống.
- Bộ câu kiểm tra không thua mức "medium".
- Báo cả số lượt bị quá tải, không giấu.

Model dự phòng có hạn mức riêng ở gói miễn phí nhưng vẫn là gói miễn phí. Muốn hết nghẽn hẳn thì phải dùng gói trả tiền, việc đó để chủ dự án quyết.

## Kiểm tra

- API: test cho `cover_url` (có ảnh, không ảnh, chuyến chưa có lịch), tên ngày bị lặp, chọn mức suy nghĩ, chuyển model khi 503, khi hết lượt, khi quá 6 giây, và khi cả hai hỏng. Dùng AI giả, không gọi mạng.
- Web: test cho vị trí nấc trên thanh giờ và chuyển chặng qua ngày. TypeScript, `npm test`, build.
- Trình duyệt: tiếng Việt và Anh, sáng và tối, bàn phím, giảm chuyển động, màn 1440 và màn hẹp, lịch một ngày và nhiều ngày, chỗ không có ảnh, bản đồ hỏng.
- Toàn bộ test API, `docs/openapi.json`, `docs/product/M3-tro-ly.md` cập nhật theo.

## Người làm tự quyết

- Tỷ lệ các ảnh, thời lượng chuyển động, góc nghiêng bản đồ, miễn đúng mô tả ở trên.
- Ngưỡng 6 giây có thể chỉnh sau khi đo.
- Làm trên nhánh mới tách từ `feat/taste-assistant`, để PR #83 giữ nguyên cho người duyệt.
