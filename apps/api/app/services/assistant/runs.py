"""The trace of every turn, and how many plannings a guest gets in a day."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import logging
import time
import uuid
from collections.abc import Iterator

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import utcnow
from app.models.trip_entities import AssistantRun
from app.services.assistant.llm import AssistantError, Model
from app.services.m5.candidates import LOCAL_TZ

logger = logging.getLogger(__name__)
GUEST_TURNS_PER_PLAN = 8  # questions and small edits a guest gets for each planning allowed


class GuestLimit(AssistantError):
    def __init__(self) -> None:
        count = settings.assistant_guest_plans_per_day
        super().__init__("guest_limit", f"Hôm nay bạn đã dùng hết {count} lượt lên lịch dành cho khách. Đăng nhập để đi tiếp nhé, lịch đang xem vẫn còn.",
                         f"You have used today's {count} guest plannings. Sign in to continue; the itinerary on screen stays.")


def guest_key(ip: str) -> str:
    """A keyed hash, so that a stored trace does not hold an address anybody could look up."""
    secret = settings.app_signing_secret or settings.auth_jwt_private_key_b64 or ""
    return hmac.new(secret.encode(), ip.encode(), hashlib.sha256).hexdigest()


def _today(db: Session, key: str, *kinds: str) -> int:
    midnight = dt.datetime.now(LOCAL_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    query = select(func.count()).select_from(AssistantRun).where(AssistantRun.guest_key == key, AssistantRun.created_at >= midnight.astimezone(dt.timezone.utc))
    return db.scalar(query.where(AssistantRun.kind.in_(kinds)) if kinds else query) or 0


class Run:
    """One turn. The row is written before the model is asked, so that a crash still leaves a trace."""

    def __init__(self, db: Session, *, user_id: str | None, guest: str | None, trip_id: int | None, message: str) -> None:
        # ponytail: counts then inserts, so parallel requests can slip one or two past the limit; the per-minute limit bounds that
        if guest and _today(db, guest) >= settings.assistant_guest_plans_per_day * GUEST_TURNS_PER_PLAN:
            raise GuestLimit()
        self.db, self.guest, self.started = db, guest, time.monotonic()
        self.id = str(uuid.uuid4())
        self.events: list[dict] = []
        self.model: Model | None = None
        self.row = AssistantRun(id=self.id, user_id=user_id, guest_key=guest, trip_id=trip_id, message=message, steps=[])
        db.execute(delete(AssistantRun).where(AssistantRun.created_at < utcnow() - dt.timedelta(days=settings.assistant_trace_days)))
        db.add(self.row)
        db.commit()

    def may_plan(self) -> bool:
        return not self.guest or _today(self.db, self.guest, "plan") < settings.assistant_guest_plans_per_day

    def planning(self) -> None:
        """Called once the turn turns out to need a new itinerary."""
        if self.row.kind == "plan":
            return
        if not self.may_plan():
            raise GuestLimit()
        self.row.kind = "plan"
        self.db.commit()

    def follow(self, events: Iterator[dict]) -> Iterator[dict]:
        """Pass the events on and keep what an administrator needs to replay the turn."""
        for event in events:
            self.events.append(_kept(event) | {"at_ms": self.elapsed})
            yield event

    @property
    def elapsed(self) -> int:
        return round((time.monotonic() - self.started) * 1000)

    def finish(self, status: str) -> None:
        model = self.model
        try:
            self.db.rollback()
            self.row.status, self.row.steps, self.row.duration_ms = status, self.events, self.elapsed
            if model:
                self.row.model, self.row.tokens_in, self.row.tokens_out = ", ".join(sorted(set(model.answered))) or model.name, model.tokens_in, model.tokens_out
            self.db.commit()
        except Exception:  # the visitor's answer matters more than its trace
            self.db.rollback()
            logger.exception("Could not store the assistant trace %s", self.id)


def _stops(event: dict) -> list[list[str]]:
    return [[f"{stop['start_time']} {event['places'][str(stop['place_id'])]['name']}" for stop in day["stops"]] for day in event["itinerary"]["days"]]


def _stay(event: dict) -> str | None:
    stay = event["itinerary"]["stay_place_id"]
    return None if stay is None else event["places"][str(stay)]["name"]


def _kept(event: dict) -> dict:
    if event["type"] == "options":
        return {"type": "options", "options": [{**{name: option[name] for name in ("title", "source", "missing", "checks")}, "stops": _stops(option), "stay": _stay(option)}
                                               for option in event["options"]]}
    if event["type"] == "itinerary":
        return {"type": "itinerary", "stops": _stops(event), "stay": _stay(event), "version": event.get("version")}
    if event["type"] == "places":
        return {"type": "places", "places": [place["name"] for place in event["places"]]}
    return event
