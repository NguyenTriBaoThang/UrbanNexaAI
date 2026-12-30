"""Where to sleep on a trip of several days. Code picks it once the days stand, by the way there and back and the money left."""

from __future__ import annotations

from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.trip_entities import TripPlace
from app.schemas.place_insights import AREAS
from app.services.assistant.brief import Brief
from app.services.assistant.pool import HCM_SLUG, local_catalog
from app.services.trip import distance
from app.services.trip.domain import DEFAULT_TRAVEL_MODE, Draft, Place, Trip
from app.services.trip.rules import budget_problem, build_itinerary, haversine_km, make_leg, stay_cost

EXT = "stay:"
LEVELS = ("binh_dan", "vua", "thoai_mai")
SHOWN = 3
_MEASURED = 12  # stays whose real roads are asked for, all in one request each way
_ROOM_SHARE, _ROOM_LIMIT, _WAY_SHARE = 0.4, 0.75, 0.05  # of the budget: for a room, at the very most for a room, for the way there and back
_LEVEL_KM = 3.0  # a room one level off is worth this many km a day


def load(db: Session) -> list[Place]:
    rows = db.scalars(select(TripPlace).where(TripPlace.destination == HCM_SLUG, TripPlace.kind == "cho-o", TripPlace.active, TripPlace.ext_id.startswith(EXT)).order_by(TripPlace.id))
    rooms = [Place.model_validate(row, from_attributes=True) for row in rows]
    return rooms or [Place.model_validate(row, from_attributes=True) for row, _ in local_catalog(db, lodging=True)]


def wanted(brief: Brief) -> bool:
    """People who live here sleep at home unless they ask for a room."""
    return brief.days > 1 and (brief.stay == "need" or brief.stay is None and brief.identity != "o_lau")


def set_aside(trip: Trip, stays: list[Place]) -> int:
    """What to keep for the room before the days are filled. Nothing when a room would eat up the trip."""
    costs = [stay_cost(trip, stay) for stay in stays if stay.price]
    if not costs or min(costs) > trip.budget * _ROOM_LIMIT:
        return 0
    return round(max((cost for cost in costs if cost <= trip.budget * _ROOM_SHARE), default=min(costs)) + trip.budget * _WAY_SHARE)


def _level(stay: Place) -> int:
    level = stay.details.get("tier")
    return LEVELS.index(level) if level in LEVELS else 1


def ranked(brief: Brief, draft: Draft, places: dict[int, Place], stays: list[Place]) -> list[Place]:
    """Nearest to where each day begins and ends, at the level they asked for. A price somebody lists beats an estimate."""
    ends = [places[day.stops[i].place_id] for day in draft.days for i in (0, -1)]
    target = LEVELS.index(brief.stay_level or brief.price_level or "vua")

    def score(stay: Place) -> tuple:
        way = sum(haversine_km(stay, end) for end in ends) / len(draft.days)
        return bool(brief.stay_areas) and stay.details.get("area") not in brief.stay_areas, not stay.price, way + _LEVEL_KM * abs(_level(stay) - target) + (stay.price_basis != "listed"), stay.id
    return sorted(stays, key=score)


def choose(trip: Trip, brief: Brief, draft: Draft, places: dict[int, Place], stays: list[Place], *, first: Collection[int] = (), skip: Collection[int] = (),
           weather: list | None = None) -> list[Place]:
    """Up to three stays the whole trip can pay for, the best first. `first` go ahead of the rest while they still fit."""
    bare = draft.model_copy(update={"stay_place_id": None})
    spent = build_itinerary(trip, bare, places, weather_forecasts=weather).total_cost if trip.budget else 0

    order = [stay for stay in ranked(brief, draft, places, stays) if stay.id not in skip and (not trip.budget or stay.price and spent + stay_cost(trip, stay) < trip.budget)]
    lead = [stay for place_id in first for stay in order if stay.id == place_id]
    rest = [stay for stay in order if stay not in lead]
    if trip.budget and not brief.stay_level:  # the cheapest near ones too, or a tight budget would never see them
        rest = list({stay.id: stay for stay in [*rest[:_MEASURED // 2], *(stay for stay in rest if not _level(stay))]}.values())
    mode = trip.travel_mode or DEFAULT_TRAVEL_MODE
    if trip.budget:
        rest = rest[:_MEASURED]
        starts, ends = ([places[day.stops[i].place_id] for day in draft.days] for i in (0, -1))
        if order:
            distance.prefetch([*lead, *rest], starts, mode)
            distance.prefetch(ends, [*lead, *rest], mode)

    def fits(stay: Place) -> bool:
        if not trip.budget:
            return True
        way = sum(make_leg(stay, start, mode, trip.travelers).cost + make_leg(end, stay, mode, trip.travelers).cost for start, end in zip(starts, ends))
        return budget_problem(spent + stay_cost(trip, stay) + way, trip.budget) is None

    chosen = [stay for stay in lead if fits(stay)][:SHOWN]
    if not chosen and (best := next(filter(fits, rest), None)):
        chosen = [best]
    if not chosen:
        return []
    if not brief.stay_level:  # something cheaper and something dearer say more than three of a kind
        rest = [*(stay for level in range(3) if level not in {_level(stay) for stay in chosen} for stay in [next((s for s in rest if _level(s) == level), None)] if stay), *rest]
    for stay in rest:
        if len(chosen) == SHOWN:
            break
        if stay not in chosen and fits(stay):
            chosen.append(stay)
    return chosen


def vouched(place: dict) -> dict:
    """The area of a stay and where its facts come from, for a place on its way to the screen."""
    if place["price_basis"] is None:
        return {"area": None, "trust": {"code": "recheck", "vi": "Giá tham khảo, cần kiểm lại", "en": "Reference rate, check before booking"}}
    known = place["price_basis"] == "listed"
    return {"area": AREAS.get(place["details"].get("area")), "trust": {
        "code": "stay", "vi": "Bản đồ mở và trang của khách sạn" if known else "Bản đồ mở, chưa có giá niêm yết",
        "en": "Open map data and the hotel's own site" if known else "Open map data, no listed price yet"}}
