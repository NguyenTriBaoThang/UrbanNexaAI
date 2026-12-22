# Quy ước triển khai thành phần

| Vị trí | Trách nhiệm | Điều cần giữ khi chỉnh |
|---|---|---|
| packages/shared/src/design.css | Font và token sáng tối, focus và giảm chuyển động | Tên biến nx, bộ glyph tiếng Việt, đồng bộ DESIGN_TOKENS.json |
| apps/web/src/layouts/AppLayout.tsx | Thanh điều hướng, tài khoản, thông báo, chuyển route và footer | Nút Escape, nhãn, đích đăng nhập, quyền xem và lối thoát |
| apps/web/src/pages/HomePage.tsx | Ảnh bìa, form, các cảnh, danh mục thật và CMS | Tên địa danh, mã POI, ảnh và alt tương ứng. Tránh render bản đồ khi chưa có ý định mở |
| apps/web/src/cinema | CSS theo bìa, bài và công cụ | Dùng biến màu, typography và khoảng cách theo khu vực. Không ép chiều rộng bảng lớn lên body |
| apps/web/src/components/cinema | Tên địa danh, GLB, globe, ánh sáng và giải phóng tài nguyên | Các trạng thái poster, loading, ready, fallback. Kiểm tra khi đổi nhanh và đóng |
| apps/web/src/components/map | Bản đồ địa lý và đồng bộ hành trình | Tọa độ, phiên bản hiệu chỉnh, sự đồng ý GPS, thuộc tính nguồn và fallback |
| TripChatPage, M3ConciergeDrawer, ChatPanel, Timeline | Hỏi đáp và tạo lịch nhiều ngày | Không sửa payload SSE để đổi kiểu hiển thị. Giữ ID, phiên bản, nguồn, giá gốc và phản hồi lỗi |
| apps/portal/src/App.tsx và PortalShell.tsx | Lazy route, nhãn khu vực, điều hướng lọc theo quyền, theme | Giữ layout lồng nhau và permission guards. Không thay route khi dịch nhãn |
| apps/portal/src/components/ui.tsx | Button, field, card, bảng, tabs, dialog | Giữ loading, disabled, label và focus. Tránh dùng màu làm tín hiệu duy nhất |

Khi thêm hành động, dùng button cho lệnh tại chỗ, Link cho URL nội bộ và a cho tài nguyên ngoài. Dùng aria-pressed cho trạng thái bật tắt, aria-expanded cho menu và aria-live cho tác vụ bất đồng bộ. Tách thông báo lỗi, tải và trống. Nhãn ảnh trang trí được để trống khi tên bên cạnh đã đủ. Kiểm tra hover bằng chuột và focus-visible bằng bàn phím.
