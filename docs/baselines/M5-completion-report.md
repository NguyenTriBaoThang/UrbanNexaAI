# Báo cáo hoàn thiện Work Package M5 (32 Task) — Tối ưu đa mục tiêu & Top 5 lịch trình

**Ngày cập nhật:** 20/12/2026 · **Phạm vi:** `M5-01` → `M5-32` · **Pilot:** Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh (TP.HCM)

Tài liệu này tổng hợp trạng thái thực tế của toàn bộ 32 task M5. Các hạng mục P1 (`M5-22`) và P2 (`M5-23`, `M5-24`) được triển khai có gate kiểm soát trung thực, tách rõ kết quả đo thực tế khỏi mục tiêu và **không tạo dữ liệu giả**.

## 1. Bảng đối chiếu 32 Task M5

| Mã | Ưu tiên | Trạng thái | Thành phần triển khai & minh chứng |
|---|---|---|---|
| M5-01 | P0 | Đạt | Giữ nguyên baseline `/api/itineraries/suggestions` + `planner_service.py` không sửa; hồ sơ `docs/baselines/M5-01-planner-baseline.md` |
| M5-02 | P0 | Đạt | `apps/api/app/schemas/m5_planner.py` (`StructuredTripRequest`), `docs/contracts/m3_m5.schema.json` — dùng chung M3/form, kiểm tra mâu thuẫn & đơn vị |
| M5-03 | P0 | Đạt | `StopKind = FREE_VISIT | BOOKED_SLOT` (`M5Stop`, `M5Leg`), map sạch sang `ItineraryStop.stop_type` (`poi_visit` / `experience_slot`) & `ItineraryLeg` |
| M5-04 | P0 | Đạt | `apps/api/app/services/m5/candidates.py` — đọc M1 published catalog H3+PostGIS, giữ `must_visit` ngoài vùng, ghi `CandidateDiagnostic` |
| M5-05 | P0 | Đạt | `apps/api/app/services/m5/simulator.py` — mô phỏng giây `A_j = D_i + τ(i,j,D_i)`, chọn khoảng mở qua nghỉ trưa, cắt nghiêm ngặt 10:01 cho ca 10:00 |
| M5-06 | P0 | Đạt | `apps/api/app/services/m5/cost.py` — `C = per_person*g + per_group + fee`, cận trên khi giá khoảng, `B=0` chỉ cho miễn phí, không coi unknown = 0 |
| M5-07 | P0 | Đạt | `apps/api/app/services/m5/inventory.py` — dùng chung `held_seats_by_slot`/`remaining_seats`, chống trừ 2 lần, kiểm expiry/version |
| M5-08 | P0 | Đạt | `simulator.py` & `solvers.py` — giữ cứng toàn bộ `must_visit`, giờ ca, deadline+buffer, xe lăn/cổng hợp lệ; không tự bỏ ghim bắt buộc |
| M5-09 | P0 | Đạt | `apps/api/app/services/m5/solvers.py` — `greedy_insertion_solve` & `exhaustive_solve` (oracle chính xác cho bài nhỏ, seed cố định) |
| M5-10 | P0 | Đạt | `beam_search_solve` — state (visited, time, cost, stops/slots, coverage, remaining must), dominance pruning, multi-group beam retention |
| M5-11 | P0 | Đạt | Tự mở rộng `beam_width` khi `< 5` nghiệm, hỗ trợ timeout/cancellation, phân biệt rõ `complete_proven_infeasible` vs `search_limit_reached` |
| M5-12 | P0 | Đạt | `apps/api/app/services/m5/scoring.py` — `F(P) = Σ w_k max_i f_ik` (submodular max-coverage chống cộng lặp) |
| M5-13 | P0 | Đạt | `U = 0.55F + 0.20(1-T_đi/H) + 0.15(1-C/B) + 0.10(1-T_chờ/H)`, chuẩn hóa trọng số khi `B=0`, xuất breakdown + `m5-utility-v1` |
| M5-14 | P0 | Đạt | `apps/api/app/services/m5/ranking.py` — canonical signature dedup + lọc Pareto (`F↑, C↓, T_đi↓, T_chờ↓`), giữ ties & reason |
| M5-15 | P0 | Đạt | `select_diverse_top_k` — ngưỡng `Δ ≤ 0.08`, MMR `M = 0.8U - 0.2 max J_opt(P,Q)` loại điểm `must` khỏi Jaccard, trả `≤ 5` không bịa |
| M5-16 | P0 | Đạt | `apps/api/app/services/m5/verifier.py` — gọi M2 `resolve_detailed_route` kiểm tuyến cuối, mô phỏng lại & backfill từ runner-up |
| M5-17 | P0 | Đạt | `POST /api/itineraries/top5` (và giữ nguyên tương thích `/api/itineraries/suggestions`) |
| M5-18 | P0 | Đạt | `apps/web/src/components/m5/M5Top5ComparisonPanel.tsx` tích hợp trong `PlannerPage.tsx` + đồng bộ M4 `urbannexa:selection-sync` |
| M5-19 | P0 | Đạt | `POST /api/itineraries/top5/select-and-hold` — kiểm lại version/tồn, khóa `FOR UPDATE`, `Idempotency-Key`, TTL 15p, test 2 khách tranh ghế cuối |
| M5-20 | P0 | Đạt | `POST /api/itineraries/{id}/replan-remaining` — giữ completed stops, confirmed bookings & locked slots, trả `M5ReplanDiff` |
| M5-21 | P0 | Đạt | `POST /api/itineraries/departure-grid` — thử lưới giờ, trả best/latest feasible với cảnh báo `is_grid_search_only=true` |
| M5-22 | P1 | Đạt (gated) | `POST /api/itineraries/eta-uncertainty` — kịch bản tương quan; ẩn `P(on-time)` và trả buffer fallback khi chưa đủ mẫu hiệu chỉnh |
| M5-23 | P2 | Đạt (scaffold) | `POST /api/itineraries/extensions/road-trip` — S-CDP dọc tuyến theo chainage, nhiều ngày giữ đêm lưu trú & budget chung |
| M5-24 | P2 | Đạt (scaffold) | `POST /api/itineraries/extensions/ev-plan` — SOC từng chặng, plug, thời gian sạc, meal-during-charge có xác minh |
| M5-25 | P0 | Đạt | `apps/api/tests/test_m5_page7_fixture.py` — tái tạo chính xác `A-W-Z, B-W-X, C-W-Y, A-W-X, A-W-Y` với `U = 0.8154, 0.8051, 0.7957, 0.8145, 0.8141` |
| M5-26 | P0 | Đạt | Biến thể buffer 5 phút loại 3 lịch qua Z; W=1 ghế làm 9 tổ hợp vô nghiệm; kiểm `B=0`, deadline, unreachable |
| M5-27 | P0 | Đạt | `scripts/run_m5_benchmark.py` — 50 yêu cầu (40 khả thi + 10 vô nghiệm), cố định seed=42, corpus & matrix chung |
| M5-28 | P0 | Đạt | **0 vi phạm hard** trên toàn bộ 166 phương án trả về (0.0%), 100% phát hiện vô nghiệm, 0.0 oracle gap trên tập bài nhỏ |
| M5-29 | P0 | Đạt | Ablation `greedy` vs `beam` vs `beam+Pareto` vs `beam+Pareto+MMR` (giảm Jaccard trùng lặp từ 0.6673 xuống 0.3410) |
| M5-30 | P0 | Đạt | Đo p50/p95 latency (325.47 / 557.97 ms), peak memory (11.5 MB), concurrency hold contention |
| M5-31 | P0 | Đạt | `apps/api/tests/test_m3_m5_e2e.py` — E2E Chat/Form → Top 5 → M4 Sync → Hold → Stale conflict & Replan |
| M5-32 | P0 | Đạt | Spec, Plan, API, OpenAPI snapshot, `m5_benchmark_summary.json`, `m5_benchmark_requests.csv`, báo cáo này |

## 2. Kết quả thực đo Benchmark Pilot 50 yêu cầu (`docs/baselines/artifacts/m5_benchmark_summary.json`)

| Cấu hình | Hard Violations | Feasible Success | Infeasible Detection | Oracle Gap (Mean) | Mean Opt Jaccard ↓ | p50 / p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `greedy_baseline` | **0** (0.0%) | 100% (40/40) | 100% (10/10) | 0.000359 | 0.6133 | 17.25 / 19.86 |
| `beam_only` | **0** (0.0%) | 100% (40/40) | 100% (10/10) | 0.000000 | 0.6673 | 335.37 / 547.92 |
| `beam_pareto` | **0** (0.0%) | 100% (40/40) | 100% (10/10) | 0.000000 | 0.4673 | 315.93 / 558.41 |
| `beam_pareto_mmr` (M5) | **0** (0.0%) | 100% (40/40) | 100% (10/10) | **0.000000** | **0.3410** | 325.47 / 557.97 |

## 3. Runbook tái lập

```bash
# Chạy kiểm thử M5 (fixture trang 7 + biến thể + API + concurrent holds + replanning + P1/P2)
cd apps/api && APP_ENV=test .venv/bin/python -m pytest -p no:cacheprovider -v tests/test_m5_page7_fixture.py tests/test_m5_api_and_holds.py

# Tái lập bộ benchmark 50 yêu cầu & xuất CSV/JSON
apps/api/.venv/bin/python scripts/run_m5_benchmark.py
```
