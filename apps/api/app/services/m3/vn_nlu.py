"""M3-04: Vietnamese-first structured slot extractor (diacritics, aliases, money, time, VN dates, validation)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.schemas.m3_chat import ExtractedSlots
from app.schemas.m5_planner import TripTaste
from app.services.m3.intents import fold_vn

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_NUMBER_WORDS = {
    "mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4,
    "nam": 5, "sau": 6, "bay": 7, "tam": 8, "chin": 9, "muoi": 10,
}


def _phrases(*phrases: str) -> re.Pattern[str]:
    """Match whole words. A phrase of several words also matches when typed without accents; a single word only as written,
    because one word without accents often means something else ("tối" and "tôi" are both "toi")."""
    def pattern(phrase: str) -> str:
        words = phrase.split()
        if len(words) == 1:
            return re.escape(phrase)
        return r"\s+".join(f"(?:{re.escape(word)}|{re.escape(fold_vn(word))})" for word in words)

    return re.compile(rf"\b(?:{'|'.join(map(pattern, phrases))})\b")


# What people write for each taste code. Words to codes only: m5/taste.py decides which places a code means.
# The first "ai" code found wins, so "bạn gái" (couple) comes before "với bạn" (friends).
_TASTE_WORDS: dict[str, re.Pattern[str]] = {code: _phrases(*words) for code, words in {
    "ai:nguoi_lon": ("ba mẹ", "bố mẹ", "cha mẹ", "ba má", "ông bà", "với mẹ", "người lớn tuổi", "người già", "người cao tuổi",
                     "parents", "grandparents", "elderly", "older people", "my mom", "my dad", "my mother", "my father"),
    "ai:gia_dinh": ("có bé", "cho bé", "em bé", "các bé", "trẻ em", "trẻ con", "trẻ nhỏ", "con nhỏ", "con nít", "với con",
                    "vợ con", "gia đình", "family", "kid", "kids", "child", "children", "baby", "toddler", "my son", "my daughter"),
    "ai:cap_doi": ("người yêu", "bạn gái", "bạn trai", "cặp đôi", "đi đôi", "hẹn hò", "vợ chồng", "với vợ", "với chồng",
                   "vợ mình", "chồng mình", "vợ tôi", "chồng tôi", "couple", "girlfriend", "boyfriend", "wife", "husband",
                   "partner", "date night", "on a date", "honeymoon"),
    "ai:nhom_dong": ("nhóm đông", "đoàn đông", "cả công ty", "nhóm công ty", "đồng nghiệp", "team building", "large group", "big group", "colleagues"),
    "ai:ban_be": ("bạn bè", "nhóm bạn", "hội bạn", "đám bạn", "với bạn", "cùng bạn", "friend", "friends"),
    "ai:mot_minh": ("một mình", "1 mình", "solo", "alone", "by myself", "just me"),
    "gu:an_uong": ("ăn uống", "ẩm thực", "món ngon", "món ăn", "đồ ăn", "ăn gì", "ăn ngon", "ăn vặt", "quán ăn", "nhà hàng",
                   "ăn sáng", "ăn trưa", "ăn tối", "quán chay", "món chay", "cơm chay", "phở", "ăn phở", "quán phở", "bún", "ăn bún",
                   "quán bún", "bánh mì", "bánh xèo", "cơm tấm", "hủ tiếu", "ăn lẩu", "food", "foodie", "eat", "eating",
                   "restaurant", "restaurants", "breakfast", "brunch", "lunch", "dinner"),
    "gu:ca_phe": ("cà phê", "cafe", "cafes", "café", "cafés", "coffee", "trà sữa", "quán nước", "tiệm trà"),
    "gu:nhau": ("nhậu", "đi nhậu", "quán nhậu", "nhậu nhẹt", "bia", "beer", "beers", "drinks"),
    "gu:bar_nhac": ("bar", "bars", "pub", "pubs", "rooftop", "cocktail", "cocktails", "nhạc sống", "nghe nhạc", "live music", "jazz",
                    "acoustic"),
    "gu:lich_su": ("lịch sử", "di tích", "di sản", "bảo tàng", "văn hóa", "văn hoá", "history", "historic", "historical", "museum",
                   "museums", "heritage", "culture", "cultural"),
    "gu:nghe_thuat": ("nghệ thuật", "mỹ thuật", "triển lãm", "phòng tranh", "xem kịch", "art", "arts", "gallery", "galleries",
                      "exhibition", "theatre", "theater"),
    "gu:tam_linh": ("tâm linh", "chùa", "đi chùa", "ngôi chùa", "viếng chùa", "lễ chùa", "nhà thờ", "đền", "temple", "temples",
                    "pagoda", "pagodas", "church", "churches", "spiritual"),
    "gu:thien_nhien": ("thiên nhiên", "công viên", "cây xanh", "nature", "a park", "the park", "parks", "garden", "gardens",
                       "green space"),
    "gu:chup_anh": ("chụp ảnh", "chụp hình", "sống ảo", "check in", "check-in", "ngắm cảnh", "tham quan", "địa danh", "photo",
                    "photos", "photography", "sightseeing", "landmark", "landmarks"),
    "gu:mua_sam": ("mua sắm", "chợ", "chợ đêm", "lưu niệm", "trung tâm thương mại", "shopping", "market", "markets",
                   "souvenir", "souvenirs", "mall"),
    "gu:vui_choi": ("vui chơi", "giải trí", "trò chơi", "karaoke", "bowling", "xem phim", "board game", "board games", "games",
                    "entertainment", "movie"),
    "gu:the_thao": ("thể thao", "chạy bộ", "đạp xe", "cầu lông", "đá bóng", "leo núi", "gym", "sport", "sports", "running", "cycling",
                    "swimming", "climbing", "badminton", "tennis"),
    "gu:handicraft": ("thủ công", "gốm", "làm gốm", "nặn gốm", "xưởng gốm", "thêu", "sơn mài", "làm nước hoa", "workshop", "workshops",
                      "handicraft", "handicrafts", "crafts", "pottery", "ceramics"),
    "gu:relaxation": ("thư giãn", "nghỉ ngơi", "trà thảo mộc", "spa", "massage", "relax", "relaxing", "relaxation", "unwind"),
    "la:lan_dau": ("lần đầu tới", "lần đầu đến", "lần đầu ghé", "lần đầu vào", "first time", "first visit"),
    "la:moi_toi": ("mới chuyển tới", "mới chuyển đến", "mới chuyển vào", "mới dọn tới", "mới dọn đến", "new in town", "just moved"),
    "la:o_lau": ("ở sài gòn lâu", "ở đây lâu", "sống ở sài gòn", "là người sài gòn", "i live here", "living here"),
    "kk:yen_tinh": ("yên tĩnh", "yên bình", "ít người", "vắng người", "tránh đông", "không đông", "quiet", "calm", "peaceful"),
    "kk:dong_vui": ("đông vui", "náo nhiệt", "sôi động", "nhộn nhịp", "lively", "buzzing", "vibrant"),
    "ngai:xep_hang": ("xếp hàng", "chờ lâu", "đợi lâu", "queue", "queues", "queuing", "long lines"),
    "ngai:nang_nong": ("nắng nóng", "ngại nắng", "sợ nắng", "tránh nắng", "ngại nóng", "sợ nóng", "tránh nóng", "heat", "too hot"),
    "ngai:ket_xe": ("kẹt xe", "tắc đường", "traffic"),
    "ngai:on": ("ồn", "ồn ào", "ngại ồn", "sợ ồn", "ghét ồn", "tránh ồn", "ít ồn", "đỡ ồn", "noise", "noisy", "loud"),
    "ngai:chat_chem": ("chặt chém", "overpriced", "tourist trap", "tourist traps", "rip off", "rip-off"),
    "ngai:gui_xe": ("khó gửi xe", "khó đậu xe", "khó đỗ xe", "chỗ gửi xe", "chỗ đậu xe", "hard to park", "parking"),
    "an:chay": ("ăn chay", "món chay", "quán chay", "đồ chay", "cơm chay", "vegetarian", "vegan"),
    "nhip:thong_tha": ("thong thả", "thảnh thơi", "chậm rãi", "không vội", "slow pace", "easy pace", "relaxed pace", "leisurely",
                       "slowly"),
    "nhip:day": ("nhiều điểm", "nhiều nơi", "nhiều chỗ", "kín lịch", "lịch dày", "packed", "as much as possible",
                 "as many places as possible"),
}.items()}
# "không thích cà phê", "don't like museums": the words that may stand between the refusal and the thing refused.
_REFUSED = re.compile(
    r"\b(?:không|khong|đừng|ghét|ghet|tránh|ngại|ngai|khỏi|no|not|never|avoid|hate|without|dont|\w+n['’]t)"
    r"(?:\s+(?:thích|thich|muốn|muon|cần|can|đi|di|ăn|an|uống|uong|xem|ghé|ghe|like|want|need|to|go|any|the))*\s+$"
)

# Minutes after midnight of each part of the day.
_PERIODS: list[tuple[re.Pattern[str], int, int]] = [
    (_phrases(*words, *(f"{prefix} {word}" for word in vi for prefix in ("buổi", "bữa", "ăn")),
              *(f"{word} {suffix}" for word in vi for suffix in ("nay", "mai", "thứ", "chủ nhật"))), start, end)
    for vi, words, start, end in [
        (("sáng",), ("sáng", "morning", "breakfast"), 8 * 60, 11 * 60 + 30),
        (("trưa",), ("trưa", "trua", "noon", "lunch", "lunchtime"), 11 * 60, 14 * 60),
        (("chiều",), ("chiều", "chieu", "afternoon"), 13 * 60 + 30, 17 * 60 + 30),
        (("tối",), ("tối", "tonight", "evening", "dinner", "tomorrow night", "friday night", "saturday night", "sunday night"),
         18 * 60, 22 * 60),
        (("khuya", "đêm"), ("khuya", "đêm", "late night", "late at night", "midnight"), 21 * 60, 23 * 60 + 59),
    ]
]
# The same words where they do not name a time.
_NOT_A_PERIOD = re.compile(
    r"\bánh sáng\b|\bsáng tạo\b|\btối (?:đa|thiểu|giản|ưu)\b|\b(?:chợ|cho|qua) (?:đêm|dem)\b|\b(?:đổi|doi|chuyển|chuyen) sang\b"
)
_SHORTEST_TRIP_MIN = 90

_DIETARY_KEYWORDS: dict[str, tuple[str, ...]] = {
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
    if re.search(r"\b(?:(?:hom|sang|trua|chieu|toi|dem|khuya) nay|today|tonight|this (?:morning|afternoon|evening))\b", folded):
        return today
    if re.search(r"\b(?:ngay kia|ngay mot|day after tomorrow)\b", folded):
        return today + timedelta(days=2)
    if re.search(r"\b(?:ngay mai|(?:sang|trua|chieu|toi|dem|khuya) mai|tomorrow)\b|^\s*mai\b", folded):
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
        "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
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
    num_pat = r"(\d{1,2}|mot|hai|ba(?! m[ea]\b)|bon|tu|nam|sau|bay|tam|chin|muoi)"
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


# "7h tối", "9 giờ sáng", "7:30pm". Plain "toi" is left out: "12 gio toi o dau" asks where I am.
_CLOCK_WITH_PART = re.compile(
    r"\b(\d{1,2})(?:\s*(?:h|giờ|gio|:)\s*(\d{2})?\s*(sáng|sang|trưa|trua|chiều|chieu|tối|đêm|khuya)\b(?!\s*\d)|(?::(\d{2}))?\s*(am|pm)\b)"
)


def _to_24h(match: re.Match[str]) -> str:
    hour, minute, part = int(match[1]), match[2] or match[4] or "00", fold_vn(match[3] or match[5])
    night = part in ("toi", "dem", "khuya")
    if night and hour == 12:
        return "23:59"
    if part == "am":
        hour %= 12
    elif hour < 12 and part != "sang" and not (part == "trua" and hour >= 10) and not (night and hour < 5):
        hour += 12
    return f"{hour:02d}:{minute}"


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
        r"(\d{1,2})(?:\s*(?::|h|gio)\s*(\d{2})?|\s*(?:h|gio)\s*(ruoi))?(?=\s|$|[.,;?!])",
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


def _minutes(clock: str) -> int:
    hour, minute = map(int, clock.split(":"))
    return hour * 60 + minute


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _time_window(spoken: str, known_start: str | None) -> tuple[str | None, str | None, str | None, list[str]]:
    """_extract_times, with the hours of a part of the day ("tối nay", "Saturday morning") for the ends left unsaid."""
    clocks = fold_vn(_CLOCK_WITH_PART.sub(_to_24h, spoken))
    start, end, query, locks = _extract_times(clocks)
    text = _NOT_A_PERIOD.sub(" ", spoken)
    if text != fold_vn(text):  # typed with accents, so these words are not "tối" and "sáng" missing theirs
        text = re.sub(r"\b(?:tôi|tới|sang)\b", " ", text)
    named = [(first, last) for words, first, last in _PERIODS if words.search(text)]
    if not named or query:
        return start, end, query, locks
    first, last = min(n[0] for n in named), max(n[1] for n in named)

    def at(clock: str) -> str:
        """ "tối nay 7h" is 19:00."""
        minutes = _minutes(clock)
        later = minutes + 12 * 60
        return _clock(later) if minutes < 12 * 60 and first >= 11 * 60 and first - 60 <= later <= last + 60 else clock

    if start is None and end is None and (said := re.search(r"\b(\d{1,2})\s*(?::|h|gio)\s*(\d{2})?\b", clocks)):
        alone = _parse_clock_str(said[1], said[2])
        if alone and first - 60 <= _minutes(at(alone)) < last:
            start = alone
    end = end and at(end)
    if start and not (end and _minutes(start) < _minutes(end) <= _minutes(at(start))):  # "từ 9h, về trước 9h tối"
        start = at(start)
    if end and (start or known_start):
        return start, end, query, locks
    window = (_minutes(start) if start else first, _minutes(end) if end else last)
    if window[1] - window[0] < _SHORTEST_TRIP_MIN:  # "tối nay từ 21h": until when?
        return start, end, query, locks
    return _clock(window[0]), _clock(window[1]), query, locks


def _spoken(message: str) -> str:
    return unicodedata.normalize("NFC", message).lower()


def _without_landmarks(spoken: str) -> str:
    """The message without the landmarks it names: "gần Nhà thờ Đức Bà" does not ask for churches."""
    plain = fold_vn(spoken)
    if len(plain) != len(spoken):
        return spoken
    for alias in _KNOWN_POI_ALIASES:
        for found in re.finditer(rf"\b{alias}\b", plain):
            spoken = spoken[:found.start()] + " " * len(alias) + spoken[found.end():]
    return spoken


def _read_taste(text: str, prior: TripTaste | None) -> TripTaste | None:
    """What the message says about taste on top of `prior`. None as long as nothing was said."""
    said: dict[str, list[str]] = {}
    refused: dict[str, list[str]] = {}
    for code, words in _TASTE_WORDS.items():
        group, name = code.split(":")
        found = [group != "ngai" and bool(_REFUSED.search(text[:match.start()])) for match in words.finditer(text)]
        if found:
            (refused if all(found) else said).setdefault(group, []).append(name)
    if not said and not refused:
        return prior
    old = prior or TripTaste()

    def merged(group: str, before: list[str]) -> list[str]:
        return [name for name in dict.fromkeys([*before, *said.get(group, [])]) if name not in refused.get(group, [])]

    def latest(group: str, before: str | None) -> str | None:
        return said[group][0] if group in said else None if before in refused.get(group, []) else before

    taste = TripTaste(
        companions=latest("ai", old.companions), likes=merged("gu", old.likes), identity=latest("la", old.identity),
        vibe=said.get("kk") or merged("kk", old.vibe), avoid=merged("ngai", old.avoid),
        vegetarian="an" in said or (old.vegetarian and "an" not in refused), pace=latest("nhip", old.pace) or "vua",
    )
    return taste if prior or taste != TripTaste() else None


def extract_vietnamese_slots(
    message: str,
    *,
    prior: ExtractedSlots | None = None,
    now: datetime | None = None,
    poi_aliases: dict[str, tuple[str, str]] | None = None,
) -> ExtractedSlots:
    """Extract structured Vietnamese travel constraints and merge safely with confirmed prior state.

    - Never overwrites confirmed prior fields unless the new message explicitly mentions them.
    - Never guesses missing trip_date or budget_vnd.
    - `now` decides what "tối nay" is, in Vietnam's time, and which hours of today are already gone.
    - Flags contradictions (e.g. start_time >= end_time, negative budget, ambiguous per-person budget).
    """
    local_now = (now or datetime.now(VN_TZ)).astimezone(VN_TZ)
    folded = fold_vn(message)
    spoken = _spoken(message)
    without_landmarks = _without_landmarks(spoken)

    said_date = _extract_vn_date(folded, local_now.date())
    trip_date = said_date or (prior.trip_date if prior else None)
    old_taste = prior.taste if prior else None
    taste = _read_taste(without_landmarks, old_taste)

    group_size = _extract_group_size(folded)
    if group_size is None:
        company, old_company = (t.companions if t else None for t in (taste, old_taste))
        known = {"mot_minh": 1, "cap_doi": 2}
        if company != old_company and (company in known or old_company in known):
            group_size = known.get(company)
        elif prior:
            group_size = prior.group_size

    budget_vnd, per_person_ambig, per_person_val, budget_err = _extract_budget(folded)
    # If user explicitly confirmed total budget or converted per-person when group_size known?
    # Spec M3-04: validate instead of guessing -> keep per_person_ambig=True so clarifier confirms!
    if budget_vnd is None and not per_person_ambig and prior:
        budget_vnd = prior.budget_vnd
        per_person_ambig, per_person_val = prior.budget_per_person_ambiguous, prior.budget_per_person_value

    start_t, end_t, query_t, slot_locks = _time_window(spoken, prior.start_time if prior else None)
    if start_t is None and prior:
        start_t = prior.start_time
    if end_t is None and prior:
        end_t = prior.end_time

    window_passed = False
    # Only a message that moves the trip: a question asked on the way must not change it.
    moved = prior is None or (trip_date, start_t, end_t) != (prior.trip_date, prior.start_time, prior.end_time)
    if moved and trip_date == local_now.date() and start_t and end_t and _minutes(start_t) < _minutes(end_t):
        # The next quarter of an hour, counting the seconds.
        soonest = -(-(local_now.hour * 3600 + local_now.minute * 60 + local_now.second) // 900) * 15
        if _minutes(start_t) < soonest:
            window_passed = _minutes(end_t) - soonest < _SHORTEST_TRIP_MIN
            if window_passed:
                trip_date = None  # the hours stay: they may suit another day
            else:
                start_t = _clock(soonest)

    # Travel mode
    mode_map = {
        "walking": ("di bo", "bo hanh", "walking", "walk"),
        "motorcycle": ("xe may", "xe gan may", "motorcycle", "motorbike"),
        "car": ("o to", "xe hoi", "taxi", "grab car", "car"),
        "transit": ("xe buyt", "bus", "metro", "tau dien", "transit"),
    }
    travel_mode = prior.travel_mode if prior else None
    travel_mode_confirmed = prior.travel_mode_confirmed if prior else False
    mode_text = fold_vn(without_landmarks)
    for mode_key, phrases in mode_map.items():
        if re.search(rf"\b(?:{'|'.join(phrases)})\b", mode_text):
            travel_mode = mode_key  # type: ignore[assignment]
            travel_mode_confirmed = True
            break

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
    if re.search(r"\b(?:xe lan|wheelchair|nguoi khuyet tat|tiep can)\b", folded):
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
    if window_passed:
        contradictions.append("TIME_WINDOW_PASSED")
    if start_t and end_t and _minutes(end_t) <= _minutes(start_t):
        contradictions.append("END_TIME_NOT_AFTER_START_TIME")
    if per_person_ambig:
        contradictions.append("BUDGET_PER_PERSON_NEEDS_GROUP_CONFIRMATION")

    # Missing required fields for full planning. A missing budget is assumed, and said, by the orchestrator.
    missing: list[str] = []
    if trip_date is None:
        missing.append("trip_date")
    if group_size is None:
        missing.append("group_size")
    if start_t is None or end_t is None:
        missing.append("time_window")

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
        intent_weights=dict(prior.intent_weights) if prior else {},  # from saved preferences only
        taste=taste,
        must_visit_names=must_names,
        prefer_names=prefer_names,
        must_visit_poi_ids=must_ids,
        prefer_poi_ids=prefer_ids,
        slot_lock_hints=merged_slot_locks,
        buffer_min=buffer_min,
        require_wheelchair=require_wheelchair,
        dietary_tags=dietary,
        indoor_only_if_rain=indoor_rain,
        delay_min=delay_min,
        query_time=query_t,
        origin_text=origin_text,
        destination_text=dest_text,
        contradictions=contradictions,
        missing_required=missing,
    )
