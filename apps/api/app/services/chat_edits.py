"""Explicit per-turn edits shared by the concierge and the multi-day workspace."""
import re
import unicodedata
from dataclasses import dataclass

from app.schemas.ai import FixedVisit


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
                   if not unicodedata.combining(c))


_DELTA = re.compile(
    r"\b(them|bot|giam|add|remove)\s+(\d{1,2}|mot|one|a)\s+(?:more\s+)?"
    r"(?:nguoi|khach|thanh vien|people|persons?|guests?|travelers?)\b"
)
_CLASS = re.compile(
    r"\b(?:lop|workshop|class|pottery class|ceramics class)\b"
    r"(?:\s+[\w-]+){0,6}?\s+(?:luc|vao luc|at|@)\s*"
    r"(?P<hour>[01]?\d|2[0-3])(?:(?:h|:|\s*gio)\s*(?P<minute>[0-5]\d)|\s*(?:h|gio)(?:\s*(?P<half>ruoi))?)?"
    r"\s*(?P<period>am|pm|sang|chieu|toi)?(?![\d:])\b"
)
_FILLER = re.compile(r"\b(?:cho|minh|tui|toi|nhom|nhe|nha|vui long|van|giu|nguyen|va|and|please|keep|the)\b|[\s,!.;]+")


@dataclass(frozen=True)
class TurnEdit:
    delta: int
    visit: FixedVisit | None
    simple: bool


def class_terms(name: str) -> set[str]:
    terms = set(re.findall(r"\w+", fold(name))) - {"lop", "lam", "workshop", "class"}
    if terms & {"pottery", "ceramics"}:
        terms = (terms - {"pottery", "ceramics"}) | {"gom"}
    return terms


def without_class(message: str) -> str:
    """The message with blanks for the class and its hour, which is not the hour of the trip."""
    original = unicodedata.normalize("NFC", message)
    match = _CLASS.search(fold(original))
    return original[:match.start()] + " " * len(match[0]) + original[match.end():] if match else message


def parse_edit(message: str) -> TurnEdit:
    original = unicodedata.normalize("NFC", message)
    text = fold(original)
    change = _DELTA.search(text)
    delta = 0
    if change:
        number = change[2]
        delta = int(number) if number.isdigit() else 1
        if change[1] in {"bot", "giam", "remove"}:
            delta = -delta
    visit = None
    match = _CLASS.search(text)
    if match:
        hour = int(match["hour"])
        if match["period"] in {"pm", "chieu", "toi"} and hour < 12:
            hour += 12
        elif match["period"] == "am" and hour == 12:
            hour = 0
        label = re.split(r"\s+(?:lúc|luc|vào lúc|vao luc|at|@)\s*", original[match.start():match.end()],
                         maxsplit=1, flags=re.I)[0]
        if len(label) <= 100:
            minute = "30" if match["half"] else match["minute"] or "00"
            visit = FixedVisit(name=label, start_time=f"{hour:02d}:{minute}")
    # Mixed requests (new budget, different date, etc.) still need the normal parser.
    rest = _CLASS.sub(" ", _DELTA.sub(" ", text, count=1), count=1)
    simple = bool(delta or visit) and not _FILLER.sub("", rest)
    return TurnEdit(delta, visit, simple)
