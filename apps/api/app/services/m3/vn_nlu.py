"""M3-04: Vietnamese-first structured slot extractor (diacritics, aliases, money, time, VN dates, validation)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.schemas.m3_chat import ExtractedSlots
from app.schemas.m5_planner import TripTaste
from app.services.m3.intents import CONDITIONAL_RAIN, fold_vn
from app.services.chat_edits import ENGLISH_NUMBERS as _ENGLISH_NUMBERS, NUMBER_WORDS as _NUMBER_WORDS, blank_dates, names_class, parse_edit, without_class

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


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
                   "và vợ", "và chồng", "cùng vợ", "cùng chồng", "vợ mình", "chồng mình", "vợ tôi", "chồng tôi", "couple", "girlfriend", "boyfriend", "wife", "husband",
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
    "gu:nghe_thuat": ("nghệ thuật", "mỹ thuật", "triển lãm", "phòng tranh", "xem kịch", "xem ảnh", "art", "arts", "gallery", "galleries",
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
# These hold a "no" and refuse nothing. Exact idioms only, with what follows them: a verb of going or avoiding never belongs here.
_NOT_A_REFUSAL = re.compile(
    r"\bkhong (?:gian|khi|chi|nhung|xa|dat|mac|sao|ro)\b|\bkhong biet\b(?! (?:uong|nhau|choi))|\bkhong (?:qua|hon|toi) (?=\d)|\bkhong (?:muon |thich )?di (?:dau )?(?:qua )?xa\b"
    r"|\b(?:khong|dung|cha|chang) (?:the |nen |duoc |co )?(?:thieu|quen|bo qua|bo lo)\b|\bkhong (?:co )?gi (?:bang|hon)\b"
    r"|\b(?:duoc|hay|phai|co) khong\b|\bkhong (?:nhi|a|vay|ta|ban oi|em oi|anh oi)\b"
    r"|\b(?:so|ngai|tranh) (?:troi )?mua\b(?! (?:sam|do|sac))|\b(?:so|ngai) (?:con )?met\b|\bavoid (?:the )?(?:rain|sun|crowds?)\b"
    r"|\bnot (?:only|just|far|sure where)\b|\b(?:not (?:more|less) than|not over|no (?:more|less) than) (?=\d)|\bwhy not\b|\bno (?:rush|hurry)\b"
    r"|\bnot too (?:far|expensive|pricey|early|late)\b|\b(?:don['’]?t|can['’]?t|cannot|never|not) (?:know|forget|miss|skip|wait|live without)\b"
    r"|\b(?:dang|buon) chan (?=muon\b|tim\b)|\bchan qua (?=di\b|muon\b)|\bbo (?:ra (?=\d)|tui\b)"
)
_REFUSAL = re.compile(
    rf"\b(?:{_NO}|ghét|ghet|tránh|né|ít|đỡ|less|fewer|ngại|ngai|sợ|chán|khỏi|trừ|ngoài trừ|ngoại trừ|ngoai tru|bỏ|hết (?=thích|muốn|mê)|dị ứng|di ung|hạn chế|han che|allergic to|(?:stay|keep|get) away from|avoid|hates?|dislikes?|without|skip|remove"
    r"|except|anything but|tired of|sick of|(?P<instead>thay vì|thay vi|hơn|instead of|(?:rather |other )?than))\b|\bnon[- ]$"
)
# "không ngại", "don't mind": what follows is no worry, and no wish either.
_NO_WORRY = re.compile(
    rf"\b{_NO}(?:\s+\w+){{0,2}}?\s+(?:ngại|ngai|sợ|ghét|ghet|tránh|lo|mind|care|worry|worried|bothered|bother|afraid|scared|avoid|hate|vấn đề|van de|problem|issue)\b"
)
# "ok with noise"
_FINE_WITH = re.compile(r"\b(?:ok|okay|fine|cool|good|comfortable|happy) with (?:the |some |a bit of |a little )?$")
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
    r"(?:\s+(?:một|mot|chút|chut|tí|ti|xíu|xiu|a bit|a little))*\s+(?:thì\s+|thi\s+)?(?:không sao|khong sao|cũng được|cung duoc|cũng ok|cũng không sao|không thành vấn đề|ok|okay|thoải mái"
    r"|(?:is|are)\s+(?:fine|ok|okay|no problem)|(?:is|are|would be|wo)\s*(?:not|n['’]?t)(?: be)?\s+(?:a |an )?(?:problem|issue|concern|big deal)|(?:does|do)n['’]?t (?:matter|bother))\b"
)
_REFUSED_AFTER = re.compile(
    rf"(?:\s+food)?\s+(?:(?:thì|thi)\s+)?(?:(?:mình|minh|tôi|toi|em|anh|i)\s+)?(?:{_NO}\s+(?:thích|thich|muốn|muon|ăn|an|uống|uong|đi|di|hợp|hop|like|want|drink|eat)"
    r"(?:\s+(?:được|duoc|lắm|lam|đâu|dau|nữa|nua|nhé|it|them))*\s*(?:$|[,.;!?])|(?:thì|thi)\s+(?:không|khong|thôi|thoi|khỏi|khoi|bỏ|bo|miễn|mien)\b"
    r"|(?:(?:thì|thi|là|la|is|are)\s+)?(?:(?:quá|qua|rất|rat|hơi|hoi|so|too|really|very|a bit)\s+)*(?:chán|chan|boring|dull|overrated)\b"
    r"|(?:is|are)(?:\s+not|n['’]?t)\s+(?:for|my|our)\b)"
)
# "cà phê có, bar không": a bare "no" after the thing refuses it only when another thing beside it gets a "yes".
_YES, _BARE_NO = r"(?:có|co|yes|ok)", r"(?:thì\s+|thi\s+)?(?:không|khong|no)"
_AFTER_A_YES, _IS_REFUSED = re.compile(rf"^\s+(?:thì\s+|thi\s+)?{_YES}\s*[,;]"), re.compile(rf"\s+{_BARE_NO}\s*(?:$|[,.;!])")
_BEFORE_A_YES = re.compile(rf"\s+{_BARE_NO}\s*[,;][^,.;!?]*\s{_YES}\s*(?:$|[,.;!])")
# "có ăn chay đâu". A "có" without a "đâu" after it is a plain yes.
_HARDLY = re.compile(r"\b(?:có|co)\b(?!.*(?:[,.;!?]|\b(?:mà|nhưng)\b))")
_AT_ALL = re.compile(r"\s+(?:gì\s+|gi\s+)?(?:đâu|dau)(?:\s+(?:nhé|nha|nhe|mà|ma|ạ|a))?\s*(?:$|[,.;!])")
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
# Anybody else beside the partner. No list of relatives is ever whole, so it is the other way round: what is joined to the couple is
# more company unless it starts like something to do, a taste, a time or a price.
_OWN = r"(?:\s+(?:mình|minh|tôi|toi|tui|em|anh|của|cua))*"
_JOINED = re.compile(
    rf"(?:\s+and\s+(?:i|me)\b)?{_OWN}\s*,?\s*(?:(?:đi|di)\s+)?(?:(?:và|va|với|voi|cùng|cung|cả|ca(?! phe\b| nhac\b)|lẫn|lan|kèm|kem|thêm|them|hoặc|hoac|or|plus|and|with|along|together)\b|[&+])"
    r"(?:\s+(?:cả|ca(?! phe\b| nhac\b)|với|voi|cùng|cung|with|also|even|một|mot|một chút|các|cac|những|nhung|a|an|the|some|any|good|nice|local|our|my))*\s+(?=\S)"
)
_NOT_COMPANY = re.compile(
    r"(?:(?:địa )?điểm|(?:dia )?diem|(?:\d+|hai|ba|bốn|bon|vài|vai|mấy|may) (?:điểm|diem|quán|quan|chỗ|cho|nơi|noi|món|mon)|giờ|gio|(?:\d+|một|mot|nửa) (?:tiếng|tieng|ngày|ngay|phần|phan|ly)|phút|phut|chút|chut|bữa|bua|đồ|nước|nuoc|trà|bánh|banh|kem|vé|tour|dịch vụ|dich vu|hoạt động|hoat dong|quận|quan|phường|khu|wifi|thời tiết|con đường|bãi|bai|máy lạnh|yêu cầu|yeu cau|thông tin|lưu ý|nữa|nua|nhiều|nhieu|có|co"
    r"|phòng|giá|trời|lịch|thời gian|thoi gian|tuổi|khách sạn|khach san|music|wheelchair|one night|gần|gan|phong cách|phong cach|ly (?:cà phê|ca phe|trà|tra|nước|nuoc)|\d+\s*(?:h|giờ|gio|:|k|tr|triệu|trieu|điểm|diem|quán|quan|places|stops|pm|am|xe)|(?:hai|2) (?:đều|deu|cùng|cung|thích|thich|muốn|muon|ngại|ngai)|không|khong|ko|chỉ|chi|đi|di|ăn|an|uống|uong|xem|nghe|chụp|chup|ghé|ghe|thăm"
    r"|dạo|dao|chơi|choi|ngắm|ngam|mua|tìm|tim|kiếm|thích|thich|muốn|muon|cần|can|ngại|ngai|sợ|so|ghét|ghet|tránh|tranh|nên|về|ve|ở|o|từ|tu|lúc|luc|đến|den|tới|cả|buổi|buoi|hôm|hom"
    r"|ngày|ngay|mai|sáng|trưa|chiều|chieu|tối|đêm|ngân|ngan|tổng|tong|khoảng|khoang|budget|được|duoc|nhau|hẹn|hen|xe|quán|quan|chỗ|cho|nơi|noi|món|view|không gian|time"
    r"|(?!sibling)\w{2,}ing|go|see|visit|eat|drink|have|has|do|try|walk|explore|enjoy|want|would|love|like|need|prefer|avoid|hate|dislike|don['’]?t|no|not|we|i|it|is"
    r"|then|maybe|after|before|back|near|around|in(?!-)|at|on|for|from|by|to|places?|nothing|something|alone|by myself)\b"
)
# After a comma almost anything may follow, so there only a word for a person counts. "Anh", "em", "bà" may also be the one who writes or is
# written to, or "she" ("em ấy"); what follows tells.
_SURELY_SOMEBODY = _phrases(
    "bà ngoại", "bà nội", "ông ngoại", "ông nội", "ông bà", "ba mẹ", "bố mẹ", "cha mẹ", "ba má", "ba mình", "ba tôi", "mẹ mình", "mẹ tôi", "mẹ", "bố", "má",
    "em bé", "bé", "trẻ em", "trẻ con", "trẻ nhỏ", "con gái", "con trai", "con nhỏ", "đứa", "em gái", "em trai", "anh trai", "chị gái", "anh chị em", "anh họ", "chị họ", "em họ",
    "dì", "mợ", "thím", "dượng", "sếp", "đồng nghiệp", "bạn bè", "bạn thân", "bạn mình", "bạn tôi", "nhóm bạn", "người bạn", "người nữa", "họ hàng", "hàng xóm",
    "mom", "mum", "mother", "dad", "father", "parent", "parents", "grandma", "grandpa", "grandmother", "grandfather", "grandparents", "brother", "brothers", "sister", "sisters",
    "sibling", "siblings", "uncle", "aunt", "cousin", "cousins", "niece", "nephew", "son", "daughter", "kid", "kids", "child", "children", "baby", "babies", "infant", "infants",
    "toddler", "toddlers", "teenager", "teenagers", "boss", "friend", "friends", "colleague", "colleagues", "relatives", "in-laws", "senior", "seniors",
).pattern
_SOMEBODY = (
    rf"(?:{_SOME}\s+)*(?:{_SURELY_SOMEBODY}|(?<=\d )(?:be|dua|chau|con|bạn|ban)\b(?!\s+(?:đường|duong|gái|gai|trai))|(?:anh|chị|em|cô|chú|bác|cháu|cậu|con|ông|bà)\b"
    rf"(?!(?:\s+(?:anh|chị|em))*\s+(?:{_NOT_COMPANY.pattern}|ơi|à|ạ|nhé|nha|gợi|giúp|giùm|có|tư|đang|sẽ|định|xin|hãy|xếp|lên|tính|hỏi|nhờ|chọn|lập|làm|là|biết|cũng|vẫn|chưa|cảm|cám"
    r"|ấy|đó|kia|xã|nhà|nào|đường|phố|hẻm|kênh)\b))(?!['’]s\b|[- ]friendly\b|(?:\s+\w+)?\s+(?:không đi|khong di|bận|ở nhà|o nha|can['’]?t (?:come|go)|(?:is|are)(?: not|n['’]?t)|won['’]?t)\b)"
)
_BESIDE = re.compile(rf"{_OWN}\s*,\s*(?:và\s+|and\s+)?{_SOMEBODY}")
_ADDED = re.compile(rf"\b(?:thêm|them|add)\s+{_SOMEBODY}")
_ANOTHER_COUPLE = re.compile(
    r"\b(?:(?!1\b)\d+|hai|ba|bốn|bon|mấy|may|vài|vai|nhiều|nhieu|các|cac|two|three|four|another|other|(?:thêm|them|với|voi|và|va|cùng|cung|with|and|plus)\s+(?:1|một|mot|a|one))"
    r"\s+(?:cặp|cap|couples?)\b"
)
_JOINED_BEFORE = re.compile(r"(?:(\w+)\s+)?(\w+)\s*(?:\b(?:và|va|cùng|cung|hoặc|hoac|or|and|plus)|[&+])\s+(?:(?:cả|my|the|her|his)\s+)?$")
_BEFORE_ONESELF = re.compile(r"\d+|nay|tuần|tuan|nhật|nhat|just|only|tonight|tomorrow|morning|afternoon|evening|night")  # not "mẹ mình và vợ"
_AN_OCCASION = re.compile(r"hẹn hò|hen ho|đi đôi|di doi|date night|on a date|honeymoon")
_ONESELF = re.compile(r"(?:mình|minh|tôi|toi|tui|me|i|myself|us|we)\b")
_WHOLE_GROUP = re.compile(r"\b(?:nhóm|nhom|mọi người|moi nguoi|cả nhà|ca nha|everyone|the group)\b")

# Minutes after midnight of each part of the day.
_PERIODS: list[tuple[re.Pattern[str], int, int]] = [
    (_phrases(*words, *(f"{prefix} {word}" for word in vi for prefix in ("buổi", "bữa", "ăn")),
              *(f"{word} {suffix}" for word in vi for suffix in ("nay", "mai", "thứ", "chủ nhật"))), start, end)
    for vi, words, start, end in [
        (("sáng",), ("sáng", "morning", "breakfast"), 8 * 60, 11 * 60 + 30),
        (("trưa",), ("trưa", "trua", "noon", "lunch", "lunchtime"), 11 * 60, 14 * 60),
        (("chiều",), ("chiều", "chieu", "afternoon"), 13 * 60 + 30, 17 * 60 + 30),
        (("tối",), ("tối", "tonight", "evening", "dinner", "tomorrow night",
                     *(f"{day} night" for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"))),
         18 * 60, 22 * 60),
        (("khuya", "đêm"), ("khuya", "đêm", "late night", "late at night", "midnight"), 21 * 60, 23 * 60 + 59),
    ]
]
# The same words where they do not name a time.
_NOT_A_PERIOD = re.compile(
    r"\bánh sáng\b|\bsáng tạo\b|\btối (?:đa|thiểu|giản|ưu)\b|\b(?:chợ|cho|qua) (?:đêm|dem)\b|\b(?:đổi|doi|chuyển|chuyen) sang\b"
    r"|\bgood (?:morning|afternoon|evening)\b|\bchào buổi \w+"
)
# What stands between a refusal and the part of the day it refuses: "không muốn đi vào buổi sáng", "don't want to go in the morning".
_TO_GO = (
    r"(?:(?:đi|di|về|ve|ra|ngoài|ngoai|chơi|choi|phải|phai|muốn|muon|thích|thich|cần|can|nên|nen|thể|the|có|co|được|duoc|rảnh|ranh|tiện|tien|kịp|kip|vào|vao|trong|ở|lúc|luc|quá|qua|trễ|tre"
    r"|muộn|còn|con|cả|ca|hết|het|các|cac|những|nhung|xếp|xep|chọn|chon|a|an|any|go|going|out|want|like|do|be|free|available|have|plan|start|come|to|in|on|at|for|during|this|too|home|back)\s+)"
)
# The verbs that take a place out of the plan, or a part of the day out of the trip, and what may stand after them. "Đi bộ" is not "bỏ".
REMOVES_VERB = r"loại bỏ|loai bo|bỏ|bo|xóa|xoá|xoa|loại|remove|delete|drop|skip|take out"
REMOVES_FILLER = r"(?:(?:qua|cả|ca|hết|het|giúp|giup|giùm|gium|luôn|luon|từ|tu|cho|mình|minh|both|out)\s+)*"
_REFUSES_PART = re.compile(
    rf"\b(?:{_NO}\s+{_TO_GO}+|(?P<word>không|khong|ko|no)\s+|(?:đừng|dung(?=\s+(?:co\s+)?di\b)|not|never|bỏ|(?<!di )bo|hủy|huỷ|tránh|né|trừ|khỏi|ngại|ngai|sợ|ghét|ghet|skip|cancel|remove|avoid|except|without|hate|dislike|thay vì|thay vi"
    rf"|instead of|rather than)\s+{_TO_GO}*)$"
)
_KEEPS_PART = re.compile(rf"\b{_NO}\s+(?:nên\s+|được\s+|muốn\s+|want to\s+)?(?:bỏ|bo|skip|miss|cancel|remove)\s+(?:(?:qua|lỡ|lo|the)\s+)*$")
# "Không nên bỏ buổi sáng" keeps the morning, "không rảnh nên bỏ buổi sáng" does not.
_TAKES_PART_OUT = re.compile(
    rf"(?:(?P<kept>\b{_NO})\s+(?:(?:nên|nen)\s+)?(?:(?!(?:nên|nen|thì|thi)\b)\w+\s+){{0,3}}?)?(?<!đi )(?<!di )\b(?:{REMOVES_VERB})\s+{REMOVES_FILLER}(?:the\s+)?$"
)
# "Tối" typed without accents beside another part of the day. At the end only after "chieu": "chieu toi di" may be "chiều tôi đi".
_PLAIN_EVENING = re.compile(r"\btoi(?=\s+khuya\b)|(?<=\bchieu )toi(?=\s*(?:$|[,.;!?])|\s+(?:nay|mai|nhe|nha|nua|dau|va|hay)\b)")
_ALSO_REFUSED = re.compile(rf"\s*(?:\b(?:hay|hoặc|hoac|or|nor|và|va|and)\b|[&/])\s*(?:(?:cả|ca|in|the)\s+)*")
_A_NEW_WISH = re.compile(r"\s+(?:thì|thi|đi|di)\b")  # "không đi buổi sáng chiều đi" goes in the afternoon
WHY = re.compile(r"\b(?:sao(?!\s+(?:cũng|cung)\b)|why|how come)(?:\s+\w+){0,3}\s+$")  # "sao mình không đi …" turns nothing down, "sao cũng được" asks nothing
_A_MEAL = re.compile(r"\b(?:ăn|bữa|an|bua)\s+(?:sáng|sang|trưa|trua|chiều|chieu|tối|toi|khuya)\b(?!\s+(?:nay|mai))|\b(?:breakfast|brunch|lunch|dinner)\b")
_PART_BEFORE_CLOCK = re.compile(r"\b(sáng|trưa|trua|chiều|chieu|tối|đêm|khuya)\s+(\d{1,2}\s*(?:h|giờ|gio|:)\s*(?:\d{2}\b)?)")  # "đến tối 9h"
_TO_MIDNIGHT = re.compile(r"\b(?:đến|tới|den|to|until|till|by|before|trước|truoc)\s+(?:nửa đêm|nua dem|midnight)\b")
_SHORTEST_TRIP_MIN = 90
_NEXT_TO_MIN = 180  # "tối mai từ 5h" may begin at 17:00; hours further from the part of the day that was named are asked about
_NEXT_YEAR_DAYS = 180  # a day and month that have passed mean next year only when that is this near

MODE_WORDS: dict[str, tuple[str, ...]] = {
    "walking": ("di bo", "bo hanh", "walking", "walk"),
    "motorcycle": ("xe may", "xe gan may", "motorcycle", "motorbike"),
    "car": ("o to", "xe hoi", "taxi", "grab car", "car"),
    "transit": ("xe buyt", "bus", "metro", "tau dien", "transit"),
}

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
    """The amount in VND, or None when it cannot be read."""
    try:
        return _money_amount(raw_num, unit, suffix_digit)
    except (ValueError, OverflowError):  # "1.5tr2", hundreds of digits
        return None


def _money_amount(raw_num: str, unit: str, suffix_digit: str | None) -> int | None:
    u = unit.lower().strip()
    if u in {"tr", "trieu", "trieu dong", "million", "millions"}:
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


class _NoSuchDay(ValueError):
    """A day that is not in the calendar, as 31/2."""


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
    elif dmy := re.search(r"(?<![\d:/h-])(\d{1,2})(?:[/-]|\s+thang\s+)(\d{1,2})(?:(?:[/-]|\s+nam\s+)(20\d{2}|\d{2}))?(?![\d:/h])" + _NOT_A_COUNT, folded):
        day, month, year = dmy.groups()
        part = re.match(r"\s*(?:(am|pm)|sang|trua|chieu|toi|dem|khuya)\b", folded[dmy.end():])
        if part and "-" in dmy[0] and (part[1] or int(day) < int(month)) and not re.search(r"\bngay\s+$", folded[:dmy.start()]):
            day = None  # "7-10 tối": hours
    else:
        day = month = year = None
    named = bool(day) and re.search(rf"\b(?:ngay|on)\s+(?:the\s+)?{day}\b|\b{day}\s+thang\b", folded) is not None
    if day and (named or year or (day, month) != ("24", "7")):  # "mở 24/7"
        if int(month) > 12 >= int(day) and (named or year):  # "on 12/27"
            day, month = month, day
        try:
            said = date(int(year or today.year) % 100 + 2000, int(month), int(day))
        except ValueError:
            if named or (1 <= int(day) <= 31 and 1 <= int(month) <= 12):
                raise _NoSuchDay from None
        else:
            if year is None and said < today:
                try:
                    next_year = said.replace(year=said.year + 1)
                except ValueError:  # 29/2
                    return said
                return next_year if (next_year - today).days <= _NEXT_YEAR_DAYS else said
            return said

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


def _extract_group_size(folded: str, spoken: str) -> tuple[int | None, int | None]:
    """The number of people in all, or else how many join ("thêm 1 người bạn") or leave ("bớt 1 người"): 0 when they only come along ("với 3 người bạn")."""
    if (leaving := parse_edit(spoken).delta) < 0:
        return None, leaving
    folded = blank_dates(folded)
    text = "".join(plain if plain == "#" else ch for ch, plain in zip(spoken, folded)) if len(spoken) == len(folded) else folded
    vi, en = r"(\d{1,2}|mot|hai|ba(?! m[ea]\b)|bon|tu|nam|sau|bay|tam|chin|muoi)", rf"(\d{{1,2}}|{'|'.join(_ENGLISH_NUMBERS)})"
    people = r"(?:nguoi(?: lon| gia)?|khach|ban|thanh vien|pax|people|persons)"
    children = r"(?:tre|be|em be|dua|con|nhoc|chau|kids?|children|child)"

    def number(word: str) -> int:
        value = int(word) if word.isdigit() else _NUMBER_WORDS.get(word) or _ENGLISH_NUMBERS[word]
        return value if 1 <= value <= 50 else 0

    if m := re.search(rf"\b(?:{vi} nguoi lon|{en} adults?)\s*(?:,|va|voi|cung|and|with|plus|\+)?\s*(?:{vi}|{en})\s*{children}\b", folded):
        grown, small = number(m[1] or m[2]), number(m[3] or m[4])
        if grown and small:
            if _is_joined_by_others(text, m.end()):
                return None, 0
            return grown + small, None

    def and_children(end: int, val: int) -> bool:
        """ "2 người 2 con": the children cannot all be among the two."""
        kids = re.match(rf"(?:\s+minh)?\s*,?\s*(?:{vi}|{en})\s*{children}\b", folded[end:])
        return kids is not None and number(kids[1] or kids[2]) >= val

    def others_follow(match: re.Match[str]) -> bool:
        """The children of "gia đình 4 người, 2 con nhỏ" are among the four."""
        whole = re.search(r"\b(?:nhom|gia dinh|nha|team|family|group|party)\b", match[0]) or re.search(r"\b(?:nhom|gia dinh|nha|team)\s+(?:\w+\s+)?$", folded[:match.start()])
        kids = re.compile(rf"\s*,\s*(?:{_SOME}\s+)*(?:{_CHILDREN}|em bé|trẻ em|{children})\b").match(text, match.end()) if whole else None
        return _is_joined_by_others(text, kids.end() if kids else match.end())

    joining: int | None = 0 if _ADDED.search(text) else None
    for m in re.finditer(
        rf"\b(?:(them|voi|cung|va|ru|dan|with|and|plus|add)\s+)?(?:{vi}\s*{people}|{en}\s+(?:more\s+)?(?:people|persons|pax|adults|of us)|{vi}\s+dua(?!\s+(?:con|nho|nhoc|be|em|ban|tre|chau)\b))\b"
        rf"(\s+(?:ban|nua|khac|more)\b)?(\s*(?:va|voi|cung|and|with|plus|\+)\s+\w+\s+{children}\b)?", folded,
    ):
        val = number(m[2] or m[3] or m[4])
        if not val:
            continue
        if m[6]:  # "4 người và 2 bé": are the children among the four?
            joining = 0
        elif " more " in m[0] or m[1] and (m[1] in ("them", "plus", "add") or m[4] or m[5] or m[0].endswith("ban")):
            joining = val if " more " in m[0] or m[1] in ("them", "plus", "add") else 0
        elif and_children(m.end(), val):
            joining = 0
        elif m[0].endswith("ban") and re.match(r"\s*(?:va|voi|cung)\s+(?:minh|toi(?! (?:mai|nay)\b)|tui|em)\b", folded[m.end():]):  # "2 người bạn và mình"
            joining = 0
        elif others_follow(m) or (m[4] and _TASTE_WORDS["ai:cap_doi"].search(text, 0, m.start())):  # "với vợ, 2 đứa"
            joining = 0
        elif joining is None:
            return val, None
    if m := re.search(rf"\b(?:nhom|gia dinh|team)\s+{vi}\b(?:\s+(?:{people}|vo chong)\b)?(?!\s+(?:cap|the he)\b)|\b(?:family|group|party|team|table) of {en}\b", folded):
        if val := number(m[1] or m[2]):
            return (None, 0) if joining is not None or and_children(m.end(), val) or others_follow(m) else (val, None)
    return None, parse_edit(folded).delta or None if joining is None else joining


def _extract_budget(folded: str) -> tuple[int | None, bool, int | None, str | None]:
    """Returns (group_budget_vnd, is_per_person_ambiguous, per_person_val, contradiction)."""
    if re.search(r"\b(?:mien phi|0\s*d|0\s*vnd|khong ton tien|free only)\b", folded):
        return 0, False, None, None
    # Detect negative budget contradiction
    if re.search(r"(?:ngan sach|budget)\s*-\s*\d+", folded):
        return None, False, None, "NEGATIVE_BUDGET"

    # Pattern supporting `1tr5`, `1.5tr`, `500k`, `1 triệu`, `800 ngàn`, `500000 vnd`, `600,000 ₫`
    money_re = re.compile(
        r"(?P<num>\d+(?:[.,]\d+)*)\s*(?P<unit>trieu|tr|millions?|nghin|ngan|k|vnd|dong|₫|d)"
        r"(?:(?P<half>\d)|\s+(?P<apart>\d)(?!\s*[-/:]\s*\d)"  # "2 triệu 2" is 2.2 million, "2 triệu 2 người" is not
        rf"(?!{_COUNTED}|\s*(?:gio|ban|dua|con|be|tre|adults?|children|child)\b))?(?![a-z0-9])",
        re.IGNORECASE,
    )
    for m in money_re.finditer(folded):
        # Ignore clock times like "9h" or "15p"
        unit = m.group("unit").lower()
        suffix = m["half"] or (m["apart"] if m["num"].isdigit() else None)
        suffix = suffix if unit in {"tr", "trieu"} else None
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
_COUNTED = r"\s*(?:nguoi|khach|people|persons|pax|friends|kids|k|tr|trieu|million|ngan|nghin|diem|noi|quan|mon|places|stops|ngay|tieng|days|hours|km|phut|min)\b"
_NOT_A_COUNT = rf"(?!{_COUNTED})"


def _clocks_first(spoken: str) -> str:
    """ "đến tối 9h" and "to noon" with the part of the day behind the hour, as in "9h tối" and "12pm"."""
    return _PART_BEFORE_CLOCK.sub(r"\2 \1 ", re.sub(r"\b(to|until|till|by|before|from|at|đến|tới)\s+noon\b", r"\1 12pm", spoken))


def _plain_clocks(spoken: str, *, part_named: bool) -> str:
    """The hours as "19:00" or "7h", without accents. English gives them no mark: "from 7 to 10", "at 8"."""
    text = _clocks_first(spoken)
    text = re.sub(r"\b(đến|tới|den|to|until|till|by|before|trước|truoc)\s+(?:nửa đêm|nua dem|midnight|(?:24|00?)\s*(?:h|giờ|gio|:00)(?!\s*\d))", r"\1 23:59", text)
    text = re.sub(r"\btối\s+(?=lúc\b|vào\b)", "", text)  # "ăn tối lúc 7h"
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
    time_text = re.sub(r"(?<![\d:/h-])\d{1,2}[/-]\d{1,2}(?:[/-](?:20)?\d{2})?(?![\d:/h])", " ", time_text)
    start_t: str | None = None
    end_t: str | None = None
    for clean_range in re.finditer(
        r"(?:tu\s+)?(\d{1,2})(?:\s*(?:h|gio)\s*(ruoi)|\s*(?::|h|gio)\s*(\d{2})?)?"
        r"\s*(?:-|–|den|toi|to)\s*"
        r"(\d{1,2})(?:\s*(?:h|gio)\s*(ruoi)|\s*(?::|h|gio)\s*(\d{2})?)?(?=\s|$|[.,;?!])",
        time_text,
    ):
        raw_span = clean_range.group(0)
        if not any(tok in raw_span for tok in ("h", ":", "gio", "den", "toi")):
            continue
        s_h, s_r, s_m, e_h, e_r, e_m = clean_range.groups()
        if re.search(r"[^\dh:]\s*\d{1,2}$", raw_span) and re.match(_COUNTED, time_text[clean_range.end():]):
            continue
        if int(s_h) <= 23 and int(e_h) <= 23:
            start_t = _parse_clock_str(s_h, s_m, bool(s_r))
            end_t = _parse_clock_str(e_h, e_m, bool(e_r))
            break

    if start_t is None:
        m_start = re.search(
            rf"\b(?:bat dau|xuat phat|khoi hanh|di luc|tu|sau|from|after|start)\s+(?:(?:luc|vao|thanh|sang|la|at)\s+)?{time_atom}",
            time_text,
        )
        if m_start:
            start_t = _parse_clock_str(m_start.group("h"), m_start.group("m"), bool(m_start.group("half")))
    if end_t is None:
        m_end = re.search(
            rf"(?:\b(?:(?:phai ve|ket thuc|tro ve|end|finish)(?: (?:luc|vao|thanh|sang|la|at))?|den|den luc|toi luc|until|till|by|before)|(?<!xuat phat )(?<!khoi hanh )(?<!di )\btruoc)\s+{time_atom}",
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


def _parts(spoken: str) -> list[tuple[int, int]]:
    text = _NOT_A_PERIOD.sub(" ", spoken)
    if text != fold_vn(text):  # typed with accents, so these words are not "tối" and "sáng" missing theirs
        text = re.sub(r"\b(?:tôi|tới|sang)\b", " ", text)
    return [(first, last) for words, first, last in _PERIODS if words.search(text)]


def _split_refused_parts(spoken: str, prior: ExtractedSlots | None) -> tuple[str, list[tuple[int, int]], bool]:
    """The message without the parts of the day it refuses ("không đi buổi sáng"), those parts, and whether one more may be refused or
    wished for ("không đi buổi sáng, buổi tối"). A part to keep ("đừng bỏ buổi sáng") is left out too when the known window has some of it."""
    text = spoken
    if spoken == fold_vn(spoken):
        spoken = _PLAIN_EVENING.sub("tối", spoken)
    masked = _NOT_A_PERIOD.sub(lambda match: "z" * len(match[0]), spoken)
    calm = _calm(spoken, _plain(spoken))
    known = (_minutes(prior.start_time), _minutes(prior.end_time)) if prior and prior.start_time and prior.end_time else None
    refused: list[tuple[int, int]] = []
    doubtful, position, before = False, 0, None
    last_one = (0, False, False)  # when the part before this one begins, whether it names a day, whether it is a meal
    for match, first, last in sorted(((m, first, last) for words, first, last in _PERIODS for m in words.finditer(masked)), key=lambda item: item[0].start()):
        gap, before_this, before = calm[position:match.start()], before, None
        kept = _KEEPS_PART.search(spoken, 0, match.start())
        a_day = re.search(r"\b(?:nay|mai|thứ|tonight|tomorrow|\w+day)\b", match[0]) is not None
        meal = re.match(r"(?:ăn|bữa|bua)\s|an\s|breakfast|lunch|dinner", match[0]) is not None
        refusal = _REFUSES_PART.search(gap)
        if not refusal and not meal and (taken := _TAKES_PART_OUT.search(gap)) and not taken["kept"]:
            refusal = taken
        position = match.end()
        (begins_before, day_before, meal_before), last_one = last_one, (first, a_day, meal)
        ends_here = re.match(r"\s*(?:$|[,.;!?])", spoken[position:]) is not None
        if re.match(r"\s*\d{1,2}\s*(?:h|giờ|gio|:)", spoken[position:]) or (meal and re.match(r"\s+(?:nay|mai)\b", spoken[position:])):
            continue  # "tối 9h" is an hour, "ăn tối nay" is about tonight
        if kept:
            if not known or min(known[1], last) <= max(known[0], first):
                continue
        elif refusal and not WHY.search(gap, 0, refusal.start()):
            word = refusal.groupdict().get("word")
            if word and (a_day if word == "no" else not (meal or re.match(r"buổi|buoi", match[0]))):
                continue  # "no, tomorrow evening", "đi không tối nay"
            before = "corrected" if a_day or re.match(r"not\b|\w+\s+(?:phải|phai)\b", refusal[0]) else "refused"
        elif before_this and _ALSO_REFUSED.fullmatch(gap):
            before = before_this
        elif (before_this and gap.isspace() and first >= begins_before and not (meal or meal_before or (a_day and day_before))
              and (ends_here or not (match[0].startswith(("buổi", "buoi")) or _A_NEW_WISH.match(spoken, position)))):
            before = before_this  # "chiều tối", "đêm khuya"
        elif before_this == "refused" and not a_day and re.fullmatch(r"\s*,\s*(?:the\s+)?", gap) and ends_here:
            before, doubtful = before_this, True
        else:
            continue
        text = text[:match.start()] + " " * len(match[0]) + text[position:]
        if before and not meal and (first, last) not in refused:
            refused.append((first, last))
    return text, refused, doubtful


def _named_date(spoken: str, folded: str, prior: ExtractedSlots | None, today: date) -> date | None:
    """ "Không đi tối nay, đi tối mai" is about tomorrow, "bỏ sáng mai, đi buổi chiều" as well. A refused "tonight" alone is no day to go."""
    known, wanted = prior.trip_date if prior else None, _split_refused_parts(spoken, prior)[0]
    if said := _extract_vn_date(fold_vn(wanted), today):
        return said
    said = _extract_vn_date(folded, today)
    if wanted != spoken and (said == today or (known and not _parts(wanted))):
        return known
    return said or known


def _is_refused(refused: list[tuple[int, int]], start: str | None, end: str | None, *, said: bool) -> bool:
    """Whether the window lies in what is refused: more than half of it, or a start that was `said` or has no end yet."""
    if not refused or not start:
        return False
    begins, ends = _minutes(start), _minutes(end) if end else 0
    if (said or not end) and any((0 if first == 8 * 60 else first) <= begins < last - 30 for first, last in refused):
        return True
    return ends > begins and 2 * sum(max(0, min(ends, last) - max(begins, first)) for first, last in refused) >= ends - begins


def _time_window(spoken: str, prior: ExtractedSlots | None) -> tuple[str | None, str | None, str | None, list[str], bool]:
    """_extract_times, moved as a whole into the part of the day that is named ("tối nay", "Saturday morning"), which also gives the
    ends left unsaid. The last value tells that the hours do not fit that part or go past midnight; the start is then a first idea of
    when, so that the answer "10 to 12" is still about the evening."""
    known_start, known_end = (prior.start_time, prior.end_time) if prior else (None, None)
    spoken, refused, doubtful = _split_refused_parts(spoken, prior)
    named = _parts(spoken)
    clocks = _plain_clocks(spoken, part_named=bool(named))
    start, end, query, locks = _extract_times(clocks)
    if query:
        return start, end, query, locks, False
    if doubtful or (not named and _is_refused(refused, start or known_start, end or known_end, said=start is not None)):
        return None, None, query, locks, True
    if not named:
        return start, end, query, locks, False
    # A part of the day that belongs to one clock ("1h sáng", "đến tối 9h") or to a meal says nothing about the rest of the trip.
    in_order = _clocks_first(spoken)
    alone = _TO_MIDNIGHT.sub(" ", _CLOCK_WITH_PART.sub(" ", in_order))
    whole = _parts(_A_MEAL.sub(" ", alone))
    exact = {_to_24h(clock) for clock in _CLOCK_WITH_PART.finditer(in_order)}
    spread = whole and _parts(alone) or named  # "chiều mai … ăn tối" lasts until after dinner
    first, last = min(n[0] for n in spread), max(n[1] for n in spread)

    def readings(clock: str, *, is_end: bool = False) -> list[int]:
        """ "7h" is 07:00 or 19:00, "7h sáng" is not. "đến 12h" of an evening is midnight, where a trip ends."""
        minutes = _minutes(clock)
        if is_end and (minutes == 0 or (minutes == 12 * 60 and last > 20 * 60 and clock not in exact)):
            return [23 * 60 + 59]
        return [minutes, minutes + 12 * 60] if minutes < 12 * 60 and clock not in exact and (is_end or first >= 11 * 60) else [minutes]

    def away(minutes: int) -> int:
        return max(first - minutes, minutes - last, 0)

    def end_after(begins: int) -> int | None:
        return next((at for at in readings(end, is_end=True) if at > begins), None)

    if start is None and end is None and (said := re.search(r"\b(\d{1,2})\s*(?::|h|gio)\s*(\d{2})?\b", clocks)):
        only = _parse_clock_str(said[1], said[2])
        if only and any(away(at) <= 60 for at in readings(only)):
            start = only
        elif only in exact:  # "sáng mai lúc 9h tối"
            return _clock(first), None, query, locks, True
    if start:
        begins = min(readings(start), key=away)
        ends = end_after(begins) if end else None
        if end and not whole and (ends is None or ends - begins < _SHORTEST_TRIP_MIN):  # "từ 9h, về trước 9h tối"
            begins = _minutes(start)
            ends = end_after(begins)
        if whole and away(begins) > _NEXT_TO_MIN:
            return _clock(first), None, query, locks, True
        if end and ends is None:
            return _clock(begins), None, query, locks, True
        if ends is None and (whole or not known_end) and last - begins >= _SHORTEST_TRIP_MIN:  # else "tối nay từ 21h": until when?
            ends = last
        return _clock(begins), None if ends is None else _clock(ends), query, locks, False
    if known_start and not whole:
        ends = end_after(_minutes(known_start)) if end else None
        return None, None if ends is None else _clock(ends), query, locks, bool(end) and ends is None
    if known_start and away(_minutes(known_start)) <= 60:  # a window said earlier stays when it is one of this part of the day
        if end and first <= _minutes(known_start) and end_after(_minutes(known_start)) == end_after(first) is not None:
            return None, _clock(end_after(first)), query, locks, False
        latest = 23 * 60 + 59 if last > 20 * 60 else last + 60
        if not end and (_minutes(known_end) <= latest if known_end else first < _minutes(known_start) <= last):
            return None, None, query, locks, False
    ends = end_after(first) if end else last
    return _clock(first), None if ends is None else _clock(ends), query, locks, ends is None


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


def _plain(text: str) -> str:
    """Without accents, and of the same length."""
    return "".join(fold_vn(ch)[:1] or "z" for ch in text)


def _calm(text: str, plain: str) -> str:
    """The text without the idioms that hold a "no" and refuse nothing."""
    for harmless in _NOT_A_REFUSAL.finditer(plain):
        text = text[:harmless.start()] + "z" * len(harmless[0]) + text[harmless.end():]
    return text


def _attitudes(text: str) -> dict[str, set[str]]:
    """What the message holds of each taste code: "wish", "refused", "fine" (no worry) or "unclear".

    Read from left to right. A refusal covers what follows it up to the next turn in the sentence, and every item of a list.
    """
    plain = _plain(text)
    text = re.sub(r"\band so on\b", " " * 9, text)  # "sợ ồn" without accents
    calm = _calm(text, plain)
    found: dict[str, set[str]] = {}
    last: tuple[str, str] | None = None  # the attitude and group of the mention before this one
    if text == plain:  # typed without accents
        calm = re.sub(r"(?<!phong )(?<!xem )\b(tr|ch)an(h?)\b", r"\1án\2", re.sub(r"(?<!di )(?<!pho )(?<!bun )(?<!thit )\bbo\b(?! me\b)", "bỏ", calm))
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
    if (_AFTER_A_YES.match(gap) and _IS_REFUSED.match(after)) or _BEFORE_A_YES.match(after) or (_HARDLY.search(gap) and _AT_ALL.match(after)):
        return "refused"
    refusals = list(_REFUSAL.finditer(gap))
    if refusals:
        refusal = refusals[-1]
        rest = gap[refusal.end():]
        joined = _AND.search(rest)
        if not (_TURNS.search(rest) or "," in rest or (joined and _WANTS.search(rest[joined.end():]))):
            if any(worry.end() >= refusal.end() for worry in _NO_WORRY.finditer(gap)):
                return "fine"
            return "swapped" if refusal["instead"] else "refused"
    elif group == "ngai" and _FINE_WITH.search(gap):
        return "fine"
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


def _is_joined_by_others(text: str, position: int, *, partner_unnamed: bool = False) -> bool:
    """Whether what follows the people named up to `position` is more people. `partner_unnamed`: a date is with one's partner."""
    if _BESIDE.match(text, position):
        return True
    joined = _JOINED.match(text, position)
    if joined and partner_unnamed and (partner := re.compile(rf"{_TASTE_WORDS['ai:cap_doi'].pattern}|\b(?:vợ|chồng)\b").match(text, joined.end())):
        return re.match(r"vợ chồng|vo chong|cặp|cap|couple", partner[0]) is not None
    return joined is not None and text[joined.end()] not in ",.;!?" and not any(
        words.match(text, joined.end()) for words in (_NOT_COMPANY, _ONESELF, *(words for code, words in _TASTE_WORDS.items() if not code.startswith("ai:"))))


def _more_company(text: str, company: str) -> bool:
    """Whether somebody else is joined to the couple or the one who goes alone: "với vợ và bà ngoại", "mẹ và vợ mình"."""
    ends = {match.end() for code, words in _TASTE_WORDS.items() if not code.startswith("ai:") for match in words.finditer(text)}
    ends |= {match.end() for match in _AN_OCCASION.finditer(text)}
    for who in _TASTE_WORDS[f"ai:{company}"].finditer(text):
        occasion = _AN_OCCASION.fullmatch(who[0]) is not None
        if _is_joined_by_others(text, who.end(), partner_unnamed=occasion):
            return True
        starts = who.start() + (len(lead[0]) if (lead := re.match(r"(?:và|va|cùng|cung)\s+", who[0])) else 0)
        joined = None if occasion else _JOINED_BEFORE.search(text, max(0, starts - 40), starts)
        if joined and re.search(r"\bc[ùu]ng\s", text[joined.end(2):starts]) and _NOT_COMPANY.fullmatch(joined[2]) and not re.search(
                rf"(?:{_SOMEBODY}|{_WHOLE_GROUP.pattern})[^,.;!?]*$", text[:joined.start(2)]):
            continue  # "đi cùng vợ" is "đi với vợ", but "mẹ mình đi cùng vợ" is one more
        if joined and joined.end(2) not in ends:
            oneself = joined[2] in ("em", "anh") or _ONESELF.fullmatch(joined[2])
            if not oneself or (joined[1] and not (_NOT_COMPANY.fullmatch(joined[1]) or _BEFORE_ONESELF.fullmatch(joined[1]))):
                return True
    return False


def _company(text: str, taste: TripTaste | None, prior: ExtractedSlots | None, folded: str) -> tuple[TripTaste | None, int | None]:
    """Who comes along and how many they are. "Couple" and "alone" give the number only when nobody else is named."""
    size, joining = _extract_group_size(folded, text)
    alone = {"mot_minh": 1, "cap_doi": 2}
    company, old_company = (t.companions if t else None for t in (taste, prior.taste if prior else None))
    crowd = joining is not None
    if company in alone:
        children, friends = _WITH_CHILDREN.search(text), _WITH_FRIENDS.search(text)
        crowd = bool(crowd or children or friends or _WITH_OTHERS.search(text) or _ANOTHER_COUPLE.search(text) or _more_company(text, company) or (company == "mot_minh" and _WHOLE_GROUP.search(text)))
        if crowd or (size and size != alone[company]):
            company = "gia_dinh" if children else "ban_be" if friends else None
            taste = taste.model_copy(update={"companions": company})
            if not (prior and prior.taste) and taste == TripTaste():
                taste = None
    if size is None:
        if joining and prior and prior.group_size:
            size = prior.group_size + joining if 1 <= prior.group_size + joining <= 50 else None  # else how many is asked
        elif not crowd and company != old_company and (company in alone or old_company in alone):
            size = alone.get(company)
        elif not crowd and prior:
            size = prior.group_size
    return taste, size


_BEFORE_AN_ANSWER = (
    r"(?:(?:da|vang|uh|um|tam|khoang|chac|tong cong|tat ca|chi|co|la|di|nhom|minh|tui minh|bon minh|ngay|luc|about|around|maybe|just|only|on|at|the|we are|we're"
    r"|there are|it's)[ ,]+)*"
)
_AFTER_AN_ANSWER = r"(?:[ ,]+(?:thoi|nhe|nha|a|minh|tui minh|bon minh|tat ca|please|total|in total|in all|(?:ke|tinh) ca (?:minh|toi|tui)|including me))*[ .!]*"
_AGREES = set("ok okay oke dung phai uh um u co vang da duoc xac nhan chinh yes yep yeah sure right correct confirm nhe nha a roi do vay".split())


def read_short_answer(message: str, field: str, *, known: ExtractedSlots, offered: str | None, now: datetime) -> str:
    """The message as it would be said in full, when it is a short answer to the question about `field`: "4" to "Nhóm bạn có mấy người?"."""
    answer = fold_vn(message).strip()
    more = re.fullmatch(r"([^,;]+)[,;]\s*(?!\s|\d{1,2}\s*(?:người|nguoi|đứa|dua|people|$))(.+)", message)  # "4, ngân sách 1 triệu"
    if more and not (field == "trip_date" and _extract_vn_date(fold_vn(more[2]), now.astimezone(VN_TZ).date())):
        head = read_short_answer(more[1], field, known=known, offered=offered, now=now)
        return message if head == more[1] else f"{head}, {more[2]}"

    def only(pattern: str) -> re.Match[str] | None:
        return re.fullmatch(_BEFORE_AN_ANSWER + pattern + _AFTER_AN_ANSWER, answer)

    if field == "group_size":
        numbers = _NUMBER_WORDS | _ENGLISH_NUMBERS
        if m := only(rf"(\d{{1,2}}|{'|'.join(numbers)})(?: (?:dua|nguoi|ban|khach|of us|people|persons|adults))?"):
            return f"{numbers.get(m[1], m[1])} người"
    elif field == "trip_date":
        if only("(?:mot|ngay mot)"):
            return "ngày kia"
        if (m := only(r"(\d{1,2})(?:st|nd|rd|th)?")) and 1 <= int(m[1]) <= 31:
            days = (now.astimezone(VN_TZ).date() + timedelta(days=ahead) for ahead in range(62))
            return next((day.isoformat() for day in days if day.day == int(m[1])), message)
        if only(r"\d{1,2}[/-]\d{1,2}"):
            return f"ngày {message.strip()}"
    elif field == "time_window":
        hour = r"(\d{1,2})(?: ?(?:h|gio|:) ?(\d{2})?)?"
        begins = _minutes(known.start_time) if known.start_time else 0
        part = "tối " if begins >= 18 * 60 else "chiều " if begins >= 13 * 60 else ""  # the evening that was asked about is still meant
        if (m := only(rf"(?:tu |from )?{hour} ?(?:-|–|den|toi|to|until|till) ?{hour}")) and max(int(m[1]), int(m[3])) <= 24:
            return f"{part if max(int(m[1]), int(m[3])) <= 12 else ''}từ {m[1]}:{m[2] or '00'} đến {m[3]}:{m[4] or '00'}"
        if known.start_time and not known.end_time and (m := only(rf"(?:den |toi |until |till |to )?{hour}")) and int(m[1]) <= 24:
            return f"{part if int(m[1]) <= 12 else ''}đến {m[1]}:{m[2] or '00'}"
    elif field == "budget_vnd" and offered and _AGREES.issuperset(re.findall(r"\w+", answer) or [""]):
        return offered
    return message


# "Từ chợ Bến Thành lúc 9 giờ" names both the start point and the clock.
# Keep the place separate from point-to-point directions and visit requests.
_TIMED_DEPARTURE = re.compile(
    r"\b(?P<from>từ|tu|from)\s+(?P<place>(?!\d{1,2}\s*(?:h|giờ|gio|:))"
    r"(?:(?!\b(?:đến|den|tới|to|until)\b)[\w'’ -]){2,90}?)\s+(?:vào lúc|vao luc|lúc|luc|at)\s*(?=\d)"
)


_ACTIVITIES = {
    "an_sang": ("an_uong", r"(?:an|bua) sang|breakfast"),
    "an_trua": ("an_uong", r"(?:an|bua) trua|lunch"),
    "an_toi": ("an_uong", r"(?:an|bua) toi|dinner"),
    "trien_lam": ("nghe_thuat", r"trien lam|xem anh|phong tranh|exhibition|galler(?:y|ies)"),
}


def _activity_roles(folded: str, taste: TripTaste | None, prior: ExtractedSlots | None) -> list[str]:
    """Keep the specific activities behind broad food and art interests across follow-ups."""
    roles = set(prior.activity_roles if prior else [])
    for role, (interest, pattern) in _ACTIVITIES.items():
        for match in re.finditer(rf"\b(?:{pattern})\b", folded):
            if re.search(r"\b(?:khong|bo|bo qua|dung|skip|no|without) (?:muon )?$", folded[:match.start()]):
                roles.discard(role)
            else:
                roles.add(role)
        if not taste or interest not in taste.likes:
            roles.discard(role)
    return sorted(roles)


def _departure_clock(spoken: str) -> str:
    return _TIMED_DEPARTURE.sub(r"\g<from> ", spoken, count=1)


def names_a_start(message: str) -> bool:
    """Whether the message says when to start, and not only until when."""
    spoken = _departure_clock(_spoken(without_class(message)))
    return _extract_times(_plain_clocks(spoken, part_named=bool(_parts(spoken))))[0] is not None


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

    no_such_day = False
    try:
        trip_date = _named_date(spoken, folded, prior, local_now.date())
    except _NoSuchDay:
        trip_date, no_such_day = None, True
    date_passed = trip_date is not None and trip_date < local_now.date()
    if date_passed:
        trip_date = None
    taste, group_size = _company(without_landmarks, _read_taste(without_landmarks, prior.taste if prior else None), prior, folded)

    budget_vnd, per_person_ambig, per_person_val, budget_err = _extract_budget(folded)
    # If user explicitly confirmed total budget or converted per-person when group_size known?
    # Spec M3-04: validate instead of guessing -> keep per_person_ambig=True so clarifier confirms!
    if budget_vnd is None and not per_person_ambig and prior:
        budget_vnd = prior.budget_vnd
        per_person_ambig, per_person_val = prior.budget_per_person_ambiguous, prior.budget_per_person_value

    edit = parse_edit(message)
    # The hour of "giữ lớp gốm lúc 10 giờ sáng" is the hour of the class, not of the trip.
    journey = _spoken(without_class(message))
    departure = _TIMED_DEPARTURE.search(journey)
    departure_place = prior.departure_place if prior else None
    if departure:
        departure_place = " ".join(departure["place"].split())
    start_t, end_t, query_t, slot_locks, window_unclear = _time_window(_departure_clock(journey), prior)
    if prior and not window_unclear:
        start_t, end_t = start_t or prior.start_time, end_t or prior.end_time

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
    travel_mode = prior.travel_mode if prior else None
    travel_mode_confirmed = prior.travel_mode_confirmed if prior else False
    mode_text = fold_vn(without_landmarks)
    for mode_key, phrases in MODE_WORDS.items():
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

    visits = fold_vn(_departure_clock(spoken)) if departure else folded
    for alias_folded, (pid, canonical_name) in sorted(all_aliases.items(), key=lambda kv: -len(kv[0])):
        if len(alias_folded) >= 4 and alias_folded in visits:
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
    prefer_indoor = prior.prefer_indoor_if_rain if prior else False
    if CONDITIONAL_RAIN.search(folded) and re.search(
        r"\b(?:uu tien|prefer)\b[^.!?]{0,64}\b(?:trong nha|indoors?)\b", folded
    ):
        prefer_indoor = True
    elif re.search(r"\b(?:trong nha|tranh mua|indoor|troi mua)\b", folded):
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
    if no_such_day:
        contradictions.append("DATE_INVALID")
    if window_passed:
        contradictions.append("TIME_WINDOW_PASSED")
    if window_unclear:
        contradictions.append("TIME_WINDOW_UNCLEAR")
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

    kept = prior.fixed_visit if prior else None
    locks_before = prior.slot_lock_hints if prior else []
    if kept and edit.dropped is not None and names_class(edit.dropped, kept.name):
        locks_before = [clock for clock in locks_before if clock != kept.start_time]
        kept = None
    visit = edit.visit or kept
    if visit:
        slot_locks.append(visit.start_time)
    merged_slot_locks = list(dict.fromkeys([*locks_before, *slot_locks]))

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
        activity_roles=_activity_roles(folded, taste, prior),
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
        departure_place=departure_place,
        prefer_indoor_if_rain=prefer_indoor,
        origin_text=origin_text,
        destination_text=dest_text,
        contradictions=contradictions,
        missing_required=missing,
    )


def shares_the_time(when: str, rest: str, prior: ExtractedSlots | None, now: datetime) -> bool:
    """Whether `when` ("tối nay", "buổi trưa") is the day or the part of the day of the trip that `rest` and `prior` tell of. What is not
    known of the trip does not tell them apart. An hour ("8h tối") or another moment ("giờ cao điểm") is not the trip."""
    named, day = _parts(_spoken(when)), extract_vietnamese_slots(when, now=now).trip_date
    if re.search(r"\d\s*(?:h|:|gi)", _spoken(when)) or not (named or day):
        return False
    trip = extract_vietnamese_slots(rest, prior=prior, now=now)
    if day and trip.trip_date and day != trip.trip_date:
        return False
    if not named or not trip.start_time:
        return True
    begins, ends = _minutes(trip.start_time), _minutes(trip.end_time) if trip.end_time else 24 * 60
    return any(2 * (min(ends, last) - max(begins, first)) >= min(ends - begins, last - first) for first, last in named)
