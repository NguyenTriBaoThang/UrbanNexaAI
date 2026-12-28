"""M3-17..M3-24: Grounded multi-intent tool orchestrator wiring M1, M2, M4, and M5."""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, time as dt_time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.adapters.llm.provider import StructuredOutputProvider
from app.adapters.routing.provider import RoutingProviderError, UnsupportedTravelMode
from app.models.entities import Booking, Experience, ExperienceSlot, POI, User
from app.schemas.ai import FixedVisit
from app.schemas.m3_chat import (
    ClarificationChip,
    ExtractedSlots,
    M3BookingPreviewCard,
    M3ConciergeRequest,
    M3ConciergeResponse,
    M3ConfirmBookingRequest,
    M3ConfirmEditRequest,
    M3RetrievalSearchRequest,
    M3RouteCard,
    M3TimePositionCard,
    POIEvidenceCard,
)
from app.schemas.m5_planner import (
    GeoPoint,
    M5DepartureGridRequest,
    M5PlanCandidate,
    M5ReplanDiff,
    M5SelectHoldRequest,
    M5SelectHoldResponse,
    LocalText,
    SlotLock,
    StructuredTripRequest,
    TripTaste,
)
from app.services.m5.inventory import SharedInventoryService
from app.services.chat_edits import class_terms, names_class, parse_edit
from app.services.experience_service import ExperienceService
from app.repositories.catalog_capacity import HOLD_STATUSES, LIVE_STATUSES
from app.repositories.experience_repository import ExperienceRepository
from app.core.pilot_area import PILOT_DISTRICT
from app.schemas.routing import DetailedRouteRequest, RouteEndpoint
from app.services.m3.clarifier import ask_again, asked_field, budget_chips, build_targeted_clarification
from app.services.m3.grounding import verify_response_grounding
from app.services.m3.intents import classify_multi_intent, fold_vn
from app.services.m3.llm_adapter import HardenedM3LLMAdapter
from app.services.m3.retrieval import search_unified_pois
from app.services.m3.security import chat_rate_limiter, detect_prompt_injection, enforce_tool_allowlist
from app.services.m3.session_store import (
    get_or_create_conversation,
    get_owned_conversation,
    get_user_preferences,
    update_conversation_state,
)
from app.services.m3.telemetry import m3_telemetry
from app.services.m3.vn_nlu import (
    extract_vietnamese_slots, names_a_start, read_short_answer, shares_the_time, MODE_WORDS, REMOVES_FILLER, REMOVES_VERB, WHY, _TASTE_WORDS, _without_landmarks,
)
from app.services.m5.optimizer import optimize_top5_from_db
from app.services.m5.service import evaluate_departure_grid, select_and_hold_plan
from app.services.m5.simulator import as_aware
from app.services.open_meteo_service import OpenMeteoUnavailable, daily_forecast
from app.services.place_insights import schedulable
from app.services.routing_service import resolve_detailed_route

logger = logging.getLogger("urbannexa.m3.orchestrator")
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_CENTER = (10.7769, 106.7009)
M3_FALLBACK_VERSION = "m3-offline-1.0.0"
ASSUMED_BUDGET_PER_PERSON_VND = 300_000
BUFFER_MIN = 5  # the same as the planner page

# Why no plan fits, and what to loosen, in the planner page's words. The first pattern that matches a code speaks for it.
_NO_PLAN: list[tuple[re.Pattern[str], str, str]] = [(re.compile(pattern), vi, en) for pattern, vi, en in [
    ("BUDGET", "Chi phí vượt ngân sách. Hãy tăng ngân sách hoặc bớt điểm muốn ghé.",
     "The cost is over your budget. Raise the budget or remove a place you picked."),
    ("DEADLINE", "Không đủ thời gian để đi rồi về đúng giờ. Hãy chọn giờ kết thúc muộn hơn.",
     "There is not enough time to go and be back on time. Choose a later end time."),
    ("MEAL", "Các bữa ăn bị xếp quá sát nhau. Hãy chọn khung giờ dài hơn hoặc bớt quán ăn muốn ghé.",
     "The meals would be too close together. Choose a longer time window or remove a restaurant you picked."),
    ("OPENING_HOURS", "Có điểm không mở cửa trong khung giờ này. Hãy đổi giờ hoặc đổi ngày.",
     "Some places are closed in this time window. Change the time or the date."),
    ("SUGGESTED_HOURS", "Khung giờ này không hợp với các điểm tìm được. Hãy đổi giờ hoặc nới khung giờ.",
     "This time window does not suit the places found. Change it or make it longer."),
    ("VEGETARIAN", "Chưa biết đủ quán có món chay quanh đây. Hãy đổi điểm xuất phát hoặc bỏ điều kiện món chay.",
     "We know too few places with vegetarian options nearby. Change your start point or drop the vegetarian condition."),
    ("MUST_VISIT", "Có điểm bạn chọn chưa xếp được vào ngày này. Hãy bỏ bớt điểm muốn ghé.",
     "A place you picked cannot be scheduled on this day. Remove some of your places."),
    ("SLOT", "Ca đặt chỗ không đủ chỗ hoặc không kịp giờ. Hãy đổi ngày, đổi giờ hoặc giảm số người.",
     "A session has too few seats or starts too early to reach. Change the date, the time or the group size."),
    ("ROUTE|ENTRANCE", "Không tìm được đường đi giữa các điểm. Hãy thử phương tiện khác.",
     "No route was found between the places. Try another way to travel."),
    ("NO_CANDIDATE", "Chưa có điểm nào phù hợp quanh điểm xuất phát. Hãy đổi điểm xuất phát hoặc bớt điều kiện.",
     "No suitable place was found near your start point. Change it or remove a condition."),
]]


def _now() -> datetime:
    return datetime.now(VN_TZ)


def _no_plan_text(codes: list[str], language: str) -> str:
    """The two main reasons in words. The planner lists its codes by how often they stopped a plan."""
    en = language == "en"
    found = [next(((e if en else v) for pattern, v, e in _NO_PLAN if pattern.search(code)), None) for code in codes]
    reasons = list(dict.fromkeys(reason for reason in found if reason))[:2] or [
        "Try a wider time window, a larger budget or fewer conditions." if en
        else "Hãy thử khung giờ rộng hơn, tăng ngân sách hoặc bớt điều kiện."
    ]
    return " ".join(["I could not build a plan that fits." if en else "Chưa xếp được lịch trình phù hợp.", *reasons])


def _no_route_text(language: str) -> str:
    if language == "en":
        return "I could not build a plan because directions are not available. Try another way to travel, or try again."
    return "Không thể xếp lịch trình do lỗi chỉ đường. Hãy thử phương tiện khác hoặc thử lại."


def _found_text(cards: list[POIEvidenceCard], language: str) -> str:
    names = ", ".join(f"{c.name} ({c.branch_label})" if c.branch_label else c.name for c in cards[:4])
    if language == "en":
        return f"I found {len(cards)} places in the catalog: {names}."
    return f"Mình tìm thấy {len(cards)} địa điểm trong danh mục: {names}."


# How a message takes places out of a plan, keeps them, swaps them or puts them back. Read without accents, except that "đi bộ" is not "bỏ".
_REMOVES = re.compile(
    rf"(?<!đi )(?<!di )\b(?:{REMOVES_VERB}|(?P<swap>thay|đổi|doi|replace|swap))\b\s*{REMOVES_FILLER}"
)
_KEEPS = re.compile(
    r"\b(?:đừng|dung|không|khong|ko|chớ|chưa|chua|do not|never|not|no|don['’]?t)(?:\s+(?:có|co|muốn|muon|cần|can|nên|nen|được|duoc|phải|phai|want to|need to|have to|ever))*\s+$"
)
# A refusal to go somewhere, as "đừng ghé", "không thích", "don't include". "Không thể không ghé" and "chưa ghé" refuse nothing, nor does "sao không ghé".
_TURNS_DOWN = re.compile(
    r"(?<!thể )(?<!the )\b(?:đừng|dung|không|khong|ko|chớ|do not|never|not|don['’]?t)\s+(?:(?:có|co|muốn|muon|cần|can|nên|nen|phải|phai|want to|need to|have to)\s+)*"
    r"(?:ghé|ghe|đến|den|tới|đi|di|vào|vao|thích|thich|muốn|muon|thêm|them|add|include|visit|go to|want|like)\s+"
)
# "Không đến Quán A trễ hơn 20h" is about when, "quá ồn" and "too" at the end are not. In doubt the place is left out: the reply names it.
_AT_A_TIME = re.compile(
    r"\s+(?:tre|muon|som|truoc|sau|luc|before|after|later|at(?!\s+all\b)|bang|dau tien|(?P<into>vao)(?!\s*(?:$|[,.;!?]|lich|ke hoach|danh sach))|first"
    r"|(?:qua|too)\s+(?:tre|muon|som|lau|late|early|soon|long|(?:(?:\d+|mot|hai|nua)\s*)?(?:h|gio|tieng|phut|dem|buoi|trua)|\d+\s*(?:h|:)\s*\d+)"
    rf"|by\s+(?:{'|'.join(word for words in MODE_WORDS.values() for word in words)}|grab|bike|bicycle|scooter|train|boat|foot)(?!\s+(?:stop|station|park)))\b"
)
# "Thích A, không B", "A chứ không B", "A, not B" and "without B" refuse B. "A không?" asks and "không chỉ B" wants it.
_REFUSES = (
    r"(?P<refuses>(?:^|[,.;!?\n]|\b(?:chứ|chu|mà|ma|nhưng|nhung|và|va)\b)\s*(?:không|khong|ko)\s+(?:(?:phải|phai)\s+)?"
    r"|(?<!if )\bnot\s+(?:to\s+)?|(?P<without>\bwithout\s+))"
)
_NEVER_WITHOUT = re.compile(r"(?:\b(?:not|never|no|cannot)\b|n['’]?t\b|\bshould (?:i|we)\b)[^,.;!?]*$")
# "Tránh A" leaves A out; "không cần tránh A", "có nên tránh A không" and "bỏ hết trừ A" do not, and "tránh A giờ cao điểm" is about when.
_AVOIDS = re.compile(rf"\b(?:tránh|(?P<all_but>trừ)|avoid)\s+|{_REFUSES}")
_NOT_AVOIDED = re.compile(r"\b(?:(?:không|khong|ko) (?:thể|the)|can['’]?t|cannot|(?:có|co)(?: (?:nên|nen|cần|can|phải|phai))?|should (?:i|we))\s+$")
_NONE = re.compile(r"\b(?:không|khong|ko|chẳng|đừng|no|not|never|don['’]?t)\b[^.;!?]*\b(?:nào|đâu|gì|any\w*)\b")
_AVOIDED_WHEN = re.compile(r"\s+(?:gio|buoi|cuoi tuan|ngay|during|in the|on)\b")
_THIS_PLACE = re.compile(r"(?:(?:quan|diem|dia diem|cho|noi)\s+(?:nay|do)|(?:this|that)\s+(?:place|stop|one))\b")
_ADDS = re.compile(r"\b(?:them|add|include|bring back|put back|ghe them)\s+(?:(?:lai|vao|ca|back|in)\s+)*")
_PUTS_BACK = re.compile(r"\b(?:cho|de|lay|dua|put|bring)\s+(?:(?:lai|ca)\s+)*")
_BACK = re.compile(r"\s+(?:(?:vao|tro|quay)\b|lai\b|back\b)(?:\s+(?:lai|vao|lich|in)\b)*")
_PLACE_NOUN = r"(?:(?:quan|diem|dia diem|cai|the|stop|place)\s+)"
_ALSO = r"\s*(?:[,&+]|\b(?:va|lan|cung|and|or|hay|hoac)\b)(?:\s*(?:va|and|ca|also|bo|xoa|remove)\b)*\s*"
_ALSO_KEPT = rf"(?!\s*(?:[,&+]|\b(?:va|and)\b)(?:\s*(?:va|and)\b)?\s*(?:bo|xoa|remove)\b){_ALSO}"  # "đừng bỏ A, bỏ B" drops B
_UNNAMED = re.compile(r"(?:quan|diem|dia diem|bot|(?:the |this |that )?(?:stop|place))\b(?! (?:xuat phat|den|ve|hen))")
_THIS_ONE = re.compile(r"\b(?:nay|do|this|that)\b")
_INSTEAD = re.compile(r"\s*\b(?:bang|sang|thanh|qua|with|by|for)\s+")
_A_TIME = re.compile(r"(?:\d|ngay|hom|sang|trua|chieu|toi|mai|thu|tomorrow|tonight|today)")
_AND_NOTHING = re.compile(r"(?:(?:di|no|it|them|luon|nhe|nha|a|thoi|giup|please)\b\s*)*(?:$|[,.;!?])")
# "quán đó có ồn không?", "is it loud there?"
_ASKS_ABOUT = re.compile(r"\bco\b(?! the\b).*\b(?:khong|ko|chua)\b\W*$|\b(?:la|co phai)\b.*\b(?:khong|ko)\b\W*$|\b(?:the nao|ra sao)\b|^\W*(?:is(?! it possible\b)|are|does|do|was)\b")
# "Đổi sang ngày 28/12 Chợ Bến Thành" moves the trip; "Bảo tàng ngày 28/12 có mở cửa không?" asks. "Chuyến đi" is no change. "I can't make it on Sunday" is no change either.
_CHANGES_WHEN = re.compile(
    r"(?:(?:^\W*|\b(?:(?:can|could|shall) we|let['’]?s|please)\s+)make it(?=\s+(?:on\s+)?(?:\d|tomorrow|\w+day\b))"
    r"|\b(?:đổi|dời|chuyển|(?:doi|chuyen)(?!\s+di\b)|change|move|switch|reschedule|postpone))\b"
)
# The words of "28/12 mình cần ghé A nhé" and of when, how many and how much. Any other word makes it a question or a remark.
_GOING_WORDS = set((
    "di den toi ghe qua vao tham choi muon phai se dinh nhat dinh nhe nha nhen minh tui em anh chung ta bon nhom cho o tai thi la va voi cung luon hay vay ok oi "
    "ngay hom nay mai mot kia sang trua chieu dem khuya buoi luc tu truoc sau khoang thu hai ba nam sau bay chu nhat cuoi tuan thang gio h ruoi phut p chuyen lich trinh "
    "nguoi khach k tr trieu ngan nghin sach vnd million thoi de chot giup "
    "go going visit do let s us lets we i d ll would like want wanna to on at in the a an my our trip and with please then from until till before after by for "
    "today tonight tomorrow morning noon afternoon evening night am pm next this weekend monday tuesday wednesday thursday friday saturday sunday "
    "people persons pax adults"
).split())
# Two words in one spelling: "về trước 21h" and "vé", "cần ghé" and "can we", "ạ" and "à", "thích ghé" and "thích".
_GOING_PHRASES = re.compile(
    r"\bve (?=truoc|luc|\d)|\b(?:can|thich|nen)(?= (?:phai |se )?(?:di|ghe|den|toi|qua|vao|tham)\b)|(?<=want )to see\b|(?<=like )to see\b|\bcho vui\b"
)
# Without a place these propose a day: "28/12 thì sao?", "tối 28/12 có gì hay", "mai được không?".
_PROPOSES = re.compile(
    r"\b(?:(?:(?:có|co)\s+)?(?:được|duoc)\s+(?:không|khong|ko)|thì sao|thi sao|(?:what|how) about|instead|(?:có|co)\s+(?:gì|gi)\s+(?:hay|vui|chơi|choi|đẹp|dep)|(?:chỗ|cho|quán|quan) (?:nào|nao)|(?:can|could|shall) we)\b"
)
_GOES = re.compile(r"\b(?:đi|ghé|di|ghe|go|going|visit)\b")
_PARTS = re.compile(r"[,.;!\n]\s+")
_WISHES = re.compile(r"\b(?:nhé|nhe|nha|nhen|please)\W*$")
_PLANS = re.compile(r"\b(?:lap|len|xep|goi y) (?:lai )?(?:lich|ke hoach)\b|\bplan (?:a|the|my|our|me|us|it)\b")


def _only_says_to_go(message: str, *, place: bool = True) -> bool:
    """Whether a message, without the names of its places, says no more than when to go, with whom, for what and for how much.
    With no `place` in it, what the visitor likes or avoids is no remark about one either."""
    text = unicodedata.normalize("NFC", message).lower()
    if not place:
        text, proposed = _PROPOSES.subn(" ", text)
        text = re.sub(r"\?\s*$", " ", text) if proposed else text
    if "?" in text:
        return False
    text = _without_landmarks(re.sub(r"\bạ\b", " ", text)).replace(_A_NAME.lower(), " ")
    for code, words in _TASTE_WORDS.items():
        if not place or code.startswith(("gu:", "ai:")):
            text = words.sub(" ", text)
    text = _GOING_PHRASES.sub(" ", " ".join(fold_vn(text).split()))
    text = re.sub(rf"\b(?:{'|'.join(word for words in MODE_WORDS.values() for word in words)})\b", " ", text)
    return _GOING_WORDS.issuperset(re.findall(r"[^\W\d_]+", text))


def _says_to_go(message: str, *, place: bool) -> bool:
    """The whole message, or its last part: "28/12 mình rảnh, đi Chợ Bến Thành", "mai mình bận, 28/12 nhé"."""
    last = _PARTS.split(message.strip(" .!\n"))[-1].lower()
    return _only_says_to_go(message, place=place) or bool(_GOES.search(last) or _WISHES.search(last)) and _only_says_to_go(last, place=place)


_KEEP_AS_IS = re.compile(
    r"\W*(?:(?:thoi|khong|a|u|uh|ok|okay|oh|well|no|actually|vay)\W+)*"
    r"(?:thoi|(?:huy|bo)(?: (?:di|bo|viec|cac|moi))*(?: (?:thay doi|sua doi|chinh sua|yeu cau))|huy(?: (?:di|bo|no))?|(?:giu|de|cu giu|cu de)(?: (?:lich|lich trinh|ke hoach))?(?: (?:nguyen|y nguyen|nhu cu|nhu vay|cu))+(?: lich(?: cu| trinh)?)?"
    r"|khong (?:can )?(?:doi|sua|thay doi)(?: gi)? nua|keep (?:it|that|everything|the plan|my plan|the current plan)?\s*(?:as (?:it )?(?:is|was)|the same|unchanged)|keep as is"
    r"|never ?mind|forget (?:it|that|about it|about that)|leave it(?: as (?:it )?is)?|no changes?|cancel(?: (?:it|that|this|(?:the|this|that|my) (?:change|changes|edit)))?)"
    r"(?:\W+(?:nhe|nha|nhe ban|di|a|vay|luon|please|then|thanks|thank you|cam on))*\W*"
)
_POINTS_AT = re.compile(r"\b(?:do|nay|kia|it|there|here|that|this|they|these|those)\b")


@dataclass
class _Change:
    """What a message does to the places of the plan."""

    message: str  # without the words that say so
    removed: list[str] = field(default_factory=list)
    required: list[str] = field(default_factory=list)  # added, or put in the place of another
    kept: list[str] = field(default_factory=list)  # "đừng bỏ …"
    unclear: bool = False  # a part of it could not be read, so none of it is done


# In no word list and not the start of a unit, so what stands beside it is read as beside any name. "28/12 quán" would be a count of
# places, and "30 p…" half an hour.
_A_NAME = "Zorba"
_PEOPLE_AT_END = re.compile(r"(?:người|nguoi)$", re.IGNORECASE)
_DAY_OR_PEOPLE = re.compile(r"\s+(?:mai|nay|người|nguoi)\b", re.IGNORECASE)


def _names_in(folded: str, names: dict[str, list[str]]) -> list[str]:
    return [name for name in names if name in folded and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", folded)]


def _without_names(message: str, names: dict[str, list[str]], written: set[str], *, short: bool = False) -> str:
    """The message with a neutral word for each place it names. A short name may be ordinary words, as "Buổi Sáng", so one of two words
    counts only as it is written in the catalog, and one of a single word never does, unless `short`. "Cà phê sáng mai" is a coffee
    tomorrow, not the place "Cà Phê Sáng"."""
    text = unicodedata.normalize("NFC", message)
    plain = "".join(fold_vn(ch)[:1] or " " for ch in text)  # the same length as the text
    spans: list[tuple[int, int]] = []
    for name in _names_in(plain, names):  # the longest first
        for found in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", plain):
            begin, end = found.span()
            words, as_written = len(name.split()), text[begin:end] in written
            own_words = _DAY_OR_PEOPLE.match(text, end) or (  # "đi cà phê 2 người", unless how many is said beside it
                not short and _PEOPLE_AT_END.search(text[begin:end])
                and extract_vietnamese_slots(f"{text[:begin]}{_A_NAME}{text[end:]}").group_size is None)
            sure = (short or words > 2 or (words == 2 and as_written)) and (as_written or not own_words)
            if sure and not any(begin < other_end and other_begin < end for other_begin, other_end in spans):
                spans.append((begin, end))
    for begin, end in sorted(spans, reverse=True):
        text = f"{text[:begin]}{_A_NAME}{text[end:]}"
    return text


def _read_change(message: str, names: dict[str, list[str]], plan: M5PlanCandidate | None, selected_poi_id: str | None,
                 prior: ExtractedSlots | None, now: datetime) -> _Change | None:
    """`names` are folded names, the longest first, with the places that carry them. `selected_poi_id` is what "quán này" means."""
    text = unicodedata.normalize("NFC", message)
    plain = "".join(fold_vn(ch)[:1] or " " for ch in text)  # the same length as the text
    in_plan = {stop.poi_id for stop in plan.stops} if plan else set()
    change = _Change(text)
    name = "|".join(map(re.escape, _names_in(plain, names))) or r"(?!)"
    item = rf"(?:(?:{name})|{_PLACE_NOUN}(?:{name}))(?!\w)"
    several = re.compile(rf"{item}(?:{_ALSO}{item})*")
    several_kept = re.compile(rf"{item}(?:{_ALSO_KEPT}{item})*")
    several_or_with = re.compile(rf"{item}(?:(?:{_ALSO}|\s+voi\s+){item})*")
    swap_to = re.compile(rf"(?:[^,.;!?]{{0,30}}?\s)??{_INSTEAD.pattern}")
    spans: list[tuple[int, int]] = []
    lower = "".join(ch.lower()[:1] for ch in text)

    def places(found: re.Match[str], *, taken_out: bool) -> list[str]:
        ids: list[str] = []
        for one in re.finditer(rf"(?<!\w)(?:{name})(?!\w)", found[0]):
            branches = names[one[0]]
            here = [poi_id for poi_id in branches if poi_id in in_plan]
            if len(here) > 1 or (len(branches) > 1 and not taken_out):  # which branch?
                change.unclear = True
            ids += branches
        return ids

    def another_name(position: int) -> bool:
        """Something with a capital that is not in the catalog, as "Phở Không Có", but not a kind of place, as "Bảo tàng nhé"."""
        if not text[position:position + 1].isupper() or re.match(r"I\b", text[position:]):
            return False
        kind = next((found for words in _TASTE_WORDS.values() if (found := words.match(lower, position))), None)
        return kind is None or re.match(r"\s+[^\W\d_]", text[kind.end():]) is not None and text[kind.end():].lstrip()[0].isupper()

    def goes_on(end: int, also: str = _ALSO) -> bool:
        more = re.compile(also).match(plain, end)
        if more is None or _REMOVES.match(lower, more.end()) or _ADDS.match(plain, more.end()):
            return False
        # After a comma a new sentence may begin, so two capitals make a name there: "bỏ Quán A, Phở Hòa".
        return _UNNAMED.match(plain, more.end()) is not None or (
            another_name(more.end()) and ("," not in more[0] or re.match(r"\w+\s+[^\W\d_]", text[more.end():]) is not None
                                          and text[more.end():].split()[1][0].isupper()))

    position = 0
    while verb := _REMOVES.search(lower, position):
        position, kept = verb.end(), _KEEPS.search(lower, 0, verb.start())
        listed = several_kept if kept else several if verb["swap"] else several_or_with
        begin, found = verb.start(), listed.match(plain, verb.end())
        end = found.end() if found else verb.end()
        if found is None and not kept and _AND_NOTHING.match(plain, end) and (  # "Quán A thì bỏ đi"
            told := re.search(rf"({several_or_with.pattern})(?:\s*,)?\s+(?:(?:thi|nen|xin|cu|minh|hay)\s+)*$", plain[:begin])
        ):
            begin, found = told.start(), several_or_with.match(plain, told.start())
        if found is None:
            if _UNNAMED.match(plain, verb.end()) or (another_name(verb.end()) and not kept):
                this = selected_poi_id if _THIS_ONE.search(plain, verb.end()) else None
                if kept:
                    change.kept += [this] if this else []
                    spans.append((kept.start(), verb.end()))
                elif this:
                    change.removed.append(this)
                elif not (verb["swap"] and change.removed):
                    change.unclear = True
            if verb["swap"] and change.removed and (instead := swap_to.match(plain, verb.end())):  # "bỏ A, thay bằng B", "thay quán này bằng B"
                other = several.match(plain, instead.end())
                if other:
                    change.required += places(other, taken_out=False)
                    spans.append((verb.start(), other.end()))
                    position = other.end()
                else:
                    change.unclear = change.unclear or another_name(instead.end())
            continue
        ids = places(found, taken_out=True)
        if kept:
            change.kept += ids
            begin = kept.start()
        else:
            change.removed += ids
        if verb["swap"] and not kept and (instead := _INSTEAD.match(plain, end)):
            if other := several.match(plain, instead.end()):
                change.required += places(other, taken_out=False)
                end = other.end()
            elif another_name(instead.end()) or _A_TIME.match(plain, instead.end()):
                change.unclear = True
        change.unclear = change.unclear or goes_on(end, _ALSO_KEPT if kept else _ALSO)
        spans.append((begin, end))
        position = max(position, end)
    for verb in _AVOIDS.finditer(lower):
        found, sentence = several_or_with.match(plain, verb.end()), max(lower.rfind(mark, 0, verb.start()) for mark in ".;!?\n") + 1
        if (
            found is None or _AT_A_TIME.match(plain, found.end()) or _AVOIDED_WHEN.match(plain, found.end())
            or any(pattern.search(lower, 0, verb.start()) for pattern in (_KEEPS, _NOT_AVOIDED, WHY))
            or (verb["refuses"] and re.compile(r"\s+(?:thi|then)\b").match(plain, found.end()))
            or (verb["without"] and _NEVER_WITHOUT.search(lower, 0, verb.start()))
            or (verb["all_but"] and (_REMOVES.search(lower, sentence, verb.start()) or _NONE.search(lower, sentence, verb.start())))
        ):
            continue
        change.removed += places(found, taken_out=True)
        change.unclear = change.unclear or goes_on(found.end())
        spans.append((verb.start(), found.end()))
    for verb in _TURNS_DOWN.finditer(lower):
        if found := several_or_with.match(plain, verb.end()):
            if WHY.search(lower, 0, verb.start()):
                continue
            if when := _AT_A_TIME.match(plain, found.end()):
                clause = re.compile(r"[^,.;!?]*").match(text, when.end())
                if not (when["into"] and shares_the_time(clause[0], text[:verb.start()] + text[clause.end():], prior, now)):
                    continue
            change.removed += places(found, taken_out=True)
            change.unclear = change.unclear or goes_on(found.end())
            spans.append((verb.start(), found.end()))
        elif this := _THIS_PLACE.match(plain, verb.end()):
            if selected_poi_id:
                change.removed.append(selected_poi_id)
                spans.append((verb.start(), this.end()))
            else:
                change.unclear = change.unclear or plan is not None
    for verb in (*_ADDS.finditer(plain), *_PUTS_BACK.finditer(plain)):
        found = several.match(plain, verb.end())
        if found is None and verb.re is _ADDS and another_name(re.compile(rf"{_PLACE_NOUN}?").match(plain, verb.end()).end()):
            change.unclear = True
        if found is None or any(begin < found.end() and verb.start() < end for begin, end in spans):
            continue
        back = _BACK.match(plain, found.end())
        if verb.re is _PUTS_BACK and back is None:
            continue
        change.required += places(found, taken_out=False)
        change.unclear = change.unclear or goes_on(found.end())
        spans.append((verb.start(), back.end() if back else found.end()))
    if change.unclear:
        change.removed, change.required, change.kept = [] if plan else change.removed, [], []  # without a plan nothing waits for the answer
    elif not spans and not change.removed:
        return None
    for begin, end in spans:
        text = text[:begin] + " " * (end - begin) + text[end:]
    change.message = text
    change.removed = [poi_id for poi_id in dict.fromkeys(change.removed) if poi_id not in change.required]
    return change


def _left_out_text(names: list[str], language: str) -> str:
    return f"I left out: {', '.join(names)}." if language == "en" else f"Mình để ngoài lịch: {', '.join(names)}."


def _not_removed_text(plan: M5PlanCandidate, language: str) -> str:
    names = ", ".join(stop.poi_name for stop in plan.stops)
    example = plan.stops[0].poi_name if plan.stops else ""
    if language == "en":
        return (f'I am not sure which place you mean, so no place was added, it was not removed and nothing has changed. Type its name, for example "remove {example}". '
                f"Your plan has: {names}.")
    return f"Mình chưa chắc bạn nói điểm nào nên chưa bỏ, chưa thêm điểm nào và chưa đổi gì. Hãy gõ tên điểm, ví dụ “bỏ {example}”. Lịch đang có: {names}."


def _about_text(cards: list[POIEvidenceCard], language: str) -> str:
    """What visitors told us about the thing asked, for each place."""
    en = language == "en"
    lines = []
    for card in cards:
        known = [card.taste_caution, *card.taste_reasons][:2] if card.taste_caution else card.taste_reasons
        said = "; ".join(note.en if en else note.vi for note in known) or ("nobody has told us about this yet" if en else "chưa có ai kể về điều này")
        lines.append(f"• {card.name}: {said}.")
    return "\n".join(lines)


def _stored_request(raw: dict | None, conv_id: str) -> StructuredTripRequest | None:
    if not raw:
        return None
    try:
        return StructuredTripRequest.model_validate(raw)
    except ValidationError:  # no exc_info: it quotes the values, which hold the visitor's taste
        logger.warning("Invalid persisted structured_request on conv=%s", conv_id)
        return None


def _load_poi_aliases(db: Session) -> tuple[dict[str, tuple[str, str]], set[str]]:
    pois = db.scalars(select(POI).where(schedulable())).all()
    aliases: dict[str, tuple[str, str]] = {}
    valid_ids: set[str] = set()
    for p in pois:
        valid_ids.add(p.id)
        name = " ".join(p.name.split())  # as it is typed
        aliases[fold_vn(name)] = (p.id, name)
        for al in (p.aliases or []):
            if al:
                aliases[fold_vn(al)] = (p.id, name)
    return aliases, valid_ids


def _resolve_poi_by_text(db: Session, text: str) -> POI | None:
    res = search_unified_pois(db, M3RetrievalSearchRequest(query=text, mode="hybrid", limit=1))
    if not res.items:
        return None
    return db.get(POI, res.items[0].poi_id)


# What is read from a message without the names of places. The rest is about the places themselves.
_TRIP_FACTS = (
    "trip_date", "start_time", "end_time", "group_size", "budget_vnd", "budget_per_person_ambiguous", "budget_per_person_value", "travel_mode",
    "travel_mode_confirmed", "slot_lock_hints", "buffer_min", "delay_min", "query_time", "contradictions", "missing_required",
)

_WHEN = ("trip_date", "start_time", "end_time", "contradictions", "missing_required", "fixed_visit", "slot_lock_hints")

_NOTHING_SAID = extract_vietnamese_slots("")

# What an edit takes from the conversation. The rest of the stored request stays, such as its start point and its confirmed delays.
_FROM_SLOTS = (
    "group_size", "budget_vnd", "travel_mode", "intent_weights", "taste", "prefer_poi_ids", "buffer_min", "require_wheelchair",
    "indoor_only_if_rain", "prefer_indoor", "activity_roles", "dietary_tags",
)


def _edit_text(plan: M5PlanCandidate, request: StructuredTripRequest, cost_delta_vnd: int | None, language: str) -> str:
    start, end = (as_aware(at).astimezone(VN_TZ) for at in (request.start_at, request.end_at))
    trip = f"{start.strftime('%d/%m/%Y %H:%M')}–{end.strftime('%H:%M')}"
    stops = " → ".join(stop.poi_name for stop in plan.stops)
    if language == "en":
        cost = f"group cost {_cost_text(plan, 'en')}" if cost_delta_vnd is None else f"cost difference {cost_delta_vnd:+,} VND"
        return (f"This is a preview of the change (revision {request.request_revision}): {trip}, {request.group_size} people, {stops}, {cost}. "
                "Required places and places already visited are kept. It applies only after you press confirm.")
    cost = f"chi phí nhóm {_cost_text(plan)}" if cost_delta_vnd is None else f"chênh lệch chi phí {cost_delta_vnd:+,} ₫"
    return (f"Đã tạo bản xem trước chỉnh sửa (revision {request.request_revision}): {trip}, {request.group_size} người, {stops}, {cost}, "
            "giữ nguyên các điểm bắt buộc và điểm đã đi. Thay đổi chỉ được áp dụng sau khi bạn bấm xác nhận.")


def _slots_to_structured_request(
    slots: ExtractedSlots,
    req: M3ConciergeRequest,
    *,
    revision: int,
    departure: POI | None = None,
) -> StructuredTripRequest | None:
    if slots.missing_required or slots.contradictions:
        return None
    # The slots of somebody signed in start from their preferences alone, and then nothing is listed as missing.
    if not (slots.trip_date and slots.start_time and slots.end_time and slots.group_size is not None):
        return None
    sh, sm = map(int, slots.start_time.split(":"))
    eh, em = map(int, slots.end_time.split(":"))
    start_dt = datetime.combine(slots.trip_date, dt_time(sh, sm), tzinfo=VN_TZ)
    end_dt = datetime.combine(slots.trip_date, dt_time(eh, em), tzinfo=VN_TZ)
    lat = req.origin_latitude if req.origin_latitude is not None else DEFAULT_CENTER[0]
    lon = req.origin_longitude if req.origin_longitude is not None else DEFAULT_CENTER[1]
    label = req.origin_label or "Trung tâm Quận 1"
    point = GeoPoint(latitude=lat, longitude=lon, label=label)
    if slots.departure_place:
        if departure is None:
            return None  # A named origin must never fall back to the default city centre.
        point = GeoPoint(latitude=departure.latitude, longitude=departure.longitude, label=departure.name, poi_id=departure.id)
    return StructuredTripRequest(
        origin=point,
        destination=point,
        start_at=start_dt,
        end_at=end_dt,
        group_size=slots.group_size,
        budget_vnd=slots.budget_vnd if slots.budget_vnd is not None else ASSUMED_BUDGET_PER_PERSON_VND * slots.group_size,
        travel_mode=slots.travel_mode or "motorcycle",
        intent_weights=slots.intent_weights,
        taste=slots.taste or TripTaste(),
        activity_roles=slots.activity_roles,
        must_visit_poi_ids=slots.must_visit_poi_ids,
        prefer_poi_ids=slots.prefer_poi_ids,
        buffer_min=slots.buffer_min if slots.buffer_min is not None else BUFFER_MIN,
        require_wheelchair=bool(slots.require_wheelchair),
        indoor_only_if_rain=bool(slots.indoor_only_if_rain),
        dietary_tags=slots.dietary_tags,
        request_revision=revision,
    )


def _find_class(db: Session, visit: FixedVisit, request: StructuredTripRequest) -> SlotLock | None:
    """The one session of the class that starts at the hour asked for, has the seats and fits the trip."""
    terms = class_terms(visit.name)
    items = ExperienceService(ExperienceRepository(db)).list(
        start_at=request.start_at, end_at=request.end_at, group_size=request.group_size,
        district=PILOT_DISTRICT, total_budget_vnd=request.budget_vnd, verified_only=True,
    )
    matches = [
        SlotLock(slot_id=slot.id, experience_id=item.id, poi_id=item.poi_id)
        for item in items if terms and terms <= class_terms(item.name)
        for slot in item.slots
        if as_aware(slot.start_at).astimezone(VN_TZ).strftime("%H:%M") == visit.start_time
        and slot.available_remaining is not None and slot.available_remaining >= request.group_size
    ]
    # A later inventory refresh can introduce a second workshop with the same title.
    # Only a previously selected slot is allowed to disambiguate it.
    pinned = {lock.slot_id for lock in request.locked_slots}
    if pinned:
        matches = [match for match in matches if match.slot_id in pinned]
    return matches[0] if len(matches) == 1 else None


def _with_session(request: StructuredTripRequest, locks: list[SlotLock]) -> StructuredTripRequest:
    """The request that keeps these sessions, also of a class that was dropped before."""
    kept = {lock.experience_id for lock in locks}
    return request.model_copy(update={
        "locked_slots": locks, "excluded_experience_ids": [e for e in request.excluded_experience_ids if e not in kept],
    })


def _booked_slots(db: Session, user_id: str | None, slot_ids: list[str]) -> set[str]:
    """Those of the sessions the visitor has booked or holds."""
    if not user_id or not slot_ids:
        return set()
    return set(db.scalars(select(Booking.slot_id).where(
        Booking.user_id == user_id, Booking.slot_id.in_(slot_ids), Booking.status.in_(LIVE_STATUSES),
        or_(Booking.status.not_in(HOLD_STATUSES), Booking.hold_expires_at > datetime.now(timezone.utc)),
    )))


def _is_class(db: Session, visit: FixedVisit, lock: SlotLock) -> bool:
    experience = db.get(Experience, lock.experience_id) if lock.experience_id else None
    return experience is not None and class_terms(visit.name) <= class_terms(experience.name)


def _no_class_text(visit: FixedVisit, group_size: int, language: str) -> str:
    if language == "en":
        return f"Cannot identify one available {visit.name} at {visit.start_time} for {group_size} people. Check the date and seats."
    return (f"Chưa xác định được duy nhất một ca {visit.name} lúc {visit.start_time} cho {group_size} người. "
            "Hãy kiểm tra ngày, địa điểm và số chỗ.")


def _budget_assumption(group_size: int) -> LocalText:
    per_person = f"{ASSUMED_BUDGET_PER_PERSON_VND:,}"
    total = f"{ASSUMED_BUDGET_PER_PERSON_VND * group_size:,}"
    return LocalText(
        code="BUDGET_ASSUMED",
        vi=f"Bạn chưa nói ngân sách nên mình tạm tính {per_person.replace(',', '.')}đ/người, cả nhóm {total.replace(',', '.')}đ.",
        en=f"You gave no budget, so I assumed {per_person} VND per person, {total} VND for the group.",
    )


def _cost_text(plan: M5PlanCandidate, language: str = "vi") -> str:
    if language == "en":
        if plan.unknown_price_count and plan.unknown_price_count == len(plan.stops):
            return "price unknown"
        text = f"{'estimated ' if plan.cost_estimated else ''}{plan.total_cost_vnd:,} VND"
        return f"{text}, without {plan.unknown_price_count} stop(s) of unknown price" if plan.unknown_price_count else text
    if plan.unknown_price_count and plan.unknown_price_count == len(plan.stops):
        return "chưa rõ giá"
    text = f"{'ước tính ' if plan.cost_estimated else ''}{plan.total_cost_vnd:,} ₫"
    return f"{text}, chưa gồm {plan.unknown_price_count} điểm chưa rõ giá" if plan.unknown_price_count else text


def _format_plan_comparison(plans: list[M5PlanCandidate], fewer_reason: str | None, language: str = "vi") -> str:
    missing_prices = any(p.unknown_price_count for p in plans)
    if language == "en":  # the planner words its strengths, trade-offs and reasons in Vietnamese only
        if not plans:
            return "No plan meets all of your conditions."
        lead = f"{len(plans)} suggested {'plan' if len(plans) == 1 else 'plans'}. No seats are held."
        if missing_prices:
            lead += " For plans with missing prices, I can't confirm the total fits your budget."
        return "\n".join([lead, *(
            f"• Plan #{p.rank}: {' → '.join(s.poi_name for s in p.stops)} | Group: {_cost_text(p, language)} | "
            f"{round(p.total_travel_sec / 60)} min travel, {round(p.total_wait_sec / 60)} min waiting | "
            f"Back at {as_aware(p.estimated_return_at).astimezone(VN_TZ).strftime('%H:%M')}."
            for p in plans
        )])
    if not plans:
        return "Không tìm thấy phương án khả thi nào thỏa toàn bộ điều kiện hiện tại."
    lines = [f"Mình tìm được {len(plans)} phương án dự kiến, chưa giữ chỗ."]
    if missing_prices:
        lines.append("Với lịch còn thiếu giá, mình chưa thể xác nhận tổng chi phí nằm trong ngân sách.")
    for p in plans:
        stops_str = " → ".join(s.poi_name for s in p.stops)
        ret_str = as_aware(p.estimated_return_at).astimezone(VN_TZ).strftime("%H:%M")
        lines.append(
            f"• Phương án #{p.rank} (U={p.utility.total_utility:.3f}, phù hợp {p.utility.fit_score:.2f}): "
            f"{stops_str} | Nhóm: {_cost_text(p)} | Đi {round(p.total_travel_sec / 60)}p, chờ {round(p.total_wait_sec / 60)}p | Về lúc {ret_str}."
        )
        if p.strengths:
            lines.append(f"  + Điểm mạnh: {p.strengths[0]}")
        if p.trade_offs:
            lines.append(f"  - Đánh đổi: {p.trade_offs[0]}")
    if fewer_reason:
        lines.append(f"Lưu ý: {fewer_reason}")
    return "\n".join(lines)


def _simulate_plan_position(plan: M5PlanCandidate, query_hhmm: str) -> M3TimePositionCard:
    qh, qm = map(int, query_hhmm.split(":"))
    if not plan.stops:
        return M3TimePositionCard(query_time=query_hhmm, status="unknown", label="Lịch trình chưa có điểm dừng.", plan_id=plan.plan_id, plan_version=plan.version)

    ref_date = as_aware(plan.stops[0].arrival_at).astimezone(VN_TZ).date()
    q_dt = datetime.combine(ref_date, dt_time(qh, qm), tzinfo=VN_TZ)

    first_leg_start = as_aware(plan.legs[0].departure_at).astimezone(VN_TZ) if plan.legs else as_aware(plan.stops[0].arrival_at).astimezone(VN_TZ)
    if q_dt < first_leg_start:
        return M3TimePositionCard(
            query_time=query_hhmm,
            status="before_start",
            label=f"Chưa xuất phát (dự kiến khởi hành lúc {first_leg_start.strftime('%H:%M')}).",
            plan_id=plan.plan_id,
            plan_version=plan.version,
        )

    for stop in plan.stops:
        arr = as_aware(stop.arrival_at).astimezone(VN_TZ)
        start = as_aware(stop.service_start_at).astimezone(VN_TZ)
        dep = as_aware(stop.departure_at).astimezone(VN_TZ)
        if arr <= q_dt < start:
            return M3TimePositionCard(
                query_time=query_hhmm,
                status="waiting",
                label=f"Đang chờ vào ca tại {stop.poi_name} (bắt đầu {start.strftime('%H:%M')}).",
                latitude=stop.latitude,
                longitude=stop.longitude,
                plan_id=plan.plan_id,
                plan_version=plan.version,
            )
        if start <= q_dt <= dep:
            return M3TimePositionCard(
                query_time=query_hhmm,
                status="visiting",
                label=f"Đang tham quan/trải nghiệm tại {stop.poi_name} ({start.strftime('%H:%M')}–{dep.strftime('%H:%M')}).",
                latitude=stop.latitude,
                longitude=stop.longitude,
                plan_id=plan.plan_id,
                plan_version=plan.version,
            )

    ret = as_aware(plan.estimated_return_at).astimezone(VN_TZ)
    if q_dt <= ret:
        return M3TimePositionCard(
            query_time=query_hhmm,
            status="travelling",
            label=f"Đang di chuyển trên lộ trình (dự kiến kết thúc lúc {ret.strftime('%H:%M')}).",
            plan_id=plan.plan_id,
            plan_version=plan.version,
        )
    return M3TimePositionCard(
        query_time=query_hhmm,
        status="completed",
        label=f"Lịch trình dự kiến đã kết thúc lúc {ret.strftime('%H:%M')}.",
        plan_id=plan.plan_id,
        plan_version=plan.version,
    )


def handle_concierge_turn(
    db: Session,
    payload: M3ConciergeRequest,
    *,
    provider: StructuredOutputProvider | None = None,
    user: User | None = None,
    rate_limit_key: str | None = None,
) -> M3ConciergeResponse:
    """Main M3 stateful concierge entry point — works identically online & offline."""
    t0 = time.perf_counter()
    actor_id = user.id if user else None
    chat_rate_limiter.check(rate_limit_key or actor_id or "anon")

    adapter = HardenedM3LLMAdapter(provider)
    language = payload.language
    en = language == "en"
    now = _now()

    # Stage 0: Prompt Injection & XSS defense
    sec = detect_prompt_injection(payload.message)
    conv = get_or_create_conversation(db, conversation_id=payload.conversation_id, user=user)
    prior_slots: ExtractedSlots | None = None
    if conv.extracted_slots:
        try:
            prior_slots = ExtractedSlots.model_validate(conv.extracted_slots)
        except ValidationError:
            # No exc_info here and below: a validation error quotes the values, which hold the visitor's taste.
            logger.warning("Corrupt persisted extracted_slots on conv=%s; resetting slots", conv.id)
            prior_slots = None
    committed_slots = prior_slots.model_copy(deep=True) if prior_slots else None

    if not sec.safe:
        reply_text = (
            "This request contains instructions that are not allowed, so it was blocked for safety. "
            "I can only help you find places, get directions, and build and compare itineraries."
        ) if en else (
            "Yêu cầu chứa chỉ thị không hợp lệ nên hệ thống đã chặn theo chính sách bảo mật. "
            "Mình chỉ hỗ trợ tìm địa điểm, chỉ đường, lập và so sánh lịch trình."
        )
        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        m3_telemetry.record(
            latency_ms=latency,
            assistant_mode=adapter.assistant_mode,
            primary_intent="out_of_scope",
            tools_invoked=0,
            security_flagged=True,
        )
        return M3ConciergeResponse(
            conversation_id=conv.id,
            request_revision=int(conv.request_revision or 1),
            assistant_mode=adapter.assistant_mode,  # type: ignore[arg-type]
            fallback_version=M3_FALLBACK_VERSION if not adapter.is_configured else None,
            intent=classify_multi_intent(""),
            reply=reply_text,
            extracted_slots=prior_slots or ExtractedSlots(),
            security_flagged=True,
            latency_ms=latency,
        )

    clean_msg = sec.sanitized_text
    poi_aliases, valid_poi_ids = _load_poi_aliases(db)

    # Apply opt-in preferences only when enabled & not opted out (M3-16)
    if user is not None and payload.use_preferences:
        prefs = get_user_preferences(db, user)
        if not prefs.opt_out:
            base = prior_slots or ExtractedSlots()
            if not base.intent_weights and prefs.preferred_intents:
                w = round(1.0 / len(prefs.preferred_intents), 4)
                base.intent_weights = {k: w for k in prefs.preferred_intents}
            if base.require_wheelchair is None and prefs.require_wheelchair:
                base.require_wheelchair = True
            if base.travel_mode is None and prefs.default_travel_mode:
                base.travel_mode = prefs.default_travel_mode
            if not base.dietary_tags and prefs.dietary_tags:
                base.dietary_tags = list(prefs.dietary_tags)
            prior_slots = base

    active_previews: list[M5PlanCandidate] = []
    for raw_p in (conv.active_previews or []):
        try:
            active_previews.append(M5PlanCandidate.model_validate(raw_p))
        except ValidationError:
            logger.warning("Skipping legacy/invalid persisted preview on conv=%s", conv.id)
    has_active_plan = bool(active_previews or payload.selected_plan_id or conv.selected_plan_id)
    standing_req = _stored_request(conv.structured_request, conv.id)
    has_plan = bool(active_previews) and standing_req is not None

    # A change that waits for confirmation, or for an answer to a question about it. The next change adds to it.
    pending = conv.pending_edit if isinstance(conv.pending_edit, dict) and has_plan else None
    draft_slots, draft_req = prior_slots, standing_req
    given_up = has_plan and _KEEP_AS_IS.fullmatch(fold_vn(clean_msg)) is not None
    if given_up:
        pending = None
    if pending:
        try:
            draft_slots = ExtractedSlots.model_validate(pending.get("extracted_slots"))
            draft_req = StructuredTripRequest.model_validate(pending.get("structured_request"))
        except ValidationError:
            logger.warning("Corrupt pending edit on conv=%s; ignoring it", conv.id)
            pending, draft_slots, draft_req = None, prior_slots, standing_req

    names: dict[str, list[str]] = {}
    for poi_id, name in sorted((pid, name) for pid, name in set(poi_aliases.values())):
        if len(name) >= 4:
            names.setdefault(fold_vn(name), []).append(poi_id)
    names = dict(sorted(names.items(), key=lambda item: -len(item[0])))

    # The plan the visitor has open: the one selected, or one with the place selected, or the first.
    open_plan_id = payload.selected_plan_id or next(
        (p.plan_id for p in active_previews if payload.selected_poi_id in {stop.poi_id for stop in p.stops}), conv.selected_plan_id)
    base_plan = next((p for p in active_previews if p.plan_id == open_plan_id), active_previews[0] if active_previews else None)
    plan_poi_ids = [stop.poi_id for stop in base_plan.stops] if base_plan else []
    in_any_plan = {stop.poi_id for p in active_previews for stop in p.stops} | {
        stop["poi_id"] for p in (pending or {}).get("plans", []) for stop in p["stops"]}  # those of a card that waits are shown too
    change = None if given_up else _read_change(clean_msg, names, base_plan, payload.selected_poi_id if payload.selected_poi_id in in_any_plan else None, draft_slots, now)
    request_msg = change.message if change else clean_msg

    # A short answer is an answer to the question that is open, also after other questions on the way.
    asked_about = next((turn["asks"] for turn in reversed(conv.turns or []) if turn.get("asks")), None)
    open_question, open_chips = build_targeted_clarification(draft_slots, language=language) if draft_slots and asked_about else (None, [])
    if open_question is None or asked_field(open_chips) != asked_about:
        open_question = asked_about = None
    if asked_about and not given_up:
        request_msg = read_short_answer(request_msg, asked_about, known=draft_slots, offered=open_chips[0].value if open_chips else None, now=now)

    # "Cơm Trưa A" says nothing about noon: when, how many and how much are read without the names.
    written = {unicodedata.normalize("NFC", name) for _, name in poi_aliases.values()}
    trip_msg = _without_names(request_msg, names, written)
    folded = fold_vn(clean_msg)
    asked = _names_in(folded, names)
    if asked and _ASKS_ABOUT.search(folded):  # "Morning có ồn không?" is about the place, unless something about the trip is left without it
        rest = _without_names(request_msg, names, written, short=True)
        left, known = extract_vietnamese_slots(rest, now=now), draft_slots or ExtractedSlots()
        if all(getattr(left, key) == getattr(_NOTHING_SAID, key) for key in _TRIP_FACTS) and (
            extract_vietnamese_slots(rest, prior=draft_slots, now=now).group_size == known.group_size
        ):
            trip_msg = rest

    plain_text = unicodedata.normalize("NFC", clean_msg).lower()
    names_place = bool(asked) or _without_landmarks(plain_text) != plain_text
    *earlier, last = _PARTS.split(trip_msg.strip(" .!\n"))
    if has_plan and earlier and _only_says_to_go(last, place=names_place) and extract_vietnamese_slots(last, now=now).trip_date:
        # "Mai mình bận, 28/12 nhé" is about 28/12.
        trip_msg = ", ".join([*(part for part in earlier if not extract_vietnamese_slots(part, now=now).trip_date), last])

    def read(prior: ExtractedSlots | None = None, aliases: dict[str, tuple[str, str]] | None = None) -> ExtractedSlots:
        everything = extract_vietnamese_slots(request_msg, prior=prior, now=now, poi_aliases=aliases)
        if trip_msg == request_msg:
            return everything
        trip = extract_vietnamese_slots(trip_msg, prior=prior, now=now)
        return everything.model_copy(update={key: getattr(trip, key) for key in _TRIP_FACTS})

    said = read()  # this message alone
    slots = read(draft_slots, poi_aliases)
    old_likes = draft_slots.taste.likes if draft_slots and draft_slots.taste else []
    likes_lost = bool(set(old_likes) - set(slots.taste.likes if slots.taste else []))
    if change and change.unclear and likes_lost:
        change = None  # "bỏ quán bar" takes back a taste, not a place
    # "Thêm 1 người", "giữ lớp gốm lúc 10 giờ", "bỏ lớp gốm" change the plan; "thêm 1 người có đông không?" does not.
    turn = parse_edit(request_msg)
    wish = re.sub(r"\b(?:co )?duoc khong\b\W*$", "", folded)
    turn_asks = "?" in wish or _ASKS_ABOUT.search(wish) is not None
    only_asks = turn_asks and not turn.simple and bool(turn.delta or turn.visit or turn.dropped is not None)
    if only_asks:
        slots = slots.model_copy(update={key: getattr(draft_slots or ExtractedSlots(), key) for key in ("group_size", "missing_required", "taste", "fixed_visit", "slot_lock_hints")})
    # The sessions of the class to drop, in the plan that is open and the change that waits.
    dropped_ids: list[str] = []
    if turn.dropped is not None and not only_asks and has_plan:
        in_plan = {lock.experience_id for lock in draft_req.locked_slots} | {stop.experience_id for stop in base_plan.stops}
        dropped_ids = [e.id for e in db.scalars(select(Experience).where(Experience.id.in_(filter(None, in_plan)))) if names_class(turn.dropped, e.name)]
    drops_class = bool(dropped_ids) or (not only_asks and slots.fixed_visit is None and draft_slots is not None and draft_slots.fixed_visit is not None)
    if change and change.unclear and drops_class:
        change = None  # "bỏ Lớp Gốm" is about a class, not a place
    said_when = bool(said.trip_date or said.start_time or said.end_time or {"DATE_PASSED", "DATE_INVALID", "TIME_WINDOW_UNCLEAR"} & {*said.contradictions}
                     or "TIME_WINDOW_UNCLEAR" in slots.contradictions)
    other_change = bool(
        said_when or said.group_size or said.travel_mode or said.budget_vnd is not None or said.budget_per_person_ambiguous
        or slots.group_size != (draft_slots.group_size if draft_slots else None)
    )
    taste_changed = slots.taste != (draft_slots.taste if draft_slots else None)  # "không thích cà phê nữa" alone says no wish
    under_way = has_active_plan or bool(prior_slots and (prior_slots.missing_required or prior_slots.contradictions))

    # "quán đó có ồn không?" asks about places and changes nothing.
    asks_about = said.taste is not None and not other_change and bool(_ASKS_ABOUT.search(folded)) and bool(asked or has_active_plan)
    about_ids = [poi_id for name in asked for poi_id in names[name]] or (
        plan_poi_ids if _POINTS_AT.search(re.sub(r"\b(?:is|are) there\b", " ", folded)) else [])
    noted = False
    if asks_about:
        slots = draft_slots or slots.model_copy(update={"taste": None})
        # "mình ngại ồn, có quán nào yên tĩnh hơn không": the first half is no question.
        told = ". ".join(part for part in re.split(r"[,.;!?\n]", request_msg) if part.strip() and not _ASKS_ABOUT.search(fold_vn(part)))
        if told and extract_vietnamese_slots(told, now=now).taste:
            noted = has_plan and pending is None
            slots = slots.model_copy(update={"taste": extract_vietnamese_slots(told, prior=slots, now=now).taste})
    # "đừng bỏ …" and nothing else
    back = {*(change.kept if change else []), *(change.required if change else []), *(
        poi_id for name in _names_in(fold_vn(request_msg), names) for poi_id in names[name])}
    only_kept = bool(
        change and has_plan and not (change.unclear or change.removed or change.required or other_change or taste_changed or turn.visit)
        and not back & {*draft_req.excluded_poi_ids}
    )
    moves_day = False
    if said_when:
        if moved := _CHANGES_WHEN.search(plain_text):
            moves_day = not _KEEPS.search(plain_text, 0, moved.start()) and not _ASKS_ABOUT.search(re.sub(r"\bco duoc khong\b", "", folded))
        else:
            moves_day = _says_to_go(_without_names(request_msg, names, written, short=True), place=names_place) or (
                not turn_asks and _PLANS.search(folded) is not None)
    # "28/12 đi với bà ngoại" may be a wish or a remark, so it is shown to be confirmed.
    unsure = has_plan and said_when and not (names_place or moves_day or turn_asks) and _GOES.search(plain_text) is not None and not re.search(r"\b(?:khong|chua|chang|not|never)\b", folded)
    turn_edits = not (given_up or only_kept) and (turn.simple or (
        not turn_asks and (drops_class or unsure or bool(turn.delta or (turn.visit and re.search(r"\b(?:giu|keep)\b", folded))))))
    # It names a day and does not say to go then. An hour alone ("kết thúc lúc 21h") is about the trip.
    remarks = bool(
        has_plan and said_when and not moves_day and not turn_edits and change is None
        and (names_place or said.trip_date or not ("TIME_WINDOW_UNCLEAR" in slots.contradictions or re.search(r"\d", trip_msg))))
    if remarks:
        slots = slots.model_copy(update={"group_size": draft_slots.group_size})
    intent = classify_multi_intent(
        "" if given_up or only_kept else trip_msg if asks_about else request_msg if asked_about else clean_msg,
        has_active_plan=has_active_plan,
        is_outing=(said_when and said.taste is not None and not remarks) or (has_plan and moves_day) or turn_edits or (under_way and likes_lost and not asks_about),
        updates_trip=not (asks_about or remarks or only_asks or given_up or only_kept) and (said.taste is not None or turn_edits or (under_way and (other_change or taste_changed))),
        changes_places=has_plan and not only_kept and (change is not None or turn_edits),
        asks_about_place=asks_about or (remarks and names_place),
        changes_nothing=remarks or only_asks,
    )
    if change:
        if standing_req and has_plan:  # a required place that is kept after all is required again
            change.required += [p for p in change.kept if p in standing_req.must_visit_poi_ids and p not in change.required]
        gone = {name for poi_id, name in poi_aliases.values() if poi_id in change.removed}
        slots = slots.model_copy(update={
            "must_visit_poi_ids": list(dict.fromkeys([*(p for p in slots.must_visit_poi_ids if p not in change.removed), *change.required])),
            "prefer_poi_ids": [p for p in slots.prefer_poi_ids if p not in change.removed],
            "must_visit_names": [name for name in slots.must_visit_names if name not in gone],
            "prefer_names": [name for name in slots.prefer_names if name not in gone],
        })
        if slots.fixed_visit and any(lock.poi_id in change.removed and _is_class(db, slots.fixed_visit, lock) for lock in (draft_req.locked_slots if draft_req else [])):
            slots = slots.model_copy(update={"fixed_visit": None})  # the class goes with its place

    # One message gives one result: a change to a plan is a preview to confirm, anything else that plans makes new plans.
    wants_plan = "optimize_top5_plans" in intent.actions
    wants_edit = "edit_itinerary_preview" in intent.actions or "replan_after_delay" in intent.actions
    editing = has_plan and (wants_edit or (pending is not None and wants_plan))
    if draft_slots and not (wants_plan or wants_edit) and (has_plan or (draft_slots.trip_date and not moves_day)):  # the day of a question or a remark is not the day of the trip
        slots = slots.model_copy(update={key: getattr(draft_slots, key) for key in _WHEN})
    if not editing and pending:  # the rest of the answer is about the trip as it stands
        slots = draft_slots = prior_slots or ExtractedSlots()

    tools_invoked: list[str] = []
    tool_error = False
    poi_cards: list[POIEvidenceCard] = []
    route_card: M3RouteCard | None = None
    plan_previews: list[M5PlanCandidate] = list(active_previews)
    fewer_reason: str | None = None
    notices: list[LocalText] = []
    edit_diff_preview: M5ReplanDiff | None = None
    requires_edit_confirmation = False
    time_pos_card: M3TimePositionCard | None = None
    departure_suggestion: dict | None = None
    booking_preview_cards: list[M3BookingPreviewCard] = []
    clarif_question: str | None = None
    clarif_chips: list[ClarificationChip] = []
    reply_parts: list[str] = []
    pending_edit_payload: dict | None = None
    no_class = False  # the class to keep has no session, so nothing is planned

    departure_name = fold_vn(slots.departure_place or "")
    match = poi_aliases.get(departure_name)
    departure = db.get(POI, match[0]) if match and len(names.get(departure_name, [])) <= 1 else None
    structured_req = _slots_to_structured_request(
        slots, payload, revision=int(conv.request_revision or 1), departure=departure,
    )
    before = draft_slots or ExtractedSlots()
    moved_now = slots.trip_date != before.trip_date or names_a_start(trip_msg) or (slots.start_time or "") < (before.start_time or "")
    moved = bool(pending and pending.get("moved")) or moved_now
    # A confirmed delay is in the stored start only. It gives way to another day or start, not to another end.
    known_req = draft_req if editing else standing_req
    if structured_req is not None and known_req is not None and not moved:
        structured_req = structured_req.model_copy(update={"start_at": max(structured_req.start_at, as_aware(known_req.start_at))})
    planning = not editing and (wants_plan or (wants_edit and (structured_req is not None or under_way)))
    if structured_req is not None:  # a place that was taken out stays out
        before_now = standing_req.excluded_poi_ids if standing_req else [p for turn in conv.turns or [] for p in turn.get("turned_down", [])]
        kept_out = [p for p in dict.fromkeys([*before_now, *(change.removed if change and not editing else [])])
                    if p not in back and p not in structured_req.must_visit_poi_ids]
        no_sessions = list(dict.fromkeys([*(standing_req.excluded_experience_ids if standing_req else []), *dropped_ids]))
        structured_req = structured_req.model_copy(update={"excluded_poi_ids": kept_out, "excluded_experience_ids": no_sessions})
    assumptions = [_budget_assumption(structured_req.group_size)] if structured_req and slots.budget_vnd is None else []

    keep = "Keep as is" if en else "Giữ như cũ"
    keep_chip = ClarificationChip(field="edit", label=keep, value=keep)

    def clarify() -> tuple[str | None, list[ClarificationChip]]:
        question, chips = build_targeted_clarification(slots, language=language)
        if not question and slots.departure_place and departure is None:
            return (
                "I couldn't identify the starting point. Use a place from the catalog, for example “from Chợ Bến Thành at 9am”."
                if en else "Mình chưa xác định được điểm xuất phát. Bạn ghi lại tên trong danh mục, ví dụ “từ Chợ Bến Thành lúc 9 giờ” nhé."
            ), []
        if question and asked_about and asked_field(chips) == asked_about and slots == draft_slots:  # nothing was read
            question = ask_again(question, chips, language=language)
        return question, chips

    def class_session(request: StructuredTripRequest, known: list[SlotLock]) -> SlotLock | None:
        """The session of the class to keep. The one kept so far stays the only one at the same hour of the same day."""
        kept_so_far = before.fixed_visit and before.fixed_visit.start_time == slots.fixed_visit.start_time and slots.trip_date == before.trip_date
        return _find_class(db, slots.fixed_visit, request.model_copy(update={"locked_slots": known if kept_so_far else []}))

    # Without a plan there is no card to show what a message takes out, so the reply says it.
    left_out = set(change.removed) if change and not has_plan else set()
    if left_out:
        reply_parts.append(_left_out_text(sorted({name for poi_id, name in poi_aliases.values() if poi_id in left_out}), language))

    # Execute ordered tool actions strictly through allowlist!
    if given_up:
        reply_parts.append("Your plan stays as it is." if en else "Lịch trình hiện tại vẫn giữ nguyên.")
    elif only_kept:
        kept_names = ", ".join(sorted({name for poi_id, name in poi_aliases.values() if poi_id in change.kept}))
        reply_parts.append(
            f"Your plan stays as it is, {kept_names or 'nothing'} was {'not ' if kept_names else ''}removed." if en
            else f"Lịch trình hiện tại vẫn giữ nguyên, mình không bỏ {kept_names or 'điểm nào'}."
        )
    elif has_plan and (remarks or only_asks) and intent.primary_intent == "out_of_scope":
        reply_parts.append(
            "Your plan stays as it is. To change it, say so, for example “move to 28/12” or “add 1 person”." if en
            else "Lịch trình hiện tại vẫn giữ nguyên. Muốn đổi thì bạn nhắn rõ, ví dụ “đổi sang ngày 28/12” hoặc “thêm 1 người”."
        )
    elif intent.primary_intent == "out_of_scope" and open_question and intent.topic != "out_of_scope":
        pass  # the answer could not be read, so the question is asked again below
    elif intent.primary_intent == "out_of_scope":
        reply_parts.append(
            "I am the UrbanNexaAI travel assistant for Ho Chi Minh City. I can find places, give directions, "
            "build and compare up to five itineraries, and check your timing."
            if en
            else "Mình là trợ lý du lịch UrbanNexaAI tại TP. Hồ Chí Minh. Mình có thể tìm địa điểm, chỉ đường, "
            "lập và so sánh tối đa 5 lịch trình, hoặc kiểm tra giờ đi/trễ giờ cho bạn."
        )

    if intent.primary_intent == "out_of_scope" and open_question and not (given_up or only_kept):
        slots = slots if pending else draft_slots
        clarif_question, clarif_chips = ask_again(open_question, open_chips, language=language), [*open_chips, *([keep_chip] if pending else [])]
        reply_parts.append(clarif_question)

    # Weather forecast branch
    rain_preference = slots.prefer_indoor_if_rain and (planning or editing)
    if (rain_preference and structured_req is not None) or (not rain_preference and "weather_forecast" in intent.actions):
        enforce_tool_allowlist("weather_forecast", {}, actor_user_id=actor_id)
        tools_invoked.append("weather_forecast")
        lat = payload.origin_latitude if payload.origin_latitude is not None else DEFAULT_CENTER[0]
        lon = payload.origin_longitude if payload.origin_longitude is not None else DEFAULT_CENTER[1]
        target_date = said.trip_date or slots.trip_date or now.date()
        label = payload.origin_label or "TP. Hồ Chí Minh"
        if rain_preference:
            lat, lon, label = structured_req.origin.latitude, structured_req.origin.longitude, structured_req.origin.label
        try:
            fc = daily_forecast(lat, lon, target_date, label)
            # Same daily rain threshold as the itinerary planner. Keep outdoor alternatives eligible.
            if rain_preference and (fc["precipitation_probability_pct"] >= 40 or fc["precipitation_sum_mm"] >= 1):
                structured_req = structured_req.model_copy(update={"prefer_indoor": True})
            reply_parts.append(
                f"Open-Meteo forecast for {target_date:%d/%m/%Y} · {fc['precipitation_probability_pct']}% chance of rain, "
                f"{fc['precipitation_sum_mm']} mm." if en else
                f"Dự báo Open-Meteo ngày {target_date.strftime('%d/%m/%Y')}: xác suất mưa {fc['precipitation_probability_pct']}%, "
                f"lượng mưa {fc['precipitation_sum_mm']} mm (nguồn: {fc['source']})."
            )
        except OpenMeteoUnavailable:
            tool_error = True
            logger.warning("Open-Meteo forecast unavailable for conv=%s date=%s", conv.id, target_date, exc_info=True)
            reply_parts.append(
                "Open-Meteo has no forecast available for this date yet." if en
                else "Hiện chưa lấy được dữ liệu thời tiết Open-Meteo, nên chưa khẳng định trời có mưa hay không."
            )

    # M3-17 Tool: POI Search (M1 unified hybrid catalog)
    if "search_m1_pois" in intent.actions:
        enforce_tool_allowlist("search_m1_pois", {"group_size": slots.group_size, "budget_vnd": slots.budget_vnd}, actor_user_id=actor_id)
        tools_invoked.append("search_m1_pois")
        search_res = search_unified_pois(
            db,
            M3RetrievalSearchRequest(
                query=" ".join([*(name for name, ids in names.items() if asks_about and set(ids) & set(about_ids)), clean_msg])[:300],
                mode="hybrid",
                # What was liked in an earlier message must not hide the place this one asks for.
                taste=said.taste if asks_about
                else slots.taste.model_copy(update={"likes": said.taste.likes if said.taste else []}) if slots.taste else None,
                latitude=payload.origin_latitude,
                longitude=payload.origin_longitude,
                must_visit_poi_ids=about_ids if asks_about else slots.must_visit_poi_ids,
                max_budget_vnd=slots.budget_vnd,
                party_size=slots.group_size,
                indoor_only=bool(slots.indoor_only_if_rain),
                limit=5,
            ),
            now=now,
        )
        poi_cards = [card for card in search_res.items if card.poi_id not in left_out]
        if about_ids := about_ids if asks_about else []:
            poi_cards = [card for card in poi_cards if card.poi_id in about_ids]
        if about_ids and poi_cards:
            reply_parts.append(_about_text(poi_cards, language))
        elif poi_cards:
            reply_parts.append(_found_text(poi_cards, language))
        else:
            reply_parts.append(
                "I found no matching place in the current catalog." if en
                else "Chưa tìm thấy địa điểm phù hợp trong danh mục hiện có."
            )

        if noted:
            reply_parts.append("I noted what you prefer. Your plan has not changed." if en else "Mình đã ghi nhận điều bạn vừa nói. Lịch trình hiện tại chưa đổi.")

    # M3-18 Tool: M2 Routing (NEVER LLM-calculated!)
    if "get_m2_route" in intent.actions:
        enforce_tool_allowlist("get_m2_route", {}, actor_user_id=actor_id)
        tools_invoked.append("get_m2_route")
        orig_poi = _resolve_poi_by_text(db, slots.origin_text) if slots.origin_text else None
        dest_poi = _resolve_poi_by_text(db, slots.destination_text) if slots.destination_text else None
        if dest_poi is None and poi_cards:
            dest_poi = db.get(POI, poi_cards[0].poi_id)
        if dest_poi is not None:
            orig_lat = orig_poi.latitude if orig_poi else (payload.origin_latitude if payload.origin_latitude is not None else DEFAULT_CENTER[0])
            orig_lon = orig_poi.longitude if orig_poi else (payload.origin_longitude if payload.origin_longitude is not None else DEFAULT_CENTER[1])
            dep_at = now
            mode = slots.travel_mode or "motorcycle"
            try:
                rt_det = resolve_detailed_route(
                    DetailedRouteRequest(
                        origin=RouteEndpoint(id=orig_poi.id if orig_poi else "origin", latitude=orig_lat, longitude=orig_lon),
                        destination=RouteEndpoint(id=dest_poi.id, latitude=dest_poi.latitude, longitude=dest_poi.longitude),
                        mode=mode,
                        departure_at=dep_at,
                        require_wheelchair=bool(slots.require_wheelchair),
                    ),
                    db,
                )
                rt = rt_det.route
                poly = None
                if rt.geometry is not None and getattr(rt.geometry, "coordinates", None):
                    poly = [(float(c[1]), float(c[0])) for c in rt.geometry.coordinates if len(c) >= 2]
                route_card = M3RouteCard(
                    origin_label=orig_poi.name if orig_poi else (payload.origin_label or "Trung tâm Quận 1 (mặc định)"),
                    destination_label=dest_poi.name,
                    origin_poi_id=orig_poi.id if orig_poi else None,
                    destination_poi_id=dest_poi.id,
                    entrance_id=rt_det.destination_entrance.entrance_id if rt_det.destination_entrance else None,
                    travel_mode=mode,
                    departure_at=dep_at,
                    distance_m=rt.distance_m,
                    duration_sec=rt.duration_sec,
                    status=rt.status,
                    is_estimated=(rt.status != "ok" or not rt.is_realtime),
                    polyline=poly,
                    network_version=rt.network_version or "v1",
                )
                if rt.status in {"ok", "fallback_haversine"} and rt.distance_m is not None and rt.duration_sec is not None:
                    est_tag = " (ước tính)" if route_card.is_estimated else ""
                    reply_parts.append(
                        f"Chỉ đường M2 ({mode}) từ {route_card.origin_label} đến {route_card.destination_label}: "
                        f"{rt.distance_m / 1000:.2f} km, dự kiến {round(rt.duration_sec / 60)} phút{est_tag}."
                    )
                else:
                    reply_parts.append(f"Không tìm thấy tuyến đường hợp lệ đến {dest_poi.name} (trạng thái: {rt.status}).")
            except UnsupportedTravelMode as err:
                tool_error = True
                logger.warning("Unsupported travel mode in M3 route tool conv=%s mode=%s: %s", conv.id, mode, err)
                reply_parts.append(f"Phương tiện '{mode}' hiện chưa được hỗ trợ cho tuyến này. Hãy thử xe máy, ô tô hoặc đi bộ.")
            except RoutingProviderError as err:
                tool_error = True
                logger.warning("M2 routing provider error in M3 conv=%s: %s", conv.id, err, exc_info=True)
                reply_parts.append("Dịch vụ chỉ đường M2 tạm thời gặp sự cố kết nối, vui lòng thử lại sau.")
        else:
            reply_parts.append("Bạn muốn chỉ đường đến địa điểm nào? Hãy nêu tên điểm đi và điểm đến cụ thể.")

    # M3-19 Tool: Plan Top-5 via M5 using shared StructuredTripRequest
    if planning:
        if structured_req is None:
            clarif_question, clarif_chips = clarify()
            if clarif_question:
                reply_parts.append(clarif_question)
        elif slots.fixed_visit and (session := class_session(structured_req, standing_req.locked_slots if standing_req else [])) is None:
            clarif_question = _no_class_text(slots.fixed_visit, structured_req.group_size, language)
            reply_parts.append(clarif_question)
            structured_req, plan_previews, planning, assumptions, no_class = None, [], False, [], True
            if not has_plan:  # kept, it would stop every later plan
                hints = [clock for clock in slots.slot_lock_hints if clock != slots.fixed_visit.start_time]
                slots = slots.model_copy(update={"fixed_visit": None, "slot_lock_hints": hints})
                reply_parts.append("I did not keep it." if en else "Mình chưa giữ lớp này.")
                without = "Plan without this class" if en else "Lập lịch không có lớp này"
                clarif_chips = [ClarificationChip(field="edit", label=without, value="plan a trip" if en else "lập lịch")]
        else:
            if slots.fixed_visit:
                structured_req = _with_session(structured_req, [session])
            enforce_tool_allowlist(
                "optimize_top5_plans",
                {"group_size": structured_req.group_size, "budget_vnd": structured_req.budget_vnd},
                actor_user_id=actor_id,
            )
            tools_invoked.append("optimize_top5_plans")
            try:
                opt = optimize_top5_from_db(db, structured_req)
                plan_previews = opt.plans
                fewer_reason = opt.fewer_than_five_reason
                notices = opt.notices
                if slots.budget_vnd is None:
                    clarif_chips = budget_chips(structured_req.group_size, language=language)
                if plan_previews:
                    reply_parts.append(_format_plan_comparison(plan_previews, fewer_reason, language))
                else:
                    reply_parts.append(_no_plan_text([*opt.infeasibility_reasons, *(n.code for n in notices)], language))
            except (UnsupportedTravelMode, RoutingProviderError) as err:
                tool_error = True
                logger.warning("M5 planning failed due to routing error conv=%s: %s", conv.id, err)
                reply_parts.append(_no_route_text(language))

    # M3-20 Tool: Compare existing Top-5 plans
    if "compare_top5_plans" in intent.actions:
        enforce_tool_allowlist("compare_top5_plans", {}, actor_user_id=actor_id)
        tools_invoked.append("compare_top5_plans")
        if plan_previews:
            reply_parts.append(_format_plan_comparison(plan_previews, fewer_reason, language))
        else:
            reply_parts.append("Chưa có danh sách phương án để so sánh. Hãy lập lịch trình trước nhé.")

    # M3-21 Tool: Safe chat-driven edit (produces preview diff, preserves locked slots & completed stops, requires confirmation!)
    if has_plan and not editing and not planning:
        structured_req = standing_req  # nothing was planned, so the plans that stand keep their request
    shown_req = structured_req
    if editing:
        tool_name = "replan_after_delay" if "replan_after_delay" in intent.actions else "edit_itinerary_preview"
        enforce_tool_allowlist(tool_name, {"budget_vnd": slots.budget_vnd}, actor_user_id=actor_id)
        tools_invoked.append(tool_name)
        shown_req, budget_note, assumptions = standing_req, assumptions, []  # until there is a preview, the plans that stand are shown
        taken_out = change.removed if change else []
        completed_set = set(payload.completed_stop_ids or conv.completed_stop_ids or [])
        preserved_locks = [lock for lock in draft_req.locked_slots if lock.poi_id not in taken_out and lock.experience_id not in dropped_ids]
        existing_lock_ids = {lk.slot_id for lk in preserved_locks}
        for s in base_plan.stops:
            if (s.stop_kind == "BOOKED_SLOT" and s.slot_id and s.slot_id not in existing_lock_ids and s.stop_id not in completed_set
                    and s.poi_id not in {*taken_out, *draft_req.excluded_poi_ids} and s.experience_id not in dropped_ids):
                preserved_locks.append(SlotLock(poi_id=s.poi_id, experience_id=s.experience_id, slot_id=s.slot_id))
                existing_lock_ids.add(s.slot_id)
        if structured_req and structured_req.start_at.date() != as_aware(draft_req.start_at).astimezone(VN_TZ).date():
            # The sessions of the other day stay only when they are booked. The class to keep is looked up again below.
            booked = _booked_slots(db, actor_id, [lock.slot_id for lock in preserved_locks])
            preserved_locks = [lock for lock in preserved_locks if lock.slot_id in booked]
        excluded = list(dict.fromkeys([
            *(p for p in draft_req.excluded_poi_ids if p not in back and p not in slots.must_visit_poi_ids), *taken_out,
            *(s.poi_id for s in base_plan.stops if s.stop_id in completed_set),
        ]))
        must = [p for p in dict.fromkeys([*draft_req.must_visit_poi_ids, *slots.must_visit_poi_ids]) if p not in excluded]
        draft_req = draft_req.model_copy(update={
            "must_visit_poi_ids": must, "excluded_poi_ids": excluded,
            "excluded_experience_ids": list(dict.fromkeys([*draft_req.excluded_experience_ids, *dropped_ids])),
        })
        # A card that was shown before this one must no longer be confirmable: it does not say what would be applied.
        target_revision = int(conv.request_revision or 1) + (2 if conv.pending_edit else 1)
        # A delay said together with something that had to be asked about waits for the answer too.
        delay_m = (slots.delay_min or 0) + (int(pending.get("delay_min") or 0) if pending and not moved_now else 0)
        if change and change.unclear:
            reply_parts.append(_not_removed_text(base_plan, language))
        elif structured_req is None:
            clarif_question, clarif_chips = clarify()
            reply_parts.append(clarif_question or "")
            clarif_chips = [*clarif_chips, keep_chip]
            pending_edit_payload = {
                "extracted_slots": slots.model_dump(mode="json"), "structured_request": draft_req.model_dump(mode="json"), "moved": moved,
                "delay_min": delay_m,
            }
        else:
            updated_req = draft_req.model_copy(update={
                **{name: getattr(structured_req, name) for name in _FROM_SLOTS},
                **({"origin": structured_req.origin, "destination": structured_req.destination} if departure else {}),
                "start_at": structured_req.start_at + timedelta(minutes=delay_m),
                "end_at": structured_req.end_at,
                "locked_slots": preserved_locks,
                "request_revision": target_revision,
            })
            reopt = None
            session = class_session(updated_req, draft_req.locked_slots) if slots.fixed_visit else None
            if session:  # another hour of the same class takes the place of the one before
                preserved_locks = [*(lock for lock in preserved_locks if lock.experience_id != session.experience_id), session]
                updated_req = _with_session(updated_req, preserved_locks)
            if slots.fixed_visit and session is None:
                clarif_question, clarif_chips = _no_class_text(slots.fixed_visit, updated_req.group_size, language), [keep_chip]
                reply_parts.append(clarif_question)
                plan_previews = []
            elif (as_aware(updated_req.end_at) - updated_req.start_at).total_seconds() <= updated_req.buffer_min * 60:
                reply_parts.append(
                    "The delay leaves no time before the end of the trip. Choose a later end time." if en
                    else "Thời gian trễ vượt quá giờ kết thúc (hoặc vượt buffer) của lịch trình hiện tại."
                )
            else:
                try:
                    reopt = optimize_top5_from_db(db, updated_req)
                except (UnsupportedTravelMode, RoutingProviderError) as err:
                    tool_error = True
                    logger.warning("Edit preview routing error conv=%s: %s", conv.id, err)
                    reply_parts.append(_no_route_text(language))
            if reopt is not None and not reopt.plans:
                reply_parts.append(
                    f"{_no_plan_text([*reopt.infeasibility_reasons, *(n.code for n in reopt.notices)], language)} "
                    + ("Your current plan has not changed." if en else "Lịch trình hiện tại vẫn giữ nguyên.")
                )
            elif reopt is not None:
                cand = reopt.plans[0]
                old_pois = [s.poi_id for s in base_plan.stops]
                new_pois = [s.poi_id for s in cand.stops]
                unsure = any(p.cost_estimated or p.unknown_price_count for p in (cand, base_plan))
                edit_diff_preview = M5ReplanDiff(
                    preserved_completed_stop_ids=sorted(completed_set),
                    preserved_booked_slot_ids=[lk.slot_id for lk in preserved_locks],
                    added_poi_ids=[p for p in new_pois if p not in old_pois],
                    removed_poi_ids=[p for p in old_pois if p not in new_pois],
                    retimed_stop_ids=[s.stop_id for s in cand.stops],
                    cost_delta_vnd=None if unsure else cand.total_cost_vnd - base_plan.total_cost_vnd,
                    travel_delta_sec=cand.total_travel_sec - base_plan.total_travel_sec,
                    reasons=[f"DELAY_{delay_m}M" if delay_m else "USER_EDIT_PREVIEW", "PENDING_USER_CONFIRMATION"],
                )
                requires_edit_confirmation = True
                pending_edit_payload = {
                    "target_revision": target_revision,
                    "extracted_slots": slots.model_dump(mode="json"),
                    "structured_request": updated_req.model_dump(mode="json"),
                    "plans": [p.model_dump(mode="json") for p in reopt.plans],
                }
                # What is shown is what will be applied.
                plan_previews, shown_req, assumptions = reopt.plans, updated_req, budget_note
                fewer_reason, notices = reopt.fewer_than_five_reason, reopt.notices
                if slots.budget_vnd is None:
                    clarif_chips = budget_chips(updated_req.group_size, language=language)
                reply_parts.append(_edit_text(cand, updated_req, edit_diff_preview.cost_delta_vnd, language))
    elif wants_edit and not planning:
        reply_parts.append(
            "There is no itinerary to change yet. Ask me for one first." if en
            else "Chưa có lịch trình hiện hành để chỉnh sửa. Hãy tạo lịch trình trước nhé."
        )

    # M3-22 Tool: Time position ("12 giờ tôi ở đâu") & Departure window ("đi lúc mấy giờ")
    if "simulate_time_position" in intent.actions:
        enforce_tool_allowlist("simulate_time_position", {}, actor_user_id=actor_id)
        tools_invoked.append("simulate_time_position")
        target_plan = next((p for p in plan_previews if p.plan_id == (payload.selected_plan_id or conv.selected_plan_id)), None) or (
            plan_previews[0] if plan_previews else None
        )
        if target_plan and slots.query_time:
            time_pos_card = _simulate_plan_position(target_plan, slots.query_time)
            reply_parts.append(f"Lúc {slots.query_time} (bản v{target_plan.version}): {time_pos_card.label} ({time_pos_card.uncertainty_note})")
        else:
            reply_parts.append("Cần chọn một phương án lịch trình và nêu rõ giờ cần kiểm tra (ví dụ: '12h tôi ở đâu?').")

    if "evaluate_departure_grid" in intent.actions:
        enforce_tool_allowlist("evaluate_departure_grid", {}, actor_user_id=actor_id)
        tools_invoked.append("evaluate_departure_grid")
        if structured_req is None:
            structured_req = shown_req = standing_req
        if structured_req is not None:
            earliest_dep = as_aware(structured_req.start_at)
            latest_dep = max(
                earliest_dep,
                min(as_aware(structured_req.end_at) - timedelta(minutes=30), earliest_dep + timedelta(minutes=60)),
            )
            try:
                grid = evaluate_departure_grid(
                    db,
                    M5DepartureGridRequest(
                        trip_request=structured_req,
                        earliest_departure=earliest_dep,
                        latest_departure=latest_dep,
                        step_min=15,
                    ),
                )
                departure_suggestion = grid.model_dump(mode="json")
                if grid.best_grid_departure:
                    best_str = as_aware(grid.best_grid_departure).astimezone(VN_TZ).strftime("%H:%M")
                    latest_str = as_aware(grid.latest_feasible_departure).astimezone(VN_TZ).strftime("%H:%M") if grid.latest_feasible_departure else best_str
                    reply_parts.append(
                        f"Theo lưới giờ M2/M5, khung giờ khởi hành tối ưu trong lưới là {best_str} (muộn nhất khả thi: {latest_str}). {grid.disclaimer}"
                    )
                else:
                    reply_parts.append("Không tìm thấy giờ khởi hành khả thi trong lưới đã kiểm tra.")
            except (UnsupportedTravelMode, RoutingProviderError) as err:
                tool_error = True
                logger.warning("Departure grid routing error conv=%s: %s", conv.id, err)
                reply_parts.append("Không thể đánh giá lưới giờ khởi hành do lỗi kết nối chỉ đường M2.")
        else:
            reply_parts.append("Cần có ngày, khung giờ và số người để đánh giá lưới giờ khởi hành.")

    # M3-24 Tool: Booking inquiry (READ-ONLY preview; NEVER auto-books!)
    if "preview_booking_hold" in intent.actions:
        enforce_tool_allowlist("preview_booking_hold", {}, actor_user_id=actor_id)
        tools_invoked.append("preview_booking_hold")
        target_plan = next((p for p in plan_previews if p.plan_id == (payload.selected_plan_id or conv.selected_plan_id)), None) or (
            plan_previews[0] if plan_previews else None
        )
        if target_plan:
            slot_ids = [s.slot_id for s in target_plan.stops if s.stop_kind == "BOOKED_SLOT" and s.slot_id]
            slot_rows = {
                r.id: r
                for r in db.scalars(select(ExperienceSlot).where(ExperienceSlot.id.in_(slot_ids))).all()
            } if slot_ids else {}
            inv_snap = SharedInventoryService(db).snapshot_for_slots(list(slot_rows.values())) if slot_rows else {}
            for stop in target_plan.stops:
                if stop.stop_kind == "BOOKED_SLOT" and stop.slot_id and stop.experience_id:
                    slot_row = slot_rows.get(stop.slot_id)
                    inv = inv_snap.get(stop.slot_id)
                    booking_preview_cards.append(
                        M3BookingPreviewCard(
                            slot_id=stop.slot_id,
                            experience_id=stop.experience_id,
                            poi_id=stop.poi_id,
                            poi_name=stop.poi_name,
                            experience_name=stop.experience_name or stop.poi_name,
                            slot_start_at=stop.service_start_at,
                            slot_end_at=stop.departure_at,
                            remaining_seats=inv.remaining_available if inv is not None else stop.remaining_seats,
                            slot_version=int(slot_row.version) if slot_row else (stop.slot_version or 1),
                            amount_vnd=stop.cost_vnd,
                        )
                    )
            if booking_preview_cards:
                reply_parts.append(
                    f"Phương án #{target_plan.rank} có {len(booking_preview_cards)} ca cần giữ chỗ. "
                    "AI không tự đặt chỗ hay thanh toán — vui lòng bấm nút 'Xác nhận giữ chỗ 15 phút' để kiểm tra lại tồn ca và tạo hold."
                )
            else:
                reply_parts.append("Phương án đang chọn chỉ gồm điểm tham quan tự do (FREE_VISIT), không cần giữ ca đặt chỗ trước.")
        else:
            reply_parts.append("Hãy lập và chọn một phương án lịch trình trước khi kiểm tra giữ chỗ.")

    reply_text = "\n\n".join(part for part in reply_parts if part) or "Mình đã ghi nhận thông tin của bạn."

    # Stage 4: Deterministic grounding check (M3-28)
    def check(text: str):
        return verify_response_grounding(
            reply_text=text,
            poi_cards=poi_cards,
            route_card=route_card,
            plan_previews=plan_previews,
            valid_poi_ids=valid_poi_ids,
            is_booking_confirmed=False,
        )

    grounding = check(reply_text)
    grounding_failed = not grounding.is_grounded
    if grounding_failed:
        logger.warning("M3 ungrounded claims detected conv=%s claims=%s", conv.id, grounding.unsupported_claims)
    if "FALSE_VERIFIED_CLAIM" in grounding.unsupported_claims:  # say only what the results hold
        parts = [
            reply_parts[0] if left_out else "",
            _found_text(poi_cards, language) if poi_cards else "",
            _format_plan_comparison(plan_previews, None, language) if plan_previews else "",
            clarif_question or "",
        ]
        reply_text = "\n\n".join(filter(None, parts)) or (
            "I could not check that answer. Please ask again." if en else "Mình chưa kiểm được câu trả lời này. Bạn hỏi lại giúp mình nhé."
        )
        grounding = check(reply_text)

    # Selection sync event for M4 2D/3D Map
    sel_poi = payload.selected_poi_id or (poi_cards[0].poi_id if poi_cards else (plan_previews[0].stops[0].poi_id if plan_previews and plan_previews[0].stops else conv.selected_poi_id))
    sel_ent = (poi_cards[0].entrance_id if poi_cards else (plan_previews[0].stops[0].entrance_id if plan_previews and plan_previews[0].stops else conv.selected_entrance_id))
    # A recalculation replaces the preview IDs. Never combine a previous plan
    # or a discovery card with the first leg of a newly ranked journey.
    selected = next((p for p in plan_previews if p.plan_id == open_plan_id), plan_previews[0] if plan_previews else None)
    sel_plan = selected.plan_id if selected else None
    sel_ver = selected.version if selected else None
    if selected and selected.stops and (requires_edit_confirmation or "optimize_top5_plans" in tools_invoked):
        sel_poi, sel_ent = selected.stops[0].poi_id, selected.stops[0].entrance_id
    selection_event = {
        "selectedPOIId": sel_poi,
        "selectedEntranceId": sel_ent,
        "selectedPlanId": sel_plan,
        "planVersion": sel_ver,
        "selectedLegId": selected.legs[0].leg_id if selected and selected.legs else None,
        "cursorTime": slots.query_time,
    }

    # A change that waits leaves the conversation as it was confirmed: its slots, its request, its plans and the plan selected.
    waiting = editing or (pending is not None and not planning) or (no_class and has_plan)
    revision = update_conversation_state(
        db,
        conv,
        slots=(committed_slots or slots) if waiting else slots,
        structured_request_dict=structured_req.model_dump(mode="json") if structured_req and not waiting else None,
        user_message=clean_msg,
        assistant_reply=reply_text,
        selected_poi_id=None if waiting else sel_poi,
        selected_entrance_id=None if waiting else sel_ent,
        selected_plan_id=None if waiting else sel_plan,
        selected_plan_version=None if waiting else sel_ver,
        completed_stop_ids=payload.completed_stop_ids or None,
        active_previews=[p.model_dump(mode="json") for p in plan_previews] if (plan_previews or planning) and not waiting else None,
        pending_edit=pending_edit_payload,
        clear_pending_edit=not waiting,
        asks=asked_field(clarif_chips) if clarif_question else None,
        turned_down=change.removed if change and not has_plan else None,
    )

    latency = round((time.perf_counter() - t0) * 1000.0, 2)
    m3_telemetry.record(
        latency_ms=latency,
        assistant_mode=adapter.assistant_mode,
        primary_intent=intent.primary_intent,
        tools_invoked=len(tools_invoked),
        tool_error=tool_error,
        grounding_failed=grounding_failed,
    )

    return M3ConciergeResponse(
        conversation_id=conv.id,
        request_revision=revision,
        assistant_mode=adapter.assistant_mode,  # type: ignore[arg-type]
        prompt_version=f"{adapter.registry['registry_version']}" if adapter.is_configured else None,
        fallback_version=M3_FALLBACK_VERSION if not adapter.is_configured else None,
        intent=intent,
        reply=reply_text,
        extracted_slots=slots,
        structured_request=shown_req,
        assumptions=assumptions,
        clarification_question=clarif_question,
        clarification_chips=clarif_chips,
        poi_cards=poi_cards,
        route_card=route_card,
        plan_previews=plan_previews,
        fewer_than_five_reason=fewer_reason,
        notices=notices,
        edit_diff_preview=edit_diff_preview,
        requires_edit_confirmation=requires_edit_confirmation,
        time_position_card=time_pos_card,
        departure_suggestion=departure_suggestion,
        booking_preview_cards=booking_preview_cards,
        selection_event=selection_event,
        tools_invoked=tools_invoked,
        grounding=grounding,
        security_flagged=False,
        latency_ms=latency,
    )


def confirm_conversation_edit(
    db: Session,
    conversation_id: str,
    payload: M3ConfirmEditRequest,
    user: User | None,
) -> dict:
    """M3-21: Apply a pending chat itinerary edit ONLY after explicit user confirmation."""
    conv = get_owned_conversation(db, conversation_id, user)
    if not conv.pending_edit or (isinstance(conv.pending_edit, dict) and "moved" in conv.pending_edit):  # a question about it is still open
        raise HTTPException(status_code=409, detail={"code": "NO_PENDING_EDIT", "message": "Không có bản chỉnh sửa nào đang chờ xác nhận."})
    if int(conv.request_revision) != int(payload.expected_revision):
        raise HTTPException(status_code=409, detail={"code": "REVISION_CONFLICT", "message": "Phiên hội thoại đã thay đổi revision. Hãy tạo lại bản xem trước."})
    if not payload.confirm:
        conv.pending_edit = None
        conv.request_revision += 1  # the next card must not share the number of the one turned down
        db.commit()
        return {"applied": False, "request_revision": conv.request_revision}
    pending = conv.pending_edit
    if not isinstance(pending, dict) or not {"structured_request", "plans", "target_revision"}.issubset(pending.keys()):
        conv.pending_edit = None
        conv.request_revision += 1
        db.commit()
        raise HTTPException(status_code=409, detail={"code": "CORRUPT_PENDING_EDIT", "message": "Bản chỉnh sửa nháp không hợp lệ, vui lòng tạo lại."})
    if "extracted_slots" in pending:
        proposed = ExtractedSlots.model_validate(pending["extracted_slots"])
        if proposed.fixed_visit:
            request = StructuredTripRequest.model_validate(pending["structured_request"])
            if not _find_class(db, proposed.fixed_visit, request):
                conv.pending_edit = None
                conv.request_revision += 1
                db.commit()
                raise HTTPException(status_code=409, detail={
                    "code": "SLOT_UNAVAILABLE",
                    "message": "Ca học đã thay đổi hoặc không còn đủ chỗ. Lịch trình cũ vẫn được giữ.",
                })
        conv.extracted_slots = pending["extracted_slots"]
    conv.structured_request = pending["structured_request"]
    conv.active_previews = pending["plans"]
    conv.request_revision = int(pending["target_revision"])
    conv.pending_edit = None
    if pending["plans"]:
        conv.selected_plan_id = pending["plans"][0]["plan_id"]
        conv.selected_plan_version = pending["plans"][0]["version"]
    db.commit()
    return {
        "applied": True,
        "request_revision": conv.request_revision,
        "selected_plan_id": conv.selected_plan_id,
        "returned_count": len(conv.active_previews or []),
    }


def confirm_conversation_booking(
    db: Session,
    conversation_id: str,
    payload: M3ConfirmBookingRequest,
    user: User,
) -> M5SelectHoldResponse:
    """M3-24: User-confirmed booking hold via M5-19 transactional hold + idempotency."""
    if not payload.confirm_hold:
        raise HTTPException(status_code=422, detail={"code": "CONFIRMATION_REQUIRED", "message": "Cần xác nhận tường minh từ người dùng để giữ chỗ."})
    conv = get_owned_conversation(db, conversation_id, user)
    previews = [M5PlanCandidate.model_validate(p) for p in (conv.active_previews or [])]
    chosen = next((p for p in previews if p.plan_id == payload.plan_id), None)
    if chosen is None or not conv.structured_request:
        raise HTTPException(status_code=404, detail={"code": "PLAN_PREVIEW_NOT_FOUND", "message": "Không tìm thấy phương án preview trong phiên hội thoại này."})
    trip_req = StructuredTripRequest.model_validate(conv.structured_request)
    res = select_and_hold_plan(
        db,
        user,
        M5SelectHoldRequest(
            plan=chosen,
            trip_request=trip_req,
            idempotency_key=payload.idempotency_key,
            expected_data_version=chosen.data_version,
            expected_slot_versions=payload.expected_slot_versions,
            confirm_hold=True,
        ),
    )
    conv.selected_plan_id = res.itinerary_id
    conv.selected_plan_version = res.itinerary_version
    db.commit()
    return res
