# Báo cáo Nghiệm thu Quản trị Danh mục Địa điểm, Lưới H3 & Địa giới Hành chính

Báo cáo tổng hợp kết quả chuẩn hóa dữ liệu không gian lai giữa **Lưới lục giác H3 đa độ phân giải** và **Ranh giới hành chính có phiên bản**, chất lượng dữ liệu vùng thí điểm TP. Hồ Chí Minh, kết quả đo kiểm thực nghiệm (Benchmark & Ablation) và nghiệm thu liên thông toàn hệ thống.

---

## 1. Thống kê Danh mục & Vùng Thí điểm (4 Phường Trung tâm TP.HCM)

Nguồn trích xuất tự động từ [geo_catalog_quality_report.json](file:///g:/GITHUB/UrbanNexaAI/docs/baselines/artifacts/geo_catalog_quality_report.json) trên phiên bản địa giới `hcmc-pilot-2026.1`:

- **Tổng số POI đang phát hành (`published`):** `1.087` POI
  - **Dữ liệu thực đã xác minh (`real_verified`):** `1.076` POI
  - **Dữ liệu mô phỏng (`simulated`):** `0` POI
  - **Đang chờ bổ sung bằng chứng (`unverified_or_pending`):** `11` POI
  - **Bản nháp / Lưu trữ (`draft_or_archived`):** tách biệt hoàn toàn, `0` bản ghi nháp rò rỉ ra API công khai.
- **Trải nghiệm & Ca hoạt động (`Experience` / `ExperienceSlot`):**
  - Tổng số trải nghiệm: `187` (`177` trải nghiệm có ca mở đã xác nhận, tổng cộng `19.029` ca khả dụng; vượt ngưỡng mục tiêu tối thiểu `80–120` POI và `15–20` trải nghiệm).
- **Bảng tỷ lệ trường còn thiếu (không tự bịa dữ liệu):**
  - Thiếu giờ mở cửa (`unknown` / `missing_hours`): `664 / 1.087` (`61,09%`) — hệ thống trả trạng thái `unknown`, không suy diễn thành `closed`.
  - Chưa tách cổng tiếp cận riêng (`poi_entrances`): `1.087` (sẵn sàng bổ sung dần qua công cụ biên tập cổng vào trên Portal).
  - Thiếu địa chỉ: `0` (`0,00%`).
  - Điểm nằm sát đường biên chung giữa hai phường (`boundary_ambiguous = true`): `1` POI (được gắn cờ kiểm duyệt thay vì gán ngẫu nhiên).

---

## 2. Độ phủ Không gian R9 & Chống Đếm trùng Ô Cắt biên

Chỉ mục tra cứu `admin_h3_lookup` trên `R8`, `R9`, `R10` gồm **`1.358` ô `core`** và **`547` ô `border`** (trong đó có **`30` ô `R9` giao cắt từ 2 phường trở lên**):

| Mã phường | Đơn vị hành chính | Số POI khớp đa giác | Ô R9 có POI hợp lệ | Mẫu số ô R9 đủ điều kiện | Ô mặt nước loại trừ | Tỷ lệ độ phủ |
|---|---|---:|---:|---:|---:|---:|
| `07901001` | Phường Tân Định | 64 | 43 | 66 | 0 | **65,15%** |
| `07901002` | Phường Sài Gòn | 185 | 38 | 55 | 6 (`saigon_river_waterway`) | **69,09%** |
| `07901003` | Phường Bến Thành | 104 | 46 | 54 | 0 | **85,19%** |
| `07901004` | Phường Cầu Ông Lãnh | 104 | 48 | 83 | 4 (`ben_nghe_canal_waterway`) | **57,83%** |
| **Toàn vùng** | **Hợp nhất khử trùng ô biên** | **456** | **147** | **226** | **10** | **65,04%** |

> [!NOTE]
> Tổng số cặp `(ô R9, phường)` của 4 phường là `66 + 55 + 54 + 83 = 258`, nhưng mẫu số toàn vùng sau khử trùng là **`226` ô R9 duy nhất** — chứng minh các ô `border` nằm trên đường ranh giới chung không bị đếm hai lần trong báo cáo độ phủ và KPI.

---

## 3. Đo kiểm Thực nghiệm Truy vấn Không gian Lai & Ablation

Trích xuất từ [geo_catalog_ablation_and_dedup.json](file:///g:/GITHUB/UrbanNexaAI/docs/baselines/artifacts/geo_catalog_ablation_and_dedup.json) và [geo_catalog_hybrid_benchmark.csv](file:///g:/GITHUB/UrbanNexaAI/docs/baselines/artifacts/geo_catalog_hybrid_benchmark.csv) (`20` vòng lặp mỗi phường):

| Phương pháp truy vấn | `mean_ms` | `p50_ms` | `p95_ms` | `Recall` so với quét đa giác chuẩn | `Precision` | Khớp tuyệt đối tập ID |
|---|---:|---:|---:|---:|---:|---|
| Quét đa giác trực tiếp (không dùng bảng lookup) | 19,76 | 18,96 | 31,04 | **1,0000** | **1,0000** | `true` (4/4 phường) |
| Lọc H3 đơn cấp `R9` + kiểm tra đa giác mọi ô | 24,70 | 23,92 | 39,30 | **1,0000** | **1,0000** | `true` (4/4 phường) |
| Truy vấn H3 Lai hai pha (`Core` nhận ngay + `Border` tinh lọc) | 25,65 | 24,07 | 38,04 | **1,0000** | **1,0000** | `true` (4/4 phường) |

- **Kế hoạch thực thi chỉ mục (`EXPLAIN QUERY PLAN`):**
  `SEARCH pois USING INDEX ix_pois_h3_r9_status (h3_r9=? AND catalog_status=?)`
- **Nhận xét trung thực về quy mô dữ liệu:** Trên tập dữ liệu cục bộ SQLite quy mô ~1.100 POI đã nạp sẵn trong bộ nhớ đệm trang, truy vấn khung bao kết hợp kiểm tra đa giác trong bộ nhớ có độ trễ tương đương (~19–25 ms) với truy vấn hai bước qua bảng `admin_h3_lookup` (do phát sinh thêm một truy vấn đọc danh sách ô). Lợi thế giảm ứng viên của pha `Core` phát huy rõ khi số lượng đa giác phức tạp hàng nghìn đỉnh trên PostGIS hoặc tập POI tăng lên hàng chục/trăm nghìn điểm, trong khi vẫn giữ **`Recall = 100%`** và **`Precision = 100%`** ở cả 3 chế độ.

---

## 4. Đánh giá Lọc trùng Xuyên biên & Nghiệm thu Liên thông

- **Ma trận nhầm lẫn bộ mẫu đối chiếu trùng lặp xuyên biên (`threshold = 0.65`):**
  - `TP = 2`, `FP = 0`, `TN = 3`, `FN = 0` → **`Precision = 1.00`**, **`Recall = 1.00`**, **`F1 = 1.00`**.
  - Phân biệt chính xác: cặp quán cà phê trùng nằm hai bên ranh giới phường (`likely_duplicate`), chuỗi thương hiệu khác địa chỉ (`distinct_branch`), và hai cửa hàng khác nhau trong cùng một trung tâm thương mại (`same_building_distinct` / `uncertain`), không bao giờ tự động gộp các ca mờ mà đưa vào hàng đợi kiểm duyệt.
- **Kiểm thử tự động & Liên thông hệ thống:**
  - Bộ kiểm thử chuyên sâu [test_geo_catalog.py](file:///g:/GITHUB/UrbanNexaAI/apps/api/tests/test_geo_catalog.py) cùng toàn bộ kiểm thử API vượt qua **`952 passed, 0 failed`**.
  - Sự kiện phát hành POI / cập nhật cổng vào qua `catalog_outbox_events` xóa bộ nhớ đệm định tuyến, gắn cờ `catalog_stale` & `routing_stale` lên lịch trình nháp và **bảo toàn 100% các booking đã xác nhận (`confirmed`)**.
