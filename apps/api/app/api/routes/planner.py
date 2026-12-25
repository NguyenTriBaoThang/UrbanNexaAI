import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.dependencies import get_llm_provider
from app.adapters.llm.provider import StructuredOutputProvider
from app.api.routing_errors import routing_http_error
from app.adapters.routing.provider import RoutingProviderError, UnsupportedTravelMode
from app.db.session import get_db
from app.core.enums import ItineraryStatus
from app.models.entities import POI, Event, Experience, ExperienceSlot, Feedback, Itinerary, ItineraryStop, ItineraryVersion, User
from app.schemas.ai import FeedbackLabelRequest
from app.schemas.m5_planner import (
    M5DepartureGridRequest,
    M5DepartureGridResponse,
    M5EtaUncertaintyRequest,
    M5EtaUncertaintyResponse,
    M5EvPlanRequest,
    M5EvPlanResponse,
    M5ReplanRequest,
    M5ReplanResponse,
    M5RoadTripRequest,
    M5RoadTripResponse,
    M5SelectHoldRequest,
    M5SelectHoldResponse,
    M5Top5Response,
    StructuredTripRequest,
)
from app.schemas.planner import ItinerarySuggestionsResponse, PlanConfirmationRequest, PlanPreviewResponse, PlanRequest, PlanResponse
from app.services.itinerary_suggestions import rank_suggestions_with_gemini, suggest_itineraries
from app.services.m5.optimizer import optimize_top5_from_db
from app.services.m5.service import (
    evaluate_departure_grid,
    evaluate_eta_uncertainty,
    evaluate_ev_plan,
    replan_remaining_itinerary,
    select_and_hold_plan,
    solve_road_trip_scdp,
)
from app.services.place_facts import snapshot_cost, stop_cost, stop_name, trip_cost
from app.services.plan_preview_token import InvalidPlanPreviewToken, issue_plan_preview_token, request_fingerprint, verify_plan_preview_token
from app.services.planner_service import NoFeasiblePlan, PlanPreviewChanged, PlannerService
from app.api.guards import public, require_user
from app.api.permissions import P

router = APIRouter(prefix="/api", tags=["planner"])


def _create_preview(payload: PlanRequest, db: Session, user: User | None) -> dict:
    result = PlannerService(db).plan(payload, user.id if user else None, persist=False)
    preview_id, token = issue_plan_preview_token(payload, result, user.id if user else None)
    return {"preview_id": preview_id, "confirmation_token": token, **result}


def _check_traveler(user: User | None) -> None:
    if user is not None and user.role != "traveler":
        raise HTTPException(status_code=403, detail={"code": "ROLE_FORBIDDEN", "message": "Only traveler accounts can create itineraries."})


@router.post("/itineraries/suggestions", response_model=ItinerarySuggestionsResponse)
def itinerary_suggestions(payload: PlanRequest, db: Session = Depends(get_db), user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True)), provider: StructuredOutputProvider = Depends(get_llm_provider)):
    _check_traveler(user)
    if payload.origin_latitude is None:
        raise HTTPException(status_code=422, detail={"code": "TRIP_ENDPOINTS_REQUIRED", "message": "Choose both departure and return points."})
    try:
        result = suggest_itineraries(db, payload)
        return rank_suggestions_with_gemini(db, payload, result, provider)
    except NoFeasiblePlan as error:
        raise HTTPException(status_code=422, detail={"code": error.code, "message": str(error), "diagnostics": error.diagnostics}) from error
    except UnsupportedTravelMode as error:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
    except RoutingProviderError as error:
        raise routing_http_error(error) from error


@router.post("/itineraries/plan", response_model=PlanResponse)
def plan_itinerary(payload: PlanRequest, db: Session = Depends(get_db), user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True))):
    _check_traveler(user)
    try:
        return PlannerService(db).plan(payload, user.id if user else None)
    except NoFeasiblePlan as error:
        raise HTTPException(status_code=422, detail={
            "code": error.code,
            "message": str(error),
            "diagnostics": error.diagnostics,
        }) from error
    except UnsupportedTravelMode as error:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
    except RoutingProviderError as error:
        raise routing_http_error(error) from error


@router.post("/itineraries/preview", response_model=PlanPreviewResponse)
def preview_itinerary(payload: PlanRequest, db: Session = Depends(get_db), user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True))):
    _check_traveler(user)
    try:
        return _create_preview(payload, db, user)
    except NoFeasiblePlan as error:
        raise HTTPException(status_code=422, detail={"code": error.code, "message": str(error)}) from error
    except UnsupportedTravelMode as error:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
    except RoutingProviderError as error:
        raise routing_http_error(error) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail={"code": "SIGNING_SECRET_NOT_CONFIGURED", "message": str(error)}) from error


@router.post("/itineraries/confirm", response_model=PlanResponse)
def confirm_itinerary(payload: PlanConfirmationRequest, db: Session = Depends(get_db), user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True))):
    _check_traveler(user)
    owner_id = user.id if user else None
    try:
        claims = verify_plan_preview_token(payload.confirmation_token, owner_id)
    except InvalidPlanPreviewToken as error:
        raise HTTPException(status_code=409, detail={
            "code": "PREVIEW_INVALID",
            "message": "The preview expired or is no longer valid. Please generate a fresh preview.",
        }) from error
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail={"code": "SIGNING_SECRET_NOT_CONFIGURED", "message": str(error)}) from error
    if claims.get("request_fingerprint") != request_fingerprint(payload.plan):
        try:
            replacement = _create_preview(payload.plan, db, user)
        except NoFeasiblePlan as error:
            raise HTTPException(status_code=409, detail={"code": "PREVIEW_STALE", "message": str(error)}) from error
        except UnsupportedTravelMode as error:
            raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
        except RoutingProviderError as error:
            raise routing_http_error(error) from error
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail={"code": "SIGNING_SECRET_NOT_CONFIGURED", "message": str(error)}) from error
        raise HTTPException(status_code=409, detail={
            "code": "PREVIEW_STALE",
            "message": "The request changed after preview. Review this updated itinerary and confirm it again.",
            "preview": replacement,
        })
    try:
        return PlannerService(db).plan(
            payload.plan,
            owner_id,
            persist=True,
            expected_plan_fingerprint=claims.get("plan_fingerprint"),
        )
    except PlanPreviewChanged as error:
        try:
            preview_id, token = issue_plan_preview_token(payload.plan, error.current_plan, owner_id)
        except RuntimeError as signing_error:
            raise HTTPException(status_code=503, detail={"code": "SIGNING_SECRET_NOT_CONFIGURED", "message": str(signing_error)}) from signing_error
        replacement = {"preview_id": preview_id, "confirmation_token": token, **error.current_plan}
        raise HTTPException(status_code=409, detail={
            "code": "PREVIEW_STALE",
            "message": "Availability or route data changed. Review this updated itinerary and confirm it again.",
            "preview": replacement,
        }) from error
    except NoFeasiblePlan as error:
        raise HTTPException(status_code=409, detail={"code": "PREVIEW_STALE", "message": str(error)}) from error
    except UnsupportedTravelMode as error:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
    except RoutingProviderError as error:
        raise routing_http_error(error) from error


@router.get("/itineraries/{itinerary_id}", response_model=PlanResponse)
def get_itinerary(itinerary_id: str, db: Session = Depends(get_db), user: User | None = Depends(require_user(P.ITINERARY_READ, optional=True))):
    record = db.get(Itinerary, itinerary_id)
    if user is not None and user.role != "traveler":
        raise HTTPException(status_code=403, detail={"code": "ROLE_FORBIDDEN", "message": "This itinerary view is for travelers."})
    if record and record.user_id and (user is None or user.id != record.user_id):
        raise HTTPException(status_code=403, detail={"code": "ITINERARY_FORBIDDEN", "message": "This itinerary belongs to another account."})
    try:
        result = PlannerService(db).get_itinerary(itinerary_id, owner_view=True)
    except RoutingProviderError as error:
        raise routing_http_error(error) from error
    if not result:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found"})
    return result


@router.get("/me/itineraries")
def list_my_itineraries(user: User = Depends(require_user(P.ITINERARY_LIST)), db: Session = Depends(get_db)):
    records = db.scalars(
        select(Itinerary).where(Itinerary.user_id == user.id).options(selectinload(Itinerary.stops)).order_by(Itinerary.created_at.desc())
    ).all()
    return [{"id": item.id, "planned_date": item.planned_date, "start_time": item.start_time,
             "return_deadline": item.return_deadline, "status": item.status, **trip_cost(map(stop_cost, item.stops)),
             "completed_at": item.completed_at, "current_version": item.current_version,
             "share_enabled": bool(item.share_token)} for item in records]


@router.get("/me/itineraries/history")
def list_completed_itineraries(user: User = Depends(require_user(P.ITINERARY_LIST)), db: Session = Depends(get_db)):
    records = db.scalars(
        select(Itinerary).where(Itinerary.user_id == user.id, Itinerary.completed_at.is_not(None))
        .options(
            selectinload(Itinerary.stops).joinedload(ItineraryStop.experience),
            selectinload(Itinerary.stops).joinedload(ItineraryStop.poi),
        )
        .order_by(Itinerary.completed_at.desc())
    ).all()
    stop_names = {item.id: [stop_name(stop) for stop in item.stops] for item in records}
    return [{"id": item.id, "planned_date": item.planned_date, "start_time": item.start_time,
             "return_deadline": item.return_deadline, "status": item.status, **trip_cost(map(stop_cost, item.stops)),
             "completed_at": item.completed_at, "current_version": item.current_version,
             "share_enabled": bool(item.share_token), "city": item.city, "group_size": item.group_size,
             "origin_label": (item.constraints or {}).get("origin_label"),
             "destination_label": (item.constraints or {}).get("destination_label") or (stop_names[item.id][-1] if stop_names[item.id] else None),
             "stop_count": len(stop_names[item.id]), "stop_names": stop_names[item.id]} for item in records]


@router.post("/itineraries/{itinerary_id}/complete")
def complete_itinerary(itinerary_id: str, user: User = Depends(require_user(P.ITINERARY_FEEDBACK)), db: Session = Depends(get_db)):
    itinerary = db.get(Itinerary, itinerary_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found."})
    _owner_only(itinerary, user)
    if itinerary.completed_at is not None:
        return {"itinerary_id": itinerary.id, "status": itinerary.status, "completed_at": itinerary.completed_at}
    stops = db.scalars(select(ItineraryStop).where(ItineraryStop.itinerary_id == itinerary.id)).all()
    if not stops:
        raise HTTPException(status_code=409, detail={"code": "ITINERARY_EMPTY", "message": "An itinerary without stops cannot be completed."})
    last_stop_end = max(stop.departure_at or stop.end_at for stop in stops)
    if last_stop_end.tzinfo is None or last_stop_end.utcoffset() is None:
        last_stop_end = last_stop_end.replace(tzinfo=timezone.utc)
    if last_stop_end > datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail={"code": "TRIP_NOT_FINISHED", "message": "You can mark the trip complete after its last scheduled stop."})
    completed_at = datetime.now(timezone.utc)
    itinerary.completed_at = completed_at
    itinerary.status = ItineraryStatus.COMPLETED.value
    for stop in stops:
        stop.status = "completed"
    db.commit()
    return {"itinerary_id": itinerary.id, "status": itinerary.status, "completed_at": completed_at}


@router.get("/itinerary-comparisons")
def compare_itineraries(first_id: str, second_id: str, user: User = Depends(require_user(P.ITINERARY_COMPARE)), db: Session = Depends(get_db)):
    if first_id == second_id:
        raise HTTPException(status_code=422, detail={"code": "SAME_ITINERARY", "message": "Choose two different itineraries."})
    records = {item.id: item for item in db.scalars(select(Itinerary).where(Itinerary.id.in_([first_id, second_id]))).all()}
    if len(records) != 2:
        raise HTTPException(status_code=404, detail={"code": "ITINERARY_NOT_FOUND", "message": "Both itineraries must exist."})
    if any(item.user_id != user.id for item in records.values()):
        raise HTTPException(status_code=403, detail={"code": "ITINERARY_FORBIDDEN", "message": "You may compare only your own itineraries."})
    left, right = records[first_id], records[second_id]
    def snapshot(item: Itinerary) -> dict:
        return {"id": item.id, "status": item.status, **trip_cost(map(stop_cost, item.stops)),
                "return_deadline": item.return_deadline or item.end_at, "stops": [
                    {"id": stop.id, "experience_id": stop.experience_id, "poi_id": stop.poi_id, "name": stop_name(stop),
                     "start_at": stop.start_at, "end_at": stop.end_at,
                     "cost_vnd": stop_cost(stop)[1], "cost_basis": stop_cost(stop)[0], "price_level": stop.price_level}
                    for stop in sorted(item.stops, key=lambda row: row.position)]}
    left_data, right_data = snapshot(left), snapshot(right)
    # What a stop is in both trips: its experience, or its place on a free visit.
    left_ids, right_ids = ([stop["experience_id"] or stop["poi_id"] for stop in data["stops"]] for data in (left_data, right_data))
    added = [stop for stop, key in zip(right_data["stops"], right_ids) if key not in left_ids]
    removed = [stop for stop, key in zip(left_data["stops"], left_ids) if key not in right_ids]
    unknown_price = left_data["unknown_price_count"] or right_data["unknown_price_count"]
    return {"first": left_data, "second": right_data,
            "cost_diff_vnd": None if unknown_price else right_data["estimated_cost_vnd"] - left_data["estimated_cost_vnd"],
            "added_stop_ids": [stop["id"] for stop in added],
            "removed_stop_ids": [stop["id"] for stop in removed],
            "added_experience_ids": [stop["experience_id"] for stop in added if stop["experience_id"]],
            "removed_experience_ids": [stop["experience_id"] for stop in removed if stop["experience_id"]],
            "order_changed": left_ids != right_ids,
            "return_deadline_diff_min": int(((right.return_deadline or right.end_at) - (left.return_deadline or left.end_at)).total_seconds() // 60)}


@router.get("/itineraries/{itinerary_id}/versions")
def itinerary_versions(itinerary_id: str, user: User = Depends(require_user(P.ITINERARY_VERSIONS)), db: Session = Depends(get_db)):
    itinerary = db.get(Itinerary, itinerary_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found."})
    _owner_only(itinerary, user)
    rows = db.scalars(select(ItineraryVersion).where(ItineraryVersion.itinerary_id == itinerary_id).order_by(ItineraryVersion.version_number)).all()
    snapshots = [stop for row in rows for stop in row.stops_snapshot]
    names = {item_id: title or name for item_id, title, name in db.execute(
        select(Experience.id, Experience.title, Experience.name).where(Experience.id.in_({stop.get("experience_id") for stop in snapshots}))
    )}
    place_names = dict(db.execute(select(POI.id, POI.name).where(POI.id.in_({stop.get("poi_id") for stop in snapshots}))).all())

    def name_of(stop: dict) -> str | None:
        if stop.get("experience_id"):
            return names.get(stop["experience_id"]) or stop["experience_id"]
        return place_names.get(stop.get("poi_id")) or stop.get("name") or stop.get("poi_name")

    def version(row: ItineraryVersion) -> dict:
        costs = [snapshot_cost(stop, itinerary) for stop in row.stops_snapshot]
        total = trip_cost(costs)
        return {"version": row.version_number, "total_cost_vnd": total.pop("estimated_cost_vnd"), **total,
                "stops": [{**stop, "name": name_of(stop), "cost_basis": basis, "cost_vnd": cost}
                          for stop, (basis, cost) in zip(row.stops_snapshot, costs)],
                "total_travel_time_s": row.total_travel_time_s, "created_at": row.created_at}

    return [version(row) for row in rows]


def _owner_only(itinerary: Itinerary, user: User) -> None:
    if itinerary.user_id != user.id:
        raise HTTPException(status_code=403, detail={"code": "ITINERARY_FORBIDDEN", "message": "This itinerary belongs to another account."})


@router.post("/itineraries/{itinerary_id}/share")
def create_share_link(itinerary_id: str, user: User = Depends(require_user(P.ITINERARY_SHARE)), db: Session = Depends(get_db)):
    itinerary = db.get(Itinerary, itinerary_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found."})
    _owner_only(itinerary, user)
    if itinerary.share_token is None:
        itinerary.share_token = secrets.token_urlsafe(32)
        db.commit()
    return {"share_url": f"/shared/{itinerary.share_token}", "share_token": itinerary.share_token}


@router.delete("/itineraries/{itinerary_id}/share", status_code=204)
def revoke_share_link(itinerary_id: str, user: User = Depends(require_user(P.ITINERARY_SHARE)), db: Session = Depends(get_db)):
    itinerary = db.get(Itinerary, itinerary_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found."})
    _owner_only(itinerary, user)
    itinerary.share_token = None
    db.commit()


@router.get("/shared/itineraries/{share_token}", response_model=PlanResponse, dependencies=[Depends(public('the unguessable share token is the credential'))])
def read_shared_itinerary(share_token: str, db: Session = Depends(get_db)):
    itinerary = db.scalar(select(Itinerary).where(Itinerary.share_token == share_token))
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "SHARE_LINK_NOT_FOUND", "message": "This share link is invalid or has been revoked."})
    return PlannerService(db).get_itinerary(itinerary.id)


@router.post("/itineraries/{itinerary_id}/feedback", status_code=201)
def submit_feedback(itinerary_id: str, payload: FeedbackLabelRequest, user: User = Depends(require_user(P.ITINERARY_FEEDBACK)), db: Session = Depends(get_db)):
    itinerary = db.get(Itinerary, itinerary_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found."})
    _owner_only(itinerary, user)
    if itinerary.completed_at is None:
        raise HTTPException(status_code=409, detail={"code": "TRIP_NOT_FINISHED", "message": "Mark the itinerary complete before sending post-trip feedback."})
    feedback = Feedback(id=secrets.token_hex(16), itinerary_id=itinerary.id, user_id=user.id,
                        rating=payload.rating, comment=payload.review_text)
    db.add(feedback)
    db.commit()
    return {"id": feedback.id, "itinerary_id": feedback.itinerary_id, "rating": feedback.rating,
            "comment": feedback.comment, "created_at": feedback.created_at}


@router.get("/itineraries/{itinerary_id}/feedback")
def list_feedback(itinerary_id: str, user: User = Depends(require_user(P.ITINERARY_FEEDBACK)), db: Session = Depends(get_db)):
    itinerary = db.get(Itinerary, itinerary_id)
    if itinerary is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Itinerary not found."})
    if itinerary.user_id != user.id:
        raise HTTPException(status_code=403, detail={"code": "ITINERARY_FORBIDDEN", "message": "Feedback is private."})
    rows = db.scalars(select(Feedback).where(Feedback.itinerary_id == itinerary_id).order_by(Feedback.created_at.desc())).all()
    return [{"id": row.id, "rating": row.rating, "comment": row.comment, "created_at": row.created_at} for row in rows]


@router.get("/notifications")
def my_notifications(user: User = Depends(require_user(P.NOTIFICATION_READ)), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Event, Itinerary, ItineraryStop, ExperienceSlot)
        .join(ExperienceSlot, Event.target_id == ExperienceSlot.id)
        .join(ItineraryStop, ItineraryStop.slot_id == ExperienceSlot.id)
        .join(Itinerary, Itinerary.id == ItineraryStop.itinerary_id)
        .where(Itinerary.user_id == user.id, Event.status == "active", Event.event_type == "SLOT_CANCELLED")
        .order_by(Event.created_at.desc()).limit(100)
    ).all()
    return [{"event_id": event.id, "itinerary_id": itinerary.id, "stop_id": stop.id,
             "slot_id": slot.id, "message": "Một ca trong lịch trình đã bị hủy.", "created_at": event.created_at}
            for event, itinerary, stop, slot in rows]


# ---------------------------------------------------------------------------
# M5 Multi-Objective Slot-Aware Top-5 Optimization Endpoints (M5-17 .. M5-24)
# ---------------------------------------------------------------------------

@router.post("/itineraries/top5", response_model=M5Top5Response)
def optimize_top5_itineraries(
    payload: StructuredTripRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True)),
):
    """M5-17: Canonical Top-5 multi-objective slot-aware optimizer shared by Planner Form & M3 Chat."""
    _check_traveler(user)
    try:
        return optimize_top5_from_db(db, payload)
    except UnsupportedTravelMode as error:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
    except RoutingProviderError as error:
        raise routing_http_error(error) from error


@router.post("/itineraries/top5/select-and-hold", response_model=M5SelectHoldResponse, status_code=201)
def select_and_hold_top5_plan(
    payload: M5SelectHoldRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.BOOKING_CREATE)),
):
    """M5-19: Re-verify versions/availability and create transactional idempotent 15-min seat holds."""
    _check_traveler(user)
    return select_and_hold_plan(db, user, payload)


@router.post("/itineraries/{itinerary_id}/replan-remaining", response_model=M5ReplanResponse)
def replan_remaining_stops(
    itinerary_id: str,
    payload: M5ReplanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.REPLAN_ADVISE)),
):
    """M5-20: Replan remaining stops preserving completed stops, confirmed bookings, and locked slots."""
    _check_traveler(user)
    try:
        return replan_remaining_itinerary(db, user, itinerary_id, payload)
    except UnsupportedTravelMode as error:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
    except RoutingProviderError as error:
        raise routing_http_error(error) from error


@router.post("/itineraries/departure-grid", response_model=M5DepartureGridResponse)
def evaluate_itinerary_departure_grid(
    payload: M5DepartureGridRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True)),
):
    """M5-21: Evaluate discrete departure-time grid via M2 against wait and deadline constraints."""
    _check_traveler(user)
    try:
        return evaluate_departure_grid(db, payload)
    except UnsupportedTravelMode as error:
        raise HTTPException(status_code=422, detail={"code": "UNSUPPORTED_TRAVEL_MODE", "message": str(error)}) from error
    except RoutingProviderError as error:
        raise routing_http_error(error) from error


@router.post("/itineraries/eta-uncertainty", response_model=M5EtaUncertaintyResponse)
def itinerary_eta_uncertainty(
    payload: M5EtaUncertaintyRequest,
    user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True)),
):
    """M5-22 (P1): Correlated travel-time uncertainty check gated on local calibration."""
    _check_traveler(user)
    return evaluate_eta_uncertainty(payload)


@router.post("/itineraries/extensions/road-trip", response_model=M5RoadTripResponse)
def road_trip_scdp(
    payload: M5RoadTripRequest,
    user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True)),
):
    """M5-23 (P2): Sequential Corridor Dynamic Programming (S-CDP) scaffold for multi-day road trips."""
    _check_traveler(user)
    return solve_road_trip_scdp(payload)


@router.post("/itineraries/extensions/ev-plan", response_model=M5EvPlanResponse)
def ev_trip_plan(
    payload: M5EvPlanRequest,
    user: User | None = Depends(require_user(P.ITINERARY_PLAN, optional=True)),
):
    """M5-24 (P2): EV SOC, plug compatibility, and charge duration scaffold."""
    _check_traveler(user)
    return evaluate_ev_plan(payload)
