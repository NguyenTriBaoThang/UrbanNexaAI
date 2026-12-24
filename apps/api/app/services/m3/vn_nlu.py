"""M3-04: Vietnamese-first structured slot extractor (diacritics, aliases, money, time, VN dates, validation)."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.schemas.m3_chat import ExtractedSlots
from app.services.m3.intents import fold_vn
from app.services.chat_edits import parse_edit

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_NUMBER_WORDS = {
    "mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4,
    "nam": 5, "sau": 6, "bay": 7, "tam": 8, "chin": 9, "muoi": 10,
}

_INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "handicraft": ("thu cong", "lam gom", "nan gom", "workshop", "theu", "son mai", "nuoc hoa", "craft", "handicraft"),
    "food": ("am thuc", "an uong", "mon an", "banh xeo", "com tam", "pho", "bun", "quan an", "nha hang", "an trua", "an toi", "food"),
    "coffee": ("ca phe", "cafe", "coffee", "tra sua", "quan nuoc", "tiem tra"),
    "culture": ("van hoa", "bao tang", "di san", "lich su", "dinh doc lap", "buu dien", "nha tho", "chua", "culture", "heritage"),
    "sightseeing": ("tham quan", "chup anh", "check in", "ngam canh", "dia danh", "sightseeing", "landmark"),
    "relaxation": ("thu gian", "relax", "spa", "massage", "nghi ngoi", "tra thao moc", "yen tinh"),
    "shopping": ("mua sam", "cho ben thanh", "shopping", "luu niem"),
}

_DIETARY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "vegetarian": ("an chay", "chay", "vegetarian", "vegan"),
    "halal": ("halal", "hoi giao"),
    "seafood_free": ("khong hai san", "di ung hai san", "no seafood"),
}

_KNOWN_POI_ALIASES: dict[str, str] = {
    "dinh doc lap": "Dinh Độc Lập",
    "hoi truong thong nhat": "Dinh Độc Lập",
    "buu dien trung tam": "Bưu điện Trung tâm Sài Gòn",
    "buu dien thanh pho": "Bưu điện Trung tâm Sài Gòn",
    "buu dien sai gon": "Bưu điện Trung tâm Sài Gòn",
    "cho ben thanh": "Chợ Bến Thành",
    "nha tho duc ba": "Nhà thờ Đức Bà",
    "nha tho tan dinh": "Nhà thờ Tân Định",
    "nha tho mau hong": "Nhà thờ Tân Định",
    "bao tang my thuat": "Bảo tàng Mỹ thuật TP.HCM",
    "bao tang chung tich chien tranh": "Bảo tàng Chứng tích Chiến tranh",
    "nha hat thanh pho": "Nhà hát Thành phố",
    "bitexco": "Bitexco Financial Tower",
    "pho di bo nguyen hue": "Phố đi bộ Nguyễn Huệ",
}


def _parse_clock_str(hour_s: str, min_s: str | None = None, half: bool = False) -> str | None:
    try:
        h = int(hour_s)
        m = 30 if half else int(min_s or 0)
    except ValueError:
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return f"{h:02d}:{m:02d}"


def _parse_money_amount(raw_num: str, unit: str, suffix_digit: str | None = None) -> int | None:
    u = unit.lower().strip()
    if u in {"tr", "trieu", "trieu dong"}:
        if suffix_digit:
            val = float(f"{raw_num}.{suffix_digit}") * 1_000_000
        else:
            if len(re.findall(r"[.,]", raw_num)) > 1:
                return None
            val = float(raw_num.replace(",", ".")) * 1_000_000
        return int(round(val))
    if u in {"k", "nghin", "ngan"}:
        if len(re.findall(r"[.,]", raw_num)) > 1:
            return None
        return int(round(float(raw_num.replace(",", ".")) * 1_000))
    cleaned = raw_num.replace(".", "").replace(",", "")
    if not cleaned.isdigit():
        return None
    return int(cleaned)


def _extract_vn_date(folded: str, today: date) -> date | None:
    if re.search(r"\b(?:hom nay|today)\b", folded):
        return today
    if re.search(r"\b(?:ngay kia|ngay mot|day after tomorrow)\b", folded):
        return today + timedelta(days=2)
    if re.search(r"\b(?:ngay mai|sang mai|chieu mai|toi mai|tomorrow)\b", folded) or folded.strip() == "mai":
        return today + timedelta(days=1)

    # Relative weekday in Vietnam (thứ 2..thứ 7, chủ nhật, cuối tuần này)
    if re.search(r"\bcuoi tuan nay\b|\bcuoi tuan\b|\bweekend\b", folded):
        days_ahead = (5 - today.weekday()) % 7  # Saturday
        return today + timedelta(days=days_ahead or 7)
    wk_map = {
        "thu 2": 0, "t2": 0, "thu hai": 0,
        "thu 3": 1, "t3": 1, "thu ba": 1,
        "thu 4": 2, "t4": 2, "thu tu": 2,
        "thu 5": 3, "t5": 3, "thu nam": 3,
        "thu 6": 4, "t6": 4, "thu sau": 4,
        "thu 7": 5, "t7": 5, "thu bay": 5,
        "chu nhat": 6, "cn": 6,
    }
    for label, target_wd in wk_map.items():
        if re.search(rf"\b{label}\b", folded):
            delta = (target_wd - today.weekday()) % 7
            if "tuan sau" in folded:
                delta += 7
            elif delta == 0:
                delta = 7
            return today + timedelta(days=delta)

    iso = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", folded)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None
    dmy = re.search(r"\b(?:ngay\s+)?(\d{1,2})[/-](\d{1,2})(?:[/-](20\d{2}))?\b", folded)
    if dmy:
        try:
            return date(int(dmy.group(3) or today.year), int(dmy.group(2)), int(dmy.group(1)))
        except ValueError:
            return None
    d_thang = re.search(r"\b(?:ngay\s+)?(\d{1,2})\s+thang\s+(\d{1,2})(?:\s+nam\s+(20\d{2}))?\b", folded)
    if d_thang:
        try:
            return date(int(d_thang.group(3) or today.year), int(d_thang.group(2)), int(d_thang.group(1)))
        except ValueError:
            return None
    return None


def _extract_group_size(folded: str) -> int | None:
    if re.search(r"\b(?:mot minh|1 minh|solo)\b", folded):
        return 1
    if re.search(r"\b(?:cap doi|hai vo chong|di doi|couple)\b", folded):
        return 2
    num_pat = r"(\d{1,2}|mot|hai|ba|bon|tu|nam|sau|bay|tam|chin|muoi)"
    m = re.search(rf"\b{num_pat}\s*(?:nguoi|khach|ban|thanh vien|pax|people|persons)\b", folded)
    if m:
        tok = m.group(1)
        val = int(tok) if tok.isdigit() else _NUMBER_WORDS.get(tok)
        if val and 1 <= val <= 50:
            return val
    m2 = re.search(rf"\b(?:nhom|gia dinh|team)\s+{num_pat}\b", folded)
    if m2:
        tok = m2.group(1)
        val = int(tok) if tok.isdigit() else _NUMBER_WORDS.get(tok)
        if val and 1 <= val <= 50:
            return val
    return None


def _extract_budget(folded: str) -> tuple[int | None, bool, int | None, str | None]:
    """Returns (group_budget_vnd, is_per_person_ambiguous, per_person_val, contradiction)."""
    if re.search(r"\b(?:mien phi|0\s*d|0\s*vnd|khong ton tien|free only)\b", folded):
        return 0, False, None, None
    # Detect negative budget contradiction
    if re.search(r"(?:ngan sach|budget)\s*-\s*\d+", folded):
        return None, False, None, "NEGATIVE_BUDGET"

    # Pattern supporting `1tr5`, `1.5tr`, `500k`, `1 triệu`, `800 ngàn`, `500000 vnd`, `600,000 ₫`
    money_re = re.compile(
        r"(?P<num>\d+(?:[.,]\d+)*)\s*(?P<unit>trieu|tr|nghin|ngan|k|vnd|dong|₫|d)\s*(?P<half>\d)?(?![a-z0-9])",
        re.IGNORECASE,
    )
    for m in money_re.finditer(folded):
        # Ignore clock times like "9h" or "15p"
        unit = m.group("unit").lower()
        suffix = m.group("half") if unit in {"tr", "trieu"} else None
        amt = _parse_money_amount(m.group("num"), unit, suffix)
        if amt is None:
            continue
        tail = folded[m.end() : m.end() + 24]
        if re.match(r"\s*(?:/\s*(?:nguoi|khach|pax)|moi\s+(?:nguoi|khach)|per\s+person)", tail):
            return None, True, amt, None
        return amt, False, None, None
    return None, False, None, None


def _extract_times(folded: str) -> tuple[str | None, str | None, str | None, list[str]]:
    """Returns (start_time, end_time, query_time, slot_lock_hints)."""
    contradictions_or_slots: list[str] = []
    time_atom = r"(?P<h>\d{1,2})\s*(?:(?::|h|gio)\s*(?P<m>\d{2})?|(?P<half>gio\s*ruoi|h\s*ruoi))"

    # Explicit range: `tu 9h den 15h`, `9h-12h`, `09:00 - 17:00`, `9h30 toi 16h`
    # Strip ISO & dd/mm dates first so date dashes never shadow time ranges!
    time_text = re.sub(r"\b20\d{2}-\d{1,2}-\d{1,2}\b", " ", folded)
    time_text = re.sub(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]20\d{2})?\b", " ", time_text)
    start_t: str | None = None
    end_t: str | None = None
    for clean_range in re.finditer(
        r"(?:tu\s+)?(\d{1,2})(?:\s*(?::|h|gio)\s*(\d{2})?|\s*(?:h|gio)\s*(ruoi))?"
        r"\s*(?:-|–|den|toi|to)\s*"
        r"(\d{1,2})(?:\s*(?::|h|gio)\s*(\d{2})?|\s*(?:h|gio)\s*(ruoi))?(?=\s|$|[.,;])",
        time_text,
    ):
        raw_span = clean_range.group(0)
        if not any(tok in raw_span for tok in ("h", ":", "gio", "den", "toi")):
            continue
        s_h, s_m, s_r, e_h, e_m, e_r = clean_range.groups()
        if int(s_h) <= 23 and int(e_h) <= 23:
            start_t = _parse_clock_str(s_h, s_m, bool(s_r))
            end_t = _parse_clock_str(e_h, e_m, bool(e_r))
            break

    if start_t is None:
        m_start = re.search(
            rf"(?:bat dau|xuat phat|khoi hanh|di luc|tu)\s+(?:luc\s+)?{time_atom}",
            time_text,
        )
        if m_start:
            start_t = _parse_clock_str(m_start.group("h"), m_start.group("m"), bool(m_start.group("half")))
    if end_t is None:
        m_end = re.search(
            rf"(?:ve truoc|phai ve|ket thuc|tro ve|den luc|toi luc)\s+{time_atom}",
            time_text,
        )
        if m_end:
            end_t = _parse_clock_str(m_end.group("h"), m_end.group("m"), bool(m_end.group("half")))

    # Query time for "12 giờ tôi ở đâu" / "10h30 nhóm mình đang ở đâu"
    query_t: str | None = None
    m_q = re.search(rf"(?:luc\s+)?{time_atom}\s*(?:nhom\s+minh|chung\s+toi|toi|minh|nhom)?\s*(?:dang\s+)?o dau", time_text)
    if not m_q:
        m_q = re.search(rf"o dau\s+luc\s+{time_atom}", time_text)
    if m_q:
        query_t = _parse_clock_str(m_q.group("h"), m_q.group("m"), bool(m_q.group("half")))

    # Explicit slot lock hints: `ca 10h`, `slot 10:00`
    for m_sl in re.finditer(rf"\b(?:ca|slot)\s+{time_atom}", folded):
        c = _parse_clock_str(m_sl.group("h"), m_sl.group("m"), bool(m_sl.group("half")))
        if c:
            contradictions_or_slots.append(c)

    return start_t, end_t, query_t, contradictions_or_slots


def extract_vietnamese_slots(
    message: str,
    *,
    prior: ExtractedSlots | None = None,
    today: date | None = None,
    poi_aliases: dict[str, tuple[str, str]] | None = None,
) -> ExtractedSlots:
    """Extract structured Vietnamese travel constraints and merge safely with confirmed prior state.

    - Never overwrites confirmed prior fields unless the new message explicitly mentions them.
    - Never guesses missing trip_date or budget_vnd.
    - Flags contradictions (e.g. start_time >= end_time, negative budget, ambiguous per-person budget).
    """
    ref_today = today or datetime.now(VN_TZ).date()
    folded = fold_vn(message)

    trip_date = _extract_vn_date(folded, ref_today) or (prior.trip_date if prior else None)
    group_size = _extract_group_size(folded)
    edit = parse_edit(message)
    if edit.delta:
        count = prior.group_size + edit.delta if prior and prior.group_size else None
        group_size = count if count and 1 <= count <= 50 else None
    elif group_size is None and prior:
        group_size = prior.group_size

    budget_vnd, per_person_ambig, per_person_val, budget_err = _extract_budget(folded)
    # If user explicitly confirmed total budget or converted per-person when group_size known?
    # Spec M3-04: validate instead of guessing -> keep per_person_ambig=True so clarifier confirms!
    if budget_vnd is None and not per_person_ambig and prior:
        budget_vnd = prior.budget_vnd

    start_t, end_t, query_t, slot_locks = _extract_times(folded)
    if start_t is None and prior:
        start_t = prior.start_time
    if end_t is None and prior:
        end_t = prior.end_time

    # Travel mode
    mode_map = {
        "walking": ("di bo", "bo hanh", "walking", "walk"),
        "motorcycle": ("xe may", "xe gan may", "motorcycle", "motorbike"),
        "car": ("o to", "xe hoi", "taxi", "grab car", "car"),
        "transit": ("xe buyt", "bus", "metro", "tau dien", "transit"),
    }
    travel_mode = prior.travel_mode if prior else None
    travel_mode_confirmed = prior.travel_mode_confirmed if prior else False
    for mode_key, phrases in mode_map.items():
        if any(p in folded for p in phrases):
            travel_mode = mode_key  # type: ignore[assignment]
            travel_mode_confirmed = True
            break

    # Interests / categories
    counts = {k: sum(folded.count(term) for term in terms) for k, terms in _INTENT_KEYWORDS.items()}
    total_hits = sum(counts.values())
    if total_hits > 0:
        intent_weights = {k: round(v / total_hits, 4) for k, v in counts.items() if v > 0}
    elif prior and prior.intent_weights:
        intent_weights = dict(prior.intent_weights)
    else:
        intent_weights = {}

    category_filter = next((k for k, v in counts.items() if v > 0), None)

    # Must-visit vs prefer POI extraction (aliases + catalog map)
    must_names = list(prior.must_visit_names) if prior else []
    prefer_names = list(prior.prefer_names) if prior else []
    must_ids = list(prior.must_visit_poi_ids) if prior else []
    prefer_ids = list(prior.prefer_poi_ids) if prior else []

    all_aliases: dict[str, tuple[str | None, str]] = {k: (None, v) for k, v in _KNOWN_POI_ALIASES.items()}
    if poi_aliases:
        for alias_folded, (pid, canonical_name) in poi_aliases.items():
            all_aliases[alias_folded] = (pid, canonical_name)

    is_must_context = bool(re.search(r"\b(?:bat buoc|nhat dinh|phai ghe|phai di|must visit|ghim)\b", folded))
    is_prefer_context = bool(re.search(r"\b(?:uu tien|thich|muon ghe|prefer)\b", folded))

    for alias_folded, (pid, canonical_name) in sorted(all_aliases.items(), key=lambda kv: -len(kv[0])):
        if len(alias_folded) >= 4 and alias_folded in folded:
            if is_must_context:
                if canonical_name not in must_names:
                    must_names.append(canonical_name)
                if pid and pid not in must_ids:
                    must_ids.append(pid)
            elif is_prefer_context or True:
                if canonical_name not in must_names and canonical_name not in prefer_names:
                    prefer_names.append(canonical_name)
                if pid and pid not in must_ids and pid not in prefer_ids:
                    prefer_ids.append(pid)

    # Buffer, wheelchair, rain, dietary, delay
    buffer_min = prior.buffer_min if prior else None
    m_buf = re.search(r"(?:du phong|buffer|tru hao)\s*(\d{1,3})\s*(?:phut|p|min)", folded)
    if m_buf:
        buffer_min = min(240, int(m_buf.group(1)))

    require_wheelchair = prior.require_wheelchair if prior else None
    if re.search(r"\b(?:xe lan|wheelchair|nguoi khuyet tat|nguoi lon tuoi|tiep can)\b", folded):
        require_wheelchair = True

    indoor_rain = prior.indoor_only_if_rain if prior else None
    if re.search(r"\b(?:trong nha|tranh mua|indoor|troi mua)\b", folded):
        indoor_rain = True

    dietary = list(prior.dietary_tags) if prior else []
    for tag, phrases in _DIETARY_KEYWORDS.items():
        if any(p in folded for p in phrases) and tag not in dietary:
            dietary.append(tag)

    delay_min: int | None = None
    m_delay = re.search(r"(?:tre|muon|delay(?:ed)?)\s+(\d{1,3})\s*(?:phut|p|min)", folded)
    if m_delay:
        delay_min = min(360, int(m_delay.group(1)))

    # Origin / destination extraction for route queries ("đi từ X đến Y")
    origin_text = prior.origin_text if prior else None
    dest_text = prior.destination_text if prior else None
    m_route = re.search(
        r"(?:đi\s+|di\s+)?(?:từ|tu)\s+(.+?)\s+(?:đến|den|tới|toi|sang|về|ve)\s+([^.,;?\n]+)",
        message,
        re.IGNORECASE,
    )
    if m_route:
        origin_text = m_route.group(1).strip()
        dest_text = m_route.group(2).strip()

    # Contradictions
    contradictions: list[str] = []
    if budget_err:
        contradictions.append(budget_err)
    if start_t and end_t:
        sh, sm = map(int, start_t.split(":"))
        eh, em = map(int, end_t.split(":"))
        if (eh, em) <= (sh, sm):
            contradictions.append("END_TIME_NOT_AFTER_START_TIME")
    if per_person_ambig:
        contradictions.append("BUDGET_PER_PERSON_NEEDS_GROUP_CONFIRMATION")

    # Missing required fields for full planning
    missing: list[str] = []
    if trip_date is None:
        missing.append("trip_date")
    if group_size is None:
        missing.append("group_size")
    if start_t is None or end_t is None:
        missing.append("time_window")
    if budget_vnd is None:
        missing.append("budget_vnd")

    visit = edit.visit or (prior.fixed_visit if prior else None)
    if visit:
        slot_locks.append(visit.start_time)
    merged_slot_locks = list(dict.fromkeys([*(prior.slot_lock_hints if prior else []), *slot_locks]))

    return ExtractedSlots(
        trip_date=trip_date,
        start_time=start_t,
        end_time=end_t,
        group_size=group_size,
        budget_vnd=budget_vnd,
        budget_per_person_ambiguous=per_person_ambig,
        budget_per_person_value=per_person_val,
        travel_mode=travel_mode,
        travel_mode_confirmed=travel_mode_confirmed,
        intent_weights=intent_weights,
        must_visit_names=must_names,
        prefer_names=prefer_names,
        must_visit_poi_ids=must_ids,
        prefer_poi_ids=prefer_ids,
        slot_lock_hints=merged_slot_locks,
        fixed_visit=visit,
        buffer_min=buffer_min,
        require_wheelchair=require_wheelchair,
        dietary_tags=dietary,
        indoor_only_if_rain=indoor_rain,
        delay_min=delay_min,
        query_time=query_t,
        origin_text=origin_text,
        destination_text=dest_text,
        category_filter=category_filter,
        contradictions=contradictions,
        missing_required=missing,
    )
