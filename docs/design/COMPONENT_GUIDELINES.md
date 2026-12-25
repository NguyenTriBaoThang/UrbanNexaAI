# Quy ước triển khai thành phần

| Vị trí | Trách nhiệm | Điều cần giữ khi chỉnh |
|---|---|---|
| packages/shared/src/design.css | Font, token sáng tối, bảy tông data-hue, focus và giảm chuyển động | Tên biến nx, glyph tiếng Việt, đồng bộ DESIGN_TOKENS.json và docs/design-tokens.json |
| apps/web/src/layouts/AppLayout.tsx | Thanh điều hướng, tài khoản, thông báo, chuyển route và footer | Nút Escape, nhãn, đích đăng nhập, quyền xem và lối thoát |
| apps/web/src/pages/HomePage.tsx | Phim mở đầu, ô nhập, chủ đề, mặt tiền, giờ rảnh, mô hình, món ăn và CMS | Địa điểm lấy mã từ API theo tên. Không dựng bản đồ khi chưa có ý định mở |
| apps/web/src/street.css, lines.css | street.css giữ bố cục từng trang, lines.css giữ màu, ảnh đầu trang và trợ lý | Dùng biến nx, không ghi mã màu mới. styles.css và design-system.css là lớp cũ, không thêm vào |
| apps/web/src/components/cinema | Tên địa danh, GLB, globe, ánh sáng và giải phóng tài nguyên | Các trạng thái poster, loading, ready, fallback. Kiểm tra khi đổi nhanh và đóng |
| apps/web/src/components/agent | Ô nhập có chi tiết được nhận ra và các bước trợ lý đã làm | Bước hiển thị lấy từ phản hồi thật. Đề xuất chỉ được áp dụng khi người dùng bấm duyệt |
| apps/web/src/components/map | Bản đồ địa lý và đồng bộ hành trình | Tọa độ, phiên bản hiệu chỉnh, sự đồng ý GPS, thuộc tính nguồn và fallback |
| TripChatPage, M3ConciergeDrawer, ChatPanel, Timeline | Hỏi đáp và tạo lịch nhiều ngày | Không sửa payload SSE để đổi kiểu hiển thị. Giữ ID, phiên bản, nguồn, giá gốc và phản hồi lỗi |
| apps/portal/src/App.tsx và PortalShell.tsx | Lazy route, nhãn khu vực, điều hướng lọc theo quyền, theme | Giữ layout lồng nhau và permission guards. Không thay route khi dịch nhãn |
| apps/portal/src/components/ui.tsx | Button, field, card, bảng, tabs, dialog | Giữ loading, disabled, label và focus. Tránh dùng màu làm tín hiệu duy nhất |
| apps/portal/src/signs.css | Giao diện portal trên Tailwind | Màu chuỗi biểu đồ đã kiểm tra với người mù màu, chạy lại kiểm tra khi đổi |

Khi thêm hành động, dùng button cho lệnh tại chỗ, Link cho URL nội bộ và a cho tài nguyên ngoài. Dùng aria-pressed cho trạng thái bật tắt, aria-expanded cho menu và aria-live cho tác vụ bất đồng bộ. Tách thông báo lỗi, tải và trống. Nhãn ảnh trang trí được để trống khi tên bên cạnh đã đủ. Kiểm tra hover bằng chuột và focus-visible bằng bàn phím.
