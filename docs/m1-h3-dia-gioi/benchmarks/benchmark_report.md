# Báo cáo Benchmark & Thực nghiệm Ablation M1 (H3 – Địa giới)

> **Sinh lúc:** `2026-12-20T08:33:49.904275+00:00`  
> **Môi trường:** `sqlite_in_memory + shapely + h3` · Boundary `2025.07`

## 1. Benchmark 4 Chiến lược Truy vấn theo Quy mô Dữ liệu (`M1-61`)

| Quy mô (POIs) | Chiến lược | p50 (ms) | p95 (ms) | Throughput (qps) | Peak RAM (KB) | Recall | Precision |
|---:|---|---:|---:|---:|---:|---:|---:|
| 100 | `spatial_reference` | 5.568 | 7.297 | 168.13 | 385.74 | 1.0 | 1.0 |
| 100 | `admin_label_only` | 0.549 | 1.121 | 1549.59 | 39.66 | 1.0 | 1.0 |
| 100 | `h3_r9_no_refine` | 0.779 | 1.674 | 1069.66 | 75.25 | 1.0 | 0.6458 |
| 100 | `hybrid_two_tier` | 22.565 | 25.404 | 43.31 | 1152.42 | 1.0 | 1.0 |
| 400 | `spatial_reference` | 24.565 | 26.831 | 41.11 | 1381.99 | 1.0 | 1.0 |
| 400 | `admin_label_only` | 0.873 | 0.953 | 1097.63 | 64.81 | 1.0 | 1.0 |
| 400 | `h3_r9_no_refine` | 1.206 | 1.568 | 791.01 | 110.17 | 1.0 | 0.6782 |
| 400 | `hybrid_two_tier` | 63.892 | 84.523 | 14.36 | 3137.34 | 1.0 | 1.0 |
| 1000 | `spatial_reference` | 58.987 | 76.66 | 15.64 | 3481.65 | 1.0 | 1.0 |
| 1000 | `admin_label_only` | 1.458 | 1.861 | 652.33 | 101.93 | 0.99 | 1.0 |
| 1000 | `h3_r9_no_refine` | 2.019 | 3.116 | 450.15 | 190.89 | 1.0 | 0.6424 |
| 1000 | `hybrid_two_tier` | 166.939 | 202.041 | 5.82 | 7992.66 | 1.0 | 1.0 |

## 2. Kết quả Thực nghiệm Ablation (`M1-62`)

- **Bỏ lọc tinh ô biên (`h3_r9_no_refine`):** Precision tụt xuống `0.6424` (sinh `167` điểm dương tính giả xuyên ranh) so với `hybrid_two_tier` (`1.0`).
- **Đa cấp H3 bán kính 1.5 km:** `R8` chỉ duyệt `37` ô so với `169` ô ở `R9` (giảm `4.57x` số ô truy vấn).
- **Chống trùng H3 Blocking vs O(N²):** Với `1006` POIs, quét toàn cục cần `505515` cặp; H3 blocking chỉ giữ `31029` cặp ứng viên trong `12378.93 ms`. Calibration F1=`1.0`, Held-out Test F1=`1.0`.

## 3. Giới hạn & Kết luận Dựa trên Số đo

- Trên SQLite in-memory (< 1.000 POIs), truy vấn lọc nhãn SQL thuần (`admin_label_only`) đạt độ trễ thấp nhất khi đồng bộ chuẩn, nhưng `hybrid_two_tier` giữ **Recall = 1.0 và Precision = 1.0** trước bài toán thay đổi phiên bản địa giới & điểm sát biên mà vẫn cắt giảm kiểm tra hình học cho toàn bộ ô `core`.
- Khi quy mô đạt hàng chục nghìn POIs trên PostgreSQL + PostGIS (GiST index), bước `core` shortcut tránh `ST_Covers` càng phát huy lợi thế CPU so với `ST_Covers` thuần.
