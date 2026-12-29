"""Read complete short briefs and construct a feasible draft from the trip catalogue."""

import re
from heapq import nsmallest

from app.services.offline_chat_fallback import _fold
from app.services.trip.domain import DEFAULT_TRAVEL_MODE, WEEKDAYS, Draft, DraftDay, DraftStop, Itinerary, Place, Trip
from app.services.trip.places import search_places
from app.services.trip.rules import build_itinerary, is_open, make_leg

# Only accept a complete, unambiguous group budget. Let the general parser
# handle dates, transport, per-person amounts, exclusions and free text.
_BRIEF = re.compile(
    r"(?:sai gon|saigon|tp\.?\s*hcm|hcmc|(?:thanh pho )?ho chi minh(?: city)?)\s*,?\s+"
    r"(?P<days>[1-7])\s*(?:ngay|days?)(?:\s*,\s*|\s+)(?:ngan sach\s+|budget\s+)?"
    r"(?:(?P<amount>\d{1,3}(?:[.,]\d{1,3})?)\s*(?:trieu|tr|million(?:\s*vnd)?|m\s*vnd)"
    r"|(?P<vnd>\d{1,3}(?:\.\d{3}){1,2}|\d{1,3}(?:,\d{3}){2}|\d{5,9})\s*(?:vnd|d|₫|dong)?)"
    r"(?:\s*,\s*|\s+)(?:(?:cho|for)\s+)?(?P<group>10|[1-9])\s*(?:nguoi|people|person)"
    r"(?:\s*,\s*|\s+)(?:thich|love|like)\s+(?P<interests>.+)"
)
_INTERESTS = {
    "ca phe": "cafe-chill",
    "cafe": "cafe-chill",
    "coffee": "cafe-chill",
    "lich su": "lich-su",
    "history": "lich-su",
    "van hoa": "van-hoa",
    "culture": "van-hoa",
    "am thuc": "an-dia-phuong",
    "food": "an-dia-phuong",
    "check in": "check-in",
}


def short_trip(message: str) -> Trip | None:
    text = " ".join(_fold(message).strip(" .!\\\n").split())
    match = _BRIEF.fullmatch(text)
    if not match:
        return None
    interests = re.split(r"\s+(?:va|and)\s+|\s*[,/&]\s*", match["interests"])
    if not all(word in _INTERESTS for word in interests):
        return None
    if match["vnd"]:
        budget = int(match["vnd"].replace(".", "").replace(",", ""))
    else:
        whole, _, fraction = match["amount"].replace(",", ".").partition(".")
        budget = int(whole) * 1_000_000 + int(fraction.ljust(6, "0"))
    if not budget:
        return None
    return Trip(
        destination="tp-hcm",
        days=int(match["days"]),
        budget=budget,
        travelers=int(match["group"]),
        preferred_tags=list(dict.fromkeys(_INTERESTS[word] for word in interests)),
    )


_SLOTS = (
    ("08:00", 45, "an-uong", "Ăn sáng"),
    ("09:30", 90, "tham-quan", "Tham quan"),
    ("12:00", 60, "an-uong", "Ăn trưa"),
    ("14:30", 60, "cafe", "Nghỉ chân và thưởng thức cà phê"),
    ("18:00", 60, "an-uong", "Ăn tối"),
)


def _pick_day(trip: Trip, places: list[Place], stay: Place | None, used: set[int]) -> list[Place]:
    # Keep several alternatives so the cheapest first meal cannot force a long detour.
    # This only compares estimates. The final itinerary uses the usual route and budget checks.
    mode = trip.travel_mode or DEFAULT_TRAVEL_MODE
    interests = set(trip.preferred_tags + trip.required_tags)
    paths: list[tuple[int, list[Place]]] = [(0, [])]
    for time, minutes, kind, _ in _SLOTS:
        options = [
            p
            for p in places
            if p.kind == kind
            and (p.id not in used or kind == "an-uong")
            # Without a start date, prefer only slots that work on any weekday.
            and all(is_open(p, day, time, minutes) for day in WEEKDAYS)
        ]
        if kind != "an-uong":
            matching = [p for p in options if interests.intersection(p.tags)]
            options = matching or options
        # Zero means unpriced, never a verified free alternative.
        options = [p for p in options if p.price > 0] or options
        expanded = []
        for cost, path in paths:
            previous = path[-1] if path else stay
            for p in options:
                if any(stop.id == p.id for stop in path):
                    continue
                score = cost + p.price * trip.travelers
                # A repeat restaurant on another day is preferable to a large detour.
                # This preference affects ordering only, never the quoted price.
                if p.id in used:
                    score += 50_000
                if previous:
                    leg = make_leg(previous, p, mode, trip.travelers)
                    score += leg.cost + 500 * leg.duration_min
                if stay and len(path) == len(_SLOTS) - 1:
                    score += make_leg(p, stay, mode, trip.travelers).cost
                expanded.append((score, [*path, p]))
        paths = nsmallest(32, expanded, key=lambda entry: entry[0])
        if not paths:
            return []
    return paths[0][1]


def catalogue_option(db, trip: Trip) -> tuple[Itinerary, dict[int, Place]] | None:
    """Offer a checked starting point for a flexible, standard-pace trip."""
    if (
        trip.start_date
        or trip.arrival_mode
        or trip.arrival_time
        or trip.departure_time
        or trip.last_day_end
        or trip.pace != "vua"
    ):
        return None
    places = search_places(db, trip.destination, "", lambda _: None, avoided_tags=trip.avoided_tags, limit=None)
    stay = None
    if trip.days > 1:
        stay = min((p for p in places if p.kind == "cho-o" and p.price > 0), key=lambda p: (p.price, p.id), default=None)
        if not stay:
            return None
    selected = {stay.id: stay} if stay else {}
    days = []
    for _ in range(trip.days):
        path = _pick_day(trip, places, stay, set(selected))
        if not path:
            return None
        selected.update((place.id, place) for place in path)
        days.append(
            DraftDay(
                stops=[
                    DraftStop(place_id=p.id, start_time=time, duration_min=minutes, reason=f"{reason} tại {p.name}.")
                    for p, (time, minutes, _, reason) in zip(path, _SLOTS, strict=True)
                ]
            )
        )
    interests = set(trip.preferred_tags + trip.required_tags)
    if not interests.issubset({tag for p in selected.values() if p.kind != "cho-o" for tag in p.tags}):
        return None
    draft = Draft(
        days=days,
        stay_place_id=stay.id if stay else None,
        summary=f"Lịch trình {trip.days} ngày cho {trip.travelers} người từ danh mục địa điểm.",
    )
    itinerary = build_itinerary(trip, draft, selected)
    if itinerary.conflicts:
        return None
    return itinerary, selected
