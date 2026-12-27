"""Owner-approved collaboration for itinerary stop lists."""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.adapters.routing.provider import MockRoutingProvider, NoRouteFound, RouteEstimate, RoutingProviderError
from app.core.enums import ItineraryStatus, PriceBasis
from app.models.entities import (
    Booking,
    Experience,
    ExperienceSlot,
    Itinerary,
    ItineraryEditProposal,
    ItineraryStop,
    ItineraryVersion,
    POI,
    User,
)
from app.repositories.experience_repository import ExperienceRepository
from app.services.availability_service import AvailabilityService
from app.services.m5.candidates import visiting_windows
from app.services.m5.cost import StopPricing, compute_stop_cost
from app.services.m5.simulator import MIN_MEAL_GAP, TimeInterval
from app.services.m5.taste import interests_met, is_main_meal
from app.services.pilot_area import is_pilot_location
from app.services.place_facts import slot_cost_basis, stop_cost, trip_cost
from app.services.place_insights import schedulable_statuses
from app.services.planner_service import PlannerService, as_aware
from app.services.routing_service import RoutingService

logger = logging.getLogger("urbannexa.collaboration")

# What a proposal names a stop by: (experience, slot) for a time slot, (stop,) for a free visit already in the trip.
StopKey = tuple[str, ...]

LIVE_BOOKING_STATUSES = (
    "pending_provider",
    "awaiting_payment",
    "confirmed",
    "cancellation_requested",
)


class CollaborationError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class _ProposalExpired(Exception):
    """The persisted proposal no longer fits current itinerary/catalog facts."""


@dataclass(frozen=True)
class _CandidateStop:
    poi: POI
    experience: Experience | None
    # The columns of the saved stop that follow from the proposal.
    values: dict


def _not_found() -> CollaborationError:
    return CollaborationError("ITINERARY_NOT_FOUND", "The itinerary or collaboration invite was not found.", 404)


def _require_traveler(user: User) -> None:
    if user.role != "traveler" or not user.is_active:
        raise CollaborationError("TRAVELER_ACCOUNT_REQUIRED", "An active traveler account is required.", 403)


def _require_owner(itinerary: Itinerary, owner: User) -> None:
    _require_traveler(owner)
    if itinerary.user_id != owner.id:
        raise CollaborationError("ITINERARY_FORBIDDEN", "Only the itinerary owner can manage collaboration.", 403)


def _load_itinerary(db: Session, itinerary_id: str, *, lock: bool = False) -> Itinerary:
    query = select(Itinerary).where(Itinerary.id == itinerary_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    itinerary = db.scalar(query)
    if itinerary is None:
        raise _not_found()
    return itinerary


def _load_stops(db: Session, itinerary_id: str, *, lock: bool = False) -> list[ItineraryStop]:
    query = select(ItineraryStop)
    if lock:
        query = query.with_for_update(of=ItineraryStop)
    return list(db.scalars(
        query
        .where(ItineraryStop.itinerary_id == itinerary_id)
        .options(
            joinedload(ItineraryStop.experience).joinedload(Experience.poi), joinedload(ItineraryStop.slot), joinedload(ItineraryStop.poi),
        )
        .order_by(ItineraryStop.stop_order)
    ).all())


def proposal_summary(proposal: ItineraryEditProposal) -> dict:
    return {
        "id": proposal.id,
        "itinerary_id": proposal.itinerary_id,
        "proposer_id": proposal.proposer_id,
        "proposer_name": proposal.proposer.display_name if proposal.proposer else None,
        "base_version": proposal.base_version,
        "proposed_stops": proposal.proposed_stops,
        "status": proposal.status,
        "reviewed_by": proposal.reviewed_by,
        "reviewer_name": proposal.reviewer.display_name if proposal.reviewer else None,
        "created_at": proposal.created_at,
        "reviewed_at": proposal.reviewed_at,
    }


def create_invite(db: Session, itinerary_id: str, owner: User) -> str:
    itinerary = _load_itinerary(db, itinerary_id, lock=True)
    _require_owner(itinerary, owner)
    token = secrets.token_urlsafe(32)
    itinerary.collaboration_token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    db.commit()
    return token


def revoke_invite(db: Session, itinerary_id: str, owner: User) -> None:
    itinerary = _load_itinerary(db, itinerary_id, lock=True)
    _require_owner(itinerary, owner)
    itinerary.collaboration_token_hash = None
    db.commit()


def find_invite_itinerary(db: Session, token: str, *, lock: bool = False) -> Itinerary:
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    query = select(Itinerary).where(Itinerary.collaboration_token_hash == digest)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    itinerary = db.scalar(query)
    if itinerary is None:
        raise CollaborationError("COLLABORATION_INVITE_NOT_FOUND", "This collaboration invite is invalid or has been revoked.", 404)
    return itinerary


def load_invite(db: Session, token: str) -> tuple[Itinerary, dict]:
    itinerary = find_invite_itinerary(db, token)
    snapshot = PlannerService(db).get_itinerary(itinerary.id)
    if snapshot is None:
        raise _not_found()
    protected_stop_ids = set(db.scalars(
        select(ItineraryStop.id).where(
            ItineraryStop.itinerary_id == itinerary.id,
            or_(ItineraryStop.is_locked.is_(True), ItineraryStop.locked.is_(True)),
        )
    ).all())
    active_booking_stop_ids = set(db.scalars(
        select(Booking.itinerary_stop_id).where(
            Booking.itinerary_id == itinerary.id,
            Booking.itinerary_stop_id.is_not(None),
            Booking.status.in_(LIVE_BOOKING_STATUSES),
        )
    ).all())
    for stop in snapshot.get("stops", []):
        stop["locked"] = bool(stop.get("id") in protected_stop_ids or stop.get("id") in active_booking_stop_ids)
    return itinerary, snapshot


def list_proposals(db: Session, itinerary_id: str) -> list[ItineraryEditProposal]:
    return list(db.scalars(
        select(ItineraryEditProposal)
        .where(ItineraryEditProposal.itinerary_id == itinerary_id)
        .options(selectinload(ItineraryEditProposal.proposer), selectinload(ItineraryEditProposal.reviewer))
        .order_by(ItineraryEditProposal.created_at.desc(), ItineraryEditProposal.id.desc())
    ).unique().all())


def _stop_key(stop: ItineraryStop) -> StopKey:
    return (stop.experience_id, stop.slot_id) if stop.slot_id else (stop.id,)


def _is_locked(stop: ItineraryStop) -> bool:
    return bool(stop.is_locked or stop.locked)


def _validate_stops(proposed_stops: list[dict], current: list[ItineraryStop]) -> list[StopKey]:
    limit = max(6, len(current))  # a longer trip can still be reordered
    if not isinstance(proposed_stops, list) or not 1 <= len(proposed_stops) <= limit:
        raise CollaborationError("INVALID_PROPOSED_STOPS", f"A proposal must contain between one and {limit} stops.", 422)
    free_visits = {stop.id for stop in current if not stop.slot_id}
    keys: list[StopKey] = []
    for index, item in enumerate(proposed_stops):
        if not isinstance(item, dict):
            raise CollaborationError("INVALID_PROPOSED_STOPS", f"Stop {index + 1} must be an object.", 422)
        if "stop_id" in item:
            stop_id = item["stop_id"]
            if not isinstance(stop_id, str) or stop_id not in free_visits:
                raise CollaborationError("INVALID_PROPOSED_STOPS", f"Stop {index + 1} is not a free visit of this itinerary.", 422)
            key: StopKey = (stop_id,)
        else:
            experience_id, slot_id = item.get("experience_id"), item.get("slot_id")
            if not isinstance(experience_id, str) or not experience_id or not isinstance(slot_id, str) or not slot_id:
                raise CollaborationError("INVALID_PROPOSED_STOPS", f"Stop {index + 1} needs an experience and time slot.", 422)
            key = (experience_id, slot_id)
        if key[0] in {other[0] for other in keys}:
            raise CollaborationError("DUPLICATE_PROPOSED_STOP", "An experience or place can appear only once in a proposal.", 422)
        keys.append(key)
    return keys


def _check_locked_stops(current: list[ItineraryStop], keys: list[StopKey]) -> None:
    locked = [_stop_key(stop) for stop in current if _is_locked(stop)]
    if [key for key in keys if key in locked] != locked:
        raise CollaborationError("LOCKED_STOPS_CHANGED", "Locked stops must remain in the same relative order and keep their experience and slot.", 422)


def submit_proposal(
    db: Session,
    itinerary_id: str,
    proposer: User,
    base_version: int,
    proposed_stops: list[dict],
    invite_token: str,
) -> ItineraryEditProposal:
    _require_traveler(proposer)
    # Serialize proposal submission with invite rotation/revocation so a command
    # that began before the link was revoked cannot commit after the revocation.
    itinerary = _load_itinerary(db, itinerary_id, lock=True)
    expected_hash = hashlib.sha256(invite_token.encode("utf-8")).hexdigest()
    if itinerary.collaboration_token_hash != expected_hash:
        raise CollaborationError("COLLABORATION_INVITE_NOT_FOUND", "This collaboration invite is invalid or has been revoked.", 404)
    if itinerary.current_version != base_version:
        raise CollaborationError("STALE_ITINERARY_VERSION", "The itinerary changed. Reload it before proposing edits.", 409)
    current = _load_stops(db, itinerary.id)
    keys = _validate_stops(proposed_stops, current)
    _check_locked_stops(current, keys)

    pairs = [key for key in keys if len(key) == 2]
    slot_pairs = set(db.execute(
        select(ExperienceSlot.experience_id, ExperienceSlot.id)
        .join(Experience, Experience.id == ExperienceSlot.experience_id)
        .where(ExperienceSlot.id.in_([slot_id for _, slot_id in pairs]))
    ).all())
    if any(pair not in slot_pairs for pair in pairs):
        raise CollaborationError("INVALID_EXPERIENCE_SLOT", "Every proposed time slot must belong to its experience.", 422)

    proposal = ItineraryEditProposal(
        itinerary_id=itinerary.id,
        proposer_id=proposer.id,
        base_version=base_version,
        proposed_stops=[dict(zip(("experience_id", "slot_id") if len(key) == 2 else ("stop_id",), key)) for key in keys],
        status="pending",
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


@dataclass(frozen=True)
class _Visit:
    """What decides when a proposed stop starts."""

    travel: timedelta
    stay: timedelta
    fixed_start: datetime | None  # a time slot or a locked stop
    is_meal: bool
    is_visit: bool
    windows: tuple[TimeInterval, ...] = ()
    hours_known: bool = False


def _start_times(
    visits: list[_Visit], cursor: datetime, last_meal: tuple[datetime, bool] | None, latest_end: datetime, *, use_guesses: bool = True
) -> list[tuple[datetime, datetime]]:
    """When each stop is reached and starts. Raises _ProposalExpired when the order does not fit.

    `last_meal` is when the last main meal ended, and whether it was a free visit. A guessed window is used only
    when the stops after it still fit, so a guess never refuses an edit.
    """
    if not visits:
        if cursor > latest_end:
            raise _ProposalExpired("The last stop no longer leaves enough time to return by the trip deadline.")
        return []
    visit, rest = visits[0], visits[1:]
    arrival = cursor + visit.travel
    # Two time slots may follow each other as before; the gap is a rule for places visited freely.
    not_before = last_meal[0] + MIN_MEAL_GAP if visit.is_meal and last_meal and (visit.is_visit or last_meal[1]) else arrival

    def rest_from(begin: datetime, guesses: bool) -> list[tuple[datetime, datetime]]:
        end = begin + visit.stay
        return _start_times(rest, end, (end, visit.is_visit) if visit.is_meal else last_meal, latest_end, use_guesses=guesses)

    if visit.fixed_start is not None:
        begin = visit.fixed_start
        if begin < arrival:
            raise _ProposalExpired("The proposed stop order does not fit the available travel time.")
        if begin < not_before:
            raise _ProposalExpired("Main meals need at least three hours between them.")
    else:
        ready = max(arrival, not_before)
        begin = next((at for window in visit.windows if (at := max(ready, window.start_at)) + visit.stay <= window.end_at), None)
        if begin is None and visit.hours_known:
            raise _ProposalExpired("A proposed place is closed at the time this order allows.")
        if not visit.hours_known and begin != ready:
            if begin is None or not use_guesses:
                begin = ready
            else:
                try:
                    rest_from(begin, guesses=False)
                except _ProposalExpired:
                    begin = ready
    return [(arrival, begin), *rest_from(begin, use_guesses)]


def _build_candidates(
    db: Session,
    itinerary: Itinerary,
    keys: list[StopKey],
    current_by_key: dict[StopKey, ItineraryStop],
    preserved_booking_keys: set[StopKey],
) -> tuple[list[_CandidateStop], int, bool]:
    repository = ExperienceRepository(db)
    availability = AvailabilityService()
    routing = RoutingService(db=db)
    start_at = as_aware(itinerary.start_time or itinerary.start_at)
    deadline = as_aware(itinerary.return_deadline or itinerary.end_at)
    if deadline <= start_at or start_at < datetime.now(timezone.utc):
        raise _ProposalExpired("The trip window is no longer valid.")
    latest_return = deadline - timedelta(minutes=(itinerary.constraints or {}).get("buffer_min") or 0)

    experiences = repository.list_experiences(slot_start_at=start_at, slot_end_at=deadline)
    experience_by_id = {experience.id: experience for experience in experiences}

    mode = {"motorcycle": "motorcycle", "car": "driving"}.get(itinerary.travel_mode, itinerary.travel_mode)

    def travel(start: tuple[float, float], end: tuple[float, float], refusal: str) -> RouteEstimate:
        nonlocal routing
        try:
            return routing.get_route(start, end, mode)
        except NoRouteFound as error:
            raise _ProposalExpired(refusal) from error
        except RoutingProviderError as error:
            if "trip_request" not in (itinerary.constraints or {}):
                raise
            # A Top 5 trip may be saved and opened with estimated legs, so it can be edited with them too.
            logger.warning("Routing failed (%s, mode %s): an edit is checked with estimated legs", type(error).__name__, mode)
            routing = MockRoutingProvider()
            return routing.get_route(start, end, mode)

    candidates: list[_CandidateStop] = []
    visits: list[_Visit] = []
    total_cost = 0
    travel_seconds = 0
    unknown_capacity = False
    previous: tuple[float, float] | None = None
    if itinerary.origin_latitude is not None and itinerary.origin_longitude is not None:
        previous = (itinerary.origin_latitude, itinerary.origin_longitude)

    for key in keys:
        current = current_by_key.get(key)
        is_visit = len(key) == 1
        if is_visit:
            experience, poi = None, current.poi
            if poi.catalog_status != "published" or poi.verification_status not in schedulable_statuses():
                raise _ProposalExpired("A proposed place is no longer available in the catalog.")
        else:
            experience_id, slot_id = key
            experience = experience_by_id.get(experience_id)
            # Only new stops are limited to the pilot area.
            if experience is None or (current is None and not is_pilot_location(experience.poi.latitude, experience.poi.longitude)):
                raise _ProposalExpired("A proposed experience is no longer available in the catalog.")
            poi = experience.poi
            slot = next((item for item in experience.slots if item.id == slot_id), None)
            if slot is None:
                raise _ProposalExpired("A proposed time slot is no longer available in the catalog.")
            slot_start, slot_end = as_aware(slot.start_at), as_aware(slot.end_at)
            if slot_start < start_at or slot_end > deadline or slot_end <= slot_start:
                raise _ProposalExpired("A proposed time slot falls outside the trip window.")
            if key in preserved_booking_keys:
                if slot.status in {"unavailable", "cancelled"}:
                    raise _ProposalExpired("A booked time slot is no longer available.")
            else:
                if not availability.can_fit(slot, itinerary.group_size):
                    raise _ProposalExpired("A proposed time slot no longer has enough reported capacity.")
                if experience.verification_status == "verified" and not repository.is_fresh_slot(slot):
                    raise _ProposalExpired("A proposed time slot's verified availability evidence has expired.")
                unknown_capacity = unknown_capacity or not availability.is_capacity_known(slot)

        point = (poi.latitude, poi.longitude)
        leg_time = timedelta()
        if previous is not None:
            leg = travel(previous, point, (
                "The route between proposed stops is no longer feasible." if candidates
                else "The route from the trip origin is no longer feasible."
            ))
            leg_time = timedelta(minutes=leg.duration_min)
            travel_seconds += leg.travel_seconds

        insight = repository.insight(poi.id)
        fixed_start, windows, hours_known = None, (), False
        if is_visit and not _is_locked(current):
            stay = as_aware(current.end_at) - as_aware(current.start_at)
            windows, hours_known = visiting_windows(poi, insight, repository.hours_expired(poi), start_at)
            price = repository.price(poi)
            cost = compute_stop_cost(
                StopPricing(price_per_person_vnd=price.per_person_vnd, basis=price.basis, level=price.level), itinerary.group_size
            )
            values = {"cost_vnd": cost.cost_vnd, "cost_basis": cost.basis, "price_level": price.level}
        else:
            fixed_start, fixed_end = (as_aware(current.start_at), as_aware(current.end_at)) if is_visit else (slot_start, slot_end)
            stay = fixed_end - fixed_start
            if is_visit:
                values = {"cost_vnd": stop_cost(current)[1] or 0}
            else:
                price_vnd = experience.price_vnd * (itinerary.group_size if experience.price_basis == PriceBasis.PER_PERSON.value else 1)
                values = {
                    "activity_duration_min": experience.duration_min, "cost_vnd": price_vnd, "cost_basis": slot_cost_basis(price_vnd),
                }
        total_cost += values["cost_vnd"]
        if total_cost > itinerary.budget_vnd:
            raise _ProposalExpired("The proposed stops exceed the trip budget.")
        candidates.append(_CandidateStop(poi, experience, values))
        visits.append(_Visit(leg_time, stay, fixed_start, is_main_meal(poi, insight), is_visit, windows, hours_known))
        previous = point

    if candidates and itinerary.destination_latitude is not None and itinerary.destination_longitude is not None:
        final_leg = travel(
            previous, (itinerary.destination_latitude, itinerary.destination_longitude),
            "The route back to the trip destination is no longer feasible.",
        )
        latest_return -= timedelta(minutes=final_leg.duration_min)
        travel_seconds += final_leg.travel_seconds

    for candidate, visit, (arrival, begin) in zip(candidates, visits, _start_times(visits, start_at, None, latest_return)):
        end = begin + visit.stay
        if not visit.is_visit:
            arrival = begin  # a time slot is saved as reached when it starts
        candidate.values.update(
            arrival_at=arrival, start_at=begin, end_at=end, departure_at=end,
            wait_duration_min=int((begin - arrival).total_seconds() // 60), status="planned",
        )

    return candidates, travel_seconds, unknown_capacity


def _mark_stale(db: Session, proposal: ItineraryEditProposal, owner: User, message: str, itinerary: Itinerary) -> dict:
    proposal.status = "stale"
    proposal.reviewed_by = owner.id
    proposal.reviewer = owner
    proposal.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "itinerary_id": itinerary.id,
        "current_version": itinerary.current_version,
        "proposal": proposal_summary(proposal),
        "error": message,
    }


def review_proposal(
    db: Session,
    itinerary_id: str,
    owner: User,
    proposal_id: str,
    decision: Literal["approve", "reject"],
    invite_token: str | None = None,
) -> dict:
    _require_traveler(owner)
    itinerary = _load_itinerary(db, itinerary_id, lock=True)
    if invite_token is not None:
        expected_hash = hashlib.sha256(invite_token.encode("utf-8")).hexdigest()
        if itinerary.collaboration_token_hash != expected_hash:
            raise CollaborationError("COLLABORATION_INVITE_NOT_FOUND", "This collaboration invite is invalid or has been revoked.", 404)
    _require_owner(itinerary, owner)
    proposal = db.scalar(
        select(ItineraryEditProposal)
        .where(ItineraryEditProposal.id == proposal_id, ItineraryEditProposal.itinerary_id == itinerary.id)
        .options(selectinload(ItineraryEditProposal.proposer), selectinload(ItineraryEditProposal.reviewer))
        .with_for_update()
    )
    if proposal is None:
        raise CollaborationError("PROPOSAL_NOT_FOUND", "This itinerary proposal was not found.", 404)
    if proposal.status != "pending":
        raise CollaborationError("PROPOSAL_ALREADY_REVIEWED", "This proposal has already been reviewed.", 409)
    if decision not in {"approve", "reject"}:
        raise CollaborationError("INVALID_PROPOSAL_DECISION", "Choose approve or reject.", 422)

    if decision == "reject":
        proposal.status = "rejected"
        proposal.reviewed_by = owner.id
        proposal.reviewer = owner
        proposal.reviewed_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "itinerary_id": itinerary.id,
            "current_version": itinerary.current_version,
            "proposal": proposal_summary(proposal),
        }

    if proposal.base_version != itinerary.current_version:
        return _mark_stale(db, proposal, owner, "The itinerary changed after this proposal was submitted.", itinerary)

    current = _load_stops(db, itinerary.id, lock=True)
    current_by_key = {_stop_key(stop): stop for stop in current}
    live_booking_stop_ids = set(db.scalars(
        select(Booking.itinerary_stop_id).where(
            Booking.itinerary_stop_id.in_([stop.id for stop in current]),
            Booking.status.in_(LIVE_BOOKING_STATUSES),
        )
    ).all()) if current else set()
    booked_keys = {key for key, stop in current_by_key.items() if stop.id in live_booking_stop_ids}
    try:
        keys = _validate_stops(proposal.proposed_stops, current)
        _check_locked_stops(current, keys)
        if booked_keys - set(keys):
            return _mark_stale(db, proposal, owner, "A stop with an active booking cannot be removed.", itinerary)
        candidates, total_travel_time_s, unknown_capacity = _build_candidates(db, itinerary, keys, current_by_key, booked_keys)
    except CollaborationError as error:
        return _mark_stale(db, proposal, owner, error.message, itinerary)
    except _ProposalExpired as error:
        return _mark_stale(db, proposal, owner, str(error), itinerary)
    except Exception:
        db.rollback()
        raise

    try:
        base_version = itinerary.current_version
        max_order = max((stop.stop_order for stop in current), default=0)
        temporary_start = max(max_order, 0) + len(current) + 1
        for index, stop in enumerate(current, start=1):
            stop.stop_order = temporary_start + index
        db.flush()

        for stop in current:
            if _stop_key(stop) not in keys:
                db.delete(stop)

        now_stops: list[ItineraryStop] = []
        for order, (key, candidate) in enumerate(zip(keys, candidates), start=1):
            stop = current_by_key.get(key)
            if stop is None:
                stop = ItineraryStop(
                    id=str(uuid4()), itinerary_id=itinerary.id, experience_id=key[0], slot_id=key[1], poi_id=candidate.poi.id,
                    is_locked=False, locked=False, **candidate.values,
                )
                db.add(stop)
            elif stop.id not in live_booking_stop_ids and not _is_locked(stop):
                for column, value in candidate.values.items():
                    setattr(stop, column, value)
            stop.stop_order = stop.position = order
            now_stops.append(stop)

        itinerary.estimated_cost_vnd = trip_cost(map(stop_cost, now_stops))["estimated_cost_vnd"]
        itinerary.current_version = base_version + 1
        itinerary.version = itinerary.current_version
        itinerary.status = ItineraryStatus.TENTATIVE.value if unknown_capacity else ItineraryStatus.FEASIBLE.value
        proposal.status = "approved"
        proposal.reviewed_by = owner.id
        proposal.reviewer = owner
        proposal.reviewed_at = datetime.now(timezone.utc)
        intent_weights = itinerary.target_intents or itinerary.constraints.get("intent_weights", {})
        requested_intents = {tag for tag, weight in intent_weights.items() if weight > 0}
        repository = ExperienceRepository(db)
        provided_intents = set().union(*(interests_met(
            requested_intents, item.poi, repository.insight(item.poi.id), (item.experience.intent_tags or []) if item.experience else [],
        ) for item in candidates))
        preserved_ratio = len(provided_intents) / len(requested_intents) if requested_intents else 1.0
        version_snapshot = [{
            "stop_id": stop.id,
            "stop_order": stop.stop_order,
            "poi_id": stop.poi_id,
            "experience_id": stop.experience_id,
            "slot_id": stop.slot_id,
            "arrival_at": as_aware(stop.arrival_at).isoformat(),
            "departure_at": as_aware(stop.departure_at).isoformat(),
            "cost_vnd": stop_cost(stop)[1],
            "cost_basis": stop_cost(stop)[0],
            "price_level": stop.price_level,
            "is_locked": stop.is_locked,
        } for stop in now_stops]
        db.add(ItineraryVersion(
            itinerary_id=itinerary.id,
            version_number=itinerary.current_version,
            stops_snapshot=version_snapshot,
            total_cost_vnd=itinerary.estimated_cost_vnd,
            total_travel_time_s=total_travel_time_s,
            preserved_intents_ratio=preserved_ratio,
        ))
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "itinerary_id": itinerary.id,
        "current_version": itinerary.current_version,
        "status": itinerary.status,
        "proposal": proposal_summary(proposal),
    }
