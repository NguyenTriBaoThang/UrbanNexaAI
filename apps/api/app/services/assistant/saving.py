"""Saved trips: load what is on screen, keep what a turn produced, and take over an itinerary made without signing in."""

from __future__ import annotations

from collections.abc import Iterator

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models.trip_entities import Trip as TripRow
from app.services.assistant.brief import Brief
from app.services.assistant.pipeline import present, rebuild, trip_of
from app.services.assistant.pool import load
from app.services.trip import store
from app.services.trip.domain import Draft, Trip
from app.services.trip.replan import to_draft
from app.services.trip.rules import validate_candidate

HISTORY = 12  # visitor messages read back to the model


def opened(db: Session, row: TripRow) -> tuple[Trip, Brief | None, Draft | None]:
    """A saved trip as a turn needs it. Trips made before briefs existed have none."""
    trip = Trip.model_validate(row.spec)
    try:
        brief = Brief.model_validate(trip.brief) if trip.brief else None
    except ValidationError:
        brief = None
    latest = store.latest_itinerary(db, row.id)
    return trip, brief, to_draft(latest[1]) if latest else None


def keep(db: Session, row: TripRow, message: str, events: Iterator[dict]) -> Iterator[dict]:
    """Store the conversation, and every changed itinerary as a new version. Options stay unsaved until one is chosen."""
    if message:
        store.log_message(db, row.id, "user", message)
    for event in events:
        if event["type"] == "itinerary":
            text = event["itinerary"]["summary"]
            if event.get("brief"):  # the version keeps the brief it was made from
                row.spec = {**row.spec, "brief": event["brief"]}
                db.flush()
            version = store.save_itinerary(db, row.id, event["itinerary"], event["places"], commit=False)
            if message:
                row.user_messages = [*(row.user_messages or []), message][-HISTORY:]
            store.log_message(db, row.id, "ai", text, version)
            event = {**event, "trip_id": row.id, "version": version}
        elif event["type"] in ("answer", "places", "confirm_replan"):
            store.log_message(db, row.id, "ai", event["text"])
        elif event["type"] == "options":
            store.log_message(db, row.id, "ai", " / ".join(option["title"] for option in event["options"]))
        yield event


def choose(db: Session, user_id: str, row: TripRow | None, brief: Brief, draft: Draft, conversation: list[tuple[str, str]]) -> dict:
    """Save the chosen itinerary, worked out again here. The caller has checked that `row` belongs to the user."""
    trip = trip_of(brief)
    itinerary, places = rebuild(db, trip, draft)
    validate_candidate(itinerary, trip.budget)
    event = present(itinerary, places, {spot.id: spot for spot in load(db, brief.dates)})
    said = [text for role, text in conversation if role == "user"][-HISTORY:]
    if row is None:
        row = TripRow(user_id=user_id, spec={}, user_messages=[])
        db.add(row)
        db.flush()
        for role, text in conversation:
            store.log_message(db, row.id, role, text, commit=False)
    used = {stop.place_id for day in itinerary.days for stop in day.stops}
    pinned = {stop.place_id for day in draft.days for stop in day.stops if stop.pinned} | set(row.pinned_place_ids or [])
    row.spec, row.user_messages, row.pending_replan = trip.model_dump(mode="json"), said or row.user_messages, None
    row.pinned_place_ids = sorted(pinned & used)
    db.flush()
    version = store.save_itinerary(db, row.id, event["itinerary"], event["places"], commit=False)
    store.log_message(db, row.id, "ai", itinerary.summary or brief.plans[0].title, version)
    return {**event, "trip_id": row.id, "version": version, "trip": row.spec, "pinned_place_ids": row.pinned_place_ids}
