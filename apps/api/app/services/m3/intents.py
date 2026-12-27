"""M3-02: 10-intent taxonomy with multi-intent decomposition for Vietnamese & English queries."""

from __future__ import annotations

import re
import unicodedata

from app.schemas.m3_chat import IntentDecomposition, M3IntentType
from app.services.chat_edits import blank_dates


def fold_vn(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)).lower()


_INTENT_PATTERNS: list[tuple[M3IntentType, tuple[str, ...], str]] = [
    (
        "delay",
        (
            r"\btre\s+\d+",
            r"\bmuon\s+\d+\s*(?:phut|p|gio|h)",
            r"\bdelay(?:ed)?\s+\d+",
            r"(?<!ngai )(?<!so )(?<!tranh )(?<!ghet )\bket xe\b",
            r"\bden tre\b",
            r"\bdi tre\b",
        ),
        "replan_after_delay",
    ),
    (
        "time_prediction",
        (
            r"\b\d{1,2}\s*(?:h|gio|:)\d{0,2}\s*(?:nhom\s+minh|chung\s+toi|toi|minh|nhom)?\s*(?:dang\s+)?o dau\b",
            r"\bo dau\s+luc\s+\d{1,2}",
            r"\bwhere\s+(?:am i|will i be)\s+at\s+\d{1,2}",
            r"\bvi tri\s+luc\s+\d{1,2}",
        ),
        "simulate_time_position",
    ),
    (
        "departure",
        (
            r"\bdi luc may gio\b",
            r"\bxuat phat luc may gio\b",
            r"\bnen di luc may gio\b",
            r"\bmay gio nen di\b",
            r"\bwhat time should i leave\b",
            r"\bdeparture time\b",
        ),
        "evaluate_departure_grid",
    ),
    (
        "booking_inquiry",
        (
            r"\bdat cho\b",
            r"\bgiu cho\b",
            r"\bgiu ca\b",
            r"\bcon cho khong\b",
            r"\bcon ghe khong\b",
            r"\bbooking\b",
            r"\breserve\b",
            r"\bbook\s+(?:lich|ca|slot|ve)\b",
        ),
        "preview_booking_hold",
    ),
    (
        "compare",
        (
            r"\bso sanh\b",
            r"\bkhac nhau\b",
            r"\bchon phuong an nao\b",
            r"\btop\s*5\b",
            r"\bcompare\b",
            r"\bphuong an nao tot hon\b",
        ),
        "compare_top5_plans",
    ),
    (
        "edit",
        (
            r"\bdoi\s+(?:diem|quan|dia diem|ca|ngan sach|gio)\b",
            r"\bthay\s+(?:bang|diem|quan)\b",
            r"\bbo\s+(?:diem|quan|bot)\b",
            r"\bthem\s+(?:diem|quan|dia diem)\b",
            r"\btang ngan sach\b",
            r"\bgiam ngan sach\b",
            r"\bsua lich\b",
            r"\bchinh lich\b",
            r"\breplace\b",
            r"\bremove stop\b",
        ),
        "edit_itinerary_preview",
    ),
    (
        "route",
        (
            r"\bchi duong\b",
            r"\bduong di\b",
            r"\bdi tu\s+.+\s+(?:den|toi)\b",
            r"\bmat bao lau\b",
            r"\bcach\b.+\bbao xa\b",
            r"\broute from\b",
            r"\bdirections\b",
            r"\beta\b",
        ),
        "get_m2_route",
    ),
    (
        "plan",
        (
            r"\blap lich\b",
            r"\b(?:phai )?(?:quay lai|tro ve|quay ve) truoc \d{1,2}\s*(?:gio|h|:)",
            r"\blich trinh\b",
            r"\bgoi y lich\b",
            r"\blen ke hoach\b",
            r"\bplan\s+(?:a\s+)?trip\b",
            r"\bitinerary\b",
            r"\bdi choi\b",
            r"\bnhom\s+\d+\b",
            r"\bngan sach\b",
            r"\b\d+\s*nguoi\b",
        ),
        "optimize_top5_plans",
    ),
    (
        "discovery",
        (
            r"\btim\s+(?:quan|diem|dia diem|cho|cafe|ca phe|workshop|xuong|tiem|bao tang|nha hang|kiem)\b",
            r"\bgoi y\s+(?:quan|diem|dia diem|cafe|ca phe|an gi|choi gi)\b",
            r"\bo dau\b",
            r"\bquan nao\b",
            r"\bgio mo cua\b",
            r"\bgia ve\b",
            r"\ban gi\b",
            r"\bchoi gi\b",
            r"\bnear\b",
            r"\bgan\b",
            r"\bcafe\b",
            r"\bca phe\b",
            r"\bbao tang\b",
            r"\bworkshop\b",
            r"\bxuong\s+gom\b",
            r"\bchua\b",
            r"\bnha tho\b",
            r"\bdinh doc lap\b",
            r"\bcho ben thanh\b",
            r"\bbuu dien\b",
        ),
        "search_m1_pois",
    ),
]

CONDITIONAL_RAIN = re.compile(r"\b(?:neu (?:troi |co )?mua|if it rains)\b")
_WEATHER_RE = re.compile(r"\b(?:thoi tiet|troi mua|co mua|du bao mua|weather|rain|nhiet do)\b")
_ASKS_PLACE_RE = re.compile(r"\b(?:tim|find|nao|dau|which|where|mo cua|open)\b")
_OUT_OF_SCOPE_RE = re.compile(
    r"\b(?:chung khoan|bitcoin|crypto|code python|viet code|giai toan|phuong trinh|dich thuat|chinh tri|bong da|xo so)\b"
)


def classify_multi_intent(
    message: str,
    *,
    has_active_plan: bool = False,
    is_outing: bool = False,
    updates_trip: bool = False,
    changes_places: bool = False,
    asks_about_place: bool = False,
    changes_nothing: bool = False,
) -> IntentDecomposition:
    """Classify one message into primary + secondary intents with ordered actions.

    `is_outing`: the message says when to go and what for or with whom, takes back a wish of the trip under way or moves it to another
    time, so it asks for a plan unless it asks for a place.
    `updates_trip`: it changes something a plan depends on, which is a request to plan when it asks for nothing else.
    `changes_places`: it takes a place out of the plan under way or puts one in, which is an edit whatever kind of place it names.
    `asks_about_place`: it asks what a place is like, which changes nothing.
    `changes_nothing`: it is a remark or a question, so a day or a group in it asks for no plan.
    """
    folded = blank_dates(fold_vn(message).strip())
    matched: list[M3IntentType] = []
    actions: list[str] = []
    topic: str | None = None

    if _WEATHER_RE.search(folded):
        topic = "weather"

    # Strong out-of-scope check when no travel signals appear
    for intent_name, patterns, action_name in _INTENT_PATTERNS:
        if any(re.search(pat, folded) for pat in patterns):
            if intent_name not in matched:
                matched.append(intent_name)
                actions.append(action_name)

    if changes_places:
        matched = [*(name for name in matched if name not in ("discovery", "plan", "edit")), "edit"]
    if changes_nothing:  # "28/12 cho 4 người đông lắm hả"
        matched = [name for name in matched if name != "plan"]
    if asks_about_place and not matched:
        matched.append("discovery")

    if (topic != "weather" or (is_outing and CONDITIONAL_RAIN.search(folded))) and not _OUT_OF_SCOPE_RE.search(folded) and (
        (not matched and updates_trip) or (matched == ["discovery"] and is_outing and not _ASKS_PLACE_RE.search(folded))
    ):
        matched.append("plan")
        actions.append("optimize_top5_plans")

    if not matched and topic == "weather":
        matched.append("discovery")
        actions.append("weather_forecast")

    if not matched:
        if _OUT_OF_SCOPE_RE.search(folded):
            return IntentDecomposition(
                primary_intent="out_of_scope",
                intents=["out_of_scope"],
                topic="out_of_scope",
                confidence=0.95,
                actions=[],
            )
        # If there's an active plan and user mentions a change cue ("rẻ hơn", "gần hơn"), treat as edit
        if has_active_plan and not changes_nothing and re.search(r"\b(?:re hon|gan hon|it di chuyen|doi lai|bo bot)\b", folded):
            return IntentDecomposition(
                primary_intent="edit",
                intents=["edit"],
                topic="itinerary_edit",
                confidence=0.80,
                actions=["edit_itinerary_preview"],
            )
        return IntentDecomposition(
            primary_intent="out_of_scope",
            intents=["out_of_scope"],
            topic="general",
            confidence=0.60,
            actions=[],
        )

    # Priority ordering when multiple intents appear together (e.g., discovery + plan -> plan is primary, both run)
    priority: list[M3IntentType] = [
        "delay",
        "time_prediction",
        "departure",
        "booking_inquiry",
        "edit",
        "compare",
        "plan",
        "route",
        "discovery",
    ]
    primary = next((p for p in priority if p in matched), matched[0])
    # Preserve logical execution order (e.g., discovery before plan when both are present)
    exec_order: list[M3IntentType] = [
        "discovery",
        "route",
        "plan",
        "compare",
        "edit",
        "delay",
        "time_prediction",
        "departure",
        "booking_inquiry",
    ]
    ordered_intents = [i for i in exec_order if i in matched]
    action_map = {intent_name: act for intent_name, _, act in _INTENT_PATTERNS}
    ordered_actions = [action_map[i] for i in ordered_intents if i in action_map]
    if topic == "weather" and "weather_forecast" not in ordered_actions:
        ordered_actions.insert(0, "weather_forecast")

    confidence = 0.92 if len(ordered_intents) == 1 else 0.88
    return IntentDecomposition(
        primary_intent=primary,
        intents=ordered_intents,
        topic=topic,
        confidence=confidence,
        actions=ordered_actions,
    )
