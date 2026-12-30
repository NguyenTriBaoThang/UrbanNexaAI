"""A turn of the assistant as a stream of events: read, search, vet, build. Every number in them comes from code."""

from __future__ import annotations

import datetime as dt
import logging
import re
import time
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace

import openai
from sqlalchemy.orm import Session

from app.schemas.place_insights import AREAS
from app.services.assistant import compose, reader, stays, vetter
from app.services.assistant.brief import MEALS, ROLES, WHOLE_DAY_NOTE, Brief, BriefError, Edits, Plan, Slot, cut_short, edited, from_tool, named_areas
from app.services.assistant.llm import AssistantError, Model, ai_busy, ai_down
from app.services.assistant.pool import _TAGS, HCM_SLUG, Spot, curated, fold, load, norm, says
from app.services.m5.candidates import LOCAL_TZ
from app.services.m5.taste import label_reasons
from app.services.place_facts import trust_label
from app.services.place_insights import DIET_NOTE, LABELS
from app.services.trip import forecast
from app.services.trip.agent import itinerary_event, place_brief
from app.services.trip.domain import Draft, DraftDay, DraftStop, Hub, Itinerary, Place, Trip
from app.services.trip.followup import followup
from app.services.trip.places import get_places
from app.services.trip.replan import to_draft
from app.services.trip.rules import RAIN_PCT, InvalidDraft, budget_problem, build_itinerary, haversine_km, push_back, schedule_problem

logger = logging.getLogger(__name__)
CENTER = (10.7769, 106.7009)
_MODE = {"di_bo": "di-bo", "xe_may": "xe-may-rieng", "o_to": "o-to-rieng", "grab": "grab"}
_WEEKDAYS = (("Thứ Hai", "Monday"), ("Thứ Ba", "Tuesday"), ("Thứ Tư", "Wednesday"), ("Thứ Năm", "Thursday"), ("Thứ Sáu", "Friday"), ("Thứ Bảy", "Saturday"), ("Chủ nhật", "Sunday"))


@dataclass
class Turn:
    """What the visitor sent and what is on their screen. `draft` is None before the first itinerary."""

    db: Session
    model: Model
    message: str
    history: list[str] = field(default_factory=list)
    brief: Brief | None = None
    draft: Draft | None = None
    trip: Trip | None = None  # a saved trip, which may predate briefs
    pending: dict | None = None
    language: str = "vi"
    planning: Callable[[], None] = lambda: None
    now: dt.datetime = field(default_factory=lambda: dt.datetime.now(LOCAL_TZ))


class _Steps:
    """The live list of what is being done. A step is sent when it starts and again when it ends."""

    def __init__(self) -> None:
        self._open: dict[str, tuple[float, dict]] = {}

    def start(self, step: str, vi: str, en: str) -> dict:
        label = {"vi": vi, "en": en}
        self._open[step] = (time.monotonic(), label)
        return {"type": "step", "id": step, "status": "running", "label": label}

    def end(self, step: str, vi: str, en: str, *, failed: bool = False) -> dict:
        started, label = self._open.pop(step)
        return {"type": "step", "id": step, "status": "failed" if failed else "done", "label": label, "detail": {"vi": vi, "en": en},
                "ms": round((time.monotonic() - started) * 1000)}


def trip_of(brief: Brief) -> Trip:
    end = brief.end if brief.end is not None and brief.end < 1440 else None
    codes = [*brief.interests, *brief.wants]
    return Trip(
        destination=HCM_SLUG, days=brief.days, start_date=brief.date, budget=brief.budget_vnd, travelers=brief.travelers, travel_mode=_MODE[brief.transport],
        preferred_tags=sorted({_TAGS[code] for code in codes if code in _TAGS}), last_day_end=f"{end // 60:02d}:{end % 60:02d}" if end is not None else None,
        brief=brief.model_dump(mode="json"),
    )


def weather_for(trip: Trip) -> list[dict | None] | None:
    return forecast.get_daily_forecasts(*CENTER, trip.start_date, trip.days, location_name="TP. Hồ Chí Minh")


def rebuild(db: Session, trip: Trip, draft: Draft) -> tuple[Itinerary, dict[int, Place]]:
    """Hours, legs and money of a draft worked out again from the catalog. Nothing the browser sent about them is used."""
    places = get_places(db, {stop.place_id for day in draft.days for stop in day.stops} | ({draft.stay_place_id} - {None}))
    return build_itinerary(trip, draft, places, weather_forecasts=weather_for(trip)), places


def present(itinerary: Itinerary, places: dict[int, Place], spots: dict[int, Spot]) -> dict:
    """The itinerary with its places, each with who vouches for it."""
    event = itinerary_event(itinerary, places)
    _vouch(event["places"], spots)
    return event


def _vouch(places: dict, spots: dict[int, Spot]) -> None:
    for place_id, place in places.items():
        if spot := spots.get(int(place_id)):
            place.update(_vouched(spot))
        elif place["kind"] == "cho-o":
            place.update(stays.vouched(place))


def vouch(db: Session, trip: Trip, itinerary: Itinerary, *shown: dict) -> None:
    """Who vouches for each place today, for a trip made here. Older trips are left as they are."""
    if not trip.brief:
        return
    dates = [day.date for day in itinerary.days if day.date] or [dt.datetime.now(LOCAL_TZ).date()]
    spots = {spot.id: spot for spot in load(db, dates)}
    for places in shown:
        _vouch(places, spots)


def _vouched(spot: Spot) -> dict:
    return {"trust": {"code": spot.trust, "vi": trust_label(spot.trust, spot.people), "en": trust_label(spot.trust, spot.people, en=True)}, "area": AREAS.get(spot.area)}


# Reading


def _facts(brief: Brief) -> list[dict]:
    """The line "this is what I understood", each fact marked as said or guessed."""
    weekday = _WEEKDAYS[brief.date.weekday()]
    shown = f"{brief.date.day}/{brief.date.month}"
    companions = LABELS[f"ai:{brief.companions}"]
    transport = {"di_bo": ("Đi bộ", "On foot"), "xe_may": ("Xe máy", "Motorbike"), "o_to": ("Ô tô riêng", "Own car"), "grab": ("Gọi xe", "Ride-hailing")}[brief.transport]
    rows = [
        ("date", f"{weekday[0]} {shown}", f"{weekday[1]} {shown}"),
        *([("days", f"{brief.days} ngày", f"{brief.days} days")] if brief.days > 1 else []),
        ("start", f"Từ {_hour(brief.plans[0].start)}", f"From {_hour(brief.plans[0].start)}"),
        *([("end", f"Về trước {_hour(brief.end)}", f"Back by {_hour(brief.end)}")] if brief.end is not None else []),
        ("travelers", f"{brief.travelers} người", f"{brief.travelers} {'person' if brief.travelers == 1 else 'people'}"),
        ("companions", companions["vi"], companions["en"]),
        ("transport", *transport),
        *([("budget_vnd", f"Dưới {brief.budget_vnd:,}đ cả nhóm".replace(",", "."), f"Under {brief.budget_vnd:,} VND in total")] if brief.budget_vnd else []),
        *([("areas", ", ".join(AREAS[area] for area in brief.areas), ", ".join(AREAS[area] for area in brief.areas))] if brief.areas else []),
        *([("vegetarian", "Ăn chay", "Vegetarian")] if brief.vegetarian else []),
        *([("stay", "Đã có chỗ ở", "Has a place to stay")] if brief.stay == "have" and brief.days > 1 else []),
    ]
    return [{"field": name, "vi": vi, "en": en, "said": name in brief.said} for name, vi, en in rows]


def _hour(minutes: int) -> str:
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def _understood(brief: Brief) -> dict:
    return {"type": "understood", "text": brief.understood, "facts": _facts(brief), "brief": brief.model_dump(mode="json")}


def _read(turn: Turn, steps: _Steps, message: str, *, plan_only: bool = False) -> Iterator[dict]:
    yield steps.start("read", "Đọc yêu cầu của bạn", "Reading your request")
    turn.db.commit()  # no database connection is held while the model thinks
    for attempt in (0, 1):
        tool, args = reader.read(turn.model, turn.history, message, turn.now, turn.brief, plan_only=plan_only)
        if tool != "lap_lich":
            break
        try:
            brief = from_tool(args, "\n".join([*turn.history, message]), turn.now)
        except BriefError:
            if attempt:
                raise AssistantError("unreadable", "Mình chưa viết được lịch từ câu này. Bạn nói rõ hơn muốn làm gì, hoặc điền vào bảng lên lịch nhé.",
                                     "I could not turn that into an itinerary. Tell me more about what you want to do, or use the planning form.") from None
            continue
        if cut_short(brief, message, turn.now.date()):
            brief = _whole_day(turn, message, brief)
        turn.planning()
        quotes = [(str(item.get("truong")), norm(str(item.get("chu") or "")).strip()) for item in args.get("bang_chung") or [] if isinstance(item, dict)]
        spoken = norm(message)
        for source, quote in quotes:
            if source == "khu_o" and quote and brief.stay_areas:  # "khách sạn quận 7" is where they sleep
                spoken = spoken.replace(quote, " ")
        (visit, _), dropped = named_areas(spoken), named_areas(message)[1]
        if visit and not brief.areas:  # the model may put the area in its summary and leave the field empty
            brief = brief.model_copy(update={"areas": visit, "said": [*brief.said, "areas"]})
        brief = reader.keep_settled(brief, turn.brief, dropped)
        if turn.brief:  # what they pressed about the room stands until this very message speaks of it
            quoted = {source for source, quote in quotes if fold(quote) and fold(quote) in fold(message)}
            brief = brief.model_copy(update={name: getattr(turn.brief, name) for name, source in (("stay", "cho_o"), ("stay_areas", "khu_o"), ("stay_level", "hang_phong"))
                                             if source not in quoted and name in turn.brief.said})
            if gone := set(dropped) & set(brief.stay_areas) - set(turn.brief.areas):  # not where the days go, so it is the room they turn down
                brief = brief.model_copy(update={"stay_areas": [area for area in brief.stay_areas if area not in gone]})
        yield steps.end("read", brief.understood or "Đã đọc xong", brief.understood or "Done")
        yield _understood(brief)
        yield from _plan(turn, steps, brief, [*turn.history, message])
        return
    turn.language = args.get("ngon_ngu") if args.get("ngon_ngu") in ("vi", "en") else turn.language
    if tool == "tim_cho":
        yield steps.end("read", "Bạn cần tìm vài chỗ", "You are looking for a few places")
        yield from _find(turn, steps, args)
    elif tool == "xem_thoi_tiet":
        yield steps.end("read", "Bạn hỏi thời tiết", "You are asking about the weather")
        yield from _weather(turn, steps, args)
    elif tool == "hoi_lai":
        yield steps.end("read", "Cần hỏi thêm một chút", "I need to ask a little more")
        questions = [{"text": str(item.get("hoi"))[:200], "options": [str(option)[:60] for option in item.get("goi_y") or [] if option][:4]}
                     for item in args.get("cau_hoi") or [] if isinstance(item, dict) and item.get("hoi")][:3]
        yield {"type": "ask", "questions": questions} if questions else _say(turn, "Bạn muốn đi chơi kiểu gì, vào lúc nào?", "What would you like to do, and when?")
    else:
        yield steps.end("read", "Trả lời luôn được", "I can answer that right away")
        text = str(args.get("tra_loi") or "").strip()[:1200]
        yield {"type": "answer", "text": text} if text else _say(turn, "Bạn kể mình nghe muốn đi chơi kiểu gì nhé.", "Tell me what kind of day you would like.")


def _whole_day(turn: Turn, message: str, brief: Brief) -> Brief:
    """One more reading that asks for whole days. The first one stands when it fails."""
    try:
        _, args = reader.read(turn.model, turn.history, message, turn.now, turn.brief, plan_only=True, note=WHOLE_DAY_NOTE)
        return from_tool(args, "\n".join([*turn.history, message]), turn.now)
    except (AssistantError, BriefError):
        return brief


def _say(turn: Turn, vi: str, en: str) -> dict:
    return {"type": "answer", "text": en if turn.language == "en" else vi}


def _find(turn: Turn, steps: _Steps, args: dict) -> Iterator[dict]:
    yield steps.start("find", "Tìm trong kho địa điểm", "Searching the catalog")
    if "cho_o" in (args.get("vai") or []):
        yield from _find_stay(turn, steps, args)
        return
    today = turn.now.date()
    spots = load(turn.db, [today])
    roles = [role for role in args.get("vai") or [] if role in ROLES]
    named, avoid = named_areas(turn.message)
    areas = [area for area in args.get("khu") or [] if area in AREAS] or named
    words = [str(word)[:40] for word in args.get("tim") or []][:3]
    must = [code for code in args.get("can") or [] if code in LABELS]
    hits = [spot for spot in spots if (not areas or spot.area in areas) and spot.area not in avoid and (any(says(spot.text, word) for word in words) if words else set(roles) & set(spot.roles))]
    if must:
        hits = [spot for spot in hits if any(code in spot.labels for code in must)]
    hits.sort(key=lambda spot: (-sum(code in spot.labels for code in must), spot.main not in roles, not spot.hours[today][1], -spot.people))
    yield steps.end("find", f"Xem {len(spots)} chỗ, {len(hits)} chỗ hợp", f"Checked {len(spots)} places, {len(hits)} match")
    if not hits:
        yield _say(turn, "Kho địa điểm của mình chưa có chỗ nào đúng ý này. Bạn thử nói rộng hơn một chút nhé.", "Our catalog has no place like that yet. Try something a little broader.")
        return
    chosen, places = hits[:6], get_places(turn.db, [spot.id for spot in hits[:6]])
    codes = [*must, *(code for code in LABELS if code.split(":")[0] in ("gu", "kk", "ai"))]
    yield {"type": "places", "text": f"{len(chosen)} places from the catalog" if turn.language == "en" else f"{len(chosen)} chỗ trong kho hợp ý bạn", "places": [
        {**place_brief(places[spot.id]), **_vouched(spot), "reasons": [{"vi": reason.vi, "en": reason.en} for reason in label_reasons(codes, spot.labels)[:2]]} for spot in chosen]}


def _find_stay(turn: Turn, steps: _Steps, args: dict) -> Iterator[dict]:
    rooms = stays.load(turn.db)
    named, avoid = named_areas(re.sub(r"khách sạn|khach san|hotels?", "", norm(turn.message)))  # here "khách sạn ở quận 7" is not where they set out from
    areas, level = [area for area in args.get("khu") or [] if area in AREAS] or named, args.get("muc_gia")
    hits = [room for room in rooms if (not areas or room.details.get("area") in areas) and room.details.get("area") not in avoid and (level not in stays.LEVELS or room.details.get("tier") == level)]
    hits.sort(key=lambda room: (not room.price, haversine_km(room, Hub(name="", lat=CENTER[0], lon=CENTER[1]))))
    yield steps.end("find", f"Xem {len(rooms)} chỗ ở, {len(hits)} chỗ hợp", f"Checked {len(rooms)} places to stay, {len(hits)} match")
    if not hits:
        yield _say(turn, "Kho của mình chưa có chỗ ở nào đúng khu và mức giá này. Bạn thử khu bên cạnh hoặc mức giá khác nhé.", "The catalog has no place to stay in that area at that price. Try a nearby area or another price.")
        return
    shown = [place_brief(room) for room in hits[:6]]
    yield {"type": "places", "text": f"{len(shown)} places to stay. Prices are for reference, per room per night." if turn.language == "en" else
           f"{len(shown)} chỗ ở hợp ý bạn. Giá để tham khảo, tính mỗi phòng mỗi đêm.", "places": [{**room, **stays.vouched(room), "reasons": []} for room in shown]}


def _weather(turn: Turn, steps: _Steps, args: dict) -> Iterator[dict]:
    yield steps.start("weather", "Xem dự báo thời tiết", "Checking the forecast")
    try:
        first = dt.date.fromisoformat(str(args.get("ngay"))[:10])
    except ValueError:
        first = turn.now.date()
    days = args.get("so_ngay") if isinstance(args.get("so_ngay"), int) and 1 <= args["so_ngay"] <= 7 else 1
    rows = [row for row in forecast.get_daily_forecasts(*CENTER, first, days, today=turn.now.date()) or [] if row]
    if not rows:
        yield steps.end("weather", "Không có dự báo", "No forecast", failed=True)
        yield _say(turn, "Mình chưa lấy được dự báo cho ngày này. Dự báo chỉ có trong 16 ngày tới.", "I could not get a forecast for that date. Forecasts only cover the next 16 days.")
        return
    yield steps.end("weather", f"Dự báo {len(rows)} ngày từ Open-Meteo", f"{len(rows)}-day forecast from Open-Meteo")
    lines = []
    for row in rows:
        date = dt.date.fromisoformat(row["forecast_date"])
        vi, en = _WEEKDAYS[date.weekday()]
        low, high, rain = row.get("temperature_2m_min_c"), row.get("temperature_2m_max_c"), row["precipitation_probability_pct"]
        heat = low is not None and high is not None
        lines.append((f"{vi} {date.day}/{date.month}: {f'{low:.0f} đến {high:.0f} độ, ' if heat else ''}khả năng mưa {rain}%.",
                      f"{en} {date.day}/{date.month}: {f'{low:.0f} to {high:.0f}°C, ' if heat else ''}{rain}% chance of rain."))
    yield _say(turn, "\n".join(vi for vi, _ in lines), "\n".join(en for _, en in lines))


# Planning


@dataclass
class _Sheet(vetter.Sheet):
    day: dt.date = dt.date.min
    source: dict | None = None  # a hand-written day, kept whole or not at all


def _wet(row: dict | None) -> bool:
    return bool(row) and row["precipitation_probability_pct"] >= RAIN_PCT


def _plan(turn: Turn, steps: _Steps, brief: Brief, said: list[str], *, avoid: frozenset[int] = frozenset(), only_day: int | None = None) -> Iterator[dict]:
    """Options for one day or one whole trip. `only_day` redoes a single day and yields nothing but its event "day"."""
    whole, rooms = brief, stays.load(turn.db) if only_day is None and stays.wanted(brief) else []
    if rooms and brief.budget_vnd:  # the days may only spend what the room leaves
        brief = brief.model_copy(update={"budget_vnd": brief.budget_vnd - stays.set_aside(trip_of(brief), rooms)})
    trip = trip_of(brief)
    yield steps.start("find", "Tìm chỗ hợp giờ, hợp đường", "Finding places that fit the hours and the route")
    weather = weather_for(trip) or [None] * brief.days
    spots = load(turn.db, brief.dates)
    if not spots:
        raise AssistantError("no_pool", "Kho địa điểm đang trống nên chưa lên lịch được.", "The catalog of places is empty, so no itinerary can be made.")
    numbers = range(brief.days) if only_day is None else [only_day]
    sheets, seen = [], Counter()
    for i, plan in ([(n, brief.plans[n]) for n in numbers] if brief.days > 1 or only_day is not None else [(0, plan) for plan in brief.plans]):
        day, plan = brief.dates[i], compose.stretched(plan)
        dry = not any(role in ("cong_vien", "the_thao") for slot in plan.slots for role in slot.roles)
        asked = brief.model_copy(update={"wants": [*brief.wants, "troi:mua"]}) if _wet(weather[i]) and dry else brief
        offers = compose.shortlist(spots, plan, asked, day, avoid, seen)
        if asked.budget_vnd != whole.budget_vnd and only_day is None and not all(offers):  # better a trip without a room than no trip
            offers = compose.shortlist(spots, plan, asked.model_copy(update={"budget_vnd": whole.budget_vnd}), day, avoid, seen)
        seen.update(spot.id for row in offers for spot in row[:4] if brief.days > 1)  # the other days should offer something else
        sheets.append(_Sheet(plan=plan, offers=offers, day=day))
    if brief.days == 1 and only_day is None:
        for item, plan, stops in compose.matching(curated(turn.db, spots), brief, brief.date)[:1]:
            sheets.append(_Sheet(plan=plan, offers=[[spot] for spot in stops], day=brief.date, source=item))
    offered = {spot.id for sheet in sheets for row in sheet.offers for spot in row}
    yield steps.end("find", f"Xem {len(spots)} chỗ, chọn ra {len(offered)} chỗ hợp giờ và đường đi", f"Checked {len(spots)} places, {len(offered)} fit the hours and the route")

    if turn.model.local_qwen:
        yield steps.start("vet", "Kiểm tra các điều cần tránh", "Checking exclusions")
    else:
        yield steps.start("vet", "Gạch những chỗ không đúng ý", "Striking out places that miss the point")
    turn.db.commit()
    try:
        vetted = _vet(turn.model, said, brief, sheets, split=brief.days > 1)
        kept = {spot.id for sheet in sheets for row in sheet.kept for spot in row}
        struck = [spot.name for spot in {spot.id: spot for sheet in sheets for row in sheet.offers for spot in row}.values() if spot.id not in kept]
        names = ", ".join(struck[:3])
        yield steps.end("vet", f"Giữ {len(kept)} chỗ, gạch {len(struck)} chỗ" + (f": {names}" + ("..." if len(struck) > 3 else "") if struck else ""),
                        f"Kept {len(kept)} places, struck out {len(struck)}" + (f": {names}" + ("..." if len(struck) > 3 else "") if struck else ""))
        yield from _second_look(turn, steps, brief, said, sheets, spots, avoid)
    except AssistantError as error:
        logger.warning("vetting failed: %s", error.code)
        vetted = False
        for sheet in sheets:
            sheet.kept = sheet.offers
        sheets = [sheet for sheet in sheets if not sheet.source]
        yield steps.end("vet", "AI không trả lời ở bước này nên các chỗ chưa được duyệt lại theo ý bạn", "The AI did not answer here, so the places were not checked against your request", failed=True)

    yield steps.start("build", "Xếp giờ, tính đường đi và tiền", "Setting the times, the route and the cost")
    by_id = {spot.id: spot for spot in spots}
    places = get_places(turn.db, {spot.id for sheet in sheets for row in sheet.kept for spot in row})
    if only_day is not None:
        built = _settle(trip, brief, sheets[0], weather[only_day], places, by_id, Counter(spot.dish for spot in spots if spot.id in avoid and spot.dish), _share(brief))
        if built is None:
            raise _no_plan(sheets)
        yield steps.end("build", f"Ngày này có {len(built[0].stops)} chặng", f"{len(built[0].stops)} stops for this day")
        yield {"type": "day", "day": built[0], "missing": _missing(sheets[0], built[1])}
        return
    options = (_whole_trip(trip, brief, whole, sheets, weather, places, by_id) or brief != whole and _whole_trip(trip_of(whole), whole, whole, sheets, weather, places, by_id) if brief.days > 1 else _choices(trip, brief, sheets, weather, places, by_id))
    if not options:
        raise _no_plan(sheets)
    settled = turn.draft.stay_place_id if turn.draft and turn.brief and (turn.brief.stay_level, turn.brief.stay_areas) == (whole.stay_level, whole.stay_areas) else None
    if rooms and _give_stay(options[0], whole, rooms, places, weather, settled) is None:
        rooms = []
    vi, en = (f"{brief.days} ngày, {sum(len(day['stops']) for day in options[0]['itinerary']['days'])} chặng",
              f"{brief.days} days, {sum(len(day['stops']) for day in options[0]['itinerary']['days'])} stops") if brief.days > 1 else (
              f"Có {len(options)} lịch để chọn", f"{len(options)} itineraries to choose from" if len(options) > 1 else "1 itinerary")
    yield steps.end("build", vi, en)
    notes = []
    if any(spot.key.startswith("sai-gon-") and spot.trust == "recheck" for spot in spots):
        notes.append({"vi": "Đang dùng danh mục Sài Gòn cục bộ. Giá và giờ mở cửa là thông tin tham khảo, cần kiểm tra trước khi đi.",
                      "en": "Using the local Saigon catalog. Check prices and opening hours before visiting."})
    if brief.asked_days > brief.days:
        notes.append({"vi": f"Mỗi lần mình lên lịch được tối đa 3 ngày, nên đây là {brief.days} ngày đầu.", "en": f"I can plan up to 3 days at a time, so these are the first {brief.days}."})
    if stays.wanted(whole) and not rooms:
        notes.append({"vi": "Mình chưa tìm được chỗ ở vừa ngân sách này, nên tổng tiền chưa gồm tiền phòng." if whole.budget_vnd else "Kho chưa có chỗ ở phù hợp, nên tổng tiền chưa gồm tiền phòng.",
                      "en": "I found no place to stay within this budget, so the total leaves the room out." if whole.budget_vnd else "The catalog has no suitable place to stay yet, so the total leaves the room out."})
    if brief.moved:
        weekday = _WEEKDAYS[brief.date.weekday()]
        notes.append({"vi": f"Giờ bạn nói hôm nay đã qua, nên mình xếp cho {weekday[0]} {brief.date.day}/{brief.date.month}. Muốn đi ngày khác thì bạn nói nhé.",
                      "en": f"That part of today has passed, so this is for {weekday[1]} {brief.date.day}/{brief.date.month}. Tell me if you want another day."})
    if brief.days == 1 and len(options) == 1 and len(sheets) > 1:
        notes.append({"vi": "Kho chưa đủ chỗ hợp để ghép lịch thứ hai khác hẳn, nên mình chỉ đưa một lịch.",
                      "en": "The catalog does not have enough suitable places for a second, different itinerary, so here is one."})
    yield {"type": "options", "options": options, "notes": notes, "vetted": vetted}


def _vet(model: Model, said: list[str], brief: Brief, sheets: list[_Sheet], *, split: bool, again: bool = False) -> bool:
    if model.local_qwen:
        from app.services.assistant import qwen

        checked = qwen.vet(model, said, sheets)
        if brief.budget_vnd:
            # The development catalog has no curated ranking. Give the cost-limited search affordable choices first.
            for sheet in sheets:
                for row in sheet.kept:
                    if row and row[0].key.startswith("sai-gon-"):
                        row.sort(key=lambda spot: spot.price.per_person_vnd)
        return checked
    if not split:
        vetter.vet(model, said, brief, sheets, again=again)
    else:
        with ThreadPoolExecutor(len(sheets)) as pool:  # one request per day, at the same time
            list(pool.map(lambda sheet: vetter.vet(model, said, brief, [sheet], again=again), sheets))
    return True


def _second_look(turn: Turn, steps: _Steps, brief: Brief, said: list[str], sheets: list[_Sheet], spots: list[Spot], avoid: frozenset[int]) -> Iterator[dict]:
    """Search wider, once, for the stops left without any place, or whose places do not fit the rest of the day."""
    again = []
    for sheet in sheets:
        if sheet.source:
            continue
        filled = [i for i, row in enumerate(sheet.kept) if row]
        empty = set(range(len(sheet.kept))) - set(filled)
        plan = sheet.plan.model_copy(update={"slots": [sheet.plan.slots[i] for i in filled]})
        limit = share / brief.travelers if (share := _share(brief)) else None
        if filled and (trial := compose.compose(plan, [sheet.kept[i] for i in filled], brief, sheet.day, used=Counter(), limit=limit, keep=1)):
            empty |= {filled[i] for i in trial[0].dropped}
        if not empty:
            continue
        near = [spot for i, row in enumerate(sheet.kept) if i not in empty for spot in row[:2]]
        clock = compose.slot_clock(sheet.plan)
        offers = [compose.second_look(spots, slot, *clock[i], brief, near, sheet.day, {spot.id for spot in sheet.offers[i]} | avoid) if i in empty else []
                  for i, slot in enumerate(sheet.plan.slots)]
        if any(offers):
            again.append((sheet, _Sheet(plan=sheet.plan, offers=offers, only=empty, day=sheet.day)))
    if not again:
        return
    count = sum(len(wider.asked) for _, wider in again)
    yield steps.start("widen", f"Tìm rộng hơn cho {count} chặng chưa có chỗ hợp", f"Looking further for {count} stops without a good place")
    try:
        _vet(turn.model, said, brief, [wider for _, wider in again], split=brief.days > 1, again=True)
    except AssistantError:  # the first round still stands; the stops are reported as missing
        yield steps.end("widen", "AI không trả lời, các chặng này để trống", "The AI did not answer, so these stops stay empty", failed=True)
        return
    found = 0
    for sheet, wider in again:
        sheet.offers = [[*row, *more] for row, more in zip(sheet.offers, wider.offers)]
        for i, row in enumerate(wider.kept):
            if row:
                sheet.kept[i], found = [*row, *sheet.kept[i]], found + 1
    yield steps.end("widen", f"Tìm được chỗ cho {found} trên {count} chặng", f"Found places for {found} of {count} stops")


def _share(brief: Brief) -> int | None:
    return brief.budget_vnd // brief.days if brief.budget_vnd else None


def _settle(trip: Trip, brief: Brief, sheet: _Sheet, weather: dict | None, places: dict[int, Place], spots: dict[int, Spot], used: Counter,
            budget: int | None) -> tuple[DraftDay, compose.Day] | None:
    """One day that holds against real roads, hours and money, or None."""
    filled = [i for i, row in enumerate(sheet.kept) if row]
    if not filled or sheet.source and len(filled) < len(sheet.kept):
        return None
    plan = sheet.plan.model_copy(update={"slots": [sheet.plan.slots[i] for i in filled]})
    one = trip.model_copy(update={"days": 1, "start_date": sheet.day, "budget": budget})
    limit = budget / brief.travelers if budget else None
    for _ in range(3):
        over = False
        for built in compose.compose(plan, [sheet.kept[i] for i in filled], brief, sheet.day, used=used, limit=limit):
            if sheet.source and built.dropped:
                continue
            draft = _timed(one, DraftDay(stops=[_stop(visit, plan.slots[visit.slot], brief, noted=bool(sheet.source)) for visit in built.visits]), weather, places, spots, sheet.day)
            if draft is None:
                continue
            itinerary = build_itinerary(one, Draft(days=[draft]), places, weather_forecasts=[weather])
            if schedule_problem(itinerary):
                continue
            if any(conflict.kind == "over_budget" for conflict in itinerary.conflicts):
                over = True
                continue
            built.visits = [replace(visit, slot=filled[visit.slot]) for visit in built.visits]
            built.dropped = [filled[i] for i in built.dropped]
            return draft, built
        if not over:
            return None
        limit *= 0.8  # the legs cost more than what was set aside for them
    return None


_DOING = {
    "an_sang": ("Ăn sáng", "Breakfast"), "an_trua": ("Ăn trưa", "Lunch"), "an_toi": ("Ăn tối", "Dinner"), "an_vat": ("Ăn vặt", "Snacks"), "ca_phe": ("Cà phê", "Coffee"),
    "nhau": ("Quán nhậu", "Beer and food"), "bar": ("Bar", "Bar"), "nhac": ("Nghe nhạc, xem diễn", "Live music or a show"), "karaoke": ("Karaoke", "Karaoke"),
    "bao_tang": ("Xem bảo tàng", "Museum"), "trien_lam": ("Xem triển lãm", "Exhibition"), "tam_linh": ("Viếng chùa, nhà thờ, hội quán", "Place of worship"),
    "tham_quan": ("Tham quan", "Sightseeing"), "cong_vien": ("Dạo công viên, bờ sông", "Park or riverside walk"), "cho": ("Đi chợ", "Market"), "mua_sam": ("Mua sắm", "Shopping"),
    "vui_choi": ("Vui chơi", "Fun and games"), "the_thao": ("Thể thao", "Sports"), "rap_phim": ("Xem phim", "Cinema"), "thu_gian": ("Thư giãn", "Relaxing"),
}


def _doing(visit: compose.Visit, slot: Slot, english: bool) -> str:
    """What to do there, from what is known of the place. The model wrote its own line before any place was chosen."""
    doing, asked = _DOING[visit.role][english], compose.asks(slot)
    known = [word for word in visit.spot.keywords if norm(word) not in norm(doing)]
    known.sort(key=lambda word: not any(says(norm(word), words) for words in asked))
    return doing + (f": {', '.join(known[:3])}" if known else "")


def _stop(visit: compose.Visit, slot: Slot, brief: Brief, *, noted: bool) -> DraftStop:
    """`noted`: the line was written by hand for this very place."""
    english = brief.language == "en"
    codes = [f"ai:{brief.companions}", *brief.wants, *brief.interests, *([f"la:{brief.identity}"] if brief.identity else [])]
    parts = [slot.what.rstrip(". ") if noted else _doing(visit, slot, english)] + [(reason.en if english else reason.vi) for reason in label_reasons(codes, visit.spot.labels)[:1]]
    if brief.vegetarian and visit.role in MEALS:
        parts.append("Check with the place before ordering" if english else DIET_NOTE.rstrip("."))
    return DraftStop(place_id=visit.spot.id, start_time=_hour(visit.arrive), duration_min=visit.leave - visit.arrive, reason=". ".join(part for part in parts if part) + ".")


def _timed(trip: Trip, day: DraftDay, weather: dict | None, places: dict[int, Place], spots: dict[int, Spot], date: dt.date) -> DraftDay | None:
    """Move later stops back where the real road takes longer than the estimate, as long as their hours allow it."""
    for i in push_back(day.stops, build_itinerary(trip, Draft(days=[day]), places, weather_forecasts=[weather]).days[0]):
        begin = _minutes(day.stops[i].start_time)
        if not any(opens <= begin and begin + day.stops[i].duration_min <= closes for opens, closes in spots[day.stops[i].place_id].hours[date][0]):
            return None
    return day


def _minutes(clock: str) -> int:
    return int(clock[:2]) * 60 + int(clock[3:])


def _missing(sheet: _Sheet, built: compose.Day) -> list[str]:
    """What the visitor wanted and this itinerary does not have, in their own words."""
    filled = {visit.slot for visit in built.visits}
    return [compose.wanted(slot) for i, slot in enumerate(sheet.plan.slots) if i not in filled and compose.wanted(slot)]


def _checks(brief: Brief, visits: list[compose.Visit], slots: list[Slot]) -> list[dict]:
    """The request point by point, met or not. No percentage: a visitor can check each line."""
    labels = [visit.spot.labels for visit in visits]
    rows = []
    for code in dict.fromkeys([f"ai:{brief.companions}", *brief.interests, *brief.wants]):
        rows.append((LABELS[code]["vi"], LABELS[code]["en"], any(code in label for label in labels)))
    for code in brief.avoid:
        rows.append((f"Tránh {LABELS[code]['vi'].lower()}", f"Avoid: {LABELS[code]['en'].lower()}", not any(code in label for label in labels)))
    if brief.vegetarian:
        meals = [visit.spot.labels for visit in visits if visit.role in MEALS]
        rows.append(("Ăn chay", "Vegetarian", bool(meals) and all("an:chay" in label for label in meals)))
    for words in dict.fromkeys(compose.wanted(slot) for slot in slots if slot.dish or slot.find):
        rows.append((words, words, any(says(visit.spot.text, words) for visit in visits)))
    return [{"vi": vi, "en": en, "ok": ok} for vi, en, ok in rows]


def _option(key: str, brief: Brief, days: list[tuple[_Sheet, DraftDay, compose.Day]], weather: list[dict | None], places: dict[int, Place], spots: dict[int, Spot]) -> dict:
    plans = [sheet.plan for sheet, _, _ in days]
    own = brief.model_copy(update={"plans": plans})
    itinerary = build_itinerary(trip_of(own), Draft(days=[draft for _, draft, _ in days], summary=plans[0].idea), places, weather_forecasts=weather)
    visits = [visit for _, _, built in days for visit in built.visits]
    source = days[0][0].source
    return {
        "id": key, "title": " / ".join(plan.title for plan in plans), "idea": plans[0].idea, "days": [{"title": plan.title, "idea": plan.idea} for plan in plans],
        "source": "curated" if source else "assistant", "brief": own.model_dump(mode="json"), "missing": [text for sheet, _, built in days for text in _missing(sheet, built)],
        "checks": _checks(brief, visits, [slot for plan in plans for slot in plan.slots]), **{name: value for name, value in present(itinerary, places, spots).items() if name != "type"},
    }


def _choices(trip: Trip, brief: Brief, sheets: list[_Sheet], weather: list, places: dict[int, Place], spots: dict[int, Spot]) -> list[dict]:
    """Two itineraries for one day, a hand-written one first when every stop of it was kept."""
    used: Counter = Counter()
    options = []
    for sheet in sorted(sheets, key=lambda sheet: sheet.source is None):
        if len(options) == 2:
            break
        if (settled := _settle(trip, brief, sheet, weather[0], places, spots, used, brief.budget_vnd)) is None:
            continue
        ids = {visit.spot.id for visit in settled[1].visits}
        if ids <= set(used):  # the same places again are not a choice
            continue
        used.update(ids)
        options.append(_option("AB"[len(options)], brief, [(sheet, *settled)], weather, places, spots))
    return options


def _whole_trip(trip: Trip, brief: Brief, whole: Brief, sheets: list[_Sheet], weather: list, places: dict[int, Place], spots: dict[int, Spot]) -> list[dict]:
    used: Counter = Counter()
    days = []
    for sheet, row in zip(sheets, weather):
        settled = _settle(trip, brief, sheet, row, places, spots, used, _share(brief))
        if settled is None:
            return []
        used.update(visit.spot.id for visit in settled[1].visits)
        used.update(visit.spot.dish for visit in settled[1].visits if visit.spot.dish)
        days.append((sheet, *settled))
    return [_option("A", whole, days, weather, places, spots)]


def _give_stay(option: dict, brief: Brief, rooms: list[Place], places: dict[int, Place], weather: list, settled: int | None) -> Place | None:
    """Put the best stay into a finished trip, with two to swap to. The one they already had stays while it still fits."""
    itinerary = Itinerary.model_validate(option["itinerary"])
    trip, draft = trip_of(Brief.model_validate(option["brief"])), to_draft(itinerary)
    chosen = stays.choose(trip, brief, draft, places, rooms, first=[settled] if settled else [], weather=weather)
    if not chosen:
        return None
    new, _ = _with_stay(trip, draft, places, chosen, weather)
    if budget_problem(new.total_cost, trip.budget):  # the road answered differently the second time
        return None
    event = present(new, {**places, chosen[0].id: chosen[0]}, {})
    option["places"] |= {key: place for key, place in event["places"].items() if key not in option["places"]}
    option |= {"itinerary": event["itinerary"], "stays": _shown(chosen)}
    return chosen[0]


def _with_stay(trip: Trip, draft: Draft, places: dict[int, Place], chosen: list[Place], weather: list | None) -> tuple[Itinerary, dict[int, Place]]:
    places = {**places, **{room.id: room for room in chosen[:1]}}
    return build_itinerary(trip, draft.model_copy(update={"stay_place_id": chosen[0].id if chosen else None}), places, weather_forecasts=weather), places


def _shown(rooms: list[Place]) -> list[dict]:
    return [{**room, **stays.vouched(room)} for room in map(place_brief, rooms)]


def _no_plan(sheets: list[_Sheet]) -> AssistantError:
    empty = [(slot, bool(sheet.offers[i])) for sheet in sheets if not sheet.source for i, slot in enumerate(sheet.plan.slots) if i >= len(sheet.kept) or not sheet.kept[i]]
    struck = any(offered for _, offered in empty)  # there were places, and none of them was what the visitor meant
    lacking = list(dict.fromkeys(words for slot, offered in empty if offered == struck and (words := compose.wanted(slot))))[:3]
    names = ", ".join(lacking)
    if struck:
        return AssistantError("no_plan", f"Mình có tìm được chỗ{f' cho: {names}' if names else ''}, nhưng không chỗ nào đúng ý bạn nên chưa ghép được lịch. Bạn thử nói rõ khu muốn đi hoặc đổi khu khác nhé.",
                              f"I found places{f' for: {names}' if names else ''}, but none matched your request, so I could not put an itinerary together. Try naming an area, or a different one.")
    if lacking:
        return AssistantError("no_plan", f"Kho địa điểm chưa có chỗ hợp cho: {names}. Bạn thử đổi giờ, đổi khu hoặc bỏ bớt điều kiện này nhé.",
                              f"The catalog has nothing suitable for: {names}. Try another time or area, or drop that condition.")
    return AssistantError("no_plan", "Chưa ghép được lịch vừa giờ, vừa đường, vừa tiền. Bạn thử nới giờ về hoặc ngân sách nhé.",
                          "No itinerary fits the hours, the route and the budget together. Try a later end or a larger budget.")


# Turns


def message(turn: Turn) -> Iterator[dict]:
    steps = _Steps()
    if turn.draft is None:
        yield from _read(turn, steps, turn.message)
    else:
        yield from _follow_up(turn, steps)


def replan(turn: Turn) -> Iterator[dict]:
    """The visitor agreed to change the whole trip."""
    if turn.model.local_qwen and turn.brief:
        from app.services.assistant.qwen import numeric_edit

        if changes := numeric_edit(turn.brief, turn.message, turn.now):
            yield from edit(turn, changes)
            return
    yield from _read(turn, _Steps(), turn.message, plan_only=True)


def edit(turn: Turn, edits: Edits) -> Iterator[dict]:
    """A fact corrected on screen: the brief is known, so the message is not read again."""
    try:
        brief = edited(turn.brief, edits, turn.now.date())
    except ValueError as error:
        text = error.errors()[0]["msg"] if hasattr(error, "errors") else str(error)
        raise AssistantError("bad_fact", text.removeprefix("Value error, "), "That value does not work. Please check the date and the times.") from None
    turn.planning()
    yield _understood(brief)
    yield from _plan(turn, _Steps(), brief, turn.history)


def redo_day(turn: Turn, number: int) -> Iterator[dict]:
    brief, draft = turn.brief, turn.draft
    if brief is None or draft is None or number >= len(draft.days) or len(brief.plans) != len(draft.days):
        raise AssistantError("no_day", "Không tìm thấy ngày này trong lịch.", "That day is not in the itinerary.")
    if any(stop.pinned for stop in draft.days[number].stops):
        raise AssistantError("pinned", "Ngày này có chỗ bạn đã ghim. Bỏ ghim rồi đổi lại nhé.", "This day holds a stop you pinned. Unpin it first.")
    turn.planning()
    trip = turn.trip or trip_of(brief)
    itinerary, _ = rebuild(turn.db, trip, draft)
    if brief.budget_vnd:  # what the other days leave
        day, room = itinerary.days[number], itinerary.stay_place_id
        way = sum(leg.cost for leg in day.legs if room is not None and room in (leg.from_place_id, leg.to_place_id))
        spent = itinerary.total_cost - sum(stop.est_cost for stop in day.stops) - sum(leg.cost for leg in day.legs)
        # The new day counts its own parking again, and its way from and to the hotel may turn out longer than the old one.
        fixed = itinerary.cost_breakdown["di_chuyen"] - sum(leg.cost for other in itinerary.days for leg in other.legs)
        spent += 2 * way - fixed // len(itinerary.days)
        brief = brief.model_copy(update={"budget_vnd": max(1, brief.budget_vnd - spent) * brief.days})
    avoid = frozenset(stop.place_id for day in draft.days for stop in day.stops)
    for event in _plan(turn, _Steps(), brief, turn.history, avoid=avoid, only_day=number):
        if event["type"] != "day":
            yield event
            continue
        changed = draft.model_copy(update={"days": [event["day"] if i == number else day for i, day in enumerate(draft.days)]})
        new, places = rebuild(turn.db, trip, changed)
        if budget_problem(new.total_cost, trip.budget):
            raise AssistantError("no_plan", "Ngày mới làm cả chuyến vượt ngân sách nên mình giữ lịch cũ. Bạn thử khách sạn rẻ hơn hoặc nới ngân sách nhé.",
                                 "The new day would take the trip over its budget, so I kept the old one. Try a cheaper place to stay or a larger budget.")
        spots = {spot.id: spot for spot in load(turn.db, turn.brief.dates)}
        yield {**present(new, places, spots), "changed": [(number, i) for i in range(len(new.days[number].stops))], "missing": event["missing"]}


def change_stay(turn: Turn, to: int | str) -> Iterator[dict]:
    """Another place to stay, or none. The days keep their stops, and no model is asked."""
    brief, draft = turn.brief, turn.draft
    if brief is None or draft is None or len(draft.days) < 2:
        raise AssistantError("no_stay", "Lịch này đi về trong ngày nên không cần chỗ ở.", "This itinerary has no night in it, so it needs no place to stay.")
    brief = brief.model_copy(update={"stay": "have" if to == "none" else "need", "said": list(dict.fromkeys([*brief.said, "stay"]))})
    steps = _Steps()
    yield steps.start("stay", "Tính lại đường đi và tiền phòng", "Working out the way and the room cost again")
    trip = (turn.trip or trip_of(brief)).model_copy(update={"brief": brief.model_dump(mode="json")})
    before = draft.stay_place_id
    old, places = rebuild(turn.db, trip, draft.model_copy(update={"stay_place_id": None}))
    weather = [day.weather_forecast for day in old.days]
    chosen: list[Place] = []
    if to != "none":
        rooms = stays.load(turn.db)
        first, skip = ([], [before]) if to == "other" else ([to, before], [])
        chosen = stays.choose(trip, brief, draft, places, rooms, first=first, skip=skip, weather=weather)
        if to != "other" and (not chosen or chosen[0].id != to):
            raise _stay_too_dear()
        if not chosen:
            raise AssistantError("no_stay", "Mình chưa tìm được chỗ ở khác vừa ngân sách này.", "I found no other place to stay within this budget.")
    new, places = _with_stay(trip, draft, places, chosen, weather)
    en = turn.language == "en"
    new.summary = (f"You now stay at {chosen[0].name}." if en else f"Đã đổi chỗ ở sang {chosen[0].name}.") if chosen else ("Your stay is left out of the itinerary." if en else "Đã bỏ chỗ ở khỏi lịch.")
    spots = {spot.id: spot for spot in load(turn.db, brief.dates)}
    yield steps.end("stay", new.summary, new.summary)
    yield {**present(new, places, spots), "stays": _shown(chosen), "brief": brief.model_dump(mode="json"), "changed": []}


def _stay_too_dear() -> AssistantError:
    return AssistantError("no_stay", "Chỗ ở này chưa rõ giá hoặc không vừa ngân sách của chuyến nên mình giữ lịch cũ. Bạn chọn chỗ khác hoặc tăng ngân sách nhé.",
                          "That place to stay has no known price or does not fit the budget of this trip, so I kept the itinerary. Pick another one or raise the budget.")


def _stay_changed(turn: Turn, trip: Trip, itinerary: dict, places: dict[int, Place], now: int | None) -> dict:
    """What goes along with a stay changed in words: the brief that asks for it, and the ones to swap to."""
    brief = turn.brief.model_copy(update={"stay": "need" if now else "have", "said": list(dict.fromkeys([*turn.brief.said, "stay"]))})
    draft = to_draft(Itinerary.model_validate(itinerary))
    places = {**places, **get_places(turn.db, {stop.place_id for day in draft.days for stop in day.stops})}
    rooms = stays.choose(trip, brief, draft, places, stays.load(turn.db), first=[place_id for place_id in (now, turn.draft.stay_place_id) if place_id]) if now else []
    if now and (not rooms or rooms[0].id != now):
        raise _stay_too_dear()
    return {"brief": brief.model_dump(mode="json"), "stays": _shown(rooms)}


def _follow_up(turn: Turn, steps: _Steps) -> Iterator[dict]:
    """A question about the itinerary on screen, or a change in words that touches only the stops it names."""
    yield steps.start("read", "Đọc tin nhắn cùng lịch đang mở", "Reading your message next to the open itinerary")
    if turn.model.local_qwen and turn.brief:
        from app.services.assistant.qwen import confirm_change

        if turn.pending and fold(turn.message).strip(" .!") in {"ok", "oke", "dong y", "xac nhan", "yes", "confirm"}:
            yield steps.end("read", "Đã xác nhận", "Confirmed")
            yield from replan(replace(turn, message=str(turn.pending["message"])))
            return
        if change := confirm_change(turn.brief, turn.message, turn.now):
            yield steps.end("read", "Cần xác nhận thay đổi", "Confirm your changes")
            yield change
            return
    trip = turn.trip or trip_of(turn.brief)
    itinerary, places = rebuild(turn.db, trip, turn.draft)
    itinerary.summary = turn.draft.summary
    weather = [day.weather_forecast for day in itinerary.days]
    turn.db.commit()
    reading, searches = True, 0
    try:
        for event in followup(turn.db, turn.model, turn.model.name, trip, itinerary, places, turn.message, [day.rain_chance for day in itinerary.days], None,
                              lambda texts: None, turn.pending, weather):
            if reading:
                reading = False
                yield steps.end("read", "Đã hiểu", "Understood")
            if event["type"] == "tool_call":
                searches += 1
                yield steps.start(f"search{searches}", f"Tìm: {event['query']}", f"Searching: {event['query']}")
                yield steps.end(f"search{searches}", f"{len(event['places'])} chỗ", f"{len(event['places'])} places")
            elif event["type"] == "replan_confirmed":
                turn.message = str(turn.pending["message"])
                yield from _read(turn, steps, turn.message, plan_only=True)
                return
            elif event["type"] == "itinerary":
                spots = {spot.id: spot for spot in load(turn.db, [day.date for day in itinerary.days if day.date] or [turn.now.date()])}
                _vouch(event["places"], spots)
                if (now := event["itinerary"]["stay_place_id"]) != turn.draft.stay_place_id and turn.brief:
                    event |= _stay_changed(turn, trip, event["itinerary"], places, now)
                yield event
            elif event["type"] == "error":
                raise AssistantError("edit_failed", event["message"], "I could not make that change. Please say which stop and what to change.")
            else:
                yield event
    except openai.RateLimitError as error:
        raise ai_busy() from error
    except openai.OpenAIError as error:
        raise ai_down() from error


def failure(error: Exception) -> dict:
    if isinstance(error, AssistantError):
        return {"type": "error", "code": error.code, "vi": error.vi, "en": error.en}
    if isinstance(error, InvalidDraft):
        return {"type": "error", "code": "invalid", "vi": str(error), "en": "That change does not fit the itinerary."}
    logger.exception("assistant turn failed", exc_info=error)
    return {"type": "error", "code": "unexpected", "vi": "Có lỗi ngoài dự tính. Bạn gửi lại giúp mình nhé.", "en": "Something went wrong. Please send that again."}
