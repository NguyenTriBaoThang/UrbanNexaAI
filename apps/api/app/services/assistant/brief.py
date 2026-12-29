"""The brief: what the visitor asked for, as the model wrote it down and code then checked field by field."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.place_insights import AREAS, ROLE_CATEGORY
from app.services.assistant.pool import fold
from app.services.place_insights import LABELS

ROLES = set(ROLE_CATEGORY) - {"homestay"}
MEALS = {"an_sang", "an_trua", "an_toi"}
MAX_DAYS = 3
MAX_SLOTS = 9
MAX_TRAVELERS = 50
TRANSPORT = ("di_bo", "xe_may", "o_to", "grab")
WANTS = {code for code in LABELS if code.split(":")[0] in ("an", "kk", "tn", "gx", "troi", "la")}
AVOIDS = {code for code in LABELS if code.startswith("ngai:")} | {"la:lan_dau", "kk:dong_vui"}
MUSTS = WANTS | {code for code in LABELS if code.split(":")[0] in ("gu", "ai")}
_GUESSED_COUNT = {"mot_minh": 1, "cap_doi": 2, "ban_be": 3, "gia_dinh": 3, "nguoi_lon": 3, "nhom_dong": 8}
# Parts of today a visitor may name: when each is over and when it starts by default (minutes).
_PARTS = {"sang nay": (660, 480), "this morning": (660, 480), "trua nay": (840, 690), "this noon": (840, 690), "chieu nay": (1080, 900), "this afternoon": (1080, 900)}
Companions = Literal["mot_minh", "cap_doi", "ban_be", "gia_dinh", "nguoi_lon", "nhom_dong"]


class _Checked(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Slot(_Checked):
    roles: list[str] = Field(min_length=1, max_length=4)
    minutes: int = Field(ge=15, le=240)
    what: str = Field(default="", max_length=120)
    must: list[str] = Field(default=[], max_length=8)
    dish: str = Field(default="", max_length=60)
    find: list[str] = Field(default=[], max_length=3)

    @field_validator("roles")
    @classmethod
    def known_roles(cls, roles: list[str]) -> list[str]:
        if not set(roles) <= ROLES:
            raise ValueError("Unknown role")
        return roles


class Plan(_Checked):
    title: str = Field(max_length=120)
    idea: str = Field(default="", max_length=300)
    start: int = Field(ge=0, lt=1440)
    slots: list[Slot] = Field(min_length=1, max_length=MAX_SLOTS)


class Brief(_Checked):
    """Codes are label ids without their group, minutes count from midnight, None is something nobody said."""

    understood: str = Field(default="", max_length=400)
    language: Literal["vi", "en"] = "vi"
    travelers: int = Field(ge=1, le=MAX_TRAVELERS)
    companions: Companions
    date: dt.date
    days: int = Field(default=1, ge=1, le=MAX_DAYS)
    start: int | None = Field(default=None, ge=0, lt=1440)
    end: int | None = Field(default=None, ge=0, le=1800)
    budget_vnd: int | None = Field(default=None, gt=0, le=1_000_000_000)  # for the whole group
    price_level: Literal["binh_dan", "vua", "thoai_mai"] | None = None
    transport: Literal["di_bo", "xe_may", "o_to", "grab"] = "xe_may"
    areas: list[str] = Field(default=[], max_length=len(AREAS))
    identity: Literal["lan_dau", "moi_toi", "o_lau"] | None = None
    vegetarian: bool = False
    stay: Literal["need", "have"] | None = None  # a place to sleep; None is nobody said, so a longer trip gets one
    stay_areas: list[str] = Field(default=[], max_length=len(AREAS))
    stay_level: Literal["binh_dan", "vua", "thoai_mai"] | None = None
    interests: list[str] = Field(default=[], max_length=12)
    wants: list[str] = Field(default=[], max_length=20)
    avoid: list[str] = Field(default=[], max_length=10)
    avoid_roles: list[str] = Field(default=[], max_length=20)
    notes: list[str] = Field(default=[], max_length=6)
    # Fields the visitor stated or corrected. The rest are guesses and the screen says so.
    said: list[str] = Field(default=[], max_length=20)
    asked_days: int = Field(default=1, ge=1, le=60)
    moved: bool = False  # the time they named today had passed, so this is for the next day
    plans: list[Plan] = Field(min_length=1, max_length=MAX_DAYS)

    @property
    def dates(self) -> list[dt.date]:
        return [self.date + dt.timedelta(days=i) for i in range(self.days)]


class BriefError(ValueError):
    """The model's answer holds no usable plan."""


def _clock(value: Any) -> int | None:
    """Minutes from "19:30". Whatever the model appended after the time is dropped."""
    found = re.match(r"\s*([01]?\d|2[0-3]):([0-5]\d)", str(value or ""))
    return int(found[1]) * 60 + int(found[2]) if found else None


def _int(value: Any, low: int, high: int) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if low <= number <= high else None


def _text(value: Any, limit: int) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _codes(value: Any, known, limit: int) -> list[str]:
    return list(dict.fromkeys(code for code in value if isinstance(code, str) and code in known))[:limit] if isinstance(value, list) else []


def _texts(value: Any, count: int, limit: int) -> list[str]:
    return [text for item in value if (text := _text(item, limit))][:count] if isinstance(value, list) else []


DAY_NUMBER = re.compile(r"^(?:ngày|day)\s+\d+\s*[:.\-–]\s*", re.IGNORECASE)  # the screen numbers the days itself


def _plan(raw: Any, start: int | None) -> Plan | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("khe"), list):
        return None
    slots: list[Slot] = []
    for item in raw["khe"][:MAX_SLOTS]:
        if not isinstance(item, dict) or not (roles := _codes(item.get("vai"), ROLES, 4)):
            continue
        slots.append(Slot(
            roles=roles, minutes=max(15, min(240, _int(item.get("phut"), 1, 1440) or 60)), what=_text(item.get("lam_gi"), 120),
            must=_codes(item.get("can"), MUSTS, 8), dish=_text(item.get("mon"), 60), find=_texts(item.get("tim"), 3, 40),
        ))
    begin = _clock(raw.get("bat_dau"))
    begin = begin if begin is not None else start
    return Plan(title=DAY_NUMBER.sub("", _text(raw.get("ten"), 120)) or "Lịch đi chơi", idea=_text(raw.get("y"), 300), start=begin, slots=slots) \
        if slots and begin is not None else None


def length(slots: list[Slot]) -> int:
    """Minutes the stops take, with a quarter of an hour on the way after each."""
    return sum(slot.minutes + 15 for slot in slots)


def _passed(quotes: str, plan: Plan, clock: int, start_said: bool) -> tuple[int, int] | None:
    """(when it was over, when it starts by default) for a time of today that is already gone."""
    if parts := [hours for words, hours in _PARTS.items() if words in quotes]:
        return max(parts) if clock >= max(parts)[0] and "toi nay" not in quotes and "tonight" not in quotes else None
    over = plan.start + length(plan.slots)
    return (1440, plan.start) if start_said and over <= clock else None


# How people refuse something, with the short forms used in chat. "Không gian" is a space, not a refusal.
_REFUSAL = re.compile(r"\b(?:(?:không|khong)(?! gian)|ko|(?<!\d )k|kg|hông|hong|đừng|dung|chẳng|tránh|ngại|sợ|ghét|khỏi|miễn|chán|ít|bớt|trừ|tru|"
                      r"(?<!ăn )(?<!an )no|not|don'?t|avoid|hate|dislike|without|never|skip|except|less)\b")
_QUIET = re.compile(r"\b(?:yen tinh|quiet)\b")


def _refused(quote: str, said_text: str) -> bool:
    quote, text = (" ".join(unicodedata.normalize("NFC", value).lower().replace("’", "'").split()) for value in (quote, said_text))
    before = text[:text.find(quote)].split()[-3:] if quote in text else []
    return _REFUSAL.search(" ".join([*before, quote])) is not None


# Areas as visitors write them. The old Quận 2 and Quận 9 are gone from the map but not from speech.
_NUMBERED = {name.split()[1]: [code] for code, name in AREAS.items() if name.startswith("Quận")} | {"2": ["thaodien", "thuthiem"], "9": ["thuduc"]}
_CALLED = {name.lower(): [code] for code, name in AREAS.items() if not name.startswith("Quận")} | {"chợ lớn": ["cholon"], "phú mỹ hưng": ["q7"]}
_CALLED |= {fold(name): codes for name, codes in _CALLED.items()}  # wholly without accents, never half: "cứ chỉ" is not Củ Chi
_AREA = re.compile(rf"(?<!\w)(?!cần giờ (?:mở|đóng|giấc))(?:(quận|quan|q|district)[ .]{{0,2}}(\d{{1,2}})|({'|'.join(_CALLED)}))(?!\w)")
# Typed without accents, "quan 4 nguoi" is a table for four, and these names are also everyday words.
_COUNTED = {"nguoi", "ng", "dua", "ban", "khach", "mon", "sao", "tang", "gio", "tieng", "phut", "k"}
_GOING = {"di", "o", "khu", "qua", "ra", "ve", "xuong", "len", "den", "gan", "quanh", "huyen", "dao"}
_PLAIN = {"cu chi": _GOING, "can gio": _GOING, "nha be": _GOING, "cho lon": {"khu", "qua", "quanh", "vung"}}
# Words that may stand between a refusal and the area: "đừng xếp lịch ở q7".
_BETWEEN = set("di xep muon thich o qua toi den vao ra len xuong ve khu vuc lich cho minh chon ghe choi an tai trong co phai can to go in the want like visit".split())
_DROPPED = re.compile(rf"(?:{_REFUSAL.pattern}|\b(?<!đừng )bỏ|\bthay(?: vì)?|\binstead of)$")
_LISTED = re.compile(r"\s*(?:,|/|&|và|va|với|voi|hoặc|hay|and|or)\s*")
# Where they live or stay is where they set out from: "mình ở q7", but not "lên lịch cho mình ở q7" or "gần nhà mình ở q7".
_US = r"(?:cả|ca|nhà|nha|gia đình|nhóm|nhom|tụi|tui|bọn|bon|chúng|khách sạn|khach san|của|cua|mình|minh|tôi|em|tớ|t|my|our|hotel|house)"
_AT = r"(?: (?:đang|dang|đều|hiện))? (?:ở|o|tại|tai)(?: (?:khu|bên|ben|phía|gần|gan))?$"
_FOR_US = re.compile(rf"\b(?:cho|giúp|giup|giùm|dùm|với|voi|gần|gan|quanh|tìm|tim|kiếm|kiem|đặt|near)(?: {_US})+(?:{_AT}|$)")
_FROM = re.compile(rf"\b{_US}{_AT}|\b(?:nhà|nha)(?: {_US})?$|(?:^|[,.;!?] )toi{_AT}|\b(?:sống|song|trọ|đang|dang){_AT}|\b(?:từ|tu|from)(?: (?:khu|phía|bên))?$"
                   r"|(?:\b(?:live|living|staying|based|i am|we are|(?:hotel|home|house) is)|(?<!to )\bstay|'m|'re) (?:in|at|near)$")


def named_areas(message: str) -> tuple[list[str], list[str]]:
    """The areas a message asks to visit and those it turns down. Where the visitor sets out from is neither."""
    text = " ".join(unicodedata.normalize("NFC", message).lower().replace("’", "'").split())
    visit, avoid, end, listing = [], [], 0, False
    for found in _AREA.finditer(text):
        kind, number, name = found.groups()
        before, after = text[:found.start()].strip(), fold(text[found.end():]).split()
        if kind == "quan" and after and after[0].strip(",.!?") in _COUNTED:
            continue
        if name in _PLAIN and (not before or fold(before).split()[-1] not in _PLAIN[name]):
            continue
        words = before.split()
        while words and fold(words[-1]) in _BETWEEN:
            words.pop()
        refused = _DROPPED.search(" ".join(words[-2:])) is not None or listing and _LISTED.fullmatch(text[end:found.start()]) is not None
        end, listing = found.end(), refused
        if refused or not _FROM.search(before) or _FOR_US.search(before):
            (avoid if refused else visit).extend(_CALLED[name] if name else _NUMBERED.get(number, []))
    return [code for code in dict.fromkeys(visit) if code not in avoid], list(dict.fromkeys(avoid))


def _one(codes) -> Callable[[Any], Any]:
    return lambda value: value if isinstance(value, str) and value in codes else None


def from_tool(args: dict, said_text: str, now: dt.datetime) -> Brief:
    """Turn the tool call into a brief. A fact counts as said only when its quote stands in the visitor's own words."""
    heard = fold(said_text)
    quotes = args.get("bang_chung") if isinstance(args.get("bang_chung"), list) else []
    proven: dict[str, list[str]] = {}  # field -> its quotes that the visitor really wrote
    for item in quotes:
        if isinstance(item, dict) and (quote := fold(str(item.get("chu") or ""))) and quote in heard:
            proven.setdefault(str(item.get("truong")), []).append(str(item["chu"]))
    values: dict[str, Any] = {}
    said: list[str] = []

    def take(name: str, source: str, value: Any) -> None:
        if value is None or value == []:
            return
        values[name] = value
        if source in proven:
            said.append(name)

    take("companions", "di_voi", _one(_GUESSED_COUNT)(args.get("di_voi")))
    take("travelers", "so_nguoi", _int(args.get("so_nguoi"), 1, MAX_TRAVELERS))
    take("start", "bat_dau", _clock(args.get("bat_dau")))
    end = _clock(args.get("ket_thuc"))
    take("end", "ket_thuc", end)
    take("price_level", "muc_gia", _one(("binh_dan", "vua", "thoai_mai"))(args.get("muc_gia")))
    take("areas", "khu", _codes(args.get("khu"), AREAS, len(AREAS)))
    take("identity", "la", _one(("lan_dau", "moi_toi", "o_lau"))(args.get("la")))
    moves = {**{mode: mode for mode in TRANSPORT}, "metro": "grab"}  # ponytail: metro rides are not computed, a ride-hail estimate stands in
    take("transport", "di_bang", moves.get(str(args.get("di_bang"))))
    # The model often quotes "ăn chay" and leaves the box empty, and sometimes quotes something else there.
    no_meat = any(re.search(r"\b(?:chay|vegetarian|vegan)", fold(quote)) for quote in proven.get("an_chay", []))
    if args.get("an_chay") is True or args.get("an_chay") is None and no_meat:
        take("vegetarian", "an_chay", True)
    for name, source, value in (("stay", "cho_o", {"can": "need", "co_roi": "have"}.get(str(args.get("cho_o")))), ("stay_areas", "khu_o", _codes(args.get("khu_o"), AREAS, len(AREAS))),
                                ("stay_level", "hang_phong", _one(("binh_dan", "vua", "thoai_mai"))(args.get("hang_phong")))):
        if source in proven:  # a guess about their room would change the money without a word
            take(name, source, value)
    try:
        date = dt.date.fromisoformat(str(args.get("ngay") or "")[:10])
    except ValueError:
        date = None
    if date and now.date() <= date <= now.date() + dt.timedelta(days=365):
        take("date", "ngay", date)

    who = values.setdefault("companions", "mot_minh" if values.get("travelers") == 1 else "nhom_dong" if values.get("travelers", 0) >= 8 else "ban_be")
    values.setdefault("travelers", _GUESSED_COUNT[who])
    values.setdefault("transport", "grab" if who in ("gia_dinh", "nguoi_lon", "nhom_dong") else "xe_may")
    asked = _int(args.get("so_ngay"), 1, 60) or 1
    if "so_ngay" in proven:
        said.append("days")
    money = _int(args.get("tien_vnd"), 1_000, 1_000_000_000)
    if money is not None:
        # A budget the visitor never named would silently bind the plan, so a guess is dropped instead of shown.
        if "tien_vnd" in proven or any(re.search(r"\d", quote) for quote in proven.get("tien_cho", [])):
            values["budget_vnd"] = money * (values["travelers"] if args.get("tien_cho") == "moi_nguoi" else 1)
            said.append("budget_vnd")

    raw = args.get("phuong_an") if isinstance(args.get("phuong_an"), list) else []
    plans = [plan for item in raw if (plan := _plan(item, values.get("start")))]
    if not plans:
        raise BriefError("no plan")
    days = min(asked, MAX_DAYS, len(plans)) if asked > 1 else 1
    plans = plans[:days] if days > 1 else plans[:2]
    first = plans[0]
    clock = now.hour * 60 + now.minute
    soon = clock + 20
    today = values.get("date", now.date()) == now.date()
    heard_when = " ".join(fold(quote) for name in ("ngay", "bat_dau") for quote in proven.get(name, []))
    if today and "date" in said and (gone := _passed(heard_when, first, clock, "start" in said)):
        over, usual = gone
        plans = [plan.model_copy(update={"start": usual}) if plan.start >= over and (days == 1 or not i) else plan for i, plan in enumerate(plans)]
        first = plans[0]
        if values.get("start", 0) >= over:
            values["start"] = usual
        values |= {"date": now.date() + dt.timedelta(days=1), "moved": True}
        said.remove("date")
    elif first.start < soon and today:
        if "date" in said or first.start >= clock:  # they mean today: leave as soon as they can
            start = min(1435, -(-soon // 15) * 15)
            plans = [plan.model_copy(update={"start": max(plan.start, start)}) if days == 1 or not i else plan for i, plan in enumerate(plans)]
            first = plans[0]
        else:
            values["date"] = now.date() + dt.timedelta(days=1)
    values.setdefault("date", now.date())
    last = values.get("end")
    if last is not None and last <= first.start:  # "until 1 am"
        values["end"] = last + 1440 if last <= 360 else None
        if values["end"] is None:
            values.pop("end")
            said = [name for name in said if name != "end"]
    wants = _codes(args.get("uu_tien"), WANTS, 20)
    # What to avoid shuts places out, so it needs the visitor's own words, and words that refuse something.
    refused = {name for name, found in proven.items() if any(_refused(quote, said_text) for quote in found)}
    if any(_QUIET.search(fold(quote)) for quote in proven.get("tranh", [])):
        refused.add("tranh")  # wanting quiet is refusing noise, but no kind of place
    avoid = [code for code in _codes(args.get("tranh"), AVOIDS, 10) if "tranh" in refused and code not in wants]
    planned = {slot.roles[0] for plan in plans for slot in plan.slots}
    return Brief(
        understood=_text(args.get("hieu"), 400), language="en" if args.get("ngon_ngu") == "en" else "vi",
        interests=_codes([f"gu:{code}" for code in args.get("gu") or [] if isinstance(code, str)], LABELS, 12),
        wants=wants, avoid=avoid,
        avoid_roles=[role for role in _codes(args.get("tranh_vai"), ROLES, 20) if "tranh_vai" in refused and role not in planned], notes=_texts(args.get("luu_y"), 6, 200),
        said=list(dict.fromkeys(said)), days=days, asked_days=asked, plans=plans, **values,
    )


_WHOLE_DAY = re.compile(r"\b(?:(?:mot|1) ngay(?! (?:nao|khac|nua|truoc|sau))|ca ngay|(?:tron|nguyen) (?:mot |1 )?ngay|(?:full|whole|entire|one) day|all day|(?:spend|for) a day)\b")
WHOLE_DAY_NOTE = "Khách nói đi cả ngày. Cả hai phương án đều phải trọn ngày: bắt đầu buổi sáng, 6 tới 8 chặng, có an_trua và an_toi. Không chia thành phương án buổi sáng và phương án buổi chiều."


def cut_short(brief: Brief, message: str, today: dt.date) -> bool:
    """Whether they asked for a whole day and got an option of a few hours, usually a morning one and an afternoon one."""
    if brief.days > 1 or brief.date == today or {"start", "end"} & set(brief.said) or not _WHOLE_DAY.search(fold(message)):
        return False
    return any(length(plan.slots) < 300 for plan in brief.plans)


class Edits(_Checked):
    """Facts the visitor corrected on screen. An explicit null clears an optional one."""

    travelers: int | None = Field(default=None, ge=1, le=MAX_TRAVELERS)
    companions: Companions | None = None
    date: dt.date | None = None
    start: int | None = Field(default=None, ge=0, lt=1440)
    end: int | None = Field(default=None, ge=0, le=1800)
    budget_vnd: int | None = Field(default=None, gt=0, le=1_000_000_000)
    transport: Literal["di_bo", "xe_may", "o_to", "grab"] | None = None
    areas: list[str] | None = Field(default=None, max_length=len(AREAS))
    vegetarian: bool | None = None


def edited(brief: Brief, edits: Edits, today: dt.date) -> Brief:
    given = edits.model_dump(exclude_unset=True)
    if (date := given.get("date")) and date < today:
        raise ValueError("Ngày đi đã qua, bạn chọn ngày khác nhé.")
    changes = {name: value for name, value in given.items() if value is not None or name in ("end", "budget_vnd")}
    if "date" in changes:
        brief = brief.model_copy(update={"moved": False})
    if "areas" in changes:
        changes["areas"] = _codes(changes["areas"], AREAS, len(AREAS))
    if (start := changes.get("start")) is not None:  # every day keeps its shape and moves with the first one
        shift = start - brief.plans[0].start
        changes["plans"] = [plan.model_copy(update={"start": max(0, min(1439, plan.start + shift))}).model_dump() for plan in brief.plans]
    end = changes.get("end", brief.end)
    begin = changes.get("start", brief.plans[0].start)
    if end is not None and end <= begin:
        raise ValueError("Giờ về phải sau giờ đi.")
    return Brief.model_validate({**brief.model_dump(), **changes, "said": list(dict.fromkeys([*brief.said, *changes.keys() - {"plans"}]))})
