# M2-28 · Đề cương kiểm thử hiện trường GPS (Field Test Protocol)

**Trạng thái:** `PENDING` (chưa thu thập chuyến thực địa; **không tạo dữ liệu GPS giả**).

## 1. Mục tiêu
Ghi nhận sai số thực tế giữa ETA của backend (`valhalla_pedestrian` cho đi bộ, `goong_directions_v2` cho xe máy/ô tô) và thời gian di chuyển thực tế trong khu vực pilot (Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh).

## 2. Điều kiện & nguyên tắc bảo mật
- Chỉ thu thập từ người tình nguyện đã xác nhận đồng ý (`consent_granted: true`).
- Lưu ẩn danh qua `POST /api/routing/gps-dataset/records` (`trip_hash` băm SHA-256).
- Không ghi email, tên, số điện thoại, địa chỉ nhà riêng hoặc log raw GPS (`observability_debug_sensitive_logs=false`).
- Tự động loại bỏ bản ghi quá hạn lưu trữ (`ROUTING_GPS_RETENTION_DAYS=30`).
- Hỗ trợ xóa theo yêu cầu: `DELETE /api/routing/gps-dataset/records/{trip_hash}`.

## 3. Lộ trình mẫu khuyến nghị (cần ghi thực tế)
| Mã tuyến | Phương tiện | Điểm đầu → Điểm cuối | Khung giờ mục tiêu | Số lần tối thiểu | Trạng thái |
|---|---|---|---|---:|---|
| FT-WALK-01 | `walking` | Bưu điện Trung tâm → Dinh Độc Lập | 07:30–08:30, 16:30–17:30 | 5 | `PENDING` |
| FT-WALK-02 | `walking` | Cầu Mống (qua kênh Bến Nghé) | 17:00–18:30 | 5 | `PENDING` |
| FT-MOTO-01 | `motorcycle` | Chợ Bến Thành → Nhà thờ Đức Bà (hai chiều) | 08:00, 12:00, 17:30 | 6 | `PENDING` |
| FT-CAR-01 | `car` | Bến Bạch Đằng → Bảo tàng Mỹ thuật (hai chiều) | 09:00, 17:30 | 4 | `PENDING` |

## 4. Trường bắt buộc cần ghi mỗi chuyến
- Thiết bị & hệ điều hành (vd: `iPhone 15 / iOS 18`, `Pixel 8 / Android 15`).
- Ngày, giờ xuất phát (`departure_at`), giờ đến (`arrival_at`), phương tiện (`mode`).
- Tình trạng thời tiết thực tế (nắng/mưa nhẹ/mưa lớn) và chất lượng sóng GPS (tốt/mất tín hiệu/nhiễu nhà cao tầng).
- ETA và `network_version` backend trả về trước khi khởi hành.

## 5. Bước cập nhật báo cáo sau khi có dữ liệu
1. Gửi bản ghi đã đồng ý qua `POST /api/routing/gps-dataset/records`.
2. Chạy `python scripts/export_m2_report.py` để tái xuất `docs/baselines/artifacts/m2_eta_metrics.csv` và `m2_latency.json`.
3. Kiểm tra ngưỡng mở khóa:
   - `>= 50` chuyến để hiệu chỉnh khoảng ETA P10–P90 (M2-20).
   - `>= 200` chuyến (`>= 30` trip_hash, `>= 5` ngày) để thử nghiệm LightGBM residual learning (M2-19).
