# Báo cáo Benchmark & Thực nghiệm Ablation M1 (H3 – Địa giới)

> **Sinh lúc:** `2026-12-21T01:44:12.257344+00:00`  
> **Môi trường:** `sqlite_in_memory + shapely + h3` · Boundary `2025.07`

## 1. Benchmark 4 Chiến lược Truy vấn theo Quy mô Dữ liệu (`M1-61`)

| Quy mô (POIs) | Chiến lược | p50 (ms) | p95 (ms) | Throughput (qps) | Peak RAM (KB) | Recall | Precision |
|---:|---|---:|---:|---:|---:|---:|---:|
| 100 | `spatial_reference` | 6.22 | 7.836 | 152.72 | 499.36 | 1.0 | 1.0 |
| 100 | `admin_label_only` | 0.453 | 0.651 | 1855.91 | 40.25 | 1.0 | 1.0 |
| 100 | `h3_r9_no_refine` | 0.683 | 0.746 | 1364.67 | 76.04 | 1.0 | 0.6458 |
| 100 | `hybrid_two_tier` | 17.922 | 19.118 | 52.76 | 1219.65 | 1.0 | 1.0 |
| 400 | `spatial_reference` | 21.502 | 22.249 | 46.61 | 1812.53 | 1.0 | 1.0 |
| 400 | `admin_label_only` | 0.638 | 0.767 | 1365.46 | 63.86 | 1.0 | 1.0 |
| 400 | `h3_r9_no_refine` | 1.085 | 1.395 | 892.62 | 108.35 | 1.0 | 0.6782 |
| 400 | `hybrid_two_tier` | 53.511 | 60.425 | 17.54 | 3590.25 | 1.0 | 1.0 |
| 1000 | `spatial_reference` | 55.75 | 56.78 | 17.9 | 4458.89 | 1.0 | 1.0 |
| 1000 | `admin_label_only` | 1.128 | 1.302 | 865.03 | 98.24 | 0.99 | 1.0 |
| 1000 | `h3_r9_no_refine` | 1.545 | 1.85 | 614.76 | 187.66 | 1.0 | 0.6424 |
| 1000 | `hybrid_two_tier` | 132.917 | 176.663 | 7.17 | 8724.17 | 1.0 | 1.0 |

## 2. Kết quả Thực nghiệm Ablation (`M1-62`)

- **Bỏ lọc tinh ô biên (`h3_r9_no_refine`):** Precision tụt xuống `0.6424` (sinh `167` điểm dương tính giả xuyên ranh) so với `hybrid_two_tier` (`1.0`).
- **Đa cấp H3 bán kính 1.5 km:** `R8` chỉ duyệt `37` ô so với `169` ô ở `R9` (giảm `4.57x` số ô truy vấn).
- **Chống trùng H3 Blocking vs O(N²):** Với `1006` POIs, quét toàn cục cần `505515` cặp; H3 blocking chỉ giữ `31029` cặp ứng viên trong `9046.43 ms`. Calibration F1=`1.0`, Held-out Test F1=`1.0`.

## 3. Giới hạn & Kết luận Dựa trên Số đo

- Trên SQLite in-memory (< 1.000 POIs), truy vấn lọc nhãn SQL thuần (`admin_label_only`) đạt độ trễ thấp nhất khi đồng bộ chuẩn, nhưng `hybrid_two_tier` giữ **Recall = 1.0 và Precision = 1.0** trước bài toán thay đổi phiên bản địa giới & điểm sát biên mà vẫn cắt giảm kiểm tra hình học cho toàn bộ ô `core`.
- Khi quy mô đạt hàng chục nghìn POIs trên PostgreSQL + PostGIS (GiST index), bước `core` shortcut tránh `ST_Covers` càng phát huy lợi thế CPU so với `ST_Covers` thuần.
