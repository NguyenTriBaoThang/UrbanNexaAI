"""M5-19..M5-24: Transactional holds, remaining-stop replanning, departure grid, and P1/P2 extensions."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.enums import ItineraryStatus, LegStatus, PriceBasis, StopType
from app.models.entities import (
    AuditLog,
    Booking,
    BookingEvent,
    Experience,
    ExperienceSlot,
    Itinerary,
    ItineraryLeg,
    ItineraryStop,
    ItineraryVersion,
    POI,
    User,
)
from app.repositories.catalog_capacity import HOLD_STATUSES, LIVE_STATUSES, held_seats_by_slot, remaining_seats
from app.repositories.experience_repository import ExperienceRepository
from app.services.account_tokens import require_verified_email
from app.services.m5.cost import CostEvaluation, StopPricing, compute_stop_cost, reaches_budget
from app.schemas.m5_planner import (
    GeoPoint,
    M5DepartureGridEntry,
    M5DepartureGridRequest,
    M5DepartureGridResponse,
    M5EtaUncertaintyRequest,
    M5EtaUncertaintyResponse,
    M5EvLegResult,
    M5EvPlanRequest,
    M5EvPlanResponse,
    M5HoldResultItem,
    M5ReplanDiff,
    M5ReplanRequest,
    M5ReplanResponse,
    M5RoadTripRequest,
    M5RoadTripResponse,
    M5RoadTripStopSpec,
    M5SelectHoldRequest,
    M5SelectHoldResponse,
    SlotLock,
    StructuredTripRequest,
    TripTaste,
)
from app.services.m5.optimizer import optimize_top5_from_db
from app.services.m5.simulator import as_aware
from app.services.m5.taste import is_main_meal
from app.services.place_facts import stop_cost, trip_cost
from app.services.place_insights import bookable_statuses, schedulable

_HOLD_TTL_MINUTES = 15


def _as_utc(value: datetime) -> datetime:
    """Normalize any aware/naive datetime to UTC so SQLite and Postgres round-trip identically."""
    return as_aware(value).astimezone(timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _expire_holds(db: Session, slot_ids: list[str], now: datetime) -> None:
    if not slot_ids:
        return
    rows = db.scalars(
        select(Booking).where(
            Booking.slot_id.in_(slot_ids),
            Booking.status.in_(HOLD_STATUSES),
            Booking.hold_expires_at.is_not(None),
            Booking.hold_expires_at <= now,
        )
    ).all()
    for row in rows:
        old = row.status
        row.status = "expired"
        row.updated_at = now
        db.add(
            BookingEvent(
                id=str(uuid4()),
                booking_id=row.id,
                actor_user_id=None,
                event_type="hold_expired",
                from_status=old,
                to_status="expired",
                details={"reason": "hold_timeout"},
                created_at=now,
            )
        )


def select_and_hold_plan(
    db: Session,
    user: User,
    payload: M5SelectHoldRequest,
) -> M5SelectHoldResponse:
    """M5-19: Re-read catalog/slot versions, revalidate, lock slots, and create idempotent 15-min holds."""
    now = _now()

    # 1. Idempotency check: return existing itinerary + holds if this user already submitted idempotency_key
    # The same request sent twice at once waits here, or both would find nothing and save the trip and its holds twice.
    db.scalar(select(User.id).where(User.id == user.id).with_for_update(key_share=True))  # lets this user's bookings through
    existing_itineraries = db.scalars(
        select(Itinerary).where(Itinerary.user_id == user.id).order_by(Itinerary.created_at.desc()).limit(50)
    ).all()
    for existing in existing_itineraries:
        constraints = existing.constraints or {}
        if constraints.get("m5_idempotency_key") == payload.idempotency_key:
            bookings = db.scalars(select(Booking).where(Booking.itinerary_id == existing.id)).all()
            hold_items: list[M5HoldResultItem] = []
            for b in bookings:
                slot = db.get(ExperienceSlot, b.slot_id)
                hold_items.append(
                    M5HoldResultItem(
                        booking_id=b.id,
                        slot_id=b.slot_id,
                        experience_id=b.experience_id,
                        quantity=b.quantity,
                        amount_vnd=b.amount_vnd,
                        status=b.status,
                        hold_expires_at=b.hold_expires_at,
                        slot_version=int(slot.version) if slot else 1,
                    )
                )
            return M5SelectHoldResponse(
                itinerary_id=existing.id,
                plan_id=payload.plan.plan_id,
                itinerary_version=existing.current_version,
                idempotency_key=payload.idempotency_key,
                reused_existing=True,
                holds=hold_items,
                data_version=existing.data_version,
                network_version=existing.network_version,
                selection_event={
                    "selectedPlanId": existing.id,
                    "planVersion": existing.current_version,
                    "selectedPOIId": payload.plan.stops[0].poi_id if payload.plan.stops else None,
                    "selectedEntranceId": payload.plan.stops[0].entrance_id if payload.plan.stops else None,
                },
            )

    if not payload.plan.stops:
        raise HTTPException(
            status_code=422,
            detail={"code": "EMPTY_PLAN_STOPS", "message": "Phương án phải có ít nhất một điểm dừng."},
        )

    # 2. Verify the POIs may still be scheduled & per-stop version freshness (handles mixed-version catalogs cleanly)
    poi_ids = [stop.poi_id for stop in payload.plan.stops]
    pois = {p.id: p for p in db.scalars(select(POI).where(POI.id.in_(poi_ids), schedulable())).all()}
    if len(pois) != len(set(poi_ids)):
        raise HTTPException(
            status_code=409,
            detail={"code": "CATALOG_POI_MISSING", "message": "Một số địa điểm trong phương án không còn được phục vụ. Vui lòng tạo lại gợi ý."},
        )
    drifted = [
        stop.poi_id
        for stop in payload.plan.stops
        if (
            (payload.expected_data_version and stop.data_version == payload.expected_data_version and pois[stop.poi_id].data_version != payload.expected_data_version)
            or (stop.data_version and pois[stop.poi_id].data_version != stop.data_version)
        )
    ]
    if drifted:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "CATALOG_VERSION_STALE",
                "message": "Dữ liệu địa điểm đã thay đổi sau khi tạo preview. Vui lòng tạo lại gợi ý.",
                "drifted_poi_ids": list(dict.fromkeys(drifted)),
            },
        )

    # 3. Lock all BOOKED_SLOT ExperienceSlots in deterministic order (prevents deadlocks & concurrent overbooking!)
    booked_stops = [stop for stop in payload.plan.stops if stop.stop_kind == "BOOKED_SLOT"]
    if payload.confirm_hold and booked_stops:
        require_verified_email(user)
    slot_ids = sorted({stop.slot_id for stop in booked_stops if stop.slot_id})
    _expire_holds(db, slot_ids, now)

    locked_slots: dict[str, ExperienceSlot] = {}
    verified_experiences: dict[str, Experience] = {}
    # Prices come from the catalogue, never from the browser. Keyed by the row they price, not by the browser's stop ids.
    repository = ExperienceRepository(db)
    slot_costs: dict[str, CostEvaluation] = {}
    visit_prices = {
        poi_id: repository.price(pois[poi_id])
        for poi_id in {stop.poi_id for stop in payload.plan.stops if stop.stop_kind == "FREE_VISIT"}
    }
    visit_costs = {
        poi_id: compute_stop_cost(
            StopPricing(price_per_person_vnd=price.per_person_vnd, basis=price.basis, level=price.level), payload.trip_request.group_size
        )
        for poi_id, price in visit_prices.items()
    }
    if slot_ids:
        slot_stmt = select(ExperienceSlot).where(ExperienceSlot.id.in_(slot_ids)).order_by(ExperienceSlot.id).with_for_update()
        for slot in db.scalars(slot_stmt).all():
            locked_slots[slot.id] = slot
        if len(locked_slots) != len(slot_ids):
            raise HTTPException(
                status_code=409,
                detail={"code": "SLOT_NOT_FOUND", "message": "Một ca trải nghiệm không còn tồn tại."},
            )
        # Re-check slot versions, experience/POI binding, expiry, status, remaining seats & SERVER-SIDE pricing!
        holds_map = held_seats_by_slot(db, slot_ids, now)
        requested_by_slot: dict[str, int] = {}
        for stop in booked_stops:
            if not stop.slot_id or not stop.experience_id:
                raise HTTPException(status_code=422, detail={"code": "INVALID_BOOKED_STOP", "message": "BOOKED_SLOT requires slot_id and experience_id."})
            slot = locked_slots[stop.slot_id]
            if slot.experience_id != stop.experience_id:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "SLOT_EXPERIENCE_MISMATCH", "message": f"Ca {slot.id} không thuộc trải nghiệm {stop.experience_id}."},
                )
            exp = db.get(Experience, slot.experience_id)
            if exp is None:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "EXPERIENCE_NOT_FOUND", "message": f"Trải nghiệm {slot.experience_id} không còn tồn tại."},
                )
            not_bookable = HTTPException(
                status_code=409,
                detail={"code": "EXPERIENCE_NOT_BOOKABLE", "message": f"Trải nghiệm {exp.id} hiện không nhận đặt chỗ."},
            )
            if exp.verification_status not in bookable_statuses():
                raise not_bookable
            if exp.poi_id != stop.poi_id:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "EXPERIENCE_POI_MISMATCH", "message": f"Trải nghiệm {exp.id} không thuộc địa điểm {stop.poi_id}."},
                )
            verified_experiences[exp.id] = exp
            pricing = StopPricing(
                price_per_person_vnd=int(exp.price_vnd) if exp.price_basis != PriceBasis.PER_GROUP.value else 0,
                price_per_group_vnd=int(exp.price_vnd) if exp.price_basis == PriceBasis.PER_GROUP.value else 0,
                is_free_verified=(exp.price_vnd == 0),
            )
            slot_costs[slot.id] = compute_stop_cost(pricing, payload.trip_request.group_size, strict_budget=True)

            expected_ver = payload.expected_slot_versions.get(slot.id, stop.slot_version)
            if expected_ver is not None and int(slot.version) != int(expected_ver):
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "SLOT_VERSION_CONFLICT",
                        "message": f"Ca {slot.id} đã thay đổi phiên bản ({expected_ver} → {slot.version}). Vui lòng kiểm tra ca khác.",
                        "slot_id": slot.id,
                    },
                )
            exp_at = as_aware(slot.expires_at) if slot.expires_at else None
            if exp_at is not None and exp_at <= now:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "SLOT_EXPIRED", "message": f"Ca {slot.id} đã hết hạn mở bán.", "slot_id": slot.id},
                )
            if slot.status in {"cancelled", "full", "unavailable"}:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "SLOT_UNAVAILABLE", "message": f"Ca {slot.id} hiện ở trạng thái {slot.status}.", "slot_id": slot.id},
                )
            if payload.confirm_hold and (refusal := repository.booking_refusal(exp, slot)):
                raise HTTPException(status_code=409, detail={"code": refusal[0], "message": refusal[1], "slot_id": slot.id})
            if not repository.is_public(exp):  # its source lapsed since the plan was made: the price is no longer known
                raise not_bookable
            requested_by_slot[slot.id] = requested_by_slot.get(slot.id, 0) + payload.trip_request.group_size
            rem = remaining_seats(slot, holds_map)
            if rem is not None and rem < requested_by_slot[slot.id]:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "SLOT_CAPACITY_CONFLICT",
                        "message": f"Ca {slot.id} không đủ {requested_by_slot[slot.id]} chỗ trống (còn {rem}). Đề nghị đổi ca khác.",
                        "slot_id": slot.id,
                        "remaining_seats": rem,
                    },
                )

    stop_costs = [
        slot_costs[stop.slot_id] if stop.stop_kind == "BOOKED_SLOT" else visit_costs[stop.poi_id]
        for stop in payload.plan.stops
    ]
    server_total_cost = sum(cost.cost_vnd for cost in stop_costs)
    budget = payload.trip_request.budget_vnd
    # Recheck catalogue prices before writing the itinerary or reserving any seats.
    # At zero, only positively verified free stops qualify.
    if budget == 0 and any(cost.basis != "free" for cost in stop_costs):
        raise HTTPException(status_code=409, detail={
            "code": "ZERO_BUDGET_REQUIRES_FREE", "message": "Có điểm chưa xác minh miễn phí. Hãy tạo lại lịch.",
        })
    if reaches_budget(server_total_cost, budget):
        raise HTTPException(status_code=409, detail={
            "code": "BUDGET_EXCEEDED",
            "message": "Chi phí hiện tại đã chạm hoặc vượt ngân sách nhóm. Hãy tạo lại lịch.",
            "total_cost_vnd": server_total_cost, "budget_vnd": budget,
        })

    # 4. Persist Itinerary, ItineraryStop (FREE_VISIT & BOOKED_SLOT), ItineraryLeg, ItineraryVersion
    itinerary = Itinerary(
        id=str(uuid4()),
        user_id=user.id,
        origin_latitude=payload.trip_request.origin.latitude,
        origin_longitude=payload.trip_request.origin.longitude,
        destination_latitude=payload.trip_request.destination.latitude,
        destination_longitude=payload.trip_request.destination.longitude,
        city="Ho Chi Minh City",
        planned_date=as_aware(payload.trip_request.start_at).date(),
        start_time=_as_utc(payload.trip_request.start_at),
        return_deadline=_as_utc(payload.trip_request.end_at),
        start_at=_as_utc(payload.trip_request.start_at),
        end_at=_as_utc(payload.trip_request.end_at),
        group_size=payload.trip_request.group_size,
        budget_vnd=payload.trip_request.budget_vnd,
        travel_mode=payload.trip_request.travel_mode,
        target_intents=payload.trip_request.normalized_intent_weights(),
        current_version=1,
        version=1,
        data_version=payload.plan.data_version,
        network_version=payload.plan.network_version,
        status=ItineraryStatus.FEASIBLE.value,
        estimated_cost_vnd=server_total_cost,
        data_mode="real" if payload.trip_request.require_verified else "mixed",
        constraints={
            "m5_idempotency_key": payload.idempotency_key,
            "m5_plan_id": payload.plan.plan_id,
            "m5_utility": payload.plan.utility.model_dump(mode="json"),
            "buffer_min": payload.trip_request.buffer_min,
            "must_visit_poi_ids": payload.trip_request.must_visit_poi_ids,
            "must_visit_experience_ids": payload.trip_request.must_visit_experience_ids,
            "origin_label": payload.trip_request.origin.label,
            "destination_label": payload.trip_request.destination.label,
            "trip_request": payload.trip_request.model_dump(mode="json"),  # private: it says who the traveler goes with
        },
    )
    db.add(itinerary)
    db.flush()

    stop_by_stop_id: dict[str, ItineraryStop] = {}
    stop_id_map: dict[str, ItineraryStop] = {}
    stops_snapshot: list[dict] = []
    for idx, (stop, cost) in enumerate(zip(payload.plan.stops, stop_costs), start=1):
        poi = pois[stop.poi_id]
        exp = verified_experiences[stop.experience_id] if stop.stop_kind == "BOOKED_SLOT" else None
        db_stop_type = StopType.EXPERIENCE_SLOT.value if stop.stop_kind == "BOOKED_SLOT" else StopType.POI_VISIT.value
        row = ItineraryStop(
            id=str(uuid4()),
            itinerary_id=itinerary.id,
            stop_type=db_stop_type,
            experience_id=stop.experience_id if stop.stop_kind == "BOOKED_SLOT" else None,
            slot_id=stop.slot_id if stop.stop_kind == "BOOKED_SLOT" else None,
            poi_id=stop.poi_id,
            entrance_id=stop.entrance_id,
            stop_order=idx,
            position=idx,
            arrival_at=_as_utc(stop.arrival_at),
            start_at=_as_utc(stop.service_start_at),
            end_at=_as_utc(stop.departure_at),
            departure_at=_as_utc(stop.departure_at),
            wait_duration_min=int(round(stop.wait_sec / 60.0)),
            activity_duration_min=int(round(stop.service_duration_sec / 60.0)),
            cost_vnd=cost.cost_vnd,
            cost_basis=cost.basis,
            price_level=None if exp else visit_prices[poi.id].level,
            status="planned",
            is_locked=bool(stop.is_must or stop.is_locked_slot),
            locked=bool(stop.is_must or stop.is_locked_slot),
        )
        db.add(row)
        db.flush()
        stop_by_stop_id[stop.stop_id] = row
        stop_id_map[stop.poi_id] = row
        stops_snapshot.append(
            {
                "stop_id": row.id,
                "stop_kind": stop.stop_kind,
                "poi_id": stop.poi_id,
                "name": (exp.title or exp.name) if exp else poi.name,
                "experience_id": row.experience_id,
                "slot_id": row.slot_id,
                "entrance_id": row.entrance_id,
                "arrival_at": row.arrival_at.isoformat(),
                "departure_at": row.departure_at.isoformat(),
                "cost_vnd": stop_cost(row)[1],
                "cost_basis": row.cost_basis,
                "price_level": row.price_level,
            }
        )

    # Persist stop-to-stop ItineraryLeg records
    leg_order = 1
    for leg in payload.plan.legs:
        from_row = stop_id_map.get(leg.from_id)
        to_row = stop_id_map.get(leg.to_id)
        if from_row is None or to_row is None or from_row.id == to_row.id:
            continue
        db.add(
            ItineraryLeg(
                id=str(uuid4()),
                itinerary_id=itinerary.id,
                itinerary_version=1,
                leg_order=leg_order,
                from_stop_id=from_row.id,
                to_stop_id=to_row.id,
                from_entrance_id=leg.from_entrance_id,
                to_entrance_id=leg.to_entrance_id,
                travel_mode=leg.travel_mode,
                departure_at=_as_utc(leg.departure_at),
                distance_m=leg.distance_m,
                duration_s=leg.duration_sec,
                status=LegStatus.OK.value if leg.status == "ok" else LegStatus.FALLBACK_HAVERSINE.value,
                polyline=json.dumps(leg.polyline) if leg.polyline else None,
                data_version=payload.plan.data_version,
                network_version=leg.network_version,
            )
        )
        leg_order += 1

    db.add(
        ItineraryVersion(
            id=str(uuid4()),
            itinerary_id=itinerary.id,
            version_number=1,
            stops_snapshot=stops_snapshot,
            total_cost_vnd=server_total_cost,
            total_travel_time_s=payload.plan.total_travel_sec,
            preserved_intents_ratio=payload.plan.utility.fit_score,
            data_version=payload.plan.data_version,
            network_version=payload.plan.network_version,
        )
    )

    # 5. Create 15-minute transactional Booking holds for BOOKED_SLOT stops (server-calculated amount!)
    holds_out: list[M5HoldResultItem] = []
    if payload.confirm_hold and booked_stops:
        hold_until = now + timedelta(minutes=_HOLD_TTL_MINUTES)
        for stop in booked_stops:
            assert stop.slot_id is not None and stop.experience_id is not None
            slot = locked_slots[stop.slot_id]
            exp = verified_experiences[stop.experience_id]
            stop_row = stop_by_stop_id[stop.stop_id]
            booking_amount = slot_costs[slot.id].cost_vnd
            booking = Booking(
                id=str(uuid4()),
                user_id=user.id,
                provider_id=exp.provider_id,
                itinerary_id=itinerary.id,
                itinerary_stop_id=stop_row.id,
                experience_id=exp.id,
                slot_id=slot.id,
                quantity=payload.trip_request.group_size,
                amount_vnd=booking_amount,
                currency="VND",
                status="pending_provider",
                hold_expires_at=hold_until,
                created_at=now,
                updated_at=now,
            )
            db.add(booking)
            db.flush()
            # The slot keeps its version: held seats are counted apart, and its sources approve that version only.
            db.add(
                BookingEvent(
                    id=str(uuid4()),
                    booking_id=booking.id,
                    actor_user_id=user.id,
                    event_type="m5_hold_created",
                    from_status=None,
                    to_status=booking.status,
                    details={"idempotency_key": payload.idempotency_key, "plan_id": payload.plan.plan_id},
                    created_at=now,
                )
            )
            db.add(
                AuditLog(
                    id=str(uuid4()),
                    actor_id=user.id,
                    action="m5.select_and_hold",
                    target_type="booking",
                    target_id=booking.id,
                    details={"slot_id": slot.id, "quantity": booking.quantity, "itinerary_id": itinerary.id},
                    created_at=now,
                )
            )
            holds_out.append(
                M5HoldResultItem(
                    booking_id=booking.id,
                    slot_id=slot.id,
                    experience_id=exp.id,
                    quantity=booking.quantity,
                    amount_vnd=booking.amount_vnd,
                    status=booking.status,
                    hold_expires_at=booking.hold_expires_at,
                    slot_version=int(slot.version),
                )
            )

    db.commit()
    return M5SelectHoldResponse(
        itinerary_id=itinerary.id,
        plan_id=payload.plan.plan_id,
        itinerary_version=itinerary.current_version,
        idempotency_key=payload.idempotency_key,
        reused_existing=False,
        holds=holds_out,
        data_version=itinerary.data_version,
        network_version=itinerary.network_version,
        selection_event={
            "selectedPlanId": itinerary.id,
            "planVersion": itinerary.current_version,
            "selectedPOIId": payload.plan.stops[0].poi_id if payload.plan.stops else None,
            "selectedEntranceId": payload.plan.stops[0].entrance_id if payload.plan.stops else None,
        },
    )


def replan_remaining_itinerary(
    db: Session,
    user: User,
    itinerary_id: str,
    payload: M5ReplanRequest,
) -> M5ReplanResponse:
    """M5-20: Replan remaining stops while strictly preserving completed stops & confirmed bookings."""
    itinerary = db.scalar(
        select(Itinerary)
        .where(Itinerary.id == itinerary_id)
        .options(selectinload(Itinerary.stops).selectinload(ItineraryStop.poi))
    )
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found."})
    if itinerary.user_id != user.id:
        raise HTTPException(status_code=403, detail={"code": "ITINERARY_FORBIDDEN", "message": "Access denied."})

    ordered_stops = sorted(itinerary.stops, key=lambda s: s.stop_order)
    completed_set = set(payload.completed_stop_ids) | {s.id for s in ordered_stops if s.status == "completed"}

    # Active/confirmed bookings on this itinerary are IMMUTABLE — never auto-cancel or mutate!
    live_bookings = db.scalars(
        select(Booking).where(Booking.itinerary_id == itinerary.id, Booking.status.in_(LIVE_STATUSES))
    ).all()
    booked_slot_ids = {b.slot_id for b in live_bookings if b.slot_id}
    booked_stop_ids = {b.itinerary_stop_id for b in live_bookings if b.itinerary_stop_id}

    completed_stops = [s for s in ordered_stops if s.id in completed_set]
    remaining_existing = [s for s in ordered_stops if s.id not in completed_set]

    # Determine replan start location & start time (delay-aware)
    if payload.current_latitude is not None and payload.current_longitude is not None:
        start_lat, start_lon = payload.current_latitude, payload.current_longitude
        start_label = "Vị trí hiện tại"
    elif completed_stops and completed_stops[-1].poi is not None:
        last_done = completed_stops[-1]
        start_lat, start_lon = last_done.poi.latitude, last_done.poi.longitude
        start_label = last_done.poi.name
    else:
        first_poi = next((s.poi for s in ordered_stops if s.poi is not None), None)
        start_lat = itinerary.origin_latitude if itinerary.origin_latitude is not None else (first_poi.latitude if first_poi else 10.7769)
        start_lon = itinerary.origin_longitude if itinerary.origin_longitude is not None else (first_poi.longitude if first_poi else 106.7009)
        start_label = (itinerary.constraints or {}).get("origin_label") or "Xuất phát"

    base_start = as_aware(payload.current_time) if payload.current_time else (
        as_aware(completed_stops[-1].departure_at) if completed_stops else as_aware(itinerary.start_at)
    )
    replan_start = base_start + timedelta(minutes=payload.delay_min)
    replan_end = as_aware(payload.new_end_at) if payload.new_end_at else as_aware(itinerary.return_deadline or itinerary.end_at)
    spent_cost = sum(stop_cost(s)[1] or 0 for s in completed_stops)
    total_budget = payload.new_budget_vnd if payload.new_budget_vnd is not None else int(itinerary.budget_vnd)
    remaining_budget = max(0, total_budget - spent_cost)

    # The whole request of a Top 5 trip; older trips do not have it.
    saved = (itinerary.constraints or {}).get("trip_request") or {}
    removed = set(payload.remove_poi_ids)
    asked_pois = set(saved.get("must_visit_poi_ids", [])) - removed
    asked_slots = {lock["slot_id"] for lock in saved.get("locked_slots", [])}

    # Preserve locked slots, confirmed bookings & the places the traveler asked for in remaining stops
    locked_slots_list: list[SlotLock] = []
    must_pois: list[str] = list(payload.add_must_poi_ids)
    excluded_pois: list[str] = [s.poi_id for s in completed_stops] + list(payload.remove_poi_ids)

    for s in remaining_existing:
        is_booked = (s.id in booked_stop_ids) or (s.slot_id in booked_slot_ids)
        is_explicit_lock = s.slot_id in set(payload.locked_slot_ids) or (s.slot_id in asked_slots and s.poi_id not in removed)
        if is_booked or is_explicit_lock:
            if s.poi_id in excluded_pois:
                excluded_pois.remove(s.poi_id)
            if s.slot_id:
                locked_slots_list.append(SlotLock(poi_id=s.poi_id, experience_id=s.experience_id, slot_id=s.slot_id))
            elif s.poi_id not in must_pois:
                must_pois.append(s.poi_id)
        elif s.poi_id in asked_pois or (not s.slot_id and (s.is_locked or s.locked) and s.poi_id not in removed):
            must_pois.append(s.poi_id)
    must_pois = list(dict.fromkeys(must_pois))
    must_experiences = [
        s.experience_id for s in remaining_existing
        if s.experience_id in saved.get("must_visit_experience_ids", []) and s.poi_id not in removed
    ]

    buffer_min = int((itinerary.constraints or {}).get("buffer_min", 0))
    failure = None
    if replan_end <= replan_start or (replan_end - replan_start).total_seconds() <= buffer_min * 60:
        failure = "DELAY_EXCEEDS_RETURN_DEADLINE"
    elif reaches_budget(spent_cost, total_budget):
        failure = "BUDGET_EXCEEDED"
    elif total_budget == 0 and any(stop_cost(s)[0] != "free" for s in completed_stops):
        failure = "ZERO_BUDGET_REQUIRES_FREE"
    if failure:
        return M5ReplanResponse(
            itinerary_id=itinerary.id,
            base_version=itinerary.current_version,
            applied=False,
            feasible=False,
            preview_plan=None,
            diff=M5ReplanDiff(
                preserved_completed_stop_ids=[s.id for s in completed_stops],
                preserved_booked_slot_ids=sorted(booked_slot_ids),
                reasons=[failure],
            ),
            infeasibility_reasons=[failure],
        )

    protected_pois = set(must_pois) | {lk.poi_id for lk in locked_slots_list if lk.poi_id}
    # The places to leave out now come first: the list is limited.
    left_out = dict.fromkeys(p for p in [*excluded_pois, *saved.get("excluded_poi_ids", [])] if p not in protected_pois)
    largest_intents = sorted(((tag, w) for tag, w in (itinerary.target_intents or {}).items() if w > 0), key=lambda item: -item[1])[:20]
    dest_lat = itinerary.destination_latitude if itinerary.destination_latitude is not None else start_lat
    dest_lon = itinerary.destination_longitude if itinerary.destination_longitude is not None else start_lon
    req = StructuredTripRequest(**{key: value for key, value in saved.items() if key != "taste"} | dict(
        origin=GeoPoint(latitude=start_lat, longitude=start_lon, label=start_label),
        destination=GeoPoint(latitude=dest_lat, longitude=dest_lon, label=(itinerary.constraints or {}).get("destination_label")),
        start_at=replan_start,
        end_at=replan_end,
        group_size=itinerary.group_size,
        budget_vnd=remaining_budget,
        travel_mode=itinerary.travel_mode if itinerary.travel_mode in {"walking", "motorcycle", "car", "driving", "transit"} else "motorcycle",
        intent_weights=dict(largest_intents) or {"general": 1.0},
        must_visit_poi_ids=must_pois,
        must_visit_experience_ids=must_experiences,
        locked_slots=locked_slots_list,
        excluded_poi_ids=list(left_out)[:100],
        buffer_min=buffer_min,
        min_stops=1,
        max_stops=min(8, max(1, min(6, len(remaining_existing) + len(payload.add_must_poi_ids) + 1), len(protected_pois))),
        verify_final_routes=True,
    ))
    if saved.get("taste"):
        # Not validated: a code retired later must not stop the replan.
        req = req.model_copy(update={"taste": TripTaste.model_construct(**saved["taste"])})
    repository = ExperienceRepository(db)
    meals = [s for s in completed_stops if is_main_meal(s.poi, repository.insight(s.poi_id))]
    if meals:
        req = req.after_meal(min(max(as_aware(s.departure_at) for s in meals), replan_start))

    # A booked amount already covers the group. A later catalogue change must
    # neither price the booking again per guest nor remove it from the preview.
    booked_prices = {}
    for row in remaining_existing:
        if row.slot_id in booked_slot_ids:
            basis, amount = stop_cost(row)
            booked_prices[row.slot_id] = StopPricing(
                price_per_group_vnd=amount or 0, basis=basis, level=row.price_level,
            )
    opt = optimize_top5_from_db(db, req, booked_slot_ids=frozenset(booked_slot_ids), booked_prices=booked_prices)
    if not opt.plans:
        return M5ReplanResponse(
            itinerary_id=itinerary.id,
            base_version=itinerary.current_version,
            applied=False,
            feasible=False,
            preview_plan=None,
            diff=M5ReplanDiff(
                preserved_completed_stop_ids=[s.id for s in completed_stops],
                preserved_booked_slot_ids=sorted(booked_slot_ids),
                reasons=opt.infeasibility_reasons or ["NO_FEASIBLE_REPLAN"],
            ),
            infeasibility_reasons=opt.infeasibility_reasons or ["NO_FEASIBLE_REPLAN"],
            notices=opt.notices,
        )

    best = opt.plans[0]
    old_rem_pois = [s.poi_id for s in remaining_existing]
    new_rem_pois = [s.poi_id for s in best.stops]
    added = [p for p in new_rem_pois if p not in old_rem_pois]
    removed = [p for p in old_rem_pois if p not in new_rem_pois]
    old_costs = [stop_cost(s) for s in remaining_existing]
    exact_costs = not (best.cost_estimated or best.unknown_price_count) and all(
        basis in ("listed", "free") for basis, _ in old_costs
    )
    old_end = max((as_aware(s.departure_at) for s in remaining_existing), default=replan_start)
    ret_delta_min = int(round((as_aware(best.estimated_return_at) - old_end).total_seconds() / 60.0))

    reasons: list[str] = []
    if payload.delay_min > 0:
        reasons.append(f"REPLAN_AFTER_DELAY_{payload.delay_min}M")
    if booked_slot_ids:
        reasons.append("CONFIRMED_BOOKINGS_PRESERVED")
    if completed_stops:
        reasons.append("COMPLETED_STOPS_LOCKED")

    diff = M5ReplanDiff(
        preserved_completed_stop_ids=[s.id for s in completed_stops],
        preserved_booked_slot_ids=sorted(booked_slot_ids),
        added_poi_ids=added,
        removed_poi_ids=removed,
        retimed_stop_ids=[s.stop_id for s in best.stops],
        cost_delta_vnd=best.total_cost_vnd - sum(cost for _, cost in old_costs) if exact_costs else None,
        travel_delta_sec=best.total_travel_sec,
        return_time_delta_min=ret_delta_min,
        reasons=reasons,
    )

    new_version: int | None = None
    if payload.apply_changes:
        # Remove only uncompleted, unbooked stops; keep completed & booked stops untouched!
        kept_booked = [s for s in remaining_existing if s.id in booked_stop_ids]
        for s in remaining_existing:
            if s.id not in booked_stop_ids:
                db.delete(s)
        db.flush()

        # Two-phase stop_order renumbering prevents UniqueConstraint("itinerary_id", "stop_order") collisions!
        temp_offset = 10_000
        for idx, s in enumerate(completed_stops + kept_booked, start=1):
            s.stop_order = temp_offset + idx
            s.position = temp_offset + idx
        db.flush()

        kept_booked_by_slot = {s.slot_id: s for s in kept_booked}
        final_rows: list[ItineraryStop] = []
        for idx, s in enumerate(completed_stops, start=1):
            s.status = "completed"
            s.stop_order = idx
            s.position = idx
            final_rows.append(s)
        next_order = len(completed_stops) + 1
        for stop in best.stops:
            if stop.slot_id in kept_booked_by_slot:
                kept_row = kept_booked_by_slot.pop(stop.slot_id)
                kept_row.stop_order = next_order
                kept_row.position = next_order
                final_rows.append(kept_row)
            else:
                db_stop_type = StopType.EXPERIENCE_SLOT.value if stop.stop_kind == "BOOKED_SLOT" else StopType.POI_VISIT.value
                new_row = ItineraryStop(
                    id=str(uuid4()),
                    itinerary_id=itinerary.id,
                    stop_type=db_stop_type,
                    experience_id=stop.experience_id if stop.stop_kind == "BOOKED_SLOT" else None,
                    slot_id=stop.slot_id if stop.stop_kind == "BOOKED_SLOT" else None,
                    poi_id=stop.poi_id,
                    entrance_id=stop.entrance_id,
                    stop_order=next_order,
                    position=next_order,
                    arrival_at=_as_utc(stop.arrival_at),
                    start_at=_as_utc(stop.service_start_at),
                    end_at=_as_utc(stop.departure_at),
                    departure_at=_as_utc(stop.departure_at),
                    wait_duration_min=int(round(stop.wait_sec / 60.0)),
                    activity_duration_min=int(round(stop.service_duration_sec / 60.0)),
                    cost_vnd=stop.cost_vnd or 0,
                    cost_basis=stop.cost_basis,
                    price_level=stop.price_level,
                    status="planned",
                    is_locked=bool(stop.is_must or stop.is_locked_slot),
                    locked=bool(stop.is_must or stop.is_locked_slot),
                )
                db.add(new_row)
                final_rows.append(new_row)
            next_order += 1
        for leftover in kept_booked_by_slot.values():
            leftover.stop_order = next_order
            leftover.position = next_order
            final_rows.append(leftover)
            next_order += 1

        new_version = int(itinerary.current_version or 1) + 1
        if payload.new_budget_vnd is not None or payload.new_end_at is not None:
            itinerary.budget_vnd = total_budget
            itinerary.end_at = itinerary.return_deadline = _as_utc(replan_end)
            if saved:
                itinerary.constraints = {
                    **itinerary.constraints, "trip_request": {
                        **saved, "budget_vnd": total_budget, "end_at": replan_end.isoformat(),
                    },
                }
        itinerary.current_version = new_version
        itinerary.version = new_version
        itinerary.estimated_cost_vnd = trip_cost(map(stop_cost, final_rows))["estimated_cost_vnd"]
        completed_snap = [
            {
                "stop_id": s.id,
                "poi_id": s.poi_id,
                "status": "completed",
                "cost_vnd": stop_cost(s)[1],
                "cost_basis": stop_cost(s)[0],
                "arrival_at": as_aware(s.arrival_at).isoformat(),
                "departure_at": as_aware(s.departure_at).isoformat(),
            }
            for s in completed_stops
        ]
        db.add(
            ItineraryVersion(
                id=str(uuid4()),
                itinerary_id=itinerary.id,
                version_number=new_version,
                stops_snapshot=completed_snap + [
                    # Worked out on reading, so a withdrawn story is no longer quoted.
                    s.model_dump(mode="json", exclude={"taste_reasons", "taste_caution", "diet_note"}) | {
                        # From the saved row: a booked stop keeps its price when the catalog changes.
                        "cost_basis": stop_cost(row)[0], "cost_vnd": stop_cost(row)[1], "price_level": row.price_level,
                        "cost_unknown": stop_cost(row)[1] is None,
                    }
                    for s, row in zip(best.stops, final_rows[len(completed_stops):])
                ],
                total_cost_vnd=itinerary.estimated_cost_vnd,
                total_travel_time_s=best.total_travel_sec,
                preserved_intents_ratio=best.utility.fit_score,
                data_version=best.data_version,
                network_version=best.network_version,
            )
        )
        db.commit()

    return M5ReplanResponse(
        itinerary_id=itinerary.id,
        base_version=itinerary.current_version if not payload.apply_changes else (itinerary.current_version - 1),
        new_version=new_version,
        applied=payload.apply_changes,
        feasible=True,
        preview_plan=best,
        diff=diff,
        notices=opt.notices,
    )


def evaluate_departure_grid(
    db: Session,
    payload: M5DepartureGridRequest,
) -> M5DepartureGridResponse:
    """M5-21: Evaluate discrete departure-time grid against wait, deadline, and utility."""
    earliest = as_aware(payload.earliest_departure)
    latest = as_aware(payload.latest_departure)
    if latest < earliest:
        raise HTTPException(status_code=422, detail={"code": "INVALID_GRID", "message": "latest_departure must be >= earliest_departure."})

    entries: list[M5DepartureGridEntry] = []
    cursor = earliest
    max_points = 16
    while cursor <= latest and len(entries) < max_points:
        if cursor >= as_aware(payload.trip_request.end_at):
            entries.append(
                M5DepartureGridEntry(
                    departure_at=cursor,
                    feasible=False,
                    infeasibility_reasons=["DEPARTURE_AFTER_DEADLINE"],
                )
            )
        else:
            trial_req = payload.trip_request.model_copy(
                update={"start_at": cursor, "verify_final_routes": False, "time_budget_ms": 800}
            )
            res = optimize_top5_from_db(db, trial_req)
            if res.plans:
                top = res.plans[0]
                entries.append(
                    M5DepartureGridEntry(
                        departure_at=cursor,
                        feasible=True,
                        total_utility=top.utility.total_utility,
                        total_wait_sec=top.total_wait_sec,
                        total_travel_sec=top.total_travel_sec,
                        estimated_return_at=top.estimated_return_at,
                    )
                )
            else:
                entries.append(
                    M5DepartureGridEntry(
                        departure_at=cursor,
                        feasible=False,
                        infeasibility_reasons=res.infeasibility_reasons,
                    )
                )
        cursor += timedelta(minutes=payload.step_min)

    feasible_entries = [e for e in entries if e.feasible]
    best_dep = (
        max(feasible_entries, key=lambda e: (e.total_utility or 0.0, -(e.total_wait_sec or 0))).departure_at
        if feasible_entries
        else None
    )
    latest_feas = feasible_entries[-1].departure_at if feasible_entries else None
    return M5DepartureGridResponse(
        entries=entries,
        best_grid_departure=best_dep,
        latest_feasible_departure=latest_feas,
        is_grid_search_only=True,
    )


def evaluate_eta_uncertainty(payload: M5EtaUncertaintyRequest) -> M5EtaUncertaintyResponse:
    """M5-22 (P1): Correlated travel-time scenario check; strictly gated on local calibration."""
    end_at = as_aware(payload.trip_request.end_at)
    start_at = as_aware(payload.trip_request.start_at)
    base_return = as_aware(payload.plan.estimated_return_at)
    base_travel = payload.plan.total_travel_sec
    buffer_sec = payload.trip_request.buffer_min * 60

    feasible = 0
    total = max(1, len(payload.scenario_multipliers))
    max_overrun_sec = 0.0
    for mult in payload.scenario_multipliers:
        # Correlated stretch across all travel legs in the itinerary
        extra_travel = max(0.0, (mult - 1.0) * base_travel)
        projected_return = base_return + timedelta(seconds=extra_travel)
        slack_sec = (end_at - projected_return).total_seconds()
        if slack_sec >= buffer_sec:
            feasible += 1
        else:
            max_overrun_sec = max(max_overrun_sec, buffer_sec - slack_sec)

    prob = round(feasible / total, 4)
    rec_buffer = max(payload.trip_request.buffer_min, int(math.ceil(max_overrun_sec / 60.0)) + 5)

    # Gate: only display P(on-time) when local GPS calibration passes with >= 50 held-out samples
    calibrated = bool(payload.calibration_passed and payload.calibration_sample_count >= 50)
    if calibrated:
        return M5EtaUncertaintyResponse(
            probability_on_time=prob,
            display_probability=True,
            recommended_buffer_min=rec_buffer,
            feasible_scenarios=feasible,
            total_scenarios=total,
            calibration_status="calibrated",
            disclaimer="Xác suất đúng giờ được tính trên tập kịch bản tương quan đã hiệu chỉnh.",
        )
    return M5EtaUncertaintyResponse(
        probability_on_time=None,
        display_probability=False,
        recommended_buffer_min=rec_buffer,
        feasible_scenarios=feasible,
        total_scenarios=total,
        calibration_status="uncalibrated_buffer_fallback",
        disclaimer=(
            "Chưa đủ dữ liệu GPS địa phương để hiệu chỉnh xác suất đúng giờ; "
            f"hệ thống ẩn P(on-time) và đề xuất dự phòng buffer tối thiểu {rec_buffer} phút."
        ),
    )


def solve_road_trip_scdp(payload: M5RoadTripRequest) -> M5RoadTripResponse:
    """M5-23 (P2): Sequential Corridor Dynamic Programming (S-CDP) for multi-day road trips."""
    # Sort strictly in forward chainage order along corridor
    ordered = sorted(payload.candidates, key=lambda c: (c.day_index, c.chainage_km, c.poi_id))
    selected: list[M5RoadTripStopSpec] = []
    remaining_budget = payload.shared_budget_vnd
    lodging_nights = 0

    for day in range(1, payload.total_days + 1):
        day_cands = [c for c in ordered if c.day_index == day]
        need_lodging = day < payload.total_days
        # DP over chainage-ordered candidates on this day: state = (idx, time_used_min) -> (utility, cost, chosen)
        # Keep Pareto-pruned frontier per candidate index for exact forward progression
        time_cap = payload.daily_time_budget_min
        lodgings = [c for c in day_cands if c.is_lodging]
        non_lodgings = [c for c in day_cands if not c.is_lodging]

        chosen_lodging: M5RoadTripStopSpec | None = None
        if need_lodging and lodgings:
            affordable = [l for l in lodgings if l.cost_vnd <= remaining_budget]
            if affordable:
                chosen_lodging = max(affordable, key=lambda l: (l.utility_score, -l.cost_vnd))
                remaining_budget -= chosen_lodging.cost_vnd
                lodging_nights += 1

        # Forward DP along non-lodging chainage stops
        # dp[i] = best (utility, cost, time_used, chainage_km, list_of_stops) ending at stop i
        dp: list[tuple[float, int, float, float, list[M5RoadTripStopSpec]]] = [
            (0.0, 0, 0.0, 0.0, [])
        ]
        for cand in non_lodgings:
            new_entries = list(dp)
            for u_prev, c_prev, t_prev, km_prev, seq_prev in dp:
                if cand.chainage_km < km_prev:
                    continue
                drive_min = ((cand.chainage_km - km_prev) / payload.avg_speed_kmh) * 60.0
                t_next = t_prev + drive_min + cand.duration_min
                c_next = c_prev + cand.cost_vnd
                if t_next <= time_cap and c_next <= remaining_budget:
                    new_entries.append((u_prev + cand.utility_score, c_next, t_next, cand.chainage_km, seq_prev + [cand]))
            # Keep top-32 states by utility then lower time/cost
            new_entries.sort(key=lambda s: (-s[0], s[2], s[1]))
            dp = new_entries[:32]

        best_day = max(dp, key=lambda s: (s[0], -s[1]))
        selected.extend(best_day[4])
        remaining_budget -= best_day[1]
        if chosen_lodging is not None:
            selected.append(chosen_lodging)

    total_cost = sum(s.cost_vnd for s in selected)
    total_util = round(sum(s.utility_score for s in selected), 4)
    return M5RoadTripResponse(
        corridor_id=payload.corridor_id,
        algorithm="S-CDP",
        enabled_for_production=False,
        pilot_accepted=False,
        selected_stops=selected,
        total_cost_vnd=total_cost,
        total_utility=total_util,
        lodging_nights_covered=lodging_nights,
        disclaimer="Mở rộng P2 (Road Trip S-CDP dọc tuyến): chưa bật nghiệm thu nội đô.",
    )


def evaluate_ev_plan(payload: M5EvPlanRequest) -> M5EvPlanResponse:
    """M5-24 (P2): Per-leg EV SOC, plug compatibility, charge duration & meal-during-charge check."""
    soc_pct = payload.initial_soc_pct
    results: list[M5EvLegResult] = []
    all_feasible = True

    for leg in payload.legs:
        used_kwh = leg.distance_km * payload.consumption_kwh_per_km
        used_pct = (used_kwh / payload.battery_capacity_kwh) * 100.0
        arrival_soc = round(soc_pct - used_pct, 2)
        if arrival_soc < payload.min_soc_pct:
            all_feasible = False
            results.append(
                M5EvLegResult(
                    from_label=leg.from_label,
                    to_label=leg.to_label,
                    arrival_soc_pct=arrival_soc,
                    departure_soc_pct=arrival_soc,
                    feasible=False,
                    reason=f"SOC_BELOW_MIN ({arrival_soc}% < {payload.min_soc_pct}%)",
                )
            )
            soc_pct = arrival_soc
            continue

        charged_kwh = 0.0
        charge_min = 0
        dep_soc = arrival_soc
        meal_verified = False
        reason: str | None = None

        if leg.charger_available_kwh and leg.charger_power_kw:
            if leg.charger_plug and leg.charger_plug != payload.vehicle_plug:
                reason = f"PLUG_INCOMPATIBLE ({leg.charger_plug} != {payload.vehicle_plug})"
            elif not leg.charger_verified:
                reason = "CHARGER_AVAILABILITY_UNVERIFIED"
            else:
                room_kwh = ((100.0 - arrival_soc) / 100.0) * payload.battery_capacity_kwh
                charged_kwh = round(min(room_kwh, leg.charger_available_kwh), 2)
                charge_min = int(math.ceil((charged_kwh / leg.charger_power_kw) * 60.0))
                dep_soc = round(min(100.0, arrival_soc + (charged_kwh / payload.battery_capacity_kwh) * 100.0), 2)
                meal_verified = bool(leg.meal_available_during_charge and leg.charger_verified)

        results.append(
            M5EvLegResult(
                from_label=leg.from_label,
                to_label=leg.to_label,
                arrival_soc_pct=arrival_soc,
                charged_kwh=charged_kwh,
                charge_duration_min=charge_min,
                departure_soc_pct=dep_soc,
                feasible=True,
                meal_during_charge_verified=meal_verified,
                reason=reason,
            )
        )
        soc_pct = dep_soc

    return M5EvPlanResponse(
        feasible=all_feasible,
        live_charger_status_supported=False,
        legs=results,
        final_soc_pct=round(soc_pct, 2),
        disclaimer="Mở rộng P2 (EV): không cam kết tình trạng trạm sạc thời gian thực chưa xác minh.",
    )
