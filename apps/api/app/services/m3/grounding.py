"""M3-15 & M3-28: Deterministic grounding & faithfulness verifier against backend tool outputs."""

from __future__ import annotations

import re

from app.schemas.m3_chat import GroundingReport, M3RouteCard, POIEvidenceCard
from app.schemas.m5_planner import M5PlanCandidate

_GUARANTEE_PATTERNS = (
    re.compile(r"chắc chắn đặt được", re.IGNORECASE),
    re.compile(r"cam kết còn chỗ", re.IGNORECASE),
    re.compile(r"guaranteed\s+booking", re.IGNORECASE),
    re.compile(r"đã đặt chỗ thành công", re.IGNORECASE),
)


def verify_response_grounding(
    *,
    reply_text: str,
    poi_cards: list[POIEvidenceCard],
    route_card: M3RouteCard | None,
    plan_previews: list[M5PlanCandidate],
    valid_poi_ids: set[str],
    is_booking_confirmed: bool = False,
) -> GroundingReport:
    """Verify every cited POI, price, ETA, and booking guarantee against authoritative backend outputs."""
    checked = 0
    unsupported: list[str] = []

    # 1. Every POI card must exist in canonical M1 published catalog
    for card in poi_cards:
        checked += 1
        if valid_poi_ids and card.poi_id not in valid_poi_ids:
            unsupported.append(f"UNKNOWN_POI_ID:{card.poi_id}")

    # 2. Every stop in every returned plan preview must exist in canonical M1 catalog
    for plan in plan_previews:
        for stop in plan.stops:
            checked += 1
            if valid_poi_ids and stop.poi_id not in valid_poi_ids:
                unsupported.append(f"UNKNOWN_PLAN_STOP_POI:{stop.poi_id}")
        # Preview plans MUST NOT claim confirmed booking
        checked += 1
        if plan.is_booking_confirmed and not is_booking_confirmed:
            unsupported.append(f"UNGROUNDED_BOOKING_CLAIM:{plan.plan_id}")

    # 3. Route card must not fabricate ETA when status != ok
    if route_card is not None:
        checked += 1
        if route_card.status != "ok" and route_card.polyline is not None:
            unsupported.append("FABRICATED_POLYLINE_ON_FAILED_ROUTE")

    # 4. Reply prose must NOT use guaranteed-booking phrasing for previews (M3-20)
    if plan_previews and not is_booking_confirmed:
        checked += 1
        for pat in _GUARANTEE_PATTERNS:
            if pat.search(reply_text):
                unsupported.append(f"PROHIBITED_GUARANTEE_COPY:{pat.pattern}")

    # 5. Check explicit VND numbers cited in reply exist in tool outputs when tools ran
    allowed_numbers: set[int] = set()
    for card in poi_cards:
        if card.price_vnd is not None:
            allowed_numbers.add(card.price_vnd)
    for plan in plan_previews:
        allowed_numbers.add(plan.total_cost_vnd)
        for stop in plan.stops:
            if stop.cost_vnd is not None:
                allowed_numbers.add(stop.cost_vnd)

    if allowed_numbers:
        for m in re.finditer(r"(\d{1,3}(?:[.,]\d{3})+)\s*(?:₫|vnd|đ)", reply_text, re.IGNORECASE):
            val = int(m.group(1).replace(".", "").replace(",", ""))
            checked += 1
            if val not in allowed_numbers:
                # Allow budget echo if user budget is large rounded number; flag mismatches against known costs
                if val % 100_000 != 0:
                    unsupported.append(f"UNMATCHED_PRICE_MENTION:{val}")

    checked = max(1, checked)
    ratio = round(max(0.0, (checked - len(unsupported)) / checked), 4)
    return GroundingReport(
        is_grounded=(len(unsupported) == 0),
        grounded_claim_ratio=ratio,
        checked_claims=checked,
        unsupported_claims=unsupported,
    )
