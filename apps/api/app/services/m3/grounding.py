"""M3-15 & M3-28: Deterministic grounding & faithfulness verifier against backend tool outputs."""

from __future__ import annotations

import re

from app.schemas.m3_chat import GroundingReport, M3RouteCard, POIEvidenceCard
from app.schemas.m5_planner import M5PlanCandidate
from app.services.m3.intents import fold_vn

_GUARANTEE_PATTERNS = (
    re.compile(r"chắc chắn đặt được", re.IGNORECASE),
    re.compile(r"cam kết còn chỗ", re.IGNORECASE),
    re.compile(r"guaranteed\s+booking", re.IGNORECASE),
    re.compile(r"đã đặt chỗ thành công", re.IGNORECASE),
)

# Read without accents and in lower case. "Bạn nên xác minh lại giờ" asks for a check, so it claims nothing.
_CHECKED = r"(?:xac (?:minh|thuc)|kiem chung|kiem dinh|chung thuc)"
_VERIFIED_CLAIM = re.compile(
    rf"\b(?:(?:da|duoc)(?: \w+){{0,6}}? {_CHECKED}|(?:co|qua|nguon|catalog|danh muc|du lieu) {_CHECKED}"
    r"|(?:da|duoc) (?:duoc )?(?:chinh thuc )?xac nhan|verified|confirmed|certified|vetted|authenticated"
    rf"|{_CHECKED}(?=(?: \S+){{0,5}}? (?:roi|xong)\b(?! (?:hay|moi|thi|di|den|toi)\b))|pass(?:ed|es)? (?:(?:our|the|all|every|its) )*(?:verification|vetting|checks?))\b"
)
# What may stand between a "not" or a "should be" and the claim it takes back. Anything else, such as "không ồn, đã xác minh", breaks the tie.
_BETWEEN = (
    r"(?:[ -]+(?:da|duoc|he|tung|qua|co|phai|la|con|ai|nao|mot|quan|diem|cho|noi|dia|nguon|thong|tin|gio|so|cac|nhung|nay|do|kia|ca|day|du|hoan|toan"
    r"|chinh|thuc|doi|ngu|cua|chung|toi|minh|ro|chac|lai|them|ky|\x00\d+\x00"
    r"|yet|been|be|being|fully|officially|independently|properly|all|actually|really|personally|currently|always|first|re|of|by|us|these|those|them|the|this|that"
    r"|places?|stops?|sources?|hours|prices?|one|is|are|was|were|has|have|here|any|a|as))*[ -]+$"
)
_DENIED = re.compile(
    rf"\b(?:chua|khong(?! gian\b| khi\b| chi\b| nhung\b)|chang|not(?! only\b| just\b)|never|none|no|nor|neither|nobody|cannot|\w+n['’]t){_BETWEEN}"
)
_ADVISED = re.compile(
    r"\b(?:can|nen|hay|phai|se|nho|dang cho|cho duoc|neu|khi|co the|vui long|tu"
    rf"|should|must|needs?(?: to)?|ha(?:s|ve) to|to (?:be|get|have)|de|will|can|could|may|might|once|when|if|until|unless|before|whether|make sure|please){_BETWEEN}"
)
# "Quán B too." repeats a claim, "Quán B is too noisy" does not.
_SO_IS = re.compile(
    r"\b(?:cung (?:vay|the|nhu (?:vay|the))|tuong tu|so (?:is|are|does|do|has)|as well as)\b|\b(?:too|as well|also|likewise)(?=\s*(?:$|[,;:)]))"
)
_ALL_OF_THEM = re.compile(r"\b(?:deu|ca hai|ca \d+|tat ca|both|all)\b")
_PLACE = "\x00"  # stands for a named place, so a name can neither make a claim nor hide in a longer one


def claims_unverified_place(text: str, places: list[tuple[str, bool]]) -> bool:
    """Whether the text calls a place verified that is not. `places` are (name, is verified).

    A claim covers the places named before it in the sentence, or else after it. With none named it speaks of all of them.
    """
    status: dict[str, bool] = {}
    for name, verified in places:
        key = fold_vn(name).strip()
        status[key] = verified and status.get(key, True)  # two branches may share a name
    names = sorted((name for name in status if name), key=lambda name: (-len(name), name))
    plain = fold_vn(text)
    for index, name in enumerate(names):
        plain = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", f"{_PLACE}{index}{_PLACE}", plain)

    def named(part: str) -> list[bool]:
        return [status[names[int(index)]] for index in re.findall(rf"{_PLACE}(\d+){_PLACE}", part)]

    claimed = False  # a claim stands, so "Quán B cũng vậy" repeats it
    for sentence in re.split(r"[.;!?](?=\s|$)|\n", plain):
        claims = list(_VERIFIED_CLAIM.finditer(sentence))
        if not claims:
            if claimed and _SO_IS.search(sentence) and not all(named(sentence)):
                return True
            continue
        read_to = 0
        for position, claim in enumerate(claims):
            word_at = claim.start() + re.search(rf"(?:{_CHECKED}|xac nhan|pass.*|\w+)$", claim[0]).start()
            before = sentence[read_to:word_at]
            after = sentence[claim.end():claims[position + 1].start() if position + 1 < len(claims) else len(sentence)]
            read_to = claim.end()
            claimed = not (_DENIED.search(before) or _ADVISED.search(before))
            if not claimed:
                continue
            covered = named(before) or named(after) or list(status.values())
            if _ALL_OF_THEM.search(before) and len(covered) < 2:
                covered = list(status.values())
            # "Quán A và B": the second name is cut short.
            covered += [status[name] for word in re.findall(rf"{_PLACE} (?:va|and|&) (\w+)", before) for name in names if name.endswith(f" {word}")]
            if _SO_IS.search(after):
                covered += named(after)
            if not covered or not all(covered):
                return True
    return False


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

    # 6. Only a verified place may be called verified
    checked += 1
    known = [(card.name, card.trust == "verified") for card in poi_cards]
    stops = [stop for plan in plan_previews for stop in plan.stops]
    known += [(stop.experience_name or stop.poi_name, stop.trust == "verified") for stop in stops]
    # A time slot is judged by the sources of its experience, which say nothing about the place.
    known += [(name, False) for name in {stop.poi_name for stop in stops} - {name for name, _ in known}]
    if claims_unverified_place(reply_text, known):
        unsupported.append("FALSE_VERIFIED_CLAIM")

    checked = max(1, checked)
    ratio = round(max(0.0, (checked - len(unsupported)) / checked), 4)
    return GroundingReport(
        is_grounded=(len(unsupported) == 0),
        grounded_claim_ratio=ratio,
        checked_claims=checked,
        unsupported_claims=unsupported,
    )
