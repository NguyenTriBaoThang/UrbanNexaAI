"""Fill a day's skeleton with real places: hours, travel, money and the clock are settled here, never by the model."""

from __future__ import annotations

import datetime as dt
import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from app.db.spatial import geodesic_distance_meters
from app.services.assistant.brief import MEALS, Brief, Plan, Slot, length, named_areas
from app.services.assistant.pool import Spot, dishes_in, norm, says

CENTRAL = ["q1", "q3", "phunhuan", "binhthanh", "cholon", "q7", "thaodien", "tanbinh"]
FAR = {"cuchi", "cangio", "namsg", "thuduc", "q12", "binhtan"}
NIGHT = {"bar", "nhau", "karaoke", "nhac"}
WALK_KM = 1.5
SHORTLIST = 11
# When a visit of each kind may begin (minutes). Meals decide the shape of the day; the place's own hours are checked as well.
BEGIN = {
    "an_sang": (360, 630), "an_trua": (645, 840), "an_toi": (1050, 1560), "an_vat": (540, 1410), "ca_phe": (420, 1350), "bar": (1080, 1600),
    "nhau": (1020, 1600), "nhac": (1110, 1560), "karaoke": (780, 1560), "tam_linh": (390, 1080), "cho": (330, 1320), "cong_vien": (330, 1290),
    "bao_tang": (450, 960), "trien_lam": (540, 1080), "rap_phim": (540, 1410), "mua_sam": (540, 1260),
}
# How long a visit can reasonably stretch while waiting for the next one.
STRETCH = {"ca_phe": 90, "tham_quan": 90, "bao_tang": 120, "trien_lam": 100, "mua_sam": 120, "vui_choi": 120, "cong_vien": 90, "cho": 75,
           "thu_gian": 120, "the_thao": 120, "an_trua": 75, "tam_linh": 60, "an_vat": 50}
_SPEED = {"di_bo": (4.5, 0), "xe_may": (17, 4), "o_to": (16, 6), "grab": (16, 6)}  # km/h in traffic, minutes to park or wait
_LEVEL = {"binh_dan": 0, "vua": 1, "thoai_mai": 2}
_QUICK_DISHES = {"cơm tấm", "phở", "bún", "mì", "hủ tiếu", "cháo", "bánh canh"}


@dataclass
class Visit:
    spot: Spot
    role: str
    arrive: int
    leave: int
    km: float
    travel: int
    slot: int


@dataclass
class Day:
    visits: list[Visit]
    score: float
    dropped: list[int] = field(default_factory=list)  # slots left out because nothing could follow them

    @property
    def cost(self) -> int:
        return sum(visit.spot.price.per_person_vnd or 0 for visit in self.visits)


def is_main(spot: Spot, role: str) -> bool:
    """Whether the place is really that kind of place, not one that merely also does it (a mansion with a coffee bar)."""
    main = spot.main
    if role in MEALS:
        return main.startswith("an_") or main == "nhau"
    if role in ("an_vat", "nhac", "karaoke"):
        return role in spot.roles
    if role == "tham_quan":
        return role in spot.roles and main in ("tham_quan", "bao_tang", "tam_linh", "cho", "cong_vien")
    return main == role


def slot_clock(plan: Plan) -> list[tuple[int, int]]:
    """When each slot would run with a quarter of an hour between them, waiting for a meal that has not begun yet."""
    at, out = plan.start, []
    for i, slot in enumerate(plan.slots):
        ready = at + (15 if i else 0)
        starts = [max(ready, BEGIN.get(role, (0, 1700))[0]) for role in slot.roles if ready <= BEGIN.get(role, (0, 1700))[1]]
        begin = min(starts, default=ready)
        out.append((begin, begin + slot.minutes))
        at = begin + slot.minutes
    return out


def stretched(plan: Plan) -> Plan:
    """Spread the wait before a meal over the visits ahead of it."""
    slots = [slot.model_copy() for slot in plan.slots]
    plan = plan.model_copy(update={"slots": slots})
    for _ in range(12):
        clock = slot_clock(plan)
        gap, i = next(((clock[i][0] - clock[i - 1][1] - 15, i) for i in range(1, len(clock)) if clock[i][0] - clock[i - 1][1] > 35), (0, 0))
        if not gap:
            break
        left = gap
        for slot in reversed(slots[:i]):
            more = min(left, max(0, STRETCH.get(slot.roles[0], 0) - slot.minutes))
            slot.minutes += more
            left -= more
        if left == gap:
            break
    return plan


def travel(a: Spot, b: Spot, mode: str) -> tuple[float, int, bool]:
    """(km, minutes, on foot) estimated from the straight line. The saved itinerary asks the road network."""
    km = geodesic_distance_meters(a.lat, a.lon, b.lat, b.lon) / 1000 * 1.35
    walk = mode == "di_bo" or km <= 0.45
    speed, extra = _SPEED["di_bo" if walk else mode]
    fast = 0.0 if walk else max(0.0, km - 8)  # the far part is on main roads
    return round(km, 1), max(2, math.ceil((km - fast) / speed * 60 + fast / 32 * 60 + extra)), walk


def _stay(spot: Spot, role: str, minutes: int) -> int:
    if role in MEALS and spot.dish in _QUICK_DISHES:
        return min(minutes, 45)
    return min(minutes, 30) if role in MEALS and spot.dish == "bánh mì" else minutes


def arrival(spot: Spot, role: str, ready: int, minutes: int, day: dt.date, *, first: bool = False) -> int | None:
    """The first time the visit fits the place's hours, waiting a little if it must. None when it never does.

    Before the first stop nobody waits: the day just starts later. Waiting for mealtime is free time, not a fault.
    No visit may begin after midnight."""
    low, high = BEGIN.get(role, (0, 1700))
    patience, since = (180, ready) if first else (45, max(ready, low) if role in MEALS else ready)
    windows, _ = spot.hours[day]
    for opens, closes in sorted(windows):
        begin = math.ceil(max(ready, low, opens) / 5) * 5
        if begin <= min(high, 1435) and begin - since <= patience + 5 and begin + minutes <= closes:
            return begin
    return None


def banned(spot: Spot, brief: Brief) -> bool:
    roles, who = set(spot.roles), brief.companions
    if spot.main in brief.avoid_roles or spot.area in FAR and spot.area not in brief.areas:
        return True
    if who == "gia_dinh" and spot.main in NIGHT or who == "nguoi_lon" and {"bar", "karaoke", "nhau"} & {spot.main}:
        return True
    if "la:lan_dau" in brief.avoid and (spot.landmark or spot.labels.get("la:lan_dau") == "ke"):
        return True
    if brief.vegetarian and roles & MEALS and spot.main not in ("cho", "mua_sam") and spot.main.startswith("an_") and "an:chay" not in spot.labels:
        return True
    if brief.budget_vnd and (spot.price.per_person_vnd or 0) >= brief.budget_vnd // brief.days / brief.travelers:
        return True  # it alone takes one person's share of the day, so no itinerary could hold it
    return "troi:mua" in brief.wants and spot.outdoor


def score(spot: Spot, role: str, brief: Brief, used: Counter, day: dt.date) -> float:
    labels = spot.labels
    value = 1.4 * math.log1p(spot.people) + (1.5 if spot.hours[day][1] else 0.0) - 1.7 * used[spot.id]
    for code in [*brief.wants, *brief.interests, *([f"la:{brief.identity}"] if brief.identity else [])]:
        value += {"ke": 2.2, "suy": 1.3}.get(labels.get(code), 0.0)
    value += 0.9 if f"ai:{brief.companions}" in labels else 0.0
    if brief.identity != "o_lau" and role not in MEALS and role != "an_vat":  # the sights a city is known for need nobody's story
        value += 2.5 if "la:lan_dau" in labels else 0.0
    value -= 2.5 * sum(code in labels for code in brief.avoid)
    value -= 0.4 if spot.main != role else 0.0
    if brief.price_level and (role in MEALS or role in ("an_vat", "bar", "nhau")):
        mine = [_LEVEL[code[5:]] for code in labels if code[5:] in _LEVEL and code.startswith("tien:")]
        value -= 1.5 * abs(sum(mine) / len(mine) - _LEVEL[brief.price_level]) if mine else 0.0
    return value


def _role(spot: Spot, slot: Slot) -> str | None:
    """The part the place plays in the slot: its main kind first, then a meal it also serves."""
    return next((role for role in slot.roles if role in spot.roles and is_main(spot, role)), None)


def build(
    options: list[list[tuple[Spot, str, float]]], plan: Plan, brief: Brief, day: dt.date, *, leg_km: float, area: str | None = None,
    used: Counter = Counter(), blocked: frozenset[int] = frozenset(), width: int = 14, limit: int | None = None, keep: int = 1,
) -> list[Day]:
    """Beam search over the slots. `options` holds for each slot the places allowed there, the role they play and a bonus."""
    beams: list[tuple[float, tuple[Visit, ...], int, int]] = [(0.0, (), plan.start, 0)]
    for i, slot in enumerate(plan.slots):
        grown = []
        for total, visits, at, spent in beams:
            taken = {visit.spot.id for visit in visits}
            eaten = {visit.spot.dish for visit in visits if visit.role in MEALS or visit.role == "an_vat"} - {""}
            for spot, role, bonus in options[i]:
                if spot.id in taken or spot.id in blocked or not visits and area and spot.area != area:
                    continue
                if (role in MEALS or role == "an_vat") and spot.dish in eaten and not ((slot.dish or slot.find) and meets(spot, slot)):  # twice a day only for the visitor who named it
                    continue
                cost = spent + (spot.price.per_person_vnd or 0)
                if limit is not None and cost >= limit:
                    continue
                km, minutes, walk = travel(visits[-1].spot, spot, brief.transport) if visits else (0.0, 0, False)
                if km > (WALK_KM if walk else leg_km):
                    continue
                stay = _stay(spot, role, slot.minutes)
                begin = arrival(spot, role, at + minutes, stay, day, first=not visits)
                if begin is None or brief.end is not None and begin + stay > brief.end:
                    continue
                if role == "an_toi" and begin >= 1245 and "tien:thoai_mai" in spot.labels:  # no fine dining that late
                    continue
                value = total + score(spot, role, brief, used, day) + bonus - 0.09 * minutes - 0.03 * max(0, begin - at - minutes)
                if spot.outdoor and 630 <= begin < 900:  # midday sun
                    value -= 2.5
                grown.append((value, (*visits, Visit(spot, role, begin, begin + stay, km, minutes, i)), begin + stay, cost))
        grown.sort(key=lambda beam: -beam[0])
        beams, tails = [], Counter()
        for beam in grown:  # do not let one last place fill the beam
            tail = beam[1][-1].spot.id
            if tails[tail] < 3:
                tails[tail] += 1
                beams.append(beam)
            if len(beams) >= width:
                break
        if not beams:
            return []
    return [Day(list(visits), total) for total, visits, _, _ in beams[:keep]]


def _leg(brief: Brief) -> float:
    return 5.0 if brief.transport in ("o_to", "grab") else 4.0


def _phrases(text: str) -> set[str]:
    words = re.findall(r"[^\W\d_]+", norm(text))
    return {" ".join(words[i:i + n]) for n in (2, 3) for i in range(len(words) - n + 1)}


def _named(slot: Slot, spots: Iterable[Spot]) -> list[Spot]:
    """Places whose name or known dishes and activities hold the words of the slot. Words that fit dozens say nothing."""
    out: dict[int, Spot] = {}
    dishes = {slot.dish, *dishes_in(slot.what)} - {""}
    for words in {*slot.find, *dishes, *_phrases(slot.what)}:
        hits = [spot for spot in spots if says(spot.text, words)]
        if words in dishes or len(hits) <= 25:
            out.update((spot.id, spot) for spot in hits)
    return list(out.values())


def asks(slot: Slot) -> list[str]:
    """What the place must have: the words of the visitor, else the dishes the model wrote into the stop."""
    return [*slot.find, *([slot.dish] if slot.dish else [])] or dishes_in(slot.what)


def serves(spot: Spot, slot: Slot) -> bool:
    """Whether the slot names something and the place has it."""
    return any(says(spot.text, words) for words in asks(slot))


def meets(spot: Spot, slot: Slot) -> bool:
    """Whether the place really has what the slot names."""
    words = [*slot.find, *([slot.dish] if slot.dish else [])]
    return not words or any(says(spot.text, word) for word in words)


def _open(spot: Spot, begin: int, end: int, day: dt.date) -> bool:
    """Open at some point of the slot, long enough for most of it."""
    return any(min(end, closes) - max(begin, opens) >= (end - begin) * 0.7 for opens, closes in spot.hours[day][0])


def _suits(spot: Spot, role: str, i: int, begin: int, end: int, day: dt.date) -> bool:
    if i:
        return _open(spot, begin, end, day)
    at = arrival(spot, role, begin, end - begin, day, first=True)  # the day may start up to an hour later for its first stop
    return at is not None and at - begin <= 60


def shortlist(pool: list[Spot], plan: Plan, brief: Brief, day: dt.date, avoid: frozenset[int] = frozenset(), seen: Counter = Counter()) -> list[list[Spot]]:
    """About a dozen places per slot that suit the hour, the route and the brief, for the model to judge.

    `avoid` is never offered; `seen` counts how often other days of the trip were already offered a place."""
    titled = [area for area in named_areas(f"{plan.title}. {plan.idea}")[0] if area not in FAR]  # a day called "Chợ Lớn" starts there
    clock, areas = slot_clock(plan), brief.areas or titled or CENTRAL
    allowed = [spot for spot in pool if spot.id not in avoid and not banned(spot, brief) and (not brief.areas or spot.area in brief.areas)]
    chosen: list[dict[int, Spot]] = [{} for _ in plan.slots]
    strict, loose = [], []
    for i, slot in enumerate(plan.slots):
        fits = [(spot, role, 0.0) for spot in allowed if (role := _role(spot, slot)) and _suits(spot, role, i, *clock[i], day)]
        ranked = lambda spots: sorted(spots, key=lambda spot: -score(spot, spot.main, brief, Counter(), day))  # noqa: E731
        named = [spot for spot in _named(slot, allowed) if _suits(spot, _role(spot, slot) or slot.roles[0], i, *clock[i], day)]
        chosen[i].update((spot.id, spot) for spot in ranked(named)[:10 if slot.dish or slot.find else 7 if asks(slot) else 4])
        loose.append(fits)
        strict.append([option for option in fits if any(code in option[0].labels for code in slot.must)] or fits if slot.must else fits)
    used = Counter(seen)
    for turn in range(8):
        found = []
        for area in areas:
            for built in build(loose if turn % 2 else strict, plan, brief, day, leg_km=_leg(brief), area=area, used=used):
                found.append((built.score, area))
                for visit in built.visits:
                    alike = sum(spot.dish == visit.spot.dish != "" for spot in chosen[visit.slot].values())
                    if len(chosen[visit.slot]) < SHORTLIST and (alike < 3 or serves(visit.spot, plan.slots[visit.slot])):  # leave room for other dishes
                        chosen[visit.slot].setdefault(visit.spot.id, visit.spot)
                    used[visit.spot.id] += 1
        if not turn and len(found) > 3:
            areas = [area for _, area in sorted(found, reverse=True)[:3]]
        if all(len(spots) >= SHORTLIST for spots in chosen):
            break
    for i, slot in enumerate(plan.slots):  # no route could be built through this slot: offer what suits it on its own
        if len(chosen[i]) < 5:
            rest = sorted(loose[i], key=lambda option: -score(option[0], option[1], brief, Counter(), day))
            chosen[i].update((spot.id, spot) for spot, _, _ in rest[:7])
    return [list(spots.values()) for spots in chosen]


def second_look(pool: list[Spot], slot: Slot, begin: int, end: int, brief: Brief, near: list[Spot], day: dt.date, seen: set[int]) -> list[Spot]:
    """The slot came back empty: look wider, nearest to the rest of the day first."""
    lat, lon = (sum(getattr(spot, axis) for spot in near) / len(near) for axis in ("lat", "lon")) if near else (10.7769, 106.7009)
    far = lambda spot: geodesic_distance_meters(lat, lon, spot.lat, spot.lon) / 1000  # noqa: E731
    named = {spot.id for spot in _named(slot, pool)}
    fits = [spot for spot in pool if spot.id not in seen and not banned(spot, brief) and (spot.id in named or _role(spot, slot))
            and _open(spot, begin, end, day) and far(spot) <= 9]
    return sorted(fits, key=lambda spot: (spot.id not in named, round(far(spot) / 2), -score(spot, spot.main, brief, Counter(), day)))[:9]


def compose(
    plan: Plan, kept: list[list[Spot]], brief: Brief, day: dt.date, *, used: Counter, limit: int | None = None, keep: int = 3
) -> list[Day]:
    """Days made only of places the model kept, best first. `kept` follows the slots, best match first, and none is empty."""
    options = []
    for slot, spots in zip(plan.slots, kept, strict=True):
        row = []
        for rank, spot in enumerate(spots):
            meal = next((role for role in slot.roles if role in MEALS and set(spot.roles) & (MEALS | {"nhau"})), None)
            role = _role(spot, slot) or next((role for role in slot.roles if role in spot.roles), None) or meal or slot.roles[0]
            row.append((spot, role, (3.0 - rank if rank < 3 else 0.0) + (4.0 if serves(spot, slot) else 0.0)))
        options.append(row)
    # A stop that names a dish goes to a place that has it; the others leave alone the dishes named here or eaten on another day.
    # Where no route allows that, one stop gives way before all do, what the visitor named last.
    dishes = {words for slot in plan.slots for words in asks(slot)} | set(used)
    named = [[option for option in row if serves(option[0], slot)] or [option for option in row if option[0].dish not in dishes] or row
             for slot, row in zip(plan.slots, options, strict=True)]
    gives = sorted((i for i, row in enumerate(named) if len(row) < len(options[i])), key=lambda i: bool(plan.slots[i].dish or plan.slots[i].find))
    choices = [named, *([*named[:i], options[i], *named[i + 1:]] for i in gives), *([options] if len(gives) > 1 else [])]
    everything = list(range(len(plan.slots)))
    fresh = frozenset(spot_id for spot_id, count in used.items() if count)
    only = frozenset(spot.id for spots in kept if fresh >= {spot.id for spot in spots} for spot in spots)  # a stop with nothing else to offer

    def attempt(chosen: list[int], leg_km: float, blocked: frozenset[int], options: list = options) -> list[Day]:
        part = plan.model_copy(update={"slots": [plan.slots[i] for i in chosen]})
        days = build([options[i] for i in chosen], part, brief, day, leg_km=leg_km, blocked=blocked, width=60, limit=limit, keep=keep)
        for built in days:
            built.visits = [replace(visit, slot=chosen[visit.slot]) for visit in built.visits]  # the days share their visits
        return days

    for blocked in dict.fromkeys([fresh, fresh - only, frozenset()]):  # the other itinerary's places only where stuck
        for leg_km in (_leg(brief), 6.5, 9.0):
            for rows in choices:
                if days := attempt(everything, leg_km, blocked, rows):
                    return days
    # Leave one stop out, never a main meal or something the visitor named.
    best: list[Day] = []
    for i in everything if len(everything) > 2 else []:
        slot = plan.slots[i]
        if set(slot.roles) & MEALS or slot.dish or slot.find:
            continue
        days = attempt([n for n in everything if n != i], 9.0, frozenset())
        if days and (not best or days[0].score > best[0].score):
            best = days
            for built in best:
                built.dropped = [i]
    return best


def wanted(slot: Slot) -> str:
    """What the slot was after, in the visitor's words, to say what the pool lacks."""
    return slot.dish or (slot.find[0] if slot.find else "") or slot.what


def matching(days: list[dict], brief: Brief, day: dt.date) -> list[tuple[dict, Plan, list[Spot]]]:
    """Hand-written days that suit the brief on that date, best first. The model still has the last word on their meaning."""
    start = brief.start if brief.start is not None else brief.plans[0].start
    named = [slot for plan in brief.plans for slot in plan.slots if slot.dish or slot.find]
    found = []
    for item in days:
        if brief.companions not in item["companions"] or abs(item["start_min"] - start) > 75:
            continue
        if brief.interests and not {code[3:] for code in brief.interests} & set(item["interests"]):
            continue
        if brief.price_level and item.get("price_level") not in (None, brief.price_level) or item["transport"] == "di_bo" != brief.transport and "transport" in brief.said:
            continue
        spots = [stop["spot"] for stop in item["stops"]]
        if any(banned(spot, brief) or brief.areas and spot.area not in brief.areas for spot in spots):
            continue
        if any(not any(meets(spot, slot) for spot in spots) for slot in named):
            continue
        plan = Plan(title=item["title"], idea=item["idea"], start=item["start_min"], slots=[
            Slot(roles=[stop["role"]], minutes=max(15, stop["minutes"]), what=stop["note"][:120]) for stop in item["stops"]
        ])
        if length(plan.slots) < min(length(asked.slots) for asked in brief.plans) * 2 / 3:  # half a day is no answer to a whole one
            continue
        overlap = len({code[3:] for code in brief.interests} & set(item["interests"])) + (brief.identity in item["identity"])
        found.append((overlap, -abs(item["start_min"] - start), item, plan, spots))
    found.sort(key=lambda row: (-row[0], -row[1], row[2]["key"]))
    return [(item, plan, spots) for _, _, item, plan, spots in found]
