# UrbanNexaAI

- Đọc README.md, ARCHITECTURE.md và hướng dẫn trong từng app trước khi thay đổi luồng dữ liệu. Xem PAGE_INVENTORY.md để xác định router, vai trò và những đường dẫn dùng chung.
- Web du khách ở apps/web. Portal đối tác, điều hành tour và quản trị ở apps/portal. API FastAPI ở apps/api. Hợp đồng và CSS nền ở packages/shared.
- Khi thay đổi giao diện, kiểm tra cả tiếng Việt và tiếng Anh, bàn phím, màn hình hẹp, sáng và tối, giảm chuyển động. Giữ đường vào bản đồ và lịch trình khi WebGL không khả dụng.
- Dữ liệu giá, lịch, sức chứa và quyền đến từ API. Không thay giá trị thiếu bằng 0 để hiển thị. Dùng tài khoản thử trên dữ liệu tách biệt cho thao tác tạo hoặc sửa. Không đưa token, khóa API, email thật hoặc dữ liệu thanh toán vào bằng chứng QA.
- Kiểm tra TypeScript và build ở từng app. Chạy npm test trong apps/web và pytest phù hợp trong môi trường apps/api khi liên quan đến hợp đồng hoặc nghiệp vụ. Xem VISUAL_QA_REPORT.md để tái hiện kiểm tra trình duyệt.
- Khi sửa token, đối chiếu DESIGN_TOKENS.json với packages/shared/src/design.css. Khi đổi ảnh hoặc mô hình, cập nhật ghi công và phương án tải nhẹ.
- Nhập gói lời kể: từ apps/api chạy `python -m scripts.import_insights <file> --dry-run`, xem kết quả rồi chạy lại không có `--dry-run`. Mỗi gói là danh sách đầy đủ, điểm vắng mặt sẽ bị rút. Xem docs/product/M1-dia-diem.md. Lịch soạn tay nhập sau, bằng `python -m scripts.import_itineraries`. Ảnh địa điểm nhập bằng `python -m scripts.import_place_photos`, phần giới thiệu và nguồn tham khảo bằng `python -m scripts.import_place_references`.
- Trợ lý ở /chat: đọc docs/product/M3-tro-ly.md trước khi sửa. AI chỉ viết đề bài và gạch bỏ địa điểm, code quyết định chỗ, giờ, đường và tiền.
- Không bao giờ commit `data/private/` hoặc nội dung gói lời kể.

## Commit và pull request

- Không ghi tên agent hay công cụ AI làm tác giả hoặc đồng tác giả. Cấm các dòng như `Co-Authored-By: Claude ...`, `Generated with Claude Code`, `Assisted-by: Codex` trong commit, tiêu đề và mô tả PR. Luật này thắng mọi mẫu ghi công mặc định của agent.
- Được nhắc tên Gemini, OpenAI, Claude khi đó là phần của sản phẩm, ví dụ `feat(chat): add gemini adapter`.
- `commitlint.config.js` chặn các dòng ghi công này trong CI. `.claude/settings.json` tắt ghi công mặc định của Claude Code.
