from datetime import datetime, timedelta, timezone

import pytest

from app.models.entities import POI, Evidence, Experience
from app.models.insight_entities import PlaceInsight
from app.services.evidence_service import REQUIRED_FIELDS
from app.services.m5.cost import StopPricing, check_budget_feasibility, compute_stop_cost
from app.services.place_facts import LEVEL_RESERVE_VND, PlacePrice, hours_expired, place_price, place_trust

NOW = datetime(2026, 7, 1, tzinfo=timezone.utc)
LATER = NOW + timedelta(days=30)


def _poi(**values) -> POI:
    return POI(**{"id": "p1", "data_revision": 1, "verification_status": "community", **values})


def _insight(*labels: str, active: bool = True, source: str = "ke") -> PlaceInsight:
    return PlaceInsight(poi_id="p1", labels={label: source for label in labels}, active=active)


def _evidence(*fields: str, **values) -> Evidence:
    return Evidence(**{
        "target_type": "poi", "target_id": "p1", "target_revision": 1, "verification_status": "verified",
        "fields_covered": list(fields), "observed_at": NOW - timedelta(days=1), "expires_at": NOW + timedelta(days=1),
        **values,
    })


@pytest.mark.parametrize("ticket_info, basis", [
    ("Vào công viên miễn phí; sự kiện riêng có thể thu phí.", "free"),
    ("Tham quan không thu vé; dịch vụ phát sinh phí riêng.", "free"),
    ("Free entry to the garden", "free"),
    ("Free admission", "free"),
    ("Miễn phí cho trẻ em, người lớn 40.000đ", "unknown"),
    ("Miễn phí gửi xe, vé 20k", "unknown"),
    ("Vé 60.000 đồng/người", "unknown"),
    (None, "unknown"),
    ("Miễn phí; dịch vụ vào cửa có thể thu phí", "unknown"),
    ("Miễn phí. Dịch vụ tham quan phát sinh phí riêng", "unknown"),
    ("Vào cửa miễn phí; dịch vụ tham quan bảo tàng phát sinh phí riêng", "unknown"),
    ("Miễn phí; dịch vụ bán vé vào cổng phát sinh phí riêng", "unknown"),
    ("Miễn phí; mua sắm là bắt buộc để vào cửa và phát sinh chi phí riêng", "unknown"),
    ("Miễn phí. Sự kiện và tham quan ban đêm có thể thu phí", "unknown"),
    ("Tham quan không gian công cộng không thu vé; dịch vụ bưu chính phát sinh phí riêng.", "free"),
    ("Vào công viên miễn phí; sự kiện hoặc dịch vụ riêng có thể thu phí.", "free"),
    ("Miễn phí", "free"),
    ("Không miễn phí", "unknown"),
    ("Không còn miễn phí", "unknown"),
    ("Miễn phí dưới 6 tuổi", "unknown"),
    ("Miễn phí người khuyết tật", "unknown"),
    ("Miễn phí với người khuyết tật", "unknown"),
    ("Miễn phí vào thứ Hai", "unknown"),
    ("Miễn phí ngày lễ", "unknown"),
    ("Free admission on Sundays", "unknown"),
    ("Free entry under 6", "unknown"),
    ("Miễn phí đến hết 31/12", "unknown"),
    ("Miễn phí khi mua đồ uống", "unknown"),
    ("Free entry with any purchase", "unknown"),
    ("Miễn phí tham quan sân; vào bảo tàng thu phí", "unknown"),
    ("Miễn phí tầng trệt, khu trên lầu thu phí", "unknown"),
    ("Vé người nước ngoài thu phí, người Việt miễn phí", "unknown"),
    ("Miễn phí gửi xe", "unknown"),
    ("Miễn phí gửi xe, vé vào cửa 30000", "unknown"),
    ("Miễn phí cho trẻ em, người lớn mua vé", "unknown"),
    ("Miễn phí cho trẻ dưới 6 tuổi", "unknown"),
    ("Free entry for children", "unknown"),
    ("Vào cửa miễn phí; khu trưng bày có bán vé", "unknown"),
    ("Miễn phí thứ Hai, chỉ áp dụng buổi sáng", "unknown"),
    ("Vào khu chợ không thu vé; mua sắm và ăn uống phát sinh chi phí riêng.", "free"),
    ("Miễn phí cho mọi người", "free"),
    ("Free admission for everyone", "free"),
])
def test_ticket_text_is_free_only_when_it_names_no_price(ticket_info, basis):
    assert place_price(_poi(ticket_info=ticket_info), None, [], NOW).basis == basis


def test_story_price_level_is_an_estimate():
    assert place_price(_poi(), _insight("tien:vua"), [], NOW) == PlacePrice("level", 150_000, "vua")
    assert place_price(_poi(), _insight("tien:binh_dan", "tien:thoai_mai"), [], NOW) == PlacePrice("level", 150_000, "vua")  # people disagree: the middle
    assert place_price(_poi(), _insight("tien:vua", "tien:thoai_mai"), [], NOW) == PlacePrice("level", 400_000, "thoai_mai")
    assert LEVEL_RESERVE_VND == {"binh_dan": 50_000, "vua": 150_000, "thoai_mai": 400_000}


@pytest.mark.parametrize("name, roles, keywords, vnd", [
    ("Cơm Tấm Hẻm Nhỏ", ["an_trua"], [], 150_000),
    ("Quán Bà Tư", ["an_sang"], ["phở", "bò kho"], 150_000),
    ("Nhà hàng Bún Đậu Sân Vườn", ["an_trua"], [], 400_000),
    ("Rạp Ánh Sáng", ["rap_phim"], [], 100_000),
    ("Chùa Bốn Mặt", ["tam_linh"], [], None),
])
def test_dear_is_measured_against_the_kind_of_place(name, roles, keywords, vnd):
    insight = _insight("tien:thoai_mai")
    insight.roles, insight.keywords = roles, keywords
    assert place_price(_poi(name=name), insight, [], NOW).per_person_vnd == vnd


@pytest.mark.parametrize("roles, amounts", [
    (["ca_phe"], (30_000, 60_000, 100_000)),
    (["ca_phe", "an_sang"], (30_000, 60_000, 100_000)),
    (["an_vat", "an_trua", "an_toi"], (30_000, 60_000, 100_000)),
    (["ca_phe", "an_trua"], (50_000, 150_000, 400_000)),  # a restaurant that is listed as a café first
    (["an_toi"], (50_000, 150_000, 400_000)),
])
def test_a_drink_or_a_snack_is_reckoned_cheaper_than_a_meal(roles, amounts):
    for level, amount in zip(("binh_dan", "vua", "thoai_mai"), amounts, strict=True):
        insight = _insight(f"tien:{level}")
        insight.roles = roles
        assert place_price(_poi(), insight, [], NOW) == PlacePrice("level", amount, level)


def test_inferred_or_withdrawn_price_label_is_unknown():
    assert place_price(_poi(), _insight("tien:vua", source="suy"), [], NOW) == PlacePrice("unknown")
    assert place_price(_poi(), _insight("tien:vua", active=False), [], NOW) == PlacePrice("unknown")


@pytest.mark.parametrize("status, basis", [("pending", "unknown"), ("verified", "unknown"), ("hidden", "free"), ("rejected", "free")])
def test_paid_experience_waiting_for_review_makes_the_price_unknown(status, basis):
    poi = _poi(ticket_info="Vào cửa miễn phí", experiences=[Experience(price_vnd=80_000, verification_status=status)])
    assert place_price(poi, None, [], NOW).basis == basis


def test_approved_ticket_price_lasts_as_long_as_its_source():
    poi, ev = _poi(ticket_price_vnd=30_000), _evidence("ticket_price_vnd")
    assert place_price(poi, None, [ev], NOW) == PlacePrice("listed", 30_000)
    assert place_price(poi, None, [ev], NOW + timedelta(days=2)).basis == "unknown"
    assert place_price(_poi(ticket_price_vnd=0), None, [ev], NOW) == PlacePrice("free", 0)


def test_lapsed_ticket_price_does_not_turn_free_through_an_older_note():
    poi, ev = _poi(ticket_price_vnd=30_000, ticket_info="Miễn phí"), _evidence("ticket_price_vnd")
    assert place_price(poi, None, [ev], NOW) == PlacePrice("listed", 30_000)
    assert place_price(poi, None, [ev], LATER) == PlacePrice("unknown")


def test_a_source_covers_a_value_only_while_the_place_holds_it():
    older = _evidence("ticket_price_vnd", "opening_hours", proposed_values={"ticket_price_vnd": 50_000, "opening_hours": "08:00-12:00"})
    newer = _evidence("ticket_price_vnd", "opening_hours", proposed_values={"ticket_price_vnd": 30_000, "opening_hours": "09:00-17:00"})
    old_values = _poi(ticket_price_vnd=50_000, opening_hours="08:00-12:00")
    # The older source lapsed; the newer one is current but states something else.
    older.expires_at = NOW
    assert place_price(old_values, None, [older, newer], NOW) == PlacePrice("unknown")
    assert hours_expired(old_values, [older, newer], NOW)
    new_values = _poi(ticket_price_vnd=30_000, opening_hours="09:00-17:00")
    assert place_price(new_values, None, [older, newer], NOW) == PlacePrice("listed", 30_000)
    assert not hours_expired(new_values, [older, newer], NOW)


def test_trust_needs_the_values_its_sources_state():
    ev = _evidence(*REQUIRED_FIELDS["poi"], proposed_values={"name": "Quán A"})
    assert place_trust(_poi(verification_status="verified", name="Quán A"), None, [ev], NOW) == "verified"
    assert place_trust(_poi(verification_status="verified", name="Quán B"), None, [ev], NOW) == "recheck"


@pytest.mark.parametrize("values", [{"verification_status": "pending"}, {"target_revision": 2}, {"target_id": "p2"}])
def test_ticket_price_needs_an_approved_source_of_this_revision(values):
    ev = _evidence("ticket_price_vnd", **values)
    assert place_price(_poi(ticket_price_vnd=30_000), None, [ev], NOW).basis == "unknown"


def test_trust_needs_a_current_source():
    poi, ev = _poi(verification_status="verified"), _evidence(*REQUIRED_FIELDS["poi"])
    insight = _insight()
    assert place_trust(poi, None, [ev], NOW) == "verified"
    assert place_trust(poi, None, [ev], LATER) == "recheck"
    assert place_trust(poi, insight, [ev], LATER) == "community"
    assert place_trust(poi, _insight(active=False), [ev], LATER) == "recheck"


@pytest.mark.parametrize("status, trust", [("simulated", "simulated"), ("community", "community"), ("unverified", "recheck")])
def test_trust_of_places_without_approval(status, trust):
    assert place_trust(_poi(verification_status=status), None, [_evidence(*REQUIRED_FIELDS["poi"])], NOW) == trust


@pytest.mark.parametrize("status", ["community", "simulated", "verified"])
def test_an_archived_place_without_a_story_must_be_rechecked(status):
    poi, ev = _poi(verification_status=status, catalog_status="archived"), _evidence(*REQUIRED_FIELDS["poi"])
    assert place_trust(poi, None, [ev], NOW) == place_trust(poi, _insight(active=False), [ev], NOW) == "recheck"
    assert place_trust(_poi(catalog_status="archived"), _insight(), [], NOW) == "community"


def test_hours_expire_only_when_every_approved_source_has_lapsed():
    old = _evidence("opening_hours")
    renewed = _evidence("opening_hours", expires_at=LATER + timedelta(days=1))
    assert not hours_expired(_poi(), [], LATER)
    assert not hours_expired(_poi(), [_evidence("opening_hours", verification_status="pending")], LATER)
    assert not hours_expired(_poi(), [old], NOW)
    assert hours_expired(_poi(), [old], LATER)
    assert not hours_expired(_poi(), [old, renewed], LATER)


def test_zero_budget_takes_only_free_stops():
    for pricing in (
        StopPricing(price_per_person_vnd=None, basis="unknown"),
        StopPricing(price_per_person_vnd=50_000, basis="level", level="binh_dan"),
    ):
        ev = compute_stop_cost(pricing, 2)
        assert ev.basis == pricing.basis
        assert check_budget_feasibility(0, ev, 0, allow_unknown_price=True) == (False, "ZERO_BUDGET_REQUIRES_FREE")
    for pricing in (StopPricing(price_per_person_vnd=0, is_free_verified=True), StopPricing(basis="free")):
        ev = compute_stop_cost(pricing, 2)
        assert (ev.basis, ev.cost_vnd) == ("free", 0)
        assert check_budget_feasibility(0, ev, 0) == (True, None)
