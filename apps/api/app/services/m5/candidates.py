"""M5-04: M1 Geo Catalog + H3/PostGIS candidate generation supporting FREE_VISIT & BOOKED_SLOT."""

from __future__ import annotations

import logging
from datetime import datetime, time as dt_time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.enums import PriceBasis
from app.db.spatial import geodesic_distance_meters
from app.models.entities import Evidence, Experience, ExperienceSlot, POI
from app.models.insight_entities import PlaceInsight
from app.repositories.experience_repository import ExperienceRepository
from app.schemas.m5_planner import CandidateDiagnostic, LocalText, M5PlanCandidate, StructuredTripRequest
from app.services.catalog_h3_geometry import cells_covering_radius, lat_lon_to_cell
from app.services.catalog_hours import evaluate_poi_hours, has_known_hours, parse_opening_hours_text
from app.services.m5.cost import StopPricing, compute_stop_cost, reaches_budget
from app.services.m5.inventory import SharedInventoryService
from app.services.m5.simulator import CandidateNode, TimeInterval, as_aware
from app.services.m5.taste import (
    MAIN_MEAL_ROLES, canonical_group, catalog_fits, diet_note, is_main_meal, is_outdoor_place, pick_by_taste, suggested_windows, taste_fits,
    taste_reasons,
)
from app.services.place_facts import current_sources, experience_trust, hours_expired, place_price, place_trust
from app.services.place_insights import schedulable, schedulable_statuses
from app.services.routing_entrances import select_entrance_for_poi


logger = logging.getLogger("urbannexa.m5.candidates")
LOCAL_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_NOT_ENOUGH_VEGETARIAN = LocalText(
    code="NOT_ENOUGH_VEGETARIAN",
    vi="Chưa biết đủ quán có món chay ở khu vực này, nên lịch có thể thiếu bữa ăn.",
    en="We know too few places with vegetarian options in this area, so the plan may leave out a meal.",
)
_DEFAULT_FREE_DURATION_MIN = {
    "food": 45,
    "coffee": 40,
    "heritage": 50,
    "culture": 55,
    "handicraft": 60,
    "nature": 45,
    "relaxation": 50,
    "shopping": 45,
    "sightseeing": 40,
}


def _extract_opening_intervals_for_date(poi: POI, target_date: datetime) -> tuple[tuple[TimeInterval, ...], bool]:
    """Convert canonical M1 structured_hours (`days`, `temporarily_closed`, `holiday_overrides`) into TimeIntervals."""
    local_dt = as_aware(target_date).astimezone(LOCAL_TZ)
    day_key = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][local_dt.weekday()]
    structured = poi.structured_hours if isinstance(poi.structured_hours, dict) else {}
    if not structured and poi.opening_hours:
        parsed = parse_opening_hours_text(poi.opening_hours)
        structured = parsed if isinstance(parsed, dict) else {}

    if structured.get("temporarily_closed"):
        return (), True

    if not has_known_hours(structured, poi.opening_hours):
        return (), False

    # Prefer canonical M1 catalog_hours schema (`days`, `holiday_overrides`), fallback to `weekly`/`periods`
    day_slots = None
    iso_date = local_dt.date().isoformat()
    holidays = structured.get("holiday_overrides") if isinstance(structured.get("holiday_overrides"), dict) else {}
    if iso_date in holidays:
        h_override = holidays[iso_date]
        if isinstance(h_override, dict) and h_override.get("closed"):
            return (), True
        if isinstance(h_override, list):
            day_slots = h_override
        elif isinstance(h_override, dict) and isinstance(h_override.get("windows"), list):
            day_slots = h_override["windows"]

    if day_slots is None:
        days_map = structured.get("days") if isinstance(structured.get("days"), dict) else {}
        if day_key in days_map:
            day_slots = days_map[day_key]
        else:
            weekly = structured.get("weekly") if isinstance(structured.get("weekly"), dict) else {}
            day_slots = weekly.get(day_key)
    if day_slots is None and isinstance(structured.get("periods"), list):
        day_slots = structured.get("periods")

    if day_slots is None:
        ev = evaluate_poi_hours(structured, poi.opening_hours, local_dt)
        if ev.state == "closed":
            return (), True
        return (), False

    if isinstance(day_slots, list) and len(day_slots) == 0:
        return (), True

    intervals: list[TimeInterval] = []
    parse_errors = 0
    for slot in day_slots:
        if not isinstance(slot, dict):
            parse_errors += 1
            continue
        open_str = slot.get("open") or slot.get("start")
        close_str = slot.get("close") or slot.get("end")
        if not open_str or not close_str:
            parse_errors += 1
            continue
        try:
            oh, om = map(int, str(open_str).split(":")[:2])
            ch, cm = map(int, str(close_str).split(":")[:2])
            if ch == 24 and cm == 0:
                start_dt = datetime.combine(local_dt.date(), dt_time(oh, om), tzinfo=LOCAL_TZ)
                end_dt = start_dt + timedelta(days=1) - timedelta(hours=oh, minutes=om)
            else:
                start_dt = datetime.combine(local_dt.date(), dt_time(oh, om), tzinfo=LOCAL_TZ)
                end_dt = datetime.combine(local_dt.date(), dt_time(ch, cm), tzinfo=LOCAL_TZ)
                if end_dt <= start_dt:
                    end_dt += timedelta(days=1)
            intervals.append(TimeInterval(start_at=start_dt, end_at=end_dt))
        except (ValueError, TypeError):
            parse_errors += 1
            logger.warning("Malformed opening-hours slot on poi=%s slot=%r", poi.id, slot)
            continue

    if not intervals and parse_errors > 0:
        return (), False
    return tuple(intervals), True


def _suggested_intervals(roles: list[str], labels: dict[str, str], target_date: datetime) -> tuple[TimeInterval, ...]:
    """Windows to aim for when opening hours are unknown. The node stays `hours_known=False`."""
    day = datetime.combine(as_aware(target_date).astimezone(LOCAL_TZ).date(), dt_time(), tzinfo=LOCAL_TZ)
    return tuple(TimeInterval(day + timedelta(hours=a), day + timedelta(hours=b)) for a, b in suggested_windows(roles, labels))


def visiting_windows(poi: POI, insight: PlaceInsight | None, expired: bool, day: datetime) -> tuple[tuple[TimeInterval, ...], bool]:
    """When to visit the place that day, and whether these are its opening hours or only a suggestion."""
    intervals, hours_known = ((), False) if expired else _extract_opening_intervals_for_date(poi, day)
    if not hours_known:
        intervals = _suggested_intervals(*((insight.roles or [], insight.labels) if insight else ([], {})), day)
    return intervals, hours_known


def _fits_trip(intervals: tuple[TimeInterval, ...], request: StructuredTripRequest, minutes: int) -> bool:
    """Whether a visit of that length fits both the trip and one of the intervals."""
    last_leave = as_aware(request.end_at) - timedelta(minutes=request.buffer_min)
    return any(
        min(iv.end_at, last_leave) - max(iv.start_at, as_aware(request.start_at)) >= timedelta(minutes=minutes)
        for iv in intervals
    )


def _fit_fields(
    poi: POI, insight: PlaceInsight | None, request: StructuredTripRequest, quality: float, extra_tags: list[str]
) -> dict:
    """The node fields that say how well a place suits this request."""
    interests = request.normalized_intent_weights()
    if not request.has_taste():
        tags = [*(poi.tags or []), *extra_tags]
        return {"group_fits": catalog_fits(category=poi.category, tags=tags, interests=interests, quality_score=quality)}
    reasons, caution = taste_reasons(poi, insight, request.taste, extra_tags=extra_tags)
    fits = taste_fits(poi, insight, request.taste, quality, interests=interests, extra_tags=extra_tags)
    if "trien_lam" in request.activity_roles and "nghe_thuat" in fits:
        # A theatre can still be visited, but is not evidence of an exhibition.
        gallery = "tourism:gallery" in (poi.tags or []) or (insight and "trien_lam" in insight.roles)
        if not gallery and "trien_lam" not in extra_tags:
            fits["nghe_thuat"] = 0.0
    return {
        "group_fits": fits,
        "taste_reasons": tuple(reasons),
        "taste_caution": caution,
    }


_ACTIVITY_NAMES = {
    "an_sang": ("bữa sáng", "breakfast"),
    "an_trua": ("bữa trưa", "lunch"),
    "an_toi": ("bữa tối", "dinner"),
    "trien_lam": ("điểm xem triển lãm", "a gallery visit"),
}


def activity_notices(
    request: StructuredTripRequest, candidates: list[CandidateNode], plans: list[M5PlanCandidate],
) -> list[LocalText]:
    """A partial preview must say which requested activities were left out."""
    if not request.activity_roles or not plans:
        return []
    by_stop = {(node.poi_id, node.slot_id): node for node in candidates}
    notices = []
    for role in dict.fromkeys(request.activity_roles):
        window = _suggested_intervals([role], {}, request.start_at)[0]
        missing = []
        for plan in plans:
            for stop in plan.stops:
                node = by_stop[stop.poi_id, stop.slot_id]
                if role == "trien_lam":
                    if node.group_fits.get("nghe_thuat", 0) > 0:
                        break
                elif node.is_main_meal and window.start_at <= stop.service_start_at and stop.departure_at <= window.end_at:
                    break
            else:
                missing.append(f"#{plan.rank}")
        if missing:
            vi, en = _ACTIVITY_NAMES[role]
            ranks = ", ".join(missing)
            notices.append(LocalText(
                code=f"ACTIVITY_MISSING_{role.upper()}",
                vi=f"Phương án {ranks} chưa có {vi}.",
                en=f"{'Plan' if len(missing) == 1 else 'Plans'} {ranks} · missing {en}.",
            ))
    return notices


def generate_m5_candidates(
    db: Session,
    request: StructuredTripRequest,
    *,
    max_candidates: int = 40,
    now: datetime | None = None,
    booked_slot_ids: frozenset[str] = frozenset(),
    booked_prices: dict[str, StopPricing] | None = None,
    notices: list[LocalText] | None = None,
) -> tuple[list[CandidateNode], list[CandidateDiagnostic], str]:
    """Generate FREE_VISIT & BOOKED_SLOT candidates from M1 published catalog + H3/PostGIS.

    Always includes `must_visit` POIs/experiences and `locked_slots` even if outside radius/H3 cells.
    `booked_slot_ids` are the traveler's own live bookings: they stay even when the place or experience was hidden since.
    `notices` collects what the traveler should be told about the candidates as a whole.
    """
    check_now = as_aware(now) if now else datetime.now(timezone.utc)
    must_poi_set = set(request.must_visit_poi_ids) | {lock.poi_id for lock in request.locked_slots if lock.poi_id}
    must_exp_set = set(request.must_visit_experience_ids) | {
        lock.experience_id for lock in request.locked_slots if lock.experience_id
    }
    locked_slot_set = {lock.slot_id for lock in request.locked_slots}
    excl_poi_set = set(request.excluded_poi_ids)
    excl_exp_set = set(request.excluded_experience_ids)
    vegetarian = request.taste is not None and request.taste.vegetarian
    meals_requested = MAIN_MEAL_ROLES.intersection(request.activity_roles)
    meal_windows = _suggested_intervals(sorted(meals_requested), {}, request.start_at) if meals_requested else ()

    # Load the POIs a plan may use, with experiences, slots, entrances
    pois = db.scalars(
        select(POI)
        .where(or_(schedulable(), POI.id.in_(
            select(Experience.poi_id).join(ExperienceSlot, ExperienceSlot.experience_id == Experience.id)
            .where(ExperienceSlot.id.in_(booked_slot_ids))
        )))
        .options(
            selectinload(POI.experiences).selectinload(Experience.slots),
            selectinload(POI.entrances),
        )
    ).unique().all()

    if not pois:
        return [], [], "v1"

    # Load evidence freshness once
    poi_ids_all = [p.id for p in pois]
    ev_rows = db.scalars(
        select(Evidence).where(or_(Evidence.verification_status == "verified", Evidence.verified_at.is_not(None)), or_(
            and_(Evidence.target_type == "poi", Evidence.target_id.in_(poi_ids_all)),
            and_(Evidence.target_type == "experience", Evidence.target_id.in_([e.id for p in pois for e in p.experiences])),
        ))
    ).all()
    evidence_by_target: dict[tuple[str | None, str | None], list[Evidence]] = {}
    for ev in ev_rows:
        evidence_by_target.setdefault((ev.target_type, ev.target_id), []).append(ev)
    insights = {
        row.poi_id: row for row in db.scalars(select(PlaceInsight).where(PlaceInsight.active.is_(True)))
        if isinstance(row.labels, dict)  # a malformed row costs its own story, never the whole plan
    }
    vegetarian_pois = {poi_id for poi_id, row in insights.items() if "an:chay" in row.labels}

    public_ids = {e.id for e in ExperienceRepository(db).public_experiences([e for p in pois for e in p.experiences])}

    # Compute H3 coverage around origin/destination midpoint + radius
    mid_lat = (request.origin.latitude + request.destination.latitude) / 2.0
    mid_lon = (request.origin.longitude + request.destination.longitude) / 2.0
    span_m = geodesic_distance_meters(
        request.origin.latitude, request.origin.longitude,
        request.destination.latitude, request.destination.longitude,
    )
    effective_radius_m = max(request.radius_m, int(span_m / 2.0) + 1500)
    h3_cells = set(cells_covering_radius(mid_lat, mid_lon, effective_radius_m, 9))

    # Collect all candidate slots for shared inventory snapshot
    all_slots: list[ExperienceSlot] = [
        slot
        for poi in pois
        for exp in (poi.experiences or [])
        for slot in (exp.slots or [])
    ]
    inventory = SharedInventoryService(db)
    slot_snapshot = inventory.snapshot_for_slots(all_slots, now=check_now)

    candidates: list[CandidateNode] = []
    diagnostics: list[CandidateDiagnostic] = []
    latest_data_version = "v1"

    for poi in pois:
        if poi.data_version and poi.data_version != "v1":
            latest_data_version = poi.data_version
        poi_offered = poi.catalog_status == "published" and poi.verification_status in schedulable_statuses()
        is_must_poi = poi.id in must_poi_set
        has_must_exp = any(e.id in must_exp_set for e in (poi.experiences or []))
        has_locked_slot = any(
            s.id in locked_slot_set
            for e in (poi.experiences or [])
            for s in (e.slots or [])
        )
        is_mandatory = is_must_poi or has_must_exp or has_locked_slot

        if poi.id in excl_poi_set and not is_mandatory:
            diagnostics.append(CandidateDiagnostic(poi_id=poi.id, reason_code="EXCLUDED_BY_USER", detail=poi.name))
            continue

        ev_list = evidence_by_target.get(("poi", poi.id)) or []
        insight = insights.get(poi.id)
        people_count = insight.people_count if insight else None
        trust = place_trust(poi, insight, ev_list, check_now)

        if request.require_verified and trust != "verified":
            diagnostics.append(CandidateDiagnostic(poi_id=poi.id, reason_code="UNVERIFIED_POI", detail=poi.name))
            if not is_mandatory:
                continue

        # Spatial filter (H3 + geodesic check); NEVER drop mandatory must-visit outside radius!
        poi_h3 = poi.h3_r9 or lat_lon_to_cell(poi.latitude, poi.longitude, 9)
        dist_m = geodesic_distance_meters(mid_lat, mid_lon, poi.latitude, poi.longitude)
        if not is_mandatory and poi_h3 not in h3_cells and dist_m > effective_radius_m:
            diagnostics.append(
                CandidateDiagnostic(poi_id=poi.id, reason_code="OUTSIDE_RADIUS", detail=f"{poi.name} ({int(dist_m)}m)")
            )
            continue

        note = diet_note(poi, insight, request.taste)
        if note and poi.id not in vegetarian_pois and not is_mandatory:
            diagnostics.append(CandidateDiagnostic(poi_id=poi.id, reason_code="VEGETARIAN_UNKNOWN", detail=poi.name))
            continue

        # Entrance selection via M2
        ent_sel = select_entrance_for_poi(
            db,
            poi.id,
            request.travel_mode,
            at_time=request.start_at,
            require_wheelchair=request.require_wheelchair,
        )
        matched_ent = next((e for e in (poi.entrances or []) if e.id == ent_sel.entrance_id), None) if ent_sel.entrance_id else None
        if request.require_wheelchair and ent_sel.status == "unavailable":
            diagnostics.append(
                CandidateDiagnostic(poi_id=poi.id, reason_code="ACCESSIBILITY_UNMET", detail=poi.name)
            )
            if not is_mandatory:
                continue

        entrance_id = ent_sel.entrance_id
        entrance_label = ent_sel.label
        entrance_lat = ent_sel.latitude if ent_sel.latitude is not None else poi.latitude
        entrance_lon = ent_sel.longitude if ent_sel.longitude is not None else poi.longitude
        wheelchair_ok = (
            bool(matched_ent.wheelchair_accessible)
            if matched_ent is not None
            else (ent_sel.status != "unavailable" if request.require_wheelchair else True)
        )
        allowed_modes = tuple(matched_ent.allowed_modes or ()) if matched_ent is not None else ()

        valid_ev = next(iter(current_sources(poi, ev_list, check_now)), None)
        verified_at = valid_ev.verified_at if valid_ev else None
        source_url = (valid_ev.source_uri if valid_ev else None) or poi.source_url
        quality = float(poi.quality_score) if poi.quality_score is not None else (0.85 if poi.verification_status == "verified" else 0.65)

        meal = is_main_meal(poi, insight)
        exps = [e for e in (poi.experiences or []) if e.id not in excl_exp_set or e.id in must_exp_set]
        booked_added_for_poi = False

        for exp in exps:
            offered = poi_offered and exp.id in public_ids
            booked = any(slot.id in booked_slot_ids for slot in exp.slots or [])
            if not offered and not booked:
                continue  # travelers may not see it: no diagnostic either
            exp_trust = experience_trust(exp, evidence_by_target.get(("experience", exp.id)) or [], check_now)
            if request.require_verified and exp_trust != "verified":
                diagnostics.append(
                    CandidateDiagnostic(poi_id=poi.id, experience_id=exp.id, reason_code="UNVERIFIED_EXPERIENCE", detail=exp.name)
                )
                if not booked:
                    continue
                offered = False  # its source lapsed after the booking: only the booked slot stays
            if request.indoor_only_if_rain and not exp.is_indoor and exp.id not in must_exp_set:
                diagnostics.append(
                    CandidateDiagnostic(poi_id=poi.id, experience_id=exp.id, reason_code="OUTDOOR_RAIN_FILTERED", detail=exp.name)
                )
                continue

            pricing = StopPricing(
                price_per_person_vnd=int(exp.price_vnd) if exp.price_basis != PriceBasis.PER_GROUP.value else 0,
                price_per_group_vnd=int(exp.price_vnd) if exp.price_basis == PriceBasis.PER_GROUP.value else 0,
                is_free_verified=(exp.price_vnd == 0),
            )
            cost_ev = compute_stop_cost(pricing, request.group_size, strict_budget=True)
            if not booked and reaches_budget(cost_ev.cost_vnd, request.budget_vnd) and exp.id not in must_exp_set:
                diagnostics.append(
                    CandidateDiagnostic(
                        poi_id=poi.id,
                        experience_id=exp.id,
                        reason_code="OVER_BUDGET",
                        detail=f"{exp.name}: {cost_ev.cost_vnd} >= {request.budget_vnd}",
                    )
                )
                continue

            slots = list(exp.slots or [])
            if slots:
                for slot in slots:
                    if not offered and slot.id not in booked_slot_ids:
                        continue
                    s_start = as_aware(slot.start_at)
                    s_end = as_aware(slot.end_at)
                    if s_end <= as_aware(request.start_at) or s_start >= as_aware(request.end_at):
                        if slot.id not in locked_slot_set:
                            continue
                    if meal and meal_windows and slot.id not in locked_slot_set and slot.id not in booked_slot_ids:
                        if not any(window.start_at <= s_start and s_end <= window.end_at for window in meal_windows):
                            continue
                    inv = slot_snapshot.get(slot.id)
                    if inv is not None:
                        ok_inv, inv_reason = inv.can_accommodate(request.group_size)
                        if not ok_inv and slot.id not in locked_slot_set:
                            diagnostics.append(
                                CandidateDiagnostic(
                                    poi_id=poi.id,
                                    experience_id=exp.id,
                                    slot_id=slot.id,
                                    reason_code=inv_reason or "SLOT_UNAVAILABLE",
                                    detail=exp.name,
                                )
                            )
                            continue
                    candidates.append(
                        CandidateNode(
                            node_id=f"slot:{slot.id}",
                            stop_kind="BOOKED_SLOT",
                            poi_id=poi.id,
                            poi_name=poi.name,
                            category=poi.category,
                            latitude=entrance_lat,
                            longitude=entrance_lon,
                            service_duration_sec=int(round((s_end - s_start).total_seconds())),
                            pricing=(booked_prices or {}).get(slot.id, pricing),
                            **_fit_fields(poi, insight, request, quality, exp.intent_tags or []),
                            diet_note=note,
                            entrance_id=entrance_id,
                            entrance_label=entrance_label,
                            wheelchair_accessible=wheelchair_ok,
                            allowed_modes=allowed_modes,
                            experience_id=exp.id,
                            experience_name=exp.title or exp.name,
                            slot_id=slot.id,
                            slot_start_at=s_start,
                            slot_end_at=s_end,
                            slot_inventory=inv,
                            is_main_meal=meal,
                            is_indoor=bool(exp.is_indoor),
                            quality_score=quality,
                            verification_status=exp.verification_status,
                            trust=exp_trust,
                            people_count=people_count,
                            data_version=poi.data_version or "v1",
                            source_url=source_url,
                            verified_at=verified_at,
                            reasons=("SLOT_VERIFIED",),
                        )
                    )
                    booked_added_for_poi = True

        # Add FREE_VISIT node if POI has no booked slots (or is explicitly a public free-visit POI)
        if poi_offered and not booked_added_for_poi:
            is_free_indoor = not is_outdoor_place(poi.category)
            if request.indoor_only_if_rain and not is_free_indoor and not is_must_poi:
                diagnostics.append(
                    CandidateDiagnostic(poi_id=poi.id, reason_code="OUTDOOR_RAIN_FILTERED", detail=poi.name)
                )
                continue
            intervals, hours_known = visiting_windows(poi, insight, hours_expired(poi, ev_list, check_now), request.start_at)
            if hours_known and not intervals and not is_must_poi:
                diagnostics.append(
                    CandidateDiagnostic(poi_id=poi.id, reason_code="CLOSED_AT_WINDOW", detail=poi.name)
                )
                continue
            dur_min = _DEFAULT_FREE_DURATION_MIN.get(canonical_group(poi.category), 45)
            # A guess must not refuse a place the traveler chose.
            if not hours_known and is_must_poi and not _fits_trip(intervals, request, dur_min):
                intervals = (TimeInterval(as_aware(request.start_at), as_aware(request.end_at)),)
            if meal and meal_windows:
                # A lunch request narrows possible visit times, never extends opening hours.
                intervals = tuple(
                    TimeInterval(max(opening.start_at, window.start_at), min(opening.end_at, window.end_at))
                    for opening in intervals for window in meal_windows
                    if max(opening.start_at, window.start_at) < min(opening.end_at, window.end_at)
                )
                if not _fits_trip(intervals, request, dur_min):
                    diagnostics.append(CandidateDiagnostic(poi_id=poi.id, reason_code="MEAL_WINDOW_CONFLICT", detail=poi.name))
                    continue
            price = place_price(poi, insight, ev_list, check_now)
            candidates.append(
                CandidateNode(
                    node_id=f"poi:{poi.id}",
                    stop_kind="FREE_VISIT",
                    poi_id=poi.id,
                    poi_name=poi.name,
                    category=poi.category,
                    latitude=entrance_lat,
                    longitude=entrance_lon,
                    service_duration_sec=dur_min * 60,
                    pricing=StopPricing(price_per_person_vnd=price.per_person_vnd, basis=price.basis, level=price.level),
                    **_fit_fields(poi, insight, request, quality, []),
                    diet_note=note,
                    entrance_id=entrance_id,
                    entrance_label=entrance_label,
                    wheelchair_accessible=wheelchair_ok,
                    allowed_modes=allowed_modes,
                    opening_intervals=intervals,
                    hours_known=hours_known,
                    is_main_meal=meal,
                    is_indoor=is_free_indoor,
                    quality_score=quality,
                    verification_status=poi.verification_status,
                    trust=trust,
                    people_count=people_count,
                    data_version=poi.data_version or "v1",
                    source_url=source_url,
                    verified_at=verified_at,
                    reasons=("FREE_VISIT_CATALOG",) if hours_known else ("FREE_VISIT_CATALOG", "HOURS_UNKNOWN"),
                )
            )

    # Counted before the cap, which may leave out known places for other reasons.
    meals = {c.poi_id for c in candidates if c.is_main_meal} & vegetarian_pois
    if notices is not None and vegetarian and len(meals) < 2 and _fits_trip(
        _suggested_intervals(sorted(MAIN_MEAL_ROLES), {}, request.start_at), request, _DEFAULT_FREE_DURATION_MIN["food"]
    ):
        notices.append(_NOT_ENOUGH_VEGETARIAN)

    # The cap is for optional candidates only, shared fairly between the interests; mandatory ones always stay
    mandatory = [
        c for c in candidates
        if c.poi_id in must_poi_set
        or (c.experience_id is not None and c.experience_id in must_exp_set)
        or (c.slot_id is not None and c.slot_id in locked_slot_set)
    ]
    optional = [c for c in candidates if c not in mandatory]
    final_candidates = mandatory + pick_by_taste(optional, list(request.normalized_intent_weights()), max_candidates)
    return final_candidates, diagnostics, latest_data_version
