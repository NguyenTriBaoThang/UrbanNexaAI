"""What is known about one place: its price per person, how far to trust it, and whether its hours have lapsed.

Evidence rows may be of any status, revision or target; only approved rows about this place count. Sources that lost their
approval must be among them, or hours they stated would look like hours nobody ever sourced.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import CostBasis, PriceLevel, Trust
from app.models.entities import Evidence, Experience, Itinerary, ItineraryStop, POI
from app.models.insight_entities import PlaceInsight
from app.services.evidence_service import REQUIRED_FIELDS, covered_fields, is_current_and_unexpired, proven_fields, utc_now

# Estimated spend per person behind each price level (under 60k, 60-300k, over 300k). Never a quoted price.
LEVEL_RESERVE_VND: dict[PriceLevel, int] = {"binh_dan": 50_000, "vua": 150_000, "thoai_mai": 400_000}
# A drink or a snack costs less than a meal at the same level: one dear coffee must not use up a whole day's budget.
SNACK_RESERVE_VND: dict[PriceLevel, int] = {"binh_dan": 30_000, "vua": 60_000, "thoai_mai": 100_000}

# "Dear" said of a bowl of phở means dear for phở, not the bill of a fine restaurant.
BOWL_RESERVE_VND: dict[PriceLevel, int] = {"binh_dan": 50_000, "vua": 90_000, "thoai_mai": 150_000}
_BOWL = re.compile(r"\b(?:phở|bún|cơm tấm|bánh mì|bánh cuốn|bánh canh|hủ tiếu|hủ tíu|mì quảng|mì vịt tiềm|cháo|xôi)\b")
# What people call dear at a temple, a park or a market is the parking or the stalls, never a price of going in.
_NO_BILL = {"tam_linh", "cong_vien", "tham_quan", "bao_tang", "cho", "mua_sam"}
_FEAST = re.compile(r"\b(?:nhà hàng|restaurant|buffet|lẩu|hải sản)\b")


def level_reserves(roles: list[str], name: str = "", dish: str = "") -> dict[PriceLevel, int]:
    """Shops of one dish, then snack places, cinemas and cafés that serve no lunch or dinner. A restaurant listed as a café keeps the price of a meal."""
    said, main = unicodedata.normalize("NFC", name).casefold(), roles[0] if roles else None
    if main in ("an_sang", "an_trua", "an_toi") and (_BOWL.search(said) or _BOWL.match(dish)) and not _FEAST.search(said):
        return BOWL_RESERVE_VND
    snack = main in ("an_vat", "rap_phim") or main == "ca_phe" and not {"an_trua", "an_toi"} & set(roles)
    return SNACK_RESERVE_VND if snack else LEVEL_RESERVE_VND


# Free entry is read only from wording recognised as a whole; anything else is unknown.
_FREE_ENTRY = re.compile(
    r"(?:(?:vào|tham quan) (?:(?:cửa|cổng|công viên|khu chợ|không gian công cộng) )?)?"
    r"(?:miễn phí|không thu vé)(?: vào cửa| tham quan)?(?: cho (?:mọi người|tất cả))?"
    r"|free (?:entry|admission)(?: to the garden)?(?: for (?:everyone|all))?"
)
# A later clause may only say that something besides entry costs money.
_SIDE_COST = re.compile(
    r"(?:(?:sự kiện(?: hoặc dịch vụ)?|dịch vụ)(?: riêng)?|dịch vụ bưu chính|mua sắm và ăn uống)"
    r" (?:có thể thu phí|phát sinh (?:chi )?phí riêng)"
)


def _says_free(ticket_info: str) -> bool:
    text = unicodedata.normalize("NFC", " ".join(ticket_info.split())).casefold()
    first, *rest = [clause.strip() for clause in re.split(r"[;.]", text) if clause.strip()] or [""]
    return bool(_FREE_ENTRY.fullmatch(first)) and all(_SIDE_COST.fullmatch(clause) for clause in rest)


@dataclass(frozen=True)
class PlacePrice:
    basis: CostBasis
    per_person_vnd: int | None = None  # None when unknown; the reserve when basis is "level"
    level: PriceLevel | None = None


def _approved(target: POI | Experience, evidence: list[Evidence]) -> list[Evidence]:
    kind = "poi" if isinstance(target, POI) else "experience"
    return [e for e in evidence if e.target_type == kind and e.target_id == target.id and e.verification_status == "verified"]


def current_sources(target: POI | Experience, evidence: list[Evidence], now: datetime) -> list[Evidence]:
    """The approved, unexpired sources that speak of the target as it stands now."""
    return [e for e in _approved(target, evidence) if e.target_revision == target.data_revision and is_current_and_unexpired(e, now)]


def _sourced(target: POI | Experience, evidence: list[Evidence], now: datetime) -> set[str]:
    """Fields whose present value a current approved source states. The one rule for price, hours and trust."""
    return proven_fields(target, current_sources(target, evidence, now))


def ticket_price(poi: POI, evidence: list[Evidence], now: datetime) -> int | None:
    """The ticket price per person while an approved source states it, else None."""
    return poi.ticket_price_vnd if "ticket_price_vnd" in _sourced(poi, evidence, now) else None


def place_price(poi: POI, insight: PlaceInsight | None, evidence: list[Evidence], now: datetime) -> PlacePrice:
    ticket = ticket_price(poi, evidence, now)
    if ticket is not None:
        return PlacePrice("free" if ticket == 0 else "listed", ticket)
    if any((x.price_vnd or 0) > 0 and x.verification_status not in ("hidden", "rejected") for x in poi.experiences):
        return PlacePrice("unknown")
    if poi.ticket_price_vnd is None and _says_free(poi.ticket_info or ""):  # once a source priced the ticket, only a source may call it free
        return PlacePrice("free", 0)
    roles = insight.roles or [] if insight else []
    if insight and insight.active and not (roles and roles[0] in _NO_BILL):
        levels = [level for level in LEVEL_RESERVE_VND if insight.labels.get(f"tien:{level}") == "ke"]
        if levels:
            # Called both cheap and dear: people disagree, so take the middle, not the dearest.
            level = "vua" if {"binh_dan", "thoai_mai"} <= set(levels) else max(levels, key=LEVEL_RESERVE_VND.__getitem__)
            return PlacePrice("level", level_reserves(roles, poi.name or "", (insight.keywords or [""])[0])[level], level)
    return PlacePrice("unknown")


def _saved_cost(
    basis: CostBasis | None, cost_vnd: int | None, itinerary: Itinerary | None, *, booked: bool
) -> tuple[CostBasis, int | None]:
    if basis is None:  # saved before the basis was recorded; tickets then held a price per person, sometimes invented
        ticket = itinerary is not None and "ticket_code" in (itinerary.constraints or {})
        basis = "listed" if booked and not ticket else "unknown"
    return basis, None if basis == "unknown" else cost_vnd


def stop_cost(stop: ItineraryStop) -> tuple[CostBasis, int | None]:
    """The price of a saved stop for the whole group, None when unknown. The column itself holds 0 for an unknown price."""
    return _saved_cost(stop.cost_basis, stop.cost_vnd, stop.itinerary, booked=bool(stop.slot_id))


def snapshot_cost(row: dict, itinerary: Itinerary) -> tuple[CostBasis, int | None]:
    """The same for a stop in the snapshot of a version. Old free visits always held 0, so an old amount is a slot's price."""
    return _saved_cost(row.get("cost_basis"), row.get("cost_vnd"), itinerary, booked=bool(row.get("slot_id") or row.get("cost_vnd")))


def trip_cost(costs: Iterable[tuple[CostBasis, int | None]]) -> dict:
    """What a saved trip costs the whole group. A stop with an unknown price adds nothing and is counted instead."""
    costs = list(costs)
    return {
        "estimated_cost_vnd": sum(cost or 0 for _, cost in costs),
        "cost_estimated": any(basis == "level" for basis, _ in costs),
        "unknown_price_count": sum(basis == "unknown" for basis, _ in costs),
    }


def stop_name(stop: ItineraryStop) -> str:
    """The experience of a saved stop, or the place itself on a free visit."""
    return (stop.experience.title or stop.experience.name) if stop.experience else stop.poi.name


def slot_cost_basis(cost_vnd: int) -> CostBasis:
    """An experience always has a price, so 0 means it is free."""
    return "listed" if cost_vnd else "free"


def place_trust(poi: POI, insight: PlaceInsight | None, evidence: list[Evidence], now: datetime) -> Trust:
    status = poi.verification_status
    if poi.catalog_status == "archived" and not (insight and insight.active):
        return "recheck"
    if status in ("simulated", "community"):
        return status
    if status != "verified":
        return "recheck"
    if REQUIRED_FIELDS["poi"] <= _sourced(poi, evidence, now):
        return "verified"
    return "community" if insight and insight.active else "recheck"


def trust_label(trust: Trust, people_count: int | None, *, en: bool = False) -> str:
    """The words for a trust value, the same ones as on the web."""
    if trust == "verified":
        return "Verified" if en else "Đã xác minh"
    if trust == "simulated":
        return "Sample data" if en else "Dữ liệu mẫu"
    if trust == "community" and people_count == 0:
        return "On the open map, no stories yet" if en else "Theo bản đồ mở, chưa có người kể"
    if trust == "recheck" or not people_count:  # a community place whose stories were withdrawn has nobody left to count
        return "Needs rechecking" if en else "Cần kiểm lại"
    if en:
        return "1 person told us about it" if people_count == 1 else f"{people_count} people told us about it"
    return f"Có {people_count} người kể"


def experience_trust(experience: Experience, evidence: list[Evidence], now: datetime) -> Trust:
    """An experience is judged by its own sources, never by those of its place."""
    if experience.verification_status == "simulated":
        return "simulated"
    sourced = REQUIRED_FIELDS["experience"] <= _sourced(experience, evidence, now)
    return "verified" if experience.verification_status == "verified" and sourced else "recheck"


def once_sourced(poi: POI, evidence: list[Evidence]) -> bool:
    """True once approved sources covered every required field, even if they have lapsed since."""
    return REQUIRED_FIELDS["poi"] <= covered_fields(_approved(poi, evidence))


def was_approved(evidence: Evidence) -> bool:
    """Approved now, or approved before it was rejected or hidden."""
    return evidence.verification_status == "verified" or evidence.verified_at is not None


def hours_expired(poi: POI, evidence: list[Evidence], now: datetime) -> bool:
    """True once a source for the hours was approved and no current one states the hours the place holds."""
    once = [e for e in evidence if e.target_type == "poi" and e.target_id == poi.id and was_approved(e)]
    return "opening_hours" in covered_fields(once) and "opening_hours" not in _sourced(poi, evidence, now)


def hours_lapsed(db: Session, poi: POI) -> bool:
    """`hours_expired` for one place whose sources are not loaded yet."""
    evidence = db.scalars(select(Evidence).where(Evidence.target_type == "poi", Evidence.target_id == poi.id)).all()
    return hours_expired(poi, evidence, utc_now())


def _without(details: dict, unwanted: Callable[[str], bool]) -> dict:
    return {key: _without(value, unwanted) if isinstance(value, dict) else value for key, value in details.items() if not unwanted(key)}


def without_hours(details: dict) -> dict:
    """The raw source details minus every opening-hours entry, at any depth."""
    return _without(details, lambda key: "hours" in key)


def without_fees(details: dict) -> dict:
    """The raw source details minus every admission price or fee text, at any depth."""
    return _without(details, {"fee", "fee_note", "charge", "public_admission_fee_vnd", "price_vnd"}.__contains__)
