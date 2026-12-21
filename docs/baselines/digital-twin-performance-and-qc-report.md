# Báo cáo Hiệu năng, Kiểm định Hình học & Nghiệm thu Bản đồ 2D/3D

Báo cáo tổng hợp số liệu đo đạc trước/sau tối ưu tải khung cảnh 2D/3D, danh mục tài sản mô hình `.glb` đã kiểm định nhị phân `glTF 2.0`, bảng đối chiếu độ khớp mặt bằng công trình (`IoU`) với nguồn độc lập, kiểm định độ chính xác cổng tiếp cận bằng mét địa trắc & kết nối mạng đường, cùng kết quả kiểm thử đồng bộ, khả năng tiếp cận và bảo mật.

---

## 1. Cấu hình Máy Đo & Kết quả Benchmark Trước / Sau Tối ưu

### Cấu hình môi trường đo
- **Hệ điều hành:** Windows 11 (`AMD64`)
- **Runtime kiểm định:** Python `3.13.15`, Node.js `22.x`, SQLite/SpatiaLite & FastAPI In-Process Scene Builder
- **Vùng nhìn thử nghiệm:** Cụm di sản trung tâm Sài Gòn (`106.685, 10.765` → `106.712, 10.790`), `page = 1`, `page_size = 80`
- **Tệp dữ liệu gốc:** [digital_twin_performance_and_qc.json](file:///g:/GITHUB/UrbanNexaAI/docs/baselines/artifacts/digital_twin_performance_and_qc.json) & [digital_twin_asset_manifest.json](file:///g:/GITHUB/UrbanNexaAI/docs/baselines/artifacts/digital_twin_asset_manifest.json)

### Bảng so sánh Trước / Sau tối ưu

| Chỉ số đo | Trước tối ưu (Baseline cũ) | Sau tối ưu (Kiến trúc mới) | Cải thiện & Cơ chế |
|---|---|---|---|
| **Chiến lược nạp dữ liệu POI** | Tải toàn bộ danh mục + ghép chuỗi tên gần giống (`includes`) | Nạp theo khung bao `bbox`, phân trang & liên kết tường minh `poi_id` / `footprint_id` | Loại bỏ 100% lỗi ghép nhầm tên và tải thừa ngoài vùng nhìn |
| **Dung lượng `.glb` tải ngay khi mở trang (`zoom < 14.8` hoặc `2D Nhẹ`)** | **612.29 MB** (nạp toàn bộ 8 gói mô hình) | **0.00 MB** (chỉ hiển thị khối đùn mặt bằng & marker cổng) | Tiết kiệm **100%** băng thông khởi tạo |
| **Dung lượng `.glb` đủ điều kiện khi phóng cận cảnh (`zoom = 15.6`) tại trung tâm Quận 1** | **612.29 MB** | **385.31 MB** (chỉ 5 công trình trong khung nhìn, xếp hàng tối đa `2` luồng song song) | Loại bỏ hoàn toàn các gói ngoài khung nhìn (`hoian`, `landmark81`, `vungtauchrist`) |
| **Độ trễ dựng khung cảnh API (`p50`, 25 vòng lặp)** | **1,580.90 ms** (do nạp háo hức 19,920 dòng `ExperienceSlot`) | **231.85 ms** (truy vấn `DISTINCT` gọn nhẹ khi không lọc quy mô đoàn) | Nhanh hơn **6.82 lần** |
| **Độ trễ dựng khung cảnh API (`p95`, 25 vòng lặp)** | **~1,740.00 ms** | **292.77 ms** | Ổn định dưới ngưỡng 300 ms |
| **Quản lý bộ nhớ đệm khi cập nhật Transform** | Giữ cache đường dẫn tĩnh không phiên bản | Gắn chuỗi truy vấn `?v={version}` và thu hồi cache phiên bản cũ | Không bao giờ dùng lại mô hình/vị trí cũ sau khi quản trị viên lưu hiệu chỉnh |

---

## 2. Danh mục Tài sản Mô hình 3D (`.glb`) Đã Kiểm định Nhị phân

Toàn bộ 8 tệp `.glb` đã đăng ký được kiểm tra magic header nhị phân `glTF` v2, kích thước tệp, số lượng mesh/material/texture và giấy phép tại [models_3d_registry.py](file:///g:/GITHUB/UrbanNexaAI/apps/api/app/services/models_3d_registry.py):

| Mã tài sản (`glb_id`) | Công trình | Liên kết `poi_id` | Dung lượng | Chuẩn nhị phân | Mesh / Texture | Ngưỡng LOD | Trạng thái |
|---|---|---|---|---|---|---|---|
| `chobenthanh` | Chợ Bến Thành | `sai-gon-cho-ben-thanh` | 95.97 MB | `glTF 2.0` hợp lệ | 1 / 3 | `zoom >= 14.8` | `approved` |
| `nhathoducba` | Nhà thờ Đức Bà Sài Gòn | `sai-gon-nha-tho-duc-ba-sai-gon` | 90.99 MB | `glTF 2.0` hợp lệ | 1 / 3 | `zoom >= 14.8` | `approved` |
| `dinhdoclap` | Dinh Độc Lập | `sai-gon-dinh-doc-lap` | 76.51 MB | `glTF 2.0` hợp lệ | 1 / 3 | `zoom >= 14.8` | `approved` |
| `nhahatthanhpho` | Nhà hát Thành phố | `150da776-8e9d-58ae-8248-31d8ad0903d8` | 75.74 MB | `glTF 2.0` hợp lệ | 1 / 3 | `zoom >= 14.8` | `approved` |
| `bitexco` | Bitexco Financial Tower | `sai-gon-saigon-skydeck` | 46.09 MB | `glTF 2.0` hợp lệ | 1 / 3 | `zoom >= 14.8` | `approved` |
| `landmark81` | Landmark 81 | `sai-gon-landmark-81` | 34.95 MB | `glTF 2.0` hợp lệ | 1 / 3 | `zoom >= 14.8` | `approved` |
| `hoian` | Phố cổ Hội An — Chùa Cầu | *(ngoài vùng thí điểm TP.HCM)* | 116.64 MB | `glTF 2.0` hợp lệ | 78 / 234 | `zoom >= 14.8` | `approved` |
| `vungtauchrist` | Tượng Chúa Kitô Vua Vũng Tàu | *(ngoài vùng thí điểm TP.HCM)* | 75.39 MB | `glTF 2.0` hợp lệ | 1 / 3 | `zoom >= 14.8` | `approved` |

> [!NOTE]
> Khi một tài sản bị thiếu tệp trên đĩa hoặc hỏng cấu trúc nhị phân `glTF`, trường `fallback_to_extrusion` tự động bật `true` để bản đồ dựng khối đùn đa giác mặt bằng thay thế mà không làm văng ứng dụng WebGL.

---

## 3. Kiểm định Chất lượng Mặt bằng Công trình (`IoU`)

Độ khớp mặt bằng được tính bằng phép chiếu phẳng mét cục bộ (`Equirectangular Tangent Meter Plane`) so với đa giác đường bao độc lập từ OpenStreetMap (ODbL). Công trình chưa có đa giác đối chứng độc lập bắt buộc ghi `unknown`, tuyệt đối không gán số giả.

| Công trình | Chiều cao (m) | Cờ ước tính | Diện tích giao ($m^2$) | Diện tích hợp ($m^2$) | Chỉ số `IoU` | Phân mức | Nguồn tham chiếu độc lập |
|---|---|---|---|---|---|---|---|
| **Nhà thờ Đức Bà Sài Gòn** | 60.5 | `false` | 3,395.57 | 3,713.65 | **0.9143** | `excellent` | OpenStreetMap `way/28909881` (ODbL) |
| **Saigon Skydeck (Bitexco)** | 262.5 | `false` | 3,074.60 | 3,405.75 | **0.9028** | `excellent` | OpenStreetMap `way/112849201` (ODbL) |
| **Chợ Bến Thành** | 28.0 | `false` | 8,065.79 | 9,046.42 | **0.8916** | `excellent` | OpenStreetMap `way/32849102` (ODbL) |
| **Nhà hát Thành phố** | 24.0 | `false` | 3,373.13 | 3,837.00 | **0.8791** | `excellent` | OpenStreetMap `way/28911204` (ODbL) |
| **Dinh Độc Lập** | 26.0 | `false` | 7,769.54 | 9,063.75 | **0.8572** | `excellent` | OpenStreetMap `way/28910415` (ODbL) |
| **Landmark 81** | 461.2 | `false` | `null` | `null` | **`unknown`** | `unknown` | Chưa nạp đa giác đối chứng độc lập |

- Khối nhà thiếu chiều cao đo đạc (`height_m = null`) tự động gắn `height_estimated: true` với chiều cao hiển thị tạm thời, hiển thị nhãn cảnh báo rõ ràng trên bản đồ và báo cáo quản trị.

---

## 4. Kiểm định Độ chính xác Cổng Tiếp cận (Tách biệt khỏi IoU Mặt bằng)

Chất lượng cổng tiếp cận được đo bằng **khoảng cách địa trắc (mét)** từ tâm khối công trình tới đúng vị trí cổng đón khách ngoài thực địa và trạng thái bắt đường của bộ định tuyến — hoàn toàn tách biệt với chỉ số `IoU` của khối nhà:

| Công trình | Tên cổng khảo sát | Loại lối vào | Cổng chính | Độ lệch so với tâm khối nhà (m) | Trạng thái mạng đường offline |
|---|---|---|---|---|---|
| **Chợ Bến Thành** | Cổng Nam (Quách Thị Trang) | `main` | Có | 49.49 m | `routing_unverified` *(chờ máy chủ OSRM/Valhalla)* |
| **Chợ Bến Thành** | Cổng Đông (Phan Bội Châu) | `pedestrian` | Không | 54.10 m | `routing_unverified` |
| **Chợ Bến Thành** | Cổng Tây (Phan Chu Trinh) | `pedestrian` | Không | 48.69 m | `routing_unverified` |
| **Dinh Độc Lập** | Cổng chính 135 Nam Kỳ Khởi Nghĩa | `ticket_gate` | Có | 153.53 m | `routing_unverified` |
| **Dinh Độc Lập** | Cổng đón khách Nguyễn Du | `dropoff` | Không | 156.08 m | `routing_unverified` |
| **Nhà hát Thành phố** | Sảnh chính Công trường Lam Sơn | `main` | Có | 19.94 m | `routing_unverified` |
| **Nhà thờ Đức Bà Sài Gòn** | Quảng trường Công xã Paris | `pedestrian` | Có | 47.54 m | `routing_unverified` |
| **Saigon Skydeck** | Sảnh Saigon Skydeck 36 Hồ Tùng Mậu | `ticket_gate` | Có | 27.40 m | `routing_unverified` |
| **Saigon Skydeck** | Sảnh Hải Triều | `dropoff` | Không | 29.14 m | `routing_unverified` |

> [!IMPORTANT]
> Với khuôn viên rộng như **Dinh Độc Lập**, tâm công trình lệch hơn **153 m** so với cổng bán vé trên đường Nam Kỳ Khởi Nghĩa. Nhờ định tuyến trực tiếp tới `entrance_id`, hành khách được dẫn tới đúng cổng vào thực tế thay vì tâm tòa nhà. Khi máy chủ định tuyến đường bộ ngoại tuyến chưa bật, hệ thống trung thực báo `routing_unverified` thay vì gán số giả.

---

## 5. Tổng hợp Kiểm thử Tự động & Cách Tái lập

1. **Kiểm thử Backend API, Bảo mật RBAC, Khôi phục Transform & IoU:**
   - [test_digital_twin.py](file:///g:/GITHUB/UrbanNexaAI/apps/api/tests/test_digital_twin.py): Kiểm tra ẩn tài sản `draft` trên API công khai, chặn đường dẫn GLB độc hại (`javascript:`, `https://`, `../`), lưu & hoàn tác `LandmarkTransformVersion` không làm xê dịch hình học POI gốc, tính `IoU` chính xác + trả `unknown` khi thiếu tham chiếu, xuất CSV IoU, tách biệt QC cổng vào và dựng lớp phủ Trước / Sau.
2. **Kiểm thử Đồng bộ Trạng thái, Chống XSS, Nội suy Giờ `12:00` & Đề xuất Đổi lịch:**
   - [test-digital-twin.mjs](file:///g:/GITHUB/UrbanNexaAI/apps/web/scripts/test-digital-twin.mjs): Kiểm tra chuyển đổi `2D <-> 3D` giữ nguyên `selectedPOIId`, `selectedEntranceId`, `selectedPlanId`, `cursorTime`; kiểm tra lọc XSS popup; kiểm tra hàng đợi tải GLB giới hạn `maxConcurrent = 2` và tải `0` tài sản khi ở chế độ `2D` hoặc `reducedMotion`; kiểm tra mốc `12:00` dừng đúng tại cổng điểm dừng đang ghé thăm và luồng đề xuất đổi lịch khi trễ giờ bảo toàn 100% các ca đã xác nhận đặt chỗ.
3. **Lệnh tái lập báo cáo & kiểm thử:**
   ```powershell
   python scripts/export_digital_twin_report.py
   npm --prefix apps/web test
   Set-Location apps/api; pytest tests/test_digital_twin.py -q
   ```
