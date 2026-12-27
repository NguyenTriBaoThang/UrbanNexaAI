# Lịch trình và chat theo gu: kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trang lập lịch và chat trả về lịch đi được thật từ các điểm có người kể, xếp theo gu của từng người, và nói rõ điều gì còn chưa chắc.

**Architecture:** Nâng cấp bộ Top 5 đang có. Một module mới trả lời ba câu về mỗi điểm (giá, độ tin cậy, giờ còn hạn không), một module chấm theo gu. Mọi nơi khác (Top 5, chat, lịch đã lưu, trang địa điểm) đọc từ hai module đó. Thời gian đi được ước lượng trên máy chủ khi so ứng viên, chỉ phương án cuối mới hỏi dịch vụ chỉ đường.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, pytest; React 19, TypeScript, Vite. Không thêm thư viện.

**Spec:** `docs/superpowers/specs/2026-12-25-lich-trinh-va-chat-theo-gu-design.md`

## Global Constraints

- Không hiện 0đ khi chưa biết giá. Không gắn "Đã xác minh" khi chưa có nguồn được duyệt và còn hạn.
- Mức giá mỗi người: bình dân dưới 60 nghìn, vừa phải 60 đến 300 nghìn, thoải mái trên 300 nghìn. Dự trù 50, 150, 400 nghìn, để một chỗ, luôn gọi là ước tính.
- Nhãn tin cậy: "Đã xác minh", "Có N người kể", "Dữ liệu mẫu", "Cần kiểm lại". Đổi câu chữ này, đổi mức giá, hoặc đổi người được duyệt nguồn thì phải hỏi chủ dự án.
- Câu cố định: "Chưa rõ giờ mở cửa, nên gọi trước", "Hỏi lại quán trước khi gọi món.", "Thời gian đi là ước tính", "chưa gồm N điểm chưa rõ giá".
- Không có nhãn nghĩa là chưa biết, không trừ điểm. Nhãn `suy` không viết như lời người kể.
- Không thêm lượt gọi AI. Test đặt `routing_provider` là `mock`, dùng dữ liệu tự đặt.
- Không chép lời kể vào repo, không ghi lời kể lấy từ đâu, không commit `data/private/`.
- Commit trên nhánh `feat/taste-planner`, không ghi công AI. Đẩy, gộp, mở PR thì hỏi trước. Không commit năm file `.docx` và hai tài liệu của dự án 1 đang nằm ngoài git.
- Trước khi tìm trong mã: `graphify query "<câu hỏi>"`. Sau khi đổi mã: `graphify update .`.
- Giao diện: kiểm tiếng Việt và Anh, sáng và tối, bàn phím, 390 px, giảm chuyển động.
- Đổi schema API thì xuất lại `docs/openapi.json` (`test_api_contract.py` so bản này).

**Bộ kiểm đầy đủ:**

```bash
(cd apps/api && APP_ENV=test ROUTING_PROVIDER=mock .venv/bin/python -m pytest -q && .venv/bin/ruff check app/ tests/)
(cd apps/web && npm run lint && npm test && node scripts/test-ui-foundation.mjs && npm run build)
(cd apps/portal && npm run lint && npm run build)
```

Các lệnh `pytest` bên dưới chạy từ `apps/api` với `APP_ENV=test ROUTING_PROVIDER=mock .venv/bin/python -m`.

## Review Focus

1. Người dùng còn bản nháp chuyến đi lưu từ trước, chưa có trường gu: trang lập lịch vẫn mở, không trắng trang. (Task 9)
2. Hỏi "tối nay" lúc 22:30: không xếp giờ đã qua, mà hỏi lại khung giờ. (Task 10)
3. Thông tin vé ghi "Miễn phí cho trẻ em, người lớn 40.000đ": không được hiện là miễn phí. (Task 1)
4. Dịch vụ chỉ đường chết hoặc chậm giữa chừng: vẫn có lịch, ghi rõ thời gian là ước tính. (Task 5)
5. Một điểm bị ẩn sau khi lịch đã lưu: mở lại và chia sẻ lịch vẫn chạy. (Task 6)

## Quyết định của kế hoạch này

Thiết kế để các việc này cho người làm. Ghi ra để dễ sửa:

- Không gửi trường `taste` thì API chạy như cũ. Trang lập lịch và chat luôn gửi, nhịp mặc định là "vừa".
- Công thức v2: 0,6 × độ phủ sở thích + 0,4 × độ hợp trung bình của các điểm. Chỉ tính độ phủ thì một điểm hợp là đủ, các điểm còn lại chọn bừa.
- Thêm cột `itinerary_stops.price_level` cạnh `cost_basis`, vì mức giá phải giữ được khi lời kể đổi sau này. Thêm cột `evidence.proposed_values`, để giá trị chờ duyệt không lộ ra trước khi được duyệt.
- "Hỏi AI" ở trang địa điểm mở chat gợi ý trong ngày. Đường dẫn hiện tại (`/chat?prompt=`) mở chat nhiều ngày, nơi không có điểm người kể.
- Nguồn chính thức vào thẳng hàng chờ kiểm duyệt, không đi qua bước "điểm nhập chờ bổ sung".
- Giữ nguyên luật: muốn duyệt một trải nghiệm mới thì địa điểm phải `verified` trước. Nới luật này là đổi quy trình duyệt, cần chủ dự án quyết.

## Cấu trúc file

| File | Việc |
|---|---|
| `apps/api/migrations/versions/0036_stop_pricing.py` (mới) | Bốn cột mới |
| `apps/api/app/services/place_facts.py` (mới) | Giá, độ tin cậy, hạn của giờ cho một điểm |
| `apps/api/app/services/m5/taste.py` (mới) | Chấm theo gu, lý do, lưu ý, khung giờ gợi ý, nhịp đi |
| `apps/api/app/services/m5/{candidates,cost,simulator,solvers,scoring,ranking,optimizer,verifier,service}.py` | Dùng hai module trên |
| `apps/api/app/services/{planner_service,itinerary_collaboration_service}.py`, `app/api/routes/{planner,ai}.py` | Lịch có điểm ghé tự do |
| `apps/api/app/services/m3/*.py` | Hiểu gu, hỏi từng câu, chặn câu nói sai |
| `apps/api/scripts/import_official_places.py` (mới), `data/official/places.json` (mới) | Nguồn chính thức |
| `apps/api/scripts/check_taste_planner.py` (mới) | 12 yêu cầu nghiệm thu |
| `apps/web/src/components/trip/tripRequest.ts`, `stopFacts.ts` (mới, có test) | Dựng yêu cầu; câu chữ giá và nhãn |
| `apps/web/src/components/planner/TastePicker.tsx` (mới) | Phần chọn gu |

---

### Task 1: Giá, độ tin cậy và hạn dữ liệu của một điểm

**Files:**
- Create: `apps/api/migrations/versions/0036_stop_pricing.py`, `apps/api/app/services/place_facts.py`, `apps/api/tests/test_place_facts.py`
- Modify: `apps/api/app/models/entities.py`, `apps/api/app/services/m5/cost.py`, `apps/api/tests/test_database_foundation.py:181`

**Interfaces — Produces:**

```python
CostBasis = Literal["listed", "free", "level", "unknown"]
PriceLevel = Literal["binh_dan", "vua", "thoai_mai"]
Trust = Literal["verified", "recheck", "community", "simulated"]
LEVEL_RESERVE_VND: dict[PriceLevel, int]  # 50_000, 150_000, 400_000

@dataclass(frozen=True)
class PlacePrice:
    basis: CostBasis
    per_person_vnd: int | None = None  # None khi unknown; số dự trù khi level
    level: PriceLevel | None = None

def place_price(poi: POI, insight: PlaceInsight | None, evidence: list[Evidence], now: datetime) -> PlacePrice
def place_trust(poi: POI, insight: PlaceInsight | None, evidence: list[Evidence], now: datetime) -> Trust
def hours_expired(poi: POI, evidence: list[Evidence], now: datetime) -> bool
```

`StopPricing` thêm `basis: CostBasis = "listed"`, `level: PriceLevel | None = None`. `CostEvaluation` thêm `basis`.

- [ ] **Step 1:** Commit thiết kế và kế hoạch này: `docs: add taste planner design and plan`. Chạy bộ kiểm đầy đủ, ghi số test đạt làm mốc.
- [ ] **Step 2: Viết test trượt**

```python
@pytest.mark.parametrize("ticket_info, basis", [
    ("Vào công viên miễn phí; sự kiện riêng có thể thu phí.", "free"),
    ("Tham quan không thu vé; dịch vụ phát sinh phí riêng.", "free"),
    ("Miễn phí cho trẻ em, người lớn 40.000đ", "unknown"),
    ("Vé 60.000 đồng/người", "unknown"),
    (None, "unknown"),
])
def test_ticket_text_is_free_only_when_it_names_no_price(ticket_info, basis):
    assert place_price(poi, None, [], NOW).basis == basis

def test_story_price_level_is_an_estimate():        # nhãn tien:vua
    assert place_price(poi, insight, [], NOW) == PlacePrice("level", 150_000, "vua")

def test_paid_experience_waiting_for_review_makes_the_price_unknown():  # ticket_info miễn phí + trải nghiệm 80.000đ pending
    assert place_price(poi, None, [], NOW).basis == "unknown"

def test_approved_ticket_price_lasts_as_long_as_its_source():
    # ticket_price_vnd=30_000, nguồn verified phủ "ticket_price_vnd", hết hạn NOW + 1 ngày
    assert place_price(poi, None, [ev], NOW) == PlacePrice("listed", 30_000)
    assert place_price(poi, None, [ev], NOW + timedelta(days=2)).basis == "unknown"

def test_trust_needs_a_current_source():
    # poi verified, nguồn phủ đủ REQUIRED_FIELDS["poi"]
    assert place_trust(poi, None, [ev], NOW) == "verified"
    assert place_trust(poi, None, [ev], LATER) == "recheck"
    assert place_trust(poi, insight, [ev], LATER) == "community"

def test_zero_budget_takes_only_free_stops():
    for pricing in (StopPricing(price_per_person_vnd=None, basis="unknown"), StopPricing(price_per_person_vnd=50_000, basis="level", level="binh_dan")):
        ev = compute_stop_cost(pricing, 2)
        assert check_budget_feasibility(0, ev, 0, allow_unknown_price=True) == (False, "ZERO_BUDGET_REQUIRES_FREE")
```

- [ ] **Step 3:** Chạy `pytest tests/test_place_facts.py -q`. Mong đợi: FAIL vì chưa có module.
- [ ] **Step 4: Migration 0036** (`down_revision = "0035_place_insights"`): `itinerary_stops.cost_basis` và `price_level` String(16) trống được; `pois.ticket_price_vnd` BigInteger trống được; `evidence.proposed_values` JSON trống được. Sửa đầu chuỗi mong đợi ở `test_database_foundation.py`.
- [ ] **Step 5: Cài đặt.** Thứ tự xét giá, dừng ở luật đầu tiên khớp:
  1. Nguồn đã duyệt, còn hạn, đúng `data_revision`, phủ `ticket_price_vnd`: 0 là `free`, còn lại là `listed`.
  2. Có trải nghiệm `price_vnd > 0` không ở trạng thái `hidden` hay `rejected`: `unknown`.
  3. `ticket_info` có "miễn phí", "không thu vé", "free entry" hoặc "free admission", và không chứa số tiền: `free`.
  4. Nhãn `tien:*` mức `ke`: `level`. Có nhiều nhãn thì lấy mức cao nhất.
  5. `unknown`.

  `hours_expired` đúng khi từng có nguồn đã duyệt phủ `opening_hours` mà không nguồn nào còn hạn. Lời kể chỉ tính khi `active`.
- [ ] **Step 6:** Chạy `pytest tests/test_place_facts.py tests/test_database_foundation.py tests/test_frame_schema.py tests/test_m5_page7_fixture.py -q`. Mong đợi: PASS.
- [ ] **Step 7:** Commit `feat(planner): tell known, estimated and unknown prices apart`.

### Task 2: Mở lịch và danh mục cho điểm có người kể

**Files:**
- Modify: `apps/api/app/services/place_insights.py`, `app/repositories/experience_repository.py`, `app/services/replanning_service.py:142`, `app/services/m5/candidates.py`, `app/services/m5/simulator.py`, `app/schemas/m5_planner.py`, `app/schemas/common.py`, `app/api/routes/catalog.py`
- Test: `apps/api/tests/test_place_insights.py`, `test_m5_api_and_holds.py`, `test_real_data_mode.py`

**Interfaces:**
- Consumes: `place_price`, `place_trust`, `hours_expired`.
- Produces: `schedulable_statuses()` gồm `community`; `bookable_statuses() -> list[str]` cho trải nghiệm (`verified`, thêm `simulated` ngoài chế độ dữ liệu thật). `M5Stop` thêm `cost_basis`, `price_level`, `trust`, `people_count: int | None`, `hours_known: bool`; `cost_vnd: int | None`. `M5PlanCandidate` thêm `cost_estimated: bool`, `unknown_price_count: int`. `CandidateNode` thêm `trust`, `people_count`. API địa điểm thêm `trust`.

- [ ] **Step 1: Viết test trượt.** Đổi `test_community_place_stays_out_of_top5_and_chat` thành:

```python
def test_community_place_reaches_top5_and_chat(db_session, community_poi):
    assert _found(db_session, community_poi) == (True, True, True, True)
```

  Trong `STATUS_RULES` đổi `community` thành `(True, True)`. Bỏ dòng `community` khỏi `test_save_plan_rejects_a_place_hidden_after_the_preview`. Thay `test_experience_on_community_place_is_not_bookable` bằng:

```python
def test_verified_experience_on_community_place_is_bookable(client, community_experience, evidence_for, monkeypatch):
    monkeypatch.setattr(settings, "real_data_only", True)
    evidence_for(community_experience)            # nguồn đã duyệt, còn hạn, đủ trường
    assert client.get(f"/api/experiences/{community_experience.id}").status_code == 200

def test_community_status_never_makes_an_experience_bookable(db_session, community_experience):
    community_experience.verification_status = "community"; db_session.commit()
    assert ExperienceRepository(db_session).get_experience(community_experience.id) is None

def test_free_visit_node_carries_its_price_basis_and_trust(db_session, community_poi):
    node = next(n for n in generate_m5_candidates(db_session, m5_request(near=community_poi))[0] if n.poi_id == community_poi.id)
    assert (node.pricing.basis, node.trust, node.people_count) == ("unknown", "community", 2)

def test_require_verified_leaves_community_places_out(db_session, community_poi):
    request = m5_request(near=community_poi).model_copy(update={"require_verified": True})
    assert community_poi.id not in {n.poi_id for n in generate_m5_candidates(db_session, request)[0]}
def test_place_with_an_expired_source_stays_listed_but_not_as_verified(client, db_session, verified_poi, monkeypatch):
    # chế độ dữ liệu thật, nguồn đủ trường nhưng hết hạn
    assert client.get(f"/api/pois/{verified_poi.id}?scope=citywide").json()["trust"] == "recheck"
```

- [ ] **Step 2:** Chạy `pytest tests/test_place_insights.py tests/test_m5_api_and_holds.py tests/test_real_data_mode.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.**
  - Mọi chỗ lọc `Experience.verification_status` dùng `bookable_statuses()`; chỗ lọc `POI` dùng `schedulable_statuses()`. `_is_public` đòi trải nghiệm đã duyệt, còn địa điểm thì `community` hoặc đã duyệt.
  - `_is_listable`: điểm `verified` chưa từng có nguồn vẫn ẩn ở chế độ dữ liệu thật như cũ. Điểm có nguồn đã hết hạn, hoặc có lời kể, thì vẫn hiện.
  - `candidates.py`: nạp `PlaceInsight` một lần cho mọi điểm. Nhánh `FREE_VISIT` lấy giá từ `place_price`, bỏ đoạn đoán từ `ticket_info`, không loại điểm vì chưa rõ giá. `hours_expired` thì coi như chưa biết giờ. Ca đặt chỗ luôn là `listed`, vì đó là số tiền lúc đặt.
  - API địa điểm trả giờ trống khi `hours_expired`.
- [ ] **Step 4:** Chạy lại lệnh ở Step 2 và `pytest tests/test_routing.py tests/test_m2_11_to_15_corridor_time.py -q`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(planner): let plans use places visitors told us about`.

### Task 3: Khung giờ gợi ý và khoảng cách bữa ăn

**Files:**
- Create: `apps/api/app/services/m5/taste.py`, `apps/api/tests/test_m5_taste.py`
- Modify: `app/services/m5/candidates.py`, `simulator.py`, `solvers.py`

**Interfaces — Produces:** `suggested_windows(roles: list[str], labels: dict[str, str]) -> list[tuple[float, float]]` (giờ trong ngày, đã gộp); `CandidateNode.is_main_meal: bool = False`; `simulate_step(..., last_meal_end_at: datetime | None = None)`; `StepTransition.last_meal_end_at`; `_BeamState.last_meal_end_at`.

| Vai trò | Giờ | Vai trò | Giờ |
|---|---|---|---|
| `an_sang` | 6–10 | `cong_vien` | 6–20 |
| `an_trua` | 10:30–14 | `tam_linh` | 7–17 |
| `an_toi` | 17–21:30 | `the_thao` | 6–21 |
| `an_vat` | 14–21 | `mua_sam`, `cho` | 9–20 |
| `ca_phe` | 7–22 | `bao_tang`, `trien_lam`, `tham_quan` | 8–17 |
| `nhau` | 16–23:30 | `vui_choi`, `rap_phim`, `thu_gian` | 9–21 |
| `bar`, `nhac` | 18–24 | `karaoke` | 14–24 |

Nhãn `khung` mức `ke` mở thêm khung, vì đã có người đi lúc đó: sáng 7–11, chiều 13–17, tối 18–21:30, đêm 21–24. Không có vai trò lẫn nhãn: 8–21.

- [ ] **Step 1: Viết test trượt**

```python
def test_suggested_windows():
    assert suggested_windows(["an_trua", "an_toi"], {}) == [(10.5, 14), (17, 21.5)]
    assert suggested_windows(["bar"], {"khung:chieu": "suy"}) == [(18, 24)]      # nhãn suy không mở thêm
    assert suggested_windows([], {}) == [(8, 21)]

def test_suggested_hours_never_look_like_opening_hours(db_session, community_poi):
    node = ...  # điểm không có giờ
    assert node.opening_intervals and node.hours_known is False
    # phương án chứa điểm này: stop.hours_known is False

def test_known_hours_stay_hard():                # giờ mở 9–11, chuyến 13–18: không phương án nào chứa điểm

def test_main_meals_are_three_hours_apart():
    # hai điểm bữa chính sát nhau, chuyến 11:00–15:00: mọi phương án có tối đa 1 bữa chính
    # chuyến 11:00–21:00: khoảng từ lúc rời bữa trước đến lúc bắt đầu bữa sau >= 3 giờ
```

- [ ] **Step 2:** Chạy `pytest tests/test_m5_taste.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.** `simulate_step` trả `MEAL_TOO_SOON` khi vi phạm. Bữa chính là điểm có vai trò `an_sang`, `an_trua` hoặc `an_toi`, hay điểm nhóm ăn uống không có lời kể. Cả ba bộ giải và `simulate_sequence` truyền `last_meal_end_at`. Điểm bắt buộc vi phạm thì báo mã lý do, không tự bỏ. `optimize_top5_from_db` bật `allow_unknown_price=True` và `allow_unknown_hours=True`.
- [ ] **Step 4:** Chạy `pytest tests/test_m5_taste.py tests/test_m5_page7_fixture.py -q`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(planner): suggest visiting hours when opening hours are unknown`.

### Task 4: Chấm điểm theo gu, kèm lý do

**Files:**
- Modify: `apps/api/app/schemas/m5_planner.py`, `app/services/m5/taste.py`, `candidates.py`, `scoring.py`, `simulator.py`, `optimizer.py`
- Test: `apps/api/tests/test_m5_taste.py`

**Interfaces — Produces:**

```python
class TripTaste(BaseModel):                 # StructuredTripRequest.taste: TripTaste | None = None
    companions: str | None = None           # mã nhóm ai, vd "cap_doi"
    likes: list[str] = []                   # mã nhóm gu, thêm "handicraft", "relaxation"
    identity: str | None = None             # lan_dau | moi_toi | o_lau
    vibe: list[str] = []                    # yen_tinh | dong_vui
    avoid: list[str] = []                   # mã nhóm ngai
    vegetarian: bool = False
    pace: Literal["thong_tha", "vua", "day"] = "vua"
    def is_set(self) -> bool                # có trường nào ngoài pace

class LocalText(BaseModel): code: str; vi: str; en: str
class StopReason(LocalText): source: Literal["ke", "suy", "catalog"]

def taste_fits(poi: POI, insight: PlaceInsight | None, taste: TripTaste, quality: float) -> dict[str, float]
def taste_reasons(poi: POI, insight: PlaceInsight | None, taste: TripTaste) -> tuple[list[StopReason], StopReason | None]
```

`M5Stop` thêm `taste_reasons: list[StopReason]` (tối đa 2), `taste_caution: StopReason | None`, `diet_note: str | None`. `M5Top5Response` thêm `notices: list[LocalText]`. Mã lạ trong `TripTaste` bị từ chối bằng 422, đối chiếu với `LABELS`.

Cách chấm: độ hợp gốc với mỗi sở thích là 0,9 khi nhãn `gu` là `ke`, 0,7 khi `suy`, còn không thì theo loại địa điểm như hiện nay. Mỗi trường khác (đi với ai, bạn là, không khí) có nhãn trùng cộng 0,1 (`ke`) hoặc 0,05 (`suy`); "lần đầu tới" gặp `is_landmark` cộng 0,1; mỗi nhãn muốn tránh trừ 0,2 (`ke`) hoặc 0,1 (`suy`). Kẹp trong 0 đến 1. Không chọn sở thích thì dùng khóa `general`.

- [ ] **Step 1: Viết test trượt**

```python
def test_told_label_beats_inferred_and_missing_label_is_neutral():
    assert fit(ke) > fit(suy)
    assert fit(khong_co_nhan_cap_doi, companions="cap_doi") == fit(khong_co_nhan_cap_doi)
def test_avoided_label_lowers_the_fit_and_becomes_the_caution():   # điểm có ngai:on ke
    assert fit(noisy, avoid=["on"]) < fit(noisy)
    assert taste_reasons(noisy_poi, noisy, TripTaste(avoid=["on"]))[1].code == "ngai:on"
def test_reasons_come_from_real_labels():
    # nhãn ai:cap_doi ke, kk:yen_tinh ke, gu:ca_phe suy; gu cặp đôi, yên tĩnh, cà phê
    assert [r.vi for r in reasons] == ["Người kể hay đi cặp đôi", "Người kể thấy không gian yên tĩnh"]
def test_inferred_reason_is_not_worded_as_a_visitor_claim():
    assert not any("kể" in r.vi or "visitors" in r.en.lower() for r in reasons if r.source != "ke")
def test_vegetarian_is_hard_for_meals():
    # hai quán ăn, một quán có an:chay; chỉ quán đó vào lịch, diet_note == DIET_NOTE
def test_too_few_vegetarian_places_is_said_out_loud():
    assert "NOT_ENOUGH_VEGETARIAN" in {n.code for n in response.notices}
def test_no_taste_keeps_the_old_formula():
    # taste=None và TripTaste() cho cùng độ hợp như trước, formula_version == "m5-utility-v1"
    # TripTaste(likes=["ca_phe"]) cho "m5-utility-v2"
def test_unknown_taste_code_is_rejected(client):
    assert client.post("/api/itineraries/top5", json=body | {"taste": {"likes": ["khong_co"]}}).status_code == 422
```

- [ ] **Step 2:** Chạy `pytest tests/test_m5_taste.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.** `normalized_intent_weights()` trả trọng số đều theo `taste.likes` khi có. Mã `gu` quy về nhóm loại địa điểm bằng một bảng: `an_uong` food; `ca_phe` coffee; `nhau`, `bar_nhac`, `vui_choi`, `the_thao` entertainment; `lich_su`, `nghe_thuat`, `tam_linh` culture; `thien_nhien` nature; `chup_anh` sightseeing; `mua_sam` shopping. `_canonical_group` nhận thêm các mã loại `an-uong`, `giai-tri`, `tham-quan`. Báo thiếu quán chay khi khung giờ chuyến đi phủ một bữa chính mà ứng viên có `an:chay` ít hơn 2.
- [ ] **Step 4:** Chạy `pytest tests/test_m5_taste.py tests/test_m5_page7_fixture.py tests/test_api_contract.py -q`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(planner): rank places by taste and say why`.

### Task 5: Chia ứng viên, nhịp đi, thời gian đi

**Files:**
- Modify: `apps/api/app/services/m5/taste.py`, `candidates.py`, `optimizer.py`, `verifier.py`, `ranking.py`, `service.py:729-790`
- Test: `apps/api/tests/test_m5_taste.py`

**Interfaces — Produces:**

```python
def pick_by_taste(nodes: list[CandidateNode], keys: list[str], limit: int) -> list[CandidateNode]
def pace_stops(pace: str, hours: float, must_count: int) -> tuple[int, int]     # (ít nhất, nhiều nhất)
def build_estimated_matrix(request: StructuredTripRequest, candidates: list[CandidateNode]) -> DictTravelMatrix
MAX_ROUTE_CALLS = 30; ROUTE_BUDGET_SEC = 3.0    # verifier.py
```

- [ ] **Step 1: Viết test trượt**

```python
def test_one_taste_cannot_take_every_seat():
    # 30 điểm cà phê, 5 điểm lịch sử, giới hạn 24: cả 5 điểm lịch sử đều có mặt
@pytest.mark.parametrize("pace, hours, expected", [("thong_tha", 5, 1), ("vua", 5, 2), ("day", 5, 3), ("day", 14, 6), ("vua", 1, 1)])
def test_pace_sets_the_minimum(pace, hours, expected):
    assert pace_stops(pace, hours, 0)[0] == expected
def test_pace_never_drops_required_places():
    assert pace_stops("thong_tha", 5, 4)[1] >= 4
def test_pace_relaxes_and_says_so():               # chỉ có 1 điểm đi được
    assert response.plans and "FEWER_STOPS_THAN_PACE" in codes(response.notices)
def test_comparing_candidates_makes_no_routing_call(monkeypatch):
    # 24 ứng viên, đếm resolve_detailed_route: 0 khi verify_final_routes=False, <= 30 khi True
def test_routing_failure_still_returns_plans(monkeypatch):
    # resolve_detailed_route ném lỗi từ lượt thứ 3
    assert response.plans and not any(p.route_verified for p in response.plans)
    assert "TRAVEL_TIME_ESTIMATED" in codes(response.notices)
def test_plan_with_an_unknown_price_is_never_called_cheapest():
    assert not any("Tiết kiệm" in s for p in plans if p.unknown_price_count for s in p.strengths)
```

- [ ] **Step 2:** Chạy `pytest tests/test_m5_taste.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.**
  - `pick_by_taste`: mỗi sở thích lấy lần lượt một điểm hợp nhất chưa chọn, đến khi đủ chỗ. Điểm bắt buộc không tính vào giới hạn.
  - `pace_stops`: ít nhất là phần nguyên của số giờ chia 3, 2 hoặc 1,5, kẹp 1 đến 6; nhiều nhất là số đó cộng 1, không quá 6, và không dưới số điểm bắt buộc. Có `taste` thì ghi đè `min_stops`, `max_stops`.
  - Chưa đủ 2 phương án thì giảm mức tối thiểu từng điểm một, giữ kết quả nhiều phương án nhất. Tất cả các lần chạy dùng chung `time_budget_ms`.
  - `build_estimated_matrix` dùng `MockRoutingProvider` đang có (đường chim bay × 1,3), đánh dấu `is_estimated`. Xoá `build_m2_matrix_lookup`.
  - Bộ kiểm đường nhớ kết quả theo cặp điểm, dùng chung giữa các phương án. Gặp lỗi, quá 30 lượt hoặc quá 3 giây thì các chặng còn lại dùng ước lượng. Kết quả "không có đường" thật vẫn loại phương án.
  - Tính lại điểm mạnh và đánh đổi sau khi kiểm đường, cho cả phương án bù. "Tiết kiệm nhất" chỉ so giữa các phương án rõ giá.
  - `evaluate_departure_grid` đặt `verify_final_routes=False`.
- [ ] **Step 4:** Chạy `pytest tests/test_m5_taste.py tests/test_m5_page7_fixture.py tests/test_m5_api_and_holds.py -q`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(planner): balance tastes, honour the pace and estimate travel locally`.

### Task 6: Lưu, mở lại và chia sẻ lịch có điểm ghé tự do

**Files:**
- Modify: `apps/api/app/services/m5/service.py:97-475`, `app/services/planner_service.py:726-900`, `app/schemas/planner.py`, `app/services/place_facts.py`
- Test: `apps/api/tests/test_free_visit_itinerary.py` (mới)

**Interfaces — Produces:** `stop_cost(stop: ItineraryStop) -> tuple[CostBasis, int | None]` trong `place_facts.py`: đọc `cost_basis`; dòng cũ để trống thì có ca là `listed`, không ca là `unknown`; `unknown` trả `None`. `ItineraryStopRead`: `experience_id`, `slot_id`, `cost_vnd` trống được; thêm `stop_kind`, `cost_basis`, `price_level`, `trust`, `people_count`, `hours_known`, `taste_reasons`. Lịch trả thêm `cost_estimated`, `unknown_price_count`. `RouteLeg` thêm `from_stop_id`, `to_stop_id` (trống ở điểm xuất phát). `constraints` lưu `trip_request` là toàn bộ yêu cầu, gồm gu.

- [ ] **Step 1: Viết test trượt** (fixture `free_plan`: phương án 3 điểm ghé tự do, giá lần lượt `free`, `level`, `unknown`, nhóm 2 người)

```python
def test_free_visit_itinerary_can_be_saved_and_reopened(client, free_plan, headers):
    trip = client.get(f"/api/itineraries/{saved_id}", headers=headers).json()
    assert [s["cost_basis"] for s in trip["stops"]] == ["free", "level", "unknown"]
    assert [s["cost_vnd"] for s in trip["stops"]] == [0, 300_000, None]
    assert (trip["estimated_cost_vnd"], trip["cost_estimated"], trip["unknown_price_count"]) == (300_000, True, 1)
    assert all(s["experience_id"] is None and s["name"] for s in trip["stops"])
def test_server_ignores_prices_sent_by_the_browser(client, free_plan, headers):
    # sửa cost_vnd, cost_basis và total_cost_vnd trước khi gửi: kết quả đọc lại như trên
def test_shared_link_opens_with_free_visits(client): ...              # 200, đủ 3 điểm
def test_saved_trip_survives_a_place_hidden_later(client, db_session): ...  # ẩn một điểm: mở lại và chia sẻ vẫn 200
def test_old_rows_without_a_basis():
    assert stop_cost(slot_stop)[0] == "listed" and stop_cost(old_free_stop) == ("unknown", None)
```

- [ ] **Step 2:** Chạy `pytest tests/test_free_visit_itinerary.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.** Khi lưu, máy chủ gọi `place_price` cho từng điểm ghé tự do và tự cộng tổng. Cột `cost_vnd` vẫn NOT NULL, ghi 0 khi `unknown`; mọi nơi đọc đi qua `stop_cost`. `_stop_dict` nhận thêm trường hợp không có trải nghiệm và ca: tên từ điểm, giờ từ `start_at` và `end_at` của điểm dừng. Ảnh chụp phiên bản ghi thêm tên, `cost_basis`, lý do. `get_itinerary` đọc phương tiện và sở thích từ `trip_request` khi có.
- [ ] **Step 4:** Chạy `pytest tests/test_free_visit_itinerary.py tests/test_m5_api_and_holds.py tests/test_planner.py -q`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(planner): save and reopen trips made of free visits`.

### Task 7: Xếp lại, cộng tác, so sánh và các chỗ đọc khác

**Files:**
- Modify: `apps/api/app/services/m5/service.py:477-727`, `app/services/itinerary_collaboration_service.py`, `app/api/routes/planner.py` (`/me/itineraries/history`, so sánh, `/versions`), `app/api/routes/ai.py:425-560`
- Test: `apps/api/tests/test_free_visit_itinerary.py`

**Interfaces:** Đề xuất cộng tác nhận mỗi điểm là `{"stop_id": ...}` cho điểm ghé tự do đang có trong lịch, hoặc `{"experience_id", "slot_id"}` như cũ. Người góp ý đổi thứ tự hoặc bỏ điểm ghé tự do; thêm điểm mới vẫn qua ca có sẵn.

- [ ] **Step 1: Viết test trượt**

```python
def test_replan_keeps_taste_and_price_basis(client, saved_free_trip):
    # apply_changes=True, trễ 30 phút: yêu cầu dựng lại có taste ban đầu, điểm mới có cost_basis
def test_history_lists_free_visits(client, saved_free_trip):
    assert history[0]["stop_count"] == 3        # đang nối trong với Experience nên mất hết
def test_collaborator_can_reorder_free_visits(client, saved_free_trip): ...   # gửi, duyệt, đọc lại đúng thứ tự
@pytest.mark.parametrize("path", [...])         # so sánh, versions, weather-advisory, tóm tắt AI, label-feedback
def test_other_readers_accept_free_visits(client, saved_free_trip, path):
    assert response.status_code == 200
```

  Tên trường và đường dẫn chính xác lấy từ route đang có.
- [ ] **Step 2:** Chạy `pytest tests/test_free_visit_itinerary.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.** `grep -rn "stop\.experience\b\|\.experience\.name" app/` và sửa mọi chỗ đọc thẳng. Tên hiển thị là trải nghiệm nếu có, không thì tên địa điểm. Số tiền đã chi khi xếp lại dùng `stop_cost`, bỏ qua điểm chưa rõ giá. Gợi ý khi trời mưa coi điểm nhóm `nature` là ngoài trời.
- [ ] **Step 4:** Chạy `pytest tests/test_free_visit_itinerary.py tests/test_ai_workflows.py tests/test_planner.py tests/test_web_client_features.py -q`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(planner): replan, share edits and compare trips with free visits`.

### Task 8: Web hiện đúng lịch đã lưu

**Files:**
- Create: `apps/web/src/components/trip/stopFacts.ts`, `stopFacts.test.ts`
- Modify: `apps/web/src/types/index.ts`, `pages/ItineraryPage.tsx`, `SharedItineraryPage.tsx`, `ComparePage.tsx`, `CollaborativeItineraryPage.tsx`, `ProfilePage.tsx`, `TripHistoryPage.tsx`, `components/CollaborationPanel.tsx`

**Interfaces — Produces:** hàm thuần, không import React:

```ts
type StopFacts = { cost_basis: 'listed' | 'free' | 'level' | 'unknown'; price_level?: string | null; cost_vnd: number | null; trust: 'verified' | 'recheck' | 'community' | 'simulated'; people_count?: number | null }
export function priceText(stop: StopFacts, groupSize: number, locale: 'vi' | 'en'): string
export function trustText(stop: StopFacts, locale: 'vi' | 'en'): string
export function totalText(total: { vnd: number; estimated: boolean; unknown: number }, locale: 'vi' | 'en'): string
```

- [ ] **Step 1: Viết test trượt**

```ts
assert.equal(priceText({ ...s, cost_basis: 'level', price_level: 'vua', cost_vnd: 300000 }, 2, 'vi'), 'Vừa phải, khoảng 60 đến 300 nghìn/người')
assert.equal(priceText({ ...s, cost_basis: 'listed', cost_vnd: 160000 }, 2, 'vi'), '80.000đ/người')
assert.equal(priceText({ ...s, cost_basis: 'unknown', cost_vnd: null }, 2, 'vi'), 'Chưa rõ giá')
assert.equal(trustText({ ...s, trust: 'community', people_count: 11 }, 'vi'), 'Có 11 người kể')
assert.equal(totalText({ vnd: 600000, estimated: true, unknown: 1 }, 'vi'), 'ước tính 600.000đ cả nhóm, chưa gồm 1 điểm chưa rõ giá')
for (const basis of ['listed', 'free', 'level', 'unknown']) assert.ok(priceText({ ...s, cost_basis: basis }, 2, 'en'))
```

- [ ] **Step 2:** Chạy `npm test` trong `apps/web`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt** hàm, rồi thay mọi chỗ in giá điểm dừng và tổng tiền ở các trang trên. Khóa React, chặng đường, so sánh phiên bản và kéo thả dùng `stop.id` thay cho `experience_id`. Nút đổi ca và đánh giá trải nghiệm chỉ hiện khi có `slot_id`. Chưa rõ giờ thì ghi "Chưa rõ giờ mở cửa, nên gọi trước".
- [ ] **Step 4:** Chạy `npm run lint && npm test && npm run build`. Mong đợi: PASS.
- [ ] **Step 5:** Mở một lịch toàn điểm ghé tự do trên bản chạy ở máy: xem, chia sẻ, cộng tác, so sánh, theo danh sách kiểm giao diện ở Global Constraints.
- [ ] **Step 6:** Commit `feat(web): show free visits and honest prices in saved trips`.

### Task 9: Trang lập lịch

**Files:**
- Create: `apps/web/src/components/planner/TastePicker.tsx`, `apps/web/src/components/trip/tripRequest.ts`, `tripRequest.test.ts`
- Modify: `apps/web/src/journey.tsx`, `pages/PlannerPage.tsx`, `components/m5/M5Top5ComparisonPanel.tsx`, `api/m3m5.ts`, `i18n.ts`

**Interfaces:**
- Consumes: `priceText`, `trustText`, `totalText` (Task 8); `insightGroups`, `labelName`.
- Produces: `TripDraft.taste: TripTaste` (cùng tên trường với API); `emptyTaste: TripTaste`; `readTaste(value: unknown): TripTaste`; `buildTripRequest(draft: TripDraft, origin: Point | null, destination: Point | null): StructuredTripRequest`; `usesTop5(ctx: { days: number; editing: boolean; fromChat: boolean }): boolean`.

- [ ] **Step 1: Viết test trượt**

```ts
assert.deepEqual(readTaste(undefined), emptyTaste)                       // nháp lưu từ trước
assert.deepEqual(readTaste({ likes: 'x', pace: 'zzz' }), emptyTaste)
assert.equal(usesTop5({ days: 1, editing: false, fromChat: false }), true)
assert.equal(usesTop5({ days: 2, editing: false, fromChat: false }), false)
assert.equal(usesTop5({ days: 1, editing: true, fromChat: false }), false)
const body = buildTripRequest(draft, null, null)
assert.deepEqual(body.origin, { latitude: 10.7769, longitude: 106.7009, label: 'Trung tâm Quận 1' })
assert.equal(body.buffer_min, 5)
assert.deepEqual(body.taste, draft.taste)
assert.ok(!('max_stops' in body) && !('intent_weights' in body))          // máy chủ quyết
```

  Đối chiếu tọa độ trung tâm với `DEFAULT_CENTER` ở `app/services/m3/orchestrator.py` và dùng đúng số đó.
- [ ] **Step 2:** Chạy `npm test`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt** theo hình mẫu ở mục 6 của thiết kế.
  - `TastePicker` dùng nút bật tắt có `aria-pressed`, nhóm bằng `fieldset`. "Đi với ai" và "Thích gì" hiện sẵn; nhịp đi, không khí, muốn tránh, món chay, bạn là nằm trong `<details>`.
  - `usesTop5` đúng thì nút chính "Gợi ý lịch cho tôi" gọi Top 5 và hiện bảng phương án ngay dưới biểu mẫu. Bỏ khối "Năm lịch trình khác nhau". Các trường hợp khác giữ bộ xếp lịch cũ và phần chọn sở thích cũ.
  - Không chọn điểm xuất phát thì ghi "Xuất phát từ trung tâm Quận 1".
  - Danh sách điểm muốn ghé gọi `getPOIs('citywide')` và gồm điểm có người kể. Bộ xếp lịch cũ vẫn chỉ nhận điểm nó xếp được, giữ thông báo `lockUnusable`.
  - Bảng phương án: tổng tiền, mỗi điểm có giá, nhãn, "Hợp vì", "Lưu ý", ghi chú giờ và món chay; `notices` ở đầu bảng. `confidenceText` đổi thành số điểm theo từng nhãn, ví dụ "1 đã xác minh, 3 có người kể". Không có phương án thì hiện lý do và gợi ý nới điều kiện.
- [ ] **Step 4:** Chạy `npm run lint && npm test && node scripts/test-ui-foundation.mjs && npm run build`. Mong đợi: PASS.
- [ ] **Step 5:** Kiểm trên trình duyệt: chọn gu, gợi ý, lưu, mở lại; tải lại trang vẫn nhớ gu; sửa lịch cũ và chuyến 2 ngày vẫn vào bộ cũ. Đủ danh sách kiểm giao diện.
- [ ] **Step 6:** Commit `feat(web): plan a day by taste`.

### Task 10: Chat hiểu gu và dùng chung bộ Top 5

**Files:**
- Modify: `apps/api/app/services/m3/vn_nlu.py`, `clarifier.py`, `orchestrator.py`, `retrieval.py`, `grounding.py`, `app/schemas/m3_chat.py`, `app/services/chat_response_service.py:213-300`
- Test: `apps/api/tests/test_m3_taste.py` (mới), `test_m3_concierge.py`, `test_m3_m5_e2e.py`

**Interfaces:**
- Consumes: `TripTaste`, `taste_fits`, `taste_reasons`, `place_price`, `place_trust`.
- Produces: `ExtractedSlots.taste: TripTaste | None`; `M3ConciergeResponse.assumptions: list[LocalText]`; `POIEvidenceCard` thêm `cost_basis`, `price_level`, `trust`, `people_count`, `taste_reasons`, `taste_caution`, `diet_note`; `extract_vietnamese_slots` nhận thời điểm hiện tại để biết giờ nào đã qua.

- [ ] **Step 1: Viết test trượt** (đồng hồ cố định 26/12/2026, 15:00 giờ Việt Nam)

```python
@pytest.mark.parametrize("text", [
    "Tối nay đi cà phê với người yêu, ngại ồn",
    "toi nay di ca phe voi nguoi yeu, ngai on",
    "Coffee tonight with my girlfriend, avoid noisy places",
])
def test_one_sentence_becomes_a_request(text):
    assert (s.trip_date, s.start_time, s.end_time, s.group_size) == (date(2026, 12, 26), "18:00", "22:00", 2)
    assert (s.taste.companions, s.taste.likes, s.taste.avoid) == ("cap_doi", ["ca_phe"], ["on"])

def test_missing_budget_is_assumed_and_said():
    assert r.structured_request.budget_vnd == 600_000
    assert "300.000" in r.assumptions[0].vi and any(c.field == "budget_vnd" for c in r.clarification_chips)
def test_tonight_asked_late_at_night_asks_for_another_time():     # 22:30
    assert r.structured_request is None and r.clarification_question
def test_asks_one_thing_at_a_time():                              # thiếu cả ngày và giờ
    assert r.clarification_question.count("?") == 1
def test_running_is_not_vegetarian():
    assert vegetarian("chạy xe máy ra quận 1") is False and vegetarian("quán chay") is True
def test_older_people_do_not_mean_a_wheelchair():
    assert (s.taste.companions, bool(s.require_wheelchair)) == ("nguoi_lon", False)
def test_taste_survives_the_next_message():                       # lượt 2: "đổi sang 19h đến 23h"
    assert second.structured_request.taste == first.structured_request.taste
def test_chat_and_planner_give_the_same_plans(client):
    top5 = client.post("/api/itineraries/top5", json=chat["structured_request"]).json()
    assert signatures(top5["plans"]) == signatures(chat["plan_previews"])
def test_chat_sends_what_the_planner_sends():
    # structured_request có buffer_min 5, verify_final_routes True, max_stops mặc định, không intent_weights
def test_search_ranks_by_taste_with_reasons_and_no_zero_price():   # hai quán cà phê, một quán có kk:yen_tinh
    assert cards[0].name == "Quán yên tĩnh" and cards[0].taste_reasons
    assert all(c.price_vnd is None for c in cards if c.cost_basis == "unknown")
def test_false_verified_claim_is_blocked():
    report = verify_response_grounding(reply_text="Các quán này đã xác minh.", poi_cards=[community_card], ...)
    assert "FALSE_VERIFIED_CLAIM" in report.unsupported_claims
    # "chưa xác minh" không bị chặn; câu trả lời gửi đi không còn chữ "đã xác minh"
```

  `vegetarian(text)` là hàm phụ trong test: đọc `slots.taste.vegetarian`, không có `taste` thì là `False`.
- [ ] **Step 2:** Chạy `pytest tests/test_m3_taste.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.**
  - Buổi trong ngày: sáng 08:00–11:30, trưa 11:00–14:00, chiều 13:30–17:30, tối 18:00–22:00, khuya 21:00–23:59. Buổi đã bắt đầu thì lấy từ bây giờ, làm tròn lên 15 phút. Còn dưới 90 phút thì hỏi lại.
  - Từ khóa gu là một bảng trong `vn_nlu.py`, có Việt không dấu và Anh, khớp theo từ. "Chay" chỉ tính khi đi cùng "ăn", "món", "quán", "đồ", "cơm", hoặc là "vegetarian", "vegan".
  - Hỏi theo thứ tự ngày, giờ, số người, mỗi lượt một câu. Biết đi một mình hoặc cặp đôi thì không hỏi số người.
  - `_slots_to_structured_request` không đặt riêng `max_stops`, `verify_final_routes` hay sở thích mặc định.
  - `retrieval.py`: giá lấy từ `place_price`. Có gu thì cộng độ hợp vào điểm xếp hạng.
  - Bỏ chữ "catalog xác minh", "nguồn xác minh", "dữ liệu đã xác minh" ở mọi câu mẫu. Kiểm câu trả lời thấy `FALSE_VERIFIED_CLAIM` thì thay bằng câu mẫu dựng từ kết quả.
  - `_catalog_context` nhận điểm `community`, và câu trả lời dự phòng nói đúng nhãn từng điểm.
- [ ] **Step 4:** Chạy `pytest tests/test_m3_taste.py tests/test_m3_concierge.py tests/test_m3_security.py tests/test_m3_m5_e2e.py tests/trip -q`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(chat): understand taste and share the planner's engine`.

### Task 11: Chat trên web và hai nút ở trang địa điểm

**Files:**
- Modify: `apps/web/src/components/m3/M3ConciergeDrawer.tsx`, `pages/TripChatPage.tsx:416-455`, `pages/PlaceDetailPage.tsx`, `pages/PlacesPage.tsx`, `types/index.ts`, `i18n.ts`

**Interfaces:** `/chat?ask=<câu hỏi>` mở chat gợi ý với câu hỏi điền sẵn, chưa gửi. `M3ConciergeDrawer` thêm `initialInput?: string`. `/chat?prompt=` và `?q=` giữ nguyên.

- [ ] **Step 1: Cài đặt.** Bỏ điều kiện `!isCommunity` và dòng chú thích phía trên ở `PlaceDetailPage`; "Hỏi AI" trỏ tới `?ask=`. Huy hiệu và dòng trạng thái dữ liệu dùng `place.trust` qua `trustText`. Thẻ quán trong chat dùng `priceText`, `trustText`, lý do và lưu ý. Hiện `assumptions` cạnh nút sửa ngân sách. Câu gợi ý tiếng Anh "Find verified cafes…" đổi thành "Find quiet cafes…".
- [ ] **Step 2:** Chạy `npm run lint && npm test && node scripts/test-ui-foundation.mjs && npm run build`. Mong đợi: PASS.
- [ ] **Step 3:** Kiểm trên trình duyệt: từ một điểm có người kể bấm từng nút, tới trang lập lịch với điểm đã chọn, tới chat với câu hỏi về điểm đó và nhận được câu trả lời. Gửi câu mẫu của thiết kế, sửa ngân sách, lưu lịch.
- [ ] **Step 4:** Commit `feat(web): open planning and chat for visitor-told places`.

### Task 12: Giá trong lịch nhiều ngày

**Files:**
- Modify: `apps/web/src/components/trip/stopFacts.ts`, `stopFacts.test.ts`, `PlacePopup.tsx:17`, `Timeline.tsx`, `tripPrint.ts`, `TripPrintView.tsx`, `GroupReviewPanel.tsx:49`

**Interfaces — Produces:** `referencePrice(vnd: number, kind: string, locale): string`.

- [ ] **Step 1: Viết test trượt**

```ts
assert.equal(referencePrice(0, 'tham-quan', 'vi'), 'Chưa rõ giá vé')
assert.equal(referencePrice(45000, 'an-uong', 'vi'), '45.000đ (giá tham khảo, chưa kiểm)')
```

  Dùng đúng mã `kind` tham quan đang có trong `api/trips.ts`.
- [ ] **Step 2:** `npm test`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt** và dùng ở màn hình, bản in, tổng tiền. Trong bảng, ghi chú "giá tham khảo, chưa kiểm" một lần ở đầu thay vì lặp mỗi dòng. Không đổi API.
- [ ] **Step 4:** `npm run lint && npm test && npm run build`. Mong đợi: PASS. Xem bản in bằng xem trước khi in.
- [ ] **Step 5:** Commit `fix(web): mark multi-day prices as unchecked`.

### Task 13: Đường nhập và duyệt nguồn chính thức

**Files:**
- Create: `apps/api/scripts/import_official_places.py`, `apps/api/tests/test_import_official_places.py`
- Modify: `apps/api/app/services/evidence_service.py`, `app/api/routes/admin.py:616-685`, `apps/portal/src/pages/admin/AdminContentPage.tsx`, `apps/portal/src/lib/types.ts`

**Interfaces — Produces:** `OPTIONAL_FIELDS = {"poi": {"ticket_price_vnd", "opening_hours"}}`; `apply_proposed_values(poi: POI, evidence: Evidence) -> None`; lệnh `python -m scripts.import_official_places <file> [--dry-run]`. Khuôn tệp:

```json
{"format": "official-places/1", "places": [{"key": "ten-ngan", "poi_id": null, "facts": {
  "name": {"value": "…", "source_url": "https://…", "viewed_on": "2026-12-26"},
  "ticket_price_vnd": {"value": 30000, "source_url": "https://…", "viewed_on": "2026-12-26"}}}]}
```

- [ ] **Step 1: Viết test trượt**

```python
def test_import_only_queues(db_session, official_file, community_poi):
    # sau khi nhập: điểm cũ không đổi gì, có Evidence pending với proposed_values, hạn = viewed_on + 90 ngày
def test_running_twice_adds_nothing(db_session, official_file):
    assert (count(Evidence), count(POI)) == after_first_run
def test_upgrade_keeps_the_same_place_and_its_story(client):
    # duyệt đủ nguồn rồi duyệt điểm: cùng id, verified, giá và địa chỉ mới, insight còn nguyên, số điểm không tăng
def test_values_apply_only_when_a_person_approves(client):
    assert price_before_approval is None and price_after_approval == 30_000
def test_two_places_with_the_same_name_are_reported_not_guessed(db_session):
    assert report.ambiguous == ["ten-ngan"] and count(Evidence) == 0
def test_rejecting_an_upgrade_keeps_the_visitor_story(client):
    # reject evidence: điểm vẫn community; reject cả điểm community: 409, trạng thái không đổi
def test_next_story_import_never_lowers_a_verified_place():   # chạy hai lần: gói sau có điểm đó, gói sau thiếu điểm đó
    assert (poi.verification_status, poi.catalog_status, poi.ticket_price_vnd) == ("verified", "published", 30_000)
@pytest.mark.parametrize("bad", ["http://…", "giá âm", "ngày xem ở tương lai", "trường lạ"])
def test_bad_file_is_refused_before_writing(bad):
    assert main([str(path_with(bad))]) != 0 and count(Evidence) == 0
```

- [ ] **Step 2:** Chạy `pytest tests/test_import_official_places.py -q`. Mong đợi: FAIL.
- [ ] **Step 3: Cài đặt.** Gộp các thông tin cùng URL và ngày xem thành một `Evidence`. Khớp điểm bằng `poi_id`, không có thì tên chuẩn hóa trùng và cách không quá 150 m, dùng lại hàm khớp của `import_insights.py`. Không khớp thì tạo điểm `pending`. Duyệt `Evidence` thì ghi giá trị vào điểm mà không tăng `data_revision`, để các nguồn khác của điểm còn hiệu lực; đổi tọa độ thì cập nhật `geom` và H3. Hàng chờ `pending` liệt kê thêm điểm chưa `verified` đã đủ trường bắt buộc. Trang quản trị hiện giá trị đề xuất cạnh giá trị đang dùng, kèm link nguồn và hạn.
- [ ] **Step 4:** Chạy `pytest tests/test_import_official_places.py tests/test_import_insights.py tests/test_place_import_staging.py tests/test_security_access_matrix.py -q` và `npm run lint && npm run build` trong `apps/portal`. Mong đợi: PASS.
- [ ] **Step 5:** Commit `feat(catalog): queue official facts for review`.

### Task 14: Lấy dữ liệu chính thức, xoá hai tệp Excel

**Files:**
- Create: `data/official/places.json`, `data/official/README.md`
- Delete: `data/raw/Sai_Gon_Places_v2.xlsx`, `outputs/sai-gon-places-20261004/Sai_Gon_Places_Enriched_2026-10-04.xlsx`
- Modify: `apps/api/scripts/import_place_candidates.py:391` (`--source` thành bắt buộc), `docs/place-import-staging.md`, `docs/baselines/M0-02-inventory.md`, `docs/baselines/M0-08-asset-manifest.md`, `data/README.md`, `data/raw/README.md`, `data/raw/Sai_Gon_Places.md`, và các file khác mà lệnh ở Step 4 tìm ra

- [ ] **Step 1:** Lấy danh sách 15 điểm và URL từ sheet `Verified_District1` và `Experiences_Verified`. Chỉ dùng làm danh sách trang cần mở, không chép giá hay giờ.
- [ ] **Step 2:** Mở từng trang chính thức. Ghi đúng điều trang nói và ngày xem. Trang không ghi, không mở được, hoặc hai trang chính thức nói khác nhau thì để trống và ghi vào README. Tọa độ được lấy từ OpenStreetMap, với URL của chính nó.
- [ ] **Step 3:** Chạy `python -m scripts.import_official_places ../../data/official/places.json --dry-run` từ `apps/api`. Mong đợi: không lỗi, in số điểm khớp, số điểm mới, số điểm mơ hồ. Mở lại ngẫu nhiên 5 thông tin để đối chiếu với trang.
- [ ] **Step 4:** Xoá hai tệp Excel, sửa tài liệu. `grep -rn "Sai_Gon_Places_v2\|Sai_Gon_Places_Enriched" --include='*.md' --include='*.py' --include='*.yml' . | grep -v docs/superpowers` không còn dòng nào.
- [ ] **Step 5:** Commit `feat(catalog): add official facts and drop the old spreadsheets`.
- [ ] **Step 6:** Nhập thật vào DB ở máy, rồi báo chủ dự án vào trang quản trị duyệt. **Người làm không tự duyệt.** Các bước sau không cần chờ việc này.

### Task 15: Nghiệm thu và tài liệu

**Files:**
- Create: `apps/api/scripts/check_taste_planner.py`
- Modify: `docs/product/M1-dia-diem.md`, `docs/data-model.md`, `docs/API_CONTRACT.md`, `docs/openapi.json`, `PAGE_INVENTORY.md`

- [ ] **Step 1: Viết lệnh kiểm.** Chỉ đọc DB (`SET TRANSACTION READ ONLY`), ngày là thứ Bảy kế tiếp, `verify_final_routes=False` trừ khi có `--real-routes`. In số phương án, thời gian và lý do; thoát mã 1 khi:
  - dưới 10 trên 12 yêu cầu có từ 2 phương án, hoặc yêu cầu không có lịch mà thiếu lý do;
  - "cặp đôi, yên tĩnh" và "nhóm bạn, đông vui" cùng giờ có phương án đầu giống nhau;
  - có điểm `unknown` mà giá khác trống, hoặc điểm `trust="verified"` mà không có nguồn còn hạn.

  12 yêu cầu: một mình, cặp đôi, nhóm bạn, gia đình có bé, cùng ba mẹ, người ở lâu, lần đầu tới, ăn chay, trời mưa, ăn khuya, ngân sách thấp, không chọn gu.
- [ ] **Step 2:** Dựng lại image API, `alembic upgrade head`, rồi `docker compose exec -e REAL_DATA_ONLY=true api python -m scripts.check_taste_planner`. Mong đợi: thoát mã 0. Trượt thì chỉnh trọng số ở Task 4 hoặc bảng giờ ở Task 3, không nới luật về giá và nhãn. Vẫn trượt thì báo số thật cho chủ dự án.
- [ ] **Step 3: Hỏi chủ dự án trước khi chạy**, vì có dùng dịch vụ chỉ đường thật: một lần `--real-routes` với yêu cầu "cặp đôi". Mong đợi: dưới 5 giây, không quá 30 lượt hỏi.
- [ ] **Step 4:** Trên trình duyệt, ở chế độ dữ liệu thật: lưu một lịch toàn điểm ghé tự do, mở lại, chia sẻ, xếp lại.
- [ ] **Step 5:** Cập nhật tài liệu: bảng tin cậy và "Việc tiếp theo" trong `M1-dia-diem.md`, bốn cột mới, các trường API mới. Chạy `graphify update .` và bộ kiểm đầy đủ, kèm `ruff check --select E,F,I,B` và `ruff format --check` trên `M0_PY_FILES` trong `.github/workflows/ci.yml`. Mong đợi: đạt hết, không ít test hơn mốc ở Task 1.
- [ ] **Step 6:** Commit `docs: describe the taste planner`. Báo kết quả từng mục nghiệm thu, rồi hỏi chủ dự án về việc đẩy nhánh.
