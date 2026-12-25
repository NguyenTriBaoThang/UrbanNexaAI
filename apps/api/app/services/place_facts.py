"""What is known about one place: its price per person, how far to trust it, and whether its hours have lapsed.

Evidence rows may be of any status, revision or target; only approved rows about this place count.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.models.entities import Evidence, POI
from app.models.insight_entities import PlaceInsight
from app.services.evidence_service import REQUIRED_FIELDS, covered_fields, is_current_and_unexpired

CostBasis = Literal["listed", "free", "level", "unknown"]
PriceLevel = Literal["binh_dan", "vua", "thoai_mai"]
Trust = Literal["verified", "recheck", "community", "simulated"]

# Estimated spend per person behind each price level (under 60k, 60-300k, over 300k). Never a quoted price.
LEVEL_RESERVE_VND: dict[PriceLevel, int] = {"binh_dan": 50_000, "vua": 150_000, "thoai_mai": 400_000}

_FREE = ("miễn phí", "không thu vé", "free entry", "free admission")
_MONEY = re.compile(r"\d{1,3}(?:[.,]\d{3})+|\d\s*(?:(?:k|đ|vnd|vnđ|đồng|nghìn|ngàn|triệu|usd)(?!\w)|[₫$])|\$\s*\d")

# Free entry that is limited to someone or some time, or text that also sells a ticket. When in doubt, it matches.
_CONDITIONAL = re.compile(
    r"\b(?:cho(?! (?:mọi người|tất cả))|for(?! (?:everyone|all)\b)|trẻ|người lớn|học sinh|sinh viên|cao tuổi"
    r"|child(?:ren)?|kids?|adults?|students?|seniors?|members?|chỉ|trừ|only|except|(?:mua|bán) vé|tickets?)\b"
)

@dataclass(frozen=True)
class PlacePrice:
    basis: CostBasis
    per_person_vnd: int | None = None  # None when unknown; the reserve when basis is "level"
    level: PriceLevel | None = None


def _approved(poi: POI, evidence: list[Evidence]) -> list[Evidence]:
    return [e for e in evidence if e.target_type == "poi" and e.target_id == poi.id and e.verification_status == "verified"]


def _current(poi: POI, evidence: list[Evidence], now: datetime) -> list[Evidence]:
    return [e for e in _approved(poi, evidence) if e.target_revision == poi.data_revision and is_current_and_unexpired(e, now)]


def place_price(poi: POI, insight: PlaceInsight | None, evidence: list[Evidence], now: datetime) -> PlacePrice:
    ticket = poi.ticket_price_vnd
    if ticket is not None and "ticket_price_vnd" in covered_fields(_current(poi, evidence, now)):
        return PlacePrice("free" if ticket == 0 else "listed", ticket)
    if any((x.price_vnd or 0) > 0 and x.verification_status not in ("hidden", "rejected") for x in poi.experiences):
        return PlacePrice("unknown")
    text = unicodedata.normalize("NFC", poi.ticket_info or "").casefold()
    if any(phrase in text for phrase in _FREE) and not (_MONEY.search(text) or _CONDITIONAL.search(text)):
        return PlacePrice("free", 0)
    if insight and insight.active:
        levels = [level for level in LEVEL_RESERVE_VND if insight.labels.get(f"tien:{level}") == "ke"]
        if levels:
            level = max(levels, key=LEVEL_RESERVE_VND.__getitem__)
            return PlacePrice("level", LEVEL_RESERVE_VND[level], level)
    return PlacePrice("unknown")


def place_trust(poi: POI, insight: PlaceInsight | None, evidence: list[Evidence], now: datetime) -> Trust:
    status = poi.verification_status
    if status in ("simulated", "community"):
        return status
    if status != "verified":
        return "recheck"
    if REQUIRED_FIELDS["poi"] <= covered_fields(_current(poi, evidence, now)):
        return "verified"
    return "community" if insight and insight.active else "recheck"


def hours_expired(poi: POI, evidence: list[Evidence], now: datetime) -> bool:
    """True once an approved source covered the hours and none of them is still current."""
    def covers_hours(rows: list[Evidence]) -> bool:
        return "opening_hours" in covered_fields(rows)

    return covers_hours(_approved(poi, evidence)) and not covers_hours(_current(poi, evidence, now))
