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

    return re.compile(rf"\b(?:{'|'.join(map(pattern, sorted(phrases, key=len, reverse=True)))})\b")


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
    "ngai:gui_xe": ("khó gửi xe", "khó đậu xe", "khó đỗ xe", "hard to park"),
    "an:chay": ("ăn chay", "món chay", "quán chay", "đồ chay", "cơm chay", "vegetarian", "vegan"),
    "nhip:thong_tha": ("thong thả", "thảnh thơi", "chậm rãi", "không vội", "slow pace", "easy pace", "relaxed pace", "leisurely",
                       "slowly"),
    "nhip:day": ("nhiều điểm", "nhiều nơi", "nhiều chỗ", "kín lịch", "lịch dày", "packed", "as much as possible",
                 "as many places as possible"),
}.items()}
# How far a refusal reaches is read in _attitude. An unclear one leaves the taste out: a missing wish beats the opposite one.
_NO = r"(?:không|khong|ko|hông|hổng|chẳng|chả|đừng|no|not|never|nor|neither|cannot|(?:do|does|did|is|are|was|were|ca|wo|would|should|could)n['’]?t)"
# These hold a "no" and refuse nothing. Matched without accents.
_NOT_A_REFUSAL = re.compile(
    r"\bkhong (?:gian|khi|chi|nhung|qua|hon|toi|xa|dat|mac|gap|voi|dong|ro|biet|sao|co gi|kho|kip)\b"
    r"|\b(?:khong|dung|cha|chang) (?:the |nen |duoc |co )?(?:thieu|quen|bo qua|bo lo)\b|\bkhong gi (?:bang|hon)\b|\bkhong (?:muon |thich )?(?:di )?(?:dau )?(?:qua )?xa\b"
    r"|\b(?:duoc|hay|phai|co) khong\b|\bkhong (?:nhi|a|vay|ta|ban oi|em oi|anh oi)\b"
    r"|\b(?:so|ngai|tranh) (?:troi )?(?:mua|xa|tre|muon|lanh|met|dong)\b|\bavoid (?:the )?(?:rain|sun|crowds?)\b"
    r"|\bnot (?:only|just|far|sure where|(?:more|less) than|over)\b|\bno (?:more|less) than\b|\bwhy not\b|\bno (?:rush|hurry)\b"
    r"|\bnot too (?!fond|keen|into|much|big)\w+|\b(?:don['’]?t|can['’]?t|cannot|never|not) (?:know|forget|miss|skip|wait|live without)\b"
    r"|\b(?:dang|buon) chan\b|\bchan qua\b|\bbo (?:ra|tui)\b"
)
_REFUSAL = re.compile(
    rf"\b(?:{_NO}|ghét|ghet|tránh|né|ít|đỡ|less|fewer|ngại|ngai|sợ|chán|khỏi|trừ|ngoài trừ|ngoại trừ|ngoai tru|bỏ|hết (?=thích|muốn|mê)|avoid|hates?|dislikes?|without|skip|remove"
    r"|except|anything but|tired of|sick of|(?P<instead>thay vì|thay vi|hơn|instead of|(?:rather |other )?than))\b"
)
# "không ngại", "don't mind": what follows is no worry, and no wish either.
_NO_WORRY = re.compile(
    rf"\b{_NO}(?:\s+\w+){{0,2}}?\s+(?:ngại|ngai|sợ|ghét|ghet|tránh|lo|mind|care|worry|worried|bothered|bother|afraid|scared|avoid|hate|vấn đề|van de|problem|issue)\b"
)
_WORRY = re.compile(r"(?:ngại|ngai|sợ|so|ghét|ghet|tránh|tranh|ít|it|đỡ|do)\s+")
_WANTS = re.compile(r"\b(?:thích|thich|muốn|muon|mê|cần|can|tìm|tim|like|likes|love|want|wants|prefer|need|enjoy|find|rather)\b")
_TURNS = re.compile(r"[.;!?\n]|\b(?:nhưng|mà|nên|thì|vì|chỉ|but|because|since|then|just|only|instead(?! of))\b")
_OR, _AND = re.compile(r"\b(?:hay(?! là\b| la\b)|hoặc|hoac|or(?! maybe\b| rather\b)|nor)\b"), re.compile(r"\b(?:và|va|and)\b|&")
# Between the items of one list nothing else stands.
_LIST_GLUE = re.compile(
    r"(?:[\s,&/]|\b(?:hay|hoặc|hoac|or|nor|và|va|and|quán|quan|các|cac|những|nhung|mấy|may|món|mon|đồ|do|chỗ|cho|nơi|noi|đi|di|ghé|ghe|xem|uống|uong"
    r"|ăn|an|bị|bi|a|the|any|to|go|going|visit|places?|see)\b)*"
)
_AFTER_ALL = re.compile(r"[^,.;!?\n]*\b(?:please|thôi|nhé|nha|instead|only|cũng được|thì được|is fine|ok|okay)\b")
_IS_FINE = re.compile(
    r"\s+(?:thì\s+|thi\s+)?(?:không sao|khong sao|cũng được|cung duoc|cũng ok|cũng không sao|không thành vấn đề|ok|okay|thoải mái"
    r"|(?:is|are)\s+(?:fine|ok|okay|no problem|not a problem|not an issue)|(?:does|do)n['’]?t (?:matter|bother))\b"
)
_REFUSED_AFTER = re.compile(
    rf"(?:\s+food)?\s+(?:(?:thì|thi)\s+)?(?:(?:mình|minh|tôi|toi|em|anh|i)\s+)?(?:{_NO}\s+(?:thích|thich|muốn|muon|ăn|an|uống|uong|đi|di|hợp|hop|like|want|drink|eat)"
    r"(?:\s+(?:được|duoc|lắm|lam|đâu|dau|nữa|nua|nhé|it|them))*\s*(?:$|[,.;!?])|(?:thì|thi)\s+(?:không|khong|thôi|thoi)\b"
    r"|(?:is|are)(?:\s+not|n['’]?t)\s+(?:for|my|our)\b)"
)
# Refusing one of these is not refusing to eat. Matched without accents.
_A_DISH = re.compile(r"chay|pho|bun|banh|com|lau|hu tieu|sang|trua|toi|breakfast|brunch|lunch|dinner")

# Company besides a partner or oneself, so the number of people is not known from the words.
_SOME = r"(?:\d+|một|mot|hai|ba|bốn|bon|mấy|may|vài|vai|các|cac|những|đám|nhóm|nhom|hội|cặp|cap|a|one|two|three|four|some|few|our|my|her|his|the)"
_CHILDREN = rf"(?:(?:{_SOME}\s+)?(?:đứa|dua)(?!\s+(?:mình|minh|tụi|tôi|em\b|bạn|ban))(?:\s+(?:con|nhỏ|nho|bé|be))?|con(?!\s+(?:đường|phố|hẻm|kênh))(?:\s+(?:gái|trai|nhỏ|nho))?|bé|cháu|kids?|child|children|son|daughter|baby)"
_WITH = r"(?:với|voi|và|va|hoặc|hoac|or|cùng|cung|thêm|them|rủ|dẫn|chở|,|&|\+|with|and|plus|bring(?:ing)?)"
_WITH_CHILDREN = re.compile(rf"(?:{_WITH}\s+(?:{_SOME}\s+)*|\b(?:\d+|hai|ba|mấy|may|two|three)\s+){_CHILDREN}\b")
_WITH_FRIENDS = re.compile(
    rf"{_WITH}\s+(?:{_SOME}\s+)*(?:(?:đứa|dua|người|nguoi|cặp|nhóm|nhom)\s+)?(?:bạn|ban|friends?|colleagues?)\b(?!\s+(?:gái|gai|trai|đời|gợi|goi|giúp|giup|tư|cho|chỉ|xem))"
)
_WITH_OTHERS = re.compile(
    rf"{_WITH}\s+(?:{_SOME}\s+)*(?:ba mẹ|bố mẹ|ba me|bo me|ông bà|ong ba|mẹ|bố|anh chị|chị|em gái|em trai|gia đình|gia dinh|parents?|mom|dad|mother|father"
    r"|brothers?|sisters?|family|người nữa|nguoi nua|others?|more people)\b"
)
_WHOLE_GROUP = re.compile(r"\b(?:nhóm|nhom|mọi người|moi nguoi|cả nhà|ca nha|everyone|the group)\b")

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
_NEXT_YEAR_DAYS = 180  # a day and month that have passed mean next year only when that is this near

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
    if re.search(r"\b(?:hom qua|yesterday)\b", folded):
        return today - timedelta(days=1)
    if re.search(r"\b(?:ngay kia|ngay mot|day after tomorrow)\b", folded):
        return today + timedelta(days=2)
    if re.search(r"\b(?:ngay mai|(?:sang|trua|chieu|toi|dem|khuya) mai|tomorrow)\b|^\s*mai\b", folded):
        return today + timedelta(days=1)

    # A date said in numbers. Clock times such as "09:00-15:00" hold a dash too.
    if iso := re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", folded):
        year, month, day = iso.groups()
    elif dmy := re.search(r"(?<![\d:/h-])(\d{1,2})(?:[/-]|\s+thang\s+)(\d{1,2})(?:(?:[/-]|\s+nam\s+)(20\d{2}))?(?![\d:/h])" + _NOT_A_COUNT, folded):
        day, month, year = dmy.groups()
    else:
        day = month = year = None
    if day and (day, month) != ("24", "7"):  # "mở 24/7"
        try:
            said = date(int(year or today.year), int(month), int(day))
            if year is None and said < today:
                next_year = said.replace(year=said.year + 1)
                return next_year if (next_year - today).days <= _NEXT_YEAR_DAYS else said
            return said
        except ValueError:
            pass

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
    return None


def _extract_group_size(folded: str) -> tuple[int | None, int | None]:
    """The number of people in all, or else how many join ("thêm 1 người bạn"): 0 when they only come along ("với 3 người bạn")."""
    num_pat = r"(\d{1,2}|mot|hai|ba(?! m[ea]\b)|bon|tu|nam|sau|bay|tam|chin|muoi)"
    joining: int | None = None
    for m in re.finditer(
        rf"\b(?:(them|voi|cung|va|ru|with|and|plus)\s+)?{num_pat}\s*(?:nguoi|khach|ban|thanh vien|pax|people|persons)\b(\s+(?:ban|nua|khac|more)\b)?", folded,
    ):
        val = int(m[2]) if m[2].isdigit() else _NUMBER_WORDS[m[2]]
        if not 1 <= val <= 50:
            continue
        if m[1] and (m[1] in ("them", "plus") or m[3] or m[0].endswith("ban")):
            joining = val if m[1] in ("them", "plus") else 0
        else:
            return val, None
    if m := re.search(rf"\b(?:nhom|gia dinh|team)\s+{num_pat}\b", folded):
        val = int(m[1]) if m[1].isdigit() else _NUMBER_WORDS[m[1]]
        if 1 <= val <= 50:
            return val, None
    return None, joining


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


# A bare number before one of these counts something: "từ 2 đến 3 người".
_COUNTED = r"\s*(?:nguoi|khach|people|persons|pax|friends|kids|k|tr|trieu|ngan|nghin|diem|noi|quan|mon|places|stops|ngay|tieng|days|hours|km|phut|min)\b"
_NOT_A_COUNT = rf"(?!{_COUNTED})"


def _plain_clocks(spoken: str, *, part_named: bool) -> str:
    """The hours as "19:00" or "7h", without accents. English gives them no mark: "from 7 to 10", "at 8"."""
    text = re.sub(r"\b(to|until|till|by|before|from|at|đến|tới)\s+noon\b", r"\1 12:00", spoken)
    text = re.sub(r"\b(sáng|trưa|trua|chiều|chieu|tối|đêm|khuya)\s+(\d{1,2}\s*(?:h|giờ|gio|:)\s*(?:\d{2}\b)?)", r"\2 \1 ", text)  # "đến tối 9h"
    text = re.sub(r"\btới\b", "đến", text)  # "tôi", "tối" and "tới" are all "toi" without accents
    text = re.sub(r"\bbetween\s+(\S+)\s+and\b", r"from \1 to", text)
    text = re.sub(r"\b(\d{1,2}) o['’]?clock\b", r"\1h", text)

    def both_pm(match: re.Match[str]) -> str:
        """ "7-10pm" is 19:00 to 22:00, "9-3pm" is 09:00 to 15:00."""
        start, end = int(match[1]), int(_to_24h(_CLOCK_WITH_PART.match(match[4]))[:2])
        return f"{start + 12}:{match[2] or '00'}{match[3]}{match[4]}" if start < 12 and start + 12 < end else match[0]

    text = re.sub(
        rf"\b(\d{{1,2}})(?:\s*(?:h|giờ|gio|:)\s*(\d{{2}})?)?(\s*(?:-|–|to|đến|den|toi)\s*)((?:{_CLOCK_WITH_PART.pattern}))", both_pm, text,
    )
    text = fold_vn(_CLOCK_WITH_PART.sub(_to_24h, text))
    dash = r"|-|–" if part_named else ""
    lead = r"" if part_named else r"\bfrom\s+"

    def marked(match: re.Match[str]) -> str:
        """ "from 9 to 5" ends in the afternoon."""
        start, end = int(match[2]), int(match[4])
        return f"{match[1]}{start}h{match[3]}{end + 12 if end <= start < 12 and not part_named else end}h"

    text = re.sub(
        rf"(?<![\d:/-])({lead})(\d{{1,2}})(\s*(?:to|until{dash})\s*)(\d{{1,2}})\b(?![:/-]\d){_NOT_A_COUNT}(?!\s*(?:h|gio)\b)", marked, text,
    )
    return re.sub(
        r"\b(at|from|after|before|by|until|till)\s+(\d{1,2})(?=\s*(?:$|[,.;!?]|(?:to|until|till|tonight|tomorrow|with|for|on|this|and)\b))", r"\1 \2h", text,
    )


def _extract_times(folded: str) -> tuple[str | None, str | None, str | None, list[str]]:
    """Returns (start_time, end_time, query_time, slot_lock_hints)."""
    contradictions_or_slots: list[str] = []
    time_atom = r"(?P<h>\d{1,2})\s*(?:(?::|h|gio)\s*(?P<m>\d{2})?|(?P<half>gio\s*ruoi|h\s*ruoi))"

    # Explicit range: `tu 9h den 15h`, `9h-12h`, `09:00 - 17:00`, `9h30 toi 16h`
    # Strip ISO & dd/mm dates first so date dashes never shadow time ranges!
    time_text = re.sub(r"\b20\d{2}-\d{1,2}-\d{1,2}\b", " ", folded)
    time_text = re.sub(r"(?<![\d:/h-])\d{1,2}[/-]\d{1,2}(?:[/-]20\d{2})?(?![\d:/h])", " ", time_text)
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
        if re.search(r"[^\dh:]\s*\d{1,2}$", raw_span) and re.match(_COUNTED, time_text[clean_range.end():]):
            continue
        if int(s_h) <= 23 and int(e_h) <= 23:
            start_t = _parse_clock_str(s_h, s_m, bool(s_r))
            end_t = _parse_clock_str(e_h, e_m, bool(e_r))
            break

    if start_t is None:
        m_start = re.search(
            rf"\b(?:bat dau|xuat phat|khoi hanh|di luc|tu|sau|from|after)\s+(?:luc\s+)?{time_atom}",
            time_text,
        )
        if m_start:
            start_t = _parse_clock_str(m_start.group("h"), m_start.group("m"), bool(m_start.group("half")))
    if end_t is None:
        m_end = re.search(
            rf"(?:\b(?:phai ve|ket thuc|tro ve|den|den luc|toi luc|until|till|by|before)|(?<!xuat phat )(?<!khoi hanh )(?<!di )\btruoc)\s+{time_atom}",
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
    def parts(text: str) -> list[tuple[int, int]]:
        text = _NOT_A_PERIOD.sub(" ", text)
        if text != fold_vn(text):  # typed with accents, so these words are not "tối" and "sáng" missing theirs
            text = re.sub(r"\b(?:tôi|tới|sang)\b", " ", text)
        return [(first, last) for words, first, last in _PERIODS if words.search(text)]

    named = parts(spoken)
    clocks = _plain_clocks(spoken, part_named=bool(named))
    start, end, query, locks = _extract_times(clocks)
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
    # "về trước 9h tối" names the evening for the clock only, so a start said earlier stays; "tối nay đến 11h" begins in the evening.
    if end and (start or (known_start and not parts(_CLOCK_WITH_PART.sub(" ", spoken)))):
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


def _attitudes(text: str) -> dict[str, set[str]]:
    """What the message holds of each taste code: "wish", "refused", "fine" (no worry) or "unclear".

    Read from left to right. A refusal covers what follows it up to the next turn in the sentence, and every item of a list.
    """
    plain = "".join(fold_vn(ch)[:1] or "z" for ch in text)  # the same length as the text
    text = re.sub(r"\band so on\b", " " * 9, text)  # "sợ ồn" without accents
    calm = text
    for harmless in _NOT_A_REFUSAL.finditer(plain):
        calm = calm[:harmless.start()] + "z" * len(harmless[0]) + calm[harmless.end():]
    found: dict[str, set[str]] = {}
    last: tuple[str, str] | None = None  # the attitude and group of the mention before this one
    here, end, before = 0, 0, None
    for match, code in sorted(
        ((match, code) for code, words in _TASTE_WORDS.items() for match in words.finditer(text)), key=lambda item: item[0].start(),
    ):
        group = code.split(":")[0]
        if match.start() >= end:  # words that share letters, as "món chay" does for two codes, are one mention
            here, before = end, last
        lead = _WORRY.match(match[0]) if group == "ngai" else None  # "ngại ồn": the refusal is part of the phrase
        attitude = _attitude(calm[here:match.start() + (lead.end() if lead else 0)], group, before, text[match.end():])
        if attitude in ("refused", "swapped") and code == "gu:an_uong" and _A_DISH.search(fold_vn(match[0])):
            attitude = "unclear"
        found.setdefault(code, set()).add("refused" if attitude == "swapped" else attitude)
        last, end = (attitude, group), max(end, match.end())
    return found


def _attitude(gap: str, group: str, before: tuple[str, str] | None, after: str) -> str:
    """The attitude to a thing, from the words since the mention before it and the words after it."""
    if group == "ngai" and _IS_FINE.match(after):
        return "fine"
    refusals = list(_REFUSAL.finditer(gap))
    if refusals:
        refusal = refusals[-1]
        rest = gap[refusal.end():]
        joined = _AND.search(rest)
        if not (_TURNS.search(rest) or "," in rest or (joined and _WANTS.search(rest[joined.end():]))):
            if any(worry.end() >= refusal.end() for worry in _NO_WORRY.finditer(gap)):
                return "fine"
            return "swapped" if refusal["instead"] else "refused"
    elif before and before[0] != "wish" and not _TURNS.search(gap):
        attitude, old_group = before
        alike, listed = group == old_group, bool(_LIST_GLUE.fullmatch(gap))
        if _OR.search(gap) and (listed or group != "ai"):
            return attitude
        if group != "ai" and not _WANTS.search(gap):
            if "," in gap:
                if alike and listed and attitude != "swapped" and not _AFTER_ALL.match(after):
                    return "unclear"
            elif _AND.search(gap):
                return attitude if listed and (alike or group == "ngai") else "unclear"
            elif old_group != "ngai":
                return "unclear"
    if _REFUSED_AFTER.match(after):
        return "refused"
    if group == "ngai" and _WANTS.search(re.split(r"[,.;!?\n]", gap)[-1]):  # "thích chỗ ồn ào"
        return "unclear"
    return "wish"


def _read_taste(text: str, prior: TripTaste | None) -> TripTaste | None:
    """What the message says about taste on top of `prior`. None as long as nothing was said."""
    said: dict[str, list[str]] = {}
    refused: dict[str, list[str]] = {}
    found = _attitudes(text)
    for code in _TASTE_WORDS:
        attitudes = found.get(code, set())
        group, name = code.split(":")
        if "wish" in attitudes or (group == "ngai" and "refused" in attitudes):
            said.setdefault(group, []).append(name)
        elif ("fine" if group == "ngai" else "refused") in attitudes:
            refused.setdefault(group, []).append(name)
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


def _company(text: str, taste: TripTaste | None, prior: ExtractedSlots | None, folded: str) -> tuple[TripTaste | None, int | None]:
    """Who comes along and how many they are. "Couple" and "alone" give the number only when nobody else is named."""
    size, joining = _extract_group_size(folded)
    alone = {"mot_minh": 1, "cap_doi": 2}
    company, old_company = (t.companions if t else None for t in (taste, prior.taste if prior else None))
    crowd = joining is not None
    if company in alone:
        children, friends = _WITH_CHILDREN.search(text), _WITH_FRIENDS.search(text)
        crowd = bool(crowd or children or friends or _WITH_OTHERS.search(text) or (company == "mot_minh" and _WHOLE_GROUP.search(text)))
        if crowd or (size and size != alone[company]):
            company = "gia_dinh" if children else "ban_be" if friends else None
            taste = taste.model_copy(update={"companions": company})
            if not (prior and prior.taste) and taste == TripTaste():
                taste = None
    if size is None:
        if joining and prior and prior.group_size:
            size = min(50, prior.group_size + joining)
        elif not crowd and company != old_company and (company in alone or old_company in alone):
            size = alone.get(company)
        elif not crowd and prior:
            size = prior.group_size
    return taste, size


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

    trip_date = _extract_vn_date(folded, local_now.date()) or (prior.trip_date if prior else None)
    date_passed = trip_date is not None and trip_date < local_now.date()
    if date_passed:
        trip_date = None
    taste, group_size = _company(spoken, _read_taste(without_landmarks, prior.taste if prior else None), prior, folded)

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
    if date_passed:
        contradictions.append("DATE_PASSED")
    if window_passed:
        contradictions.append("TIME_WINDOW_PASSED")
    if start_t and end_t and _minutes(end_t) <= _minutes(start_t):
        contradictions.append("END_TIME_NOT_AFTER_START_TIME")
    elif start_t and end_t and _minutes(end_t) - _minutes(start_t) < max(_SHORTEST_TRIP_MIN, (buffer_min or 0) + 1):
        contradictions.append("TIME_WINDOW_TOO_SHORT")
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
