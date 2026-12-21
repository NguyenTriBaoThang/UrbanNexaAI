# Kiến trúc Bản đồ Tương tác 2D/3D, Bản sao Số Đô thị & Hành trình Đồng bộ

Tài liệu đặc tả kiến trúc kỹ thuật, đăng ký tài sản mô hình 3D (`.glb`), bộ điều hợp chuyển đổi bản đồ 2D/3D không mất trạng thái, kiểm định chất lượng hình học (IoU mặt bằng & độ lệch bắt đường cổng tiếp cận), tối ưu tải theo vùng nhìn và đồng bộ hành trình theo thời gian.

---

## 1. Sơ đồ Kiến trúc Liên thông

```mermaid
flowchart LR
    Store["Kho Trạng thái Chọn Dùng chung\n(POI, Cổng vào, Phương án, Chặng, Mốc giờ, Chế độ 2D/3D)"]
    Catalog["Danh mục Không gian & H3\n(POI, Cổng tiếp cận, Khối nhà, Ô H3)"]
    Routing["Định tuyến & Ngữ cảnh\n(Polyline thực, ETA, Thời tiết & Ngập)"]
    Registry["Kho Tài sản 3D & Lịch sử Transform\n(Kiểm định nhị phân glTF 2.0, URI có phiên bản)"]
    Adapter["Bộ Điều hợp Bản đồ 2D / 3D\n(WebGL Three.js + Khối đùn 3D + Bản đồ 2D Nhẹ)"]
    Timeline["Dòng Thời gian & Thanh trượt Giờ\n(So sánh Top 5, Nội suy vị trí, Đề xuất đổi lịch)"]
    Portal["Portal Quản trị Bản sao Số\n(Hiệu chỉnh Transform, IoU Khối nhà, Trước / Sau)"]

    Catalog -->|"ID tường minh & phiên bản"| Registry
    Catalog -->|"Khung bao (bbox) & phân trang"| Adapter
    Routing -->|"Geometry theo chế độ & cờ ước tính"| Adapter
    Routing -->|"Thời lượng & trạng thái chặng"| Timeline
    Registry -->|"Tải lười theo zoom/vùng nhìn (tối đa 2 luồng)"| Adapter
    Store <-->|"Action định kiểu, không vòng lặp"| Adapter
    Store <-->|"Đồng bộ điểm dừng, cổng & mốc giờ"| Timeline
    Portal -->|"Lưu phiên bản & hoàn tác Transform"| Registry
    Portal -->|"Xem trước Trước / Sau (không tự phát hành)"| Catalog
```

---

## 2. Thành phần & Hợp đồng Tích hợp Chính

| Thành phần | Tệp triển khai | Trách nhiệm & Bất biến kỹ thuật |
|---|---|---|
| **Kho Tài sản 3D & Lịch sử Transform** | [digital_twin_entities.py](file:///g:/GITHUB/UrbanNexaAI/apps/api/app/models/digital_twin_entities.py), [models_3d_registry.py](file:///g:/GITHUB/UrbanNexaAI/apps/api/app/services/models_3d_registry.py) | Quản lý `glb_id`, liên kết tường minh `poi_id` và `footprint_id` (tuyệt đối không ghép theo tên gần giống), kiểm tra magic header nhị phân `glTF` v2, lưu lịch sử `landmark_transform_versions` và khôi phục thông số mà không làm thay đổi tọa độ POI gốc. |
| **API Khung cảnh Vùng nhìn** | [models_3d_scene.py](file:///g:/GITHUB/UrbanNexaAI/apps/api/app/api/routes/models_3d_scene.py) | `GET /api/digital-twin/scene` nhận `bbox`, `zoom`, `page`, `page_size`; chỉ trả tài sản `approved` kèm URI có phiên bản `?v={version}`, cờ `height_estimated: true` cho khối nhà chưa có chiều cao đo đạc, không lộ tài sản `draft` ra ngoài. |
| **Kiểm định IoU & Cổng tiếp cận** | [admin_digital_twin.py](file:///g:/GITHUB/UrbanNexaAI/apps/api/app/api/routes/admin_digital_twin.py) | Tính `IoU = diện tích giao / diện tích hợp` trong mặt phẳng mét tiếp tuyến với nguồn OSM độc lập (ghi rõ `unknown` khi chưa có mẫu đối chứng độc lập); tách riêng kiểm định sai số mét & kết nối mạng đường của cổng tiếp cận; dựng lớp phủ xem trước Trước / Sau. |
| **Động cơ Đồng bộ & Tải lười 2D/3D** | [digitalTwinEngine.ts](file:///g:/GITHUB/UrbanNexaAI/apps/web/src/lib/digitalTwinEngine.ts), [store.ts](file:///g:/GITHUB/UrbanNexaAI/packages/shared/src/store.ts) | Chuyển đổi qua lại `2D <-> 3D` giữ nguyên toàn bộ lựa chọn; hàng đợi tải GLB giới hạn tối đa `2` luồng đồng thời, hủy bộ nhớ đệm cũ ngay khi `version` tăng; lọc chống XSS trên popup và danh sách trắng URI `/models_3d/...glb`. |
| **Không gian Khám phá & Dòng thời gian** | [DigitalTwinWorkspace.tsx](file:///g:/GITHUB/UrbanNexaAI/apps/web/src/components/map/DigitalTwinWorkspace.tsx), [Map3DPage.tsx](file:///g:/GITHUB/UrbanNexaAI/apps/web/src/pages/Map3DPage.tsx) | Chọn đúng cổng tiếp cận (`entrance_id`), vẽ polyline thực phân màu theo phương tiện (nét đứt cho chặng ước tính, không nối thẳng giả khi `unavailable`), so sánh Top 5 phương án không trộn chặng, thanh trượt mô phỏng vị trí theo giờ (`12:00` dừng đúng tại cổng tham quan), đề xuất đổi lịch giữ nguyên ca đã đặt chỗ và giao diện di động/tiếp cận bàn phím. |
| **Portal Quản trị Bản sao Số** | [AdminDigitalTwinPage.tsx](file:///g:/GITHUB/UrbanNexaAI/apps/portal/src/pages/admin/AdminDigitalTwinPage.tsx) | Quản lý kho GLB, chỉnh tọa độ neo/góc xoay/tỷ lệ mét và hoàn tác phiên bản, xuất CSV IoU khối nhà, kiểm tra cổng vào và xem bản đồ đối chiếu Trước / Sau tại `/admin/digital-twin`. |

---

## 3. Tối ưu Hiệu năng, Khả năng Tiếp cận & Bảo mật

1. **Tải theo Vùng nhìn & Cấp chi tiết (LOD):**
   - Kho mô hình đầy đủ trên đĩa có tổng dung lượng **612.29 MB** cho 8 tệp `.glb` đã đăng ký (bao gồm cả các mô hình ngoài TP.HCM như Hội An, Vũng Tàu).
   - Ở mức thu nhỏ (`zoom < 14.8`), chế độ `2D Nhẹ`, hoặc khi bật `Giảm hiệu ứng` (`prefers-reduced-motion`), lượng tải `.glb` là **`0 MB`** (chỉ hiển thị khối đùn 3D nhẹ / đa giác mặt bằng). Khi phóng lớn vào vùng nhìn trung tâm Sài Gòn, chỉ các công trình nằm trong khung nhìn hiện tại mới được xếp hàng tải tối đa `2` luồng song song.
   - Mô hình thiếu tệp hoặc hỏng header nhị phân tự động chuyển sang khối đùn mặt bằng (`fallback_to_extrusion = true`), không gây lỗi trang.
2. **Bảo mật & Phân quyền:**
   - Mọi chuỗi hiển thị trong popup được lọc ký tự HTML (`sanitizeMapText`), chặn hoàn toàn mã kịch bản chèn vào tên/địa chỉ.
   - Bộ kiểm định URI chặn giao thức `javascript:`, `data:`, đường dẫn leo thư mục `..` và tên miền ngoài.
   - Các API hiệu chỉnh transform, xem nháp và kiểm định chất lượng bắt buộc quyền quản trị (`admin:models_3d`, `admin:places`, `admin:dashboard`).
   - Định vị GPS hoàn toàn tùy chọn và chỉ kích hoạt sau hộp thoại xin phép người dùng.
