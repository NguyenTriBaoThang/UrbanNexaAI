"""Explicit per-turn edits shared by the concierge and the multi-day workspace."""
import re
import unicodedata
from dataclasses import dataclass

from app.schemas.ai import FixedVisit


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
                   if not unicodedata.combining(c))


# "28/12", "28.12", "28-12-2026", "28 tháng 12", "ngày 28", "19:30". "2-3 người" is a range, so two rising numbers with a dash need "ngày" or a year.
_DATE = re.compile(
    r"(?<!\d)\d{1,2}:\d{2}\b|(?<![\d:/.-])(?:\d{1,2}([/.-])\d{1,2}\1(?:20)?\d{2}|\d{1,2}[/.]\d{1,2}|(?P<day>\d{1,2})-(?P<month>\d{1,2})|\d{1,2}\s+thang\s+\d{1,2}"
    r"|(?<=\bngay )(?P<alone>\d{1,2}))(?![\d/:])"
)
# "Ngày 28", but not "trong ngày 4 người" and "2 ngày 4 bạn".
_A_DAY = re.compile(r"(?<!\btrong )(?<!\bca )(?<!\bmoi )(?<!\bcuoi )(?<!\bnua )(?<!\d )(?<!\bmot )(?<!\bhai )(?<!\bba )\bngay\s+$")
_COUNTS_PEOPLE = re.compile(r"\s*(?:nguoi(?! nha\b)|khach|people|persons)\b")


def blank_dates(text: str) -> str:
    """Folded text of the same length without its dates and clock times, so that "28/12 bạn nhé" is not twelve people."""
    def blank(date: re.Match[str]) -> str:
        unsure = date["alone"] or (date["day"] and int(date["day"]) <= int(date["month"]))
        if unsure and (not _A_DAY.search(text[:date.start()]) or _COUNTS_PEOPLE.match(text, date.end())):
            return date[0]
        return "#" * len(date[0])
    return _DATE.sub(blank, text)


NUMBER_WORDS = {
    "mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4,
    "nam": 5, "sau": 6, "bay": 7, "tam": 8, "chin": 9, "muoi": 10,
}
ENGLISH_NUMBERS = {word: value for value, word in enumerate("one two three four five six seven eight nine ten".split(), 1)}
_NUMBERS = {**NUMBER_WORDS, **ENGLISH_NUMBERS, "a": 1}

_DELTA = re.compile(
    rf"\b(them|bot|giam|add|remove)\s+(\d{{1,2}}|{'|'.join(_NUMBERS)})\s+(?:more\s+)?"
    r"(?:nguoi|khach|ban|thanh vien|people|persons?|guests?|travelers?)\b"
)
_CLASS_NOUN = r"(?:lop|workshop|class)"
_CLASS = re.compile(
    r"\b(?:lop|workshop|class|pottery class|ceramics class|hoc lam gom)\b"
    r"(?:\s+[\w-]+){0,6}?\s+(?:luc|vao luc|at|@)\s*"
    r"(?P<hour>[01]?\d|2[0-3])(?:(?:h|:|\s*gio)\s*(?P<minute>[0-5]\d)|\s*(?:h|gio)(?:\s*(?P<half>ruoi))?)?"
    r"(?P<part>\s*(?P<period>am|pm|sang|chieu|toi))?(?![\d:])\b"
)
# "Bỏ lớp gốm", "không giữ lớp gốm nữa", "drop the pottery class". "Đừng bỏ lớp gốm" keeps it.
_DROPS_CLASS = re.compile(
    r"(?<!\bdi )\b(?:(?P<no>dung|khong|ko|don['’]?t|do not|not|never)\s+(?:(?:nen|muon|can|the|want to|need to)\s+)*)?"
    r"(?:(?P<drop>bo|huy|xoa|loai|drop|cancel|remove|skip)|(?P<keep>giu|hoc|can|keep|need|want))\s+"
    rf"(?P<name>(?:(?!(?:giu|keep|va|and|vi)\b)\w+\s+){{0,3}}?{_CLASS_NOUN}\b(?:(?!\s+(?:va|and|vi|nhung|but|because)\b)[^,.;!?\n])*)"
)
_NOT_A_NAME = set("luc vao at gio h ruoi sang chieu toi am pm nua nhe nha di luon giup minh the my this that nay do kia hoc cho em anh please anymore from plan".split())
_FILLER = re.compile(r"\b(?:cho|minh|tui|toi|nhom|nhe|nha|nua|vui long|van|giu|nguyen|va|and|please|keep|the)\b|[\s,!.;]+")


@dataclass(frozen=True)
class TurnEdit:
    delta: int
    visit: FixedVisit | None
    simple: bool
    dropped: frozenset[str] | None = None  # the words of the class to drop, none for "bỏ lớp này"


def class_terms(name: str) -> set[str]:
    terms = set(re.findall(r"\w+", fold(name))) - {"lop", "hoc", "lam", "workshop", "class"}
    if terms & {"pottery", "ceramics"}:
        terms = (terms - {"pottery", "ceramics"}) | {"gom"}
    return terms


def names_class(words: frozenset[str], name: str) -> bool:
    """Whether the words of a dropped class are about the class `name`."""
    terms = class_terms(name)
    return not words or words <= terms or terms <= words


def _find_class(original: str, text: str) -> tuple[re.Match[str], int, str | None] | None:
    """The class with its hour, where it ends, and the part of the day of that hour."""
    if not (match := _CLASS.search(text)):
        return None
    period = match["period"]
    # "10h tôi đi" and "10h sang quán khác" name no part of the day: a message with accents writes "tối" and "sáng".
    if period in {"sang", "toi"} and original.lower() != text and original[match.start("period"):match.end("period")].lower() not in {"sáng", "tối"}:
        return match, match.start("part"), None
    return match, match.end(), period


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def _without_dropped(original: str) -> tuple[str, frozenset[str] | None]:
    """The message without the class it drops, and the words of that class."""
    for match in _DROPS_CLASS.finditer(fold(original)):
        if bool(match["no"]) != bool(match["drop"]):  # "không giữ" and "bỏ", not "đừng bỏ" and "giữ"
            words = class_terms(match["name"])
            return _blank(original, *match.span()), frozenset(word for word in words - _NOT_A_NAME if not re.match(r"\d", word))
    return original, None


def without_class(message: str) -> str:
    """The message with blanks for the class and its hour, which is not the hour of the trip."""
    original, dropped = _without_dropped(unicodedata.normalize("NFC", message))
    if found := _find_class(original, fold(original)):
        return _blank(original, found[0].start(), found[1])
    return message if dropped is None else original


def parse_edit(message: str) -> TurnEdit:
    original, dropped = _without_dropped(unicodedata.normalize("NFC", message))
    text = fold(original)
    change = _DELTA.search(text)
    delta = 0
    if change:
        delta = _NUMBERS.get(change[2]) or int(change[2])
        if change[1] in {"bot", "giam", "remove"}:
            delta = -delta
    visit = None
    if found := _find_class(original, text):
        match, end, period = found
        hour = int(match["hour"])
        if period in {"pm", "chieu", "toi"} and hour < 12:
            hour += 12
        elif period == "am" and hour == 12:
            hour = 0
        label = re.split(r"\s+(?:lúc|luc|vào lúc|vao luc|at|@)\s*", original[match.start():match.end()],
                         maxsplit=1, flags=re.I)[0]
        if len(label) <= 100:
            minute = "30" if match["half"] else match["minute"] or "00"
            visit = FixedVisit(name=label, start_time=f"{hour:02d}:{minute}")
        text = _blank(text, match.start(), end)
    # Mixed requests (new budget, different date, etc.) still need the normal parser.
    simple = bool(delta or visit) and dropped is None and not _FILLER.sub("", _DELTA.sub(" ", text, count=1))
    return TurnEdit(delta, visit, simple, dropped)
