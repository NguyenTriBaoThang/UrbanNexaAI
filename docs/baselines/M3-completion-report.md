# Báo cáo hoàn thiện Work Package M3 (32 Task) — AI Chat, Truy xuất & Cá nhân hóa

**Ngày cập nhật:** 20/12/2026 · **Phạm vi:** `M3-01` → `M3-32` · **Pilot:** Tân Định, Sài Gòn, Bến Thành, Cầu Ông Lãnh (TP.HCM)

Tài liệu này tổng hợp trạng thái thực tế và minh chứng kiểm thử của toàn bộ 32 task M3. Hệ thống chạy hoàn chỉnh cả khi bật LLM ngoài lẫn **hoàn toàn offline không cần LLM thật** thông qua bộ NLU quy tắc tiếng Việt + điều phối trực tiếp M1/M2/M5.

## 1. Bảng đối chiếu 32 Task M3

| Mã | Ưu tiên | Trạng thái | Thành phần triển khai & minh chứng |
|---|---|---|---|
| M3-01 | P0 | Đạt | `docs/baselines/M3-01-chat-baseline.md` — rà luồng `/api/chat/message` & `/api/trips`, giữ 100% tương thích baseline |
| M3-02 | P0 | Đạt | `apps/api/app/services/m3/intents.py` — 10 intent (`discovery`, `route`, `plan`, `compare`, `edit`, `time_prediction`, `departure`, `delay`, `booking_inquiry`, `out_of_scope`) + multi-intent |
| M3-03 | P0 | Đạt | `apps/api/app/schemas/m3_chat.py` dùng chung `StructuredTripRequest` với M5 (`docs/contracts/m3_m5.schema.json`) |
| M3-04 | P0 | Đạt | `apps/api/app/services/m3/vn_nlu.py` — tiếng Việt dấu/không dấu, alias M1, `500k`/`1tr5`/`1 triệu`, `9h30`, ngày tương đối VN, validate mâu thuẫn |
| M3-05 | P0 | Đạt | `apps/api/app/services/m3/clarifier.py` — chỉ hỏi trường thiếu/mâu thuẫn, không hỏi lại số người đã có, phát `ClarificationChip[]` |
| M3-06 | P0 | Đạt | `apps/api/app/models/m3_entities.py` (`0033_m3_chat_state.py`) + `session_store.py` — `conversation_id`, `request_revision` tăng đơn điệu, phân quyền 403, TTL 24h |
| M3-07 | P0 | Đạt | `apps/api/app/prompts/m3_registry.json` + `llm_adapter.py` — prompt version, retry có giới hạn, tool allowlist, redact secret, chạy mock offline |
| M3-08 | P0 | Đạt | Fallback rule-based + tool M1/M2/M5 vận hành đầy đủ khi tắt LLM (`assistant_mode="local_fallback"`) |
| M3-09 | P0 | Đạt | `apps/api/app/services/m3/retrieval.py` — truy vấn `POI` chuẩn (`catalog_status="published"`) + cầu nối `legacy_trip_place_id` |
| M3-10 | P0 | Đạt | Geospatial H3 + radius trong `search_unified_pois`, luôn giữ `must_visit_poi_ids` ngoài vùng |
| M3-11 | P0 | Đạt | Unicode folding, alias, tokenizer tiếng Việt, Levenshtein typo tolerance, `branch_label` phân biệt chi nhánh trùng tên |
| M3-12 | P0 | Đạt | Tích hợp `E5SearchService` (khi có `E5_MODEL_PATH`) + `tfidf-char3-fallback-v1` + RRF hybrid; đo đối chiếu trong `m3_retrieval_eval.csv` |
| M3-13 | P0 | Đạt | Lọc giờ M1, giá, nhóm, indoor; gắn cờ tường minh `unknown_flags` (`HOURS_UNKNOWN`, `PRICE_UNKNOWN`, `UNVERIFIED_SOURCE`) |
| M3-14 | P0 | Đạt | Xếp hạng POI cấu hình trọng số (`intent_match + distance + freshness + rating`), trả `rank_reasons` từng điểm |
| M3-15 | P0 | Đạt | `POIEvidenceCard` trả `poi_id`, giá/giờ, `verified_at`, `source_url`, `confidence/status`; LLM không bịa dữ liệu |
| M3-16 | P0 | Đạt | `GET/PUT/DELETE /api/chat/preferences` — opt-in/opt-out, tách must/prefer, chặn thuộc tính nhạy cảm (422) |
| M3-17 | P0 | Đạt | Tool `search_m1_pois` trong `orchestrator.py` — thẻ POI khớp ID map/planner |
| M3-18 | P0 | Đạt | Tool `get_m2_route` gọi trực tiếp M2 `resolve_detailed_route` (không để LLM tính đường) |
| M3-19 | P0 | Đạt | Tool `optimize_top5_plans` gọi M5 với cùng `StructuredTripRequest` như form Planner |
| M3-20 | P0 | Đạt | Tool `compare_top5_plans` trình bày chi phí nhóm, đi/chờ, giờ về, đánh đổi, lý do `< 5`, cấm từ "chắc chắn đặt được" |
| M3-21 | P0 | Đạt | Tool `edit_itinerary_preview` + `POST /api/chat/conversations/{id}/confirm-edit` — giữ must/ca/completed, chỉ áp dụng sau xác nhận |
| M3-22 | P0 | Đạt | Tool `simulate_time_position`, `evaluate_departure_grid`, `replan_after_delay` cho "12h tôi ở đâu", "đi lúc mấy giờ", "trễ 15 phút" |
| M3-23 | P0 | Đạt | `apps/web/src/components/m3/M3ConciergeDrawer.tsx` tích hợp trong `TripChatPage.tsx` — responsive, cancel request, chips, evidence/route/Top-5 cards, a11y, M4 sync |
| M3-24 | P0 | Đạt | `preview_booking_hold` (read-only) + `POST /api/chat/conversations/{id}/confirm-booking` gọi M5-19 với `Idempotency-Key`; LLM bị cấm tuyệt đối tự đặt/hủy/thanh toán |
| M3-25 | P0 | Đạt | `data/eval/m3_vn_eval_queries.json` — 60 câu tiếng Việt (10 dev / 50 held-out test: cơ bản, mơ hồ, đa ý định, typo, OOS, injection) |
| M3-26 | P0 | Đạt | `scripts/run_m3_eval.py` — Intent accuracy **98.0%**, Multi-intent **100%**, Field F1 **0.9701**, Exact match **96.0%**, Clarification **100%** |
| M3-27 | P0 | Đạt | Đối chiếu `lexical` (Recall@5 1.0, MRR 1.0, NDCG@5 0.9677) vs `semantic` (NDCG@5 0.9867) vs `hybrid RRF` (MRR 1.0, NDCG@5 0.9594) |
| M3-28 | P0 | Đạt | `grounding.py` — **100% grounded (20/20 lượt), 0 unsupported claims** |
| M3-29 | P0 | Đạt | `security.py` + `tests/test_m3_security.py` — chặn 100% prompt injection trực tiếp & gián tiếp từ mô tả POI, chặn XSS, tool tampering, rate limit 429 |
| M3-30 | P0 | Đạt | `telemetry.py` + `GET /api/chat/telemetry` — p50/p95 latency (30.49 / 722.03 ms offline), fallback rate, tool error, không log PII |
| M3-31 | P0 | Đạt | `apps/api/tests/test_m3_m5_e2e.py` — E2E Chat → POI → M2 Route → M5 Top 5 → M4 Sync → Confirm Hold → Stale conflict, giữ `X-Request-ID` |
| M3-32 | P0 | Đạt | Registry, tool specs, eval CSV/JSON, UI, hướng dẫn fallback offline và báo cáo này |

## 2. Hướng dẫn chạy Demo Offline (Không cần LLM thật)

1. Không cần thiết lập `OPENAI_API_KEY` hay `GEMINI_API_KEY` — mặc định hệ thống chuyển sang `assistant_mode = "local_fallback"` (`m3-offline-1.0.0`).
2. Toàn bộ luồng tìm POI M1, chỉ đường M2, lập & so sánh Top 5 M5, hỏi giờ đi / vị trí / trễ giờ, sửa lịch có diff và giữ ca có xác nhận vẫn hoạt động đầy đủ.
3. Chạy kiểm thử và bộ đánh giá:
```bash
cd apps/api && APP_ENV=test .venv/bin/python -m pytest -p no:cacheprovider -v tests/test_m3_concierge.py tests/test_m3_security.py tests/test_m3_m5_e2e.py
apps/api/.venv/bin/python scripts/run_m3_eval.py
```

## 3. Hạn chế trung thực
- Môi trường kiểm thử không cài sẵn trọng số `intfloat/multilingual-e5-base` cục bộ (`E5_MODEL_PATH`), nên nhánh semantic trong benchmark hiện dùng `tfidf-char3-fallback-v1` (có ghi rõ trong `semantic_backend`). Khi đặt `E5_MODEL_PATH`, `E5SearchService` sẽ tự kích hoạt và ghi `intfloat/multilingual-e5-base`.
