from collections.abc import Iterable
from datetime import datetime, timezone
from itertools import batched

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.entities import Booking, ExperienceSlot

HOLD_STATUSES = ("pending_provider", "awaiting_payment")
LIVE_STATUSES = (*HOLD_STATUSES, "confirmed", "cancellation_requested")


def held_seats_by_slot(db: Session, slot_ids: Iterable[str], now: datetime | None = None) -> dict[str, int]:
    """Count active reservations in batches without modifying provider-reported capacity."""
    now = now or datetime.now(timezone.utc)
    held = {}
    for ids in batched(dict.fromkeys(slot_ids), 900):
        rows = db.execute(
            select(Booking.slot_id, func.sum(Booking.quantity))
            .where(
                Booking.slot_id.in_(ids),
                Booking.status.in_(LIVE_STATUSES),
                or_(Booking.status.not_in(HOLD_STATUSES), Booking.hold_expires_at > now),
            )
            .group_by(Booking.slot_id)
        )
        held.update({key: int(count) for key, count in rows})
    return held


def remaining_seats(slot: ExperienceSlot, held: dict[str, int]) -> int | None:
    if slot.available_reported is None:
        return None
    return max(0, slot.available_reported - held.get(slot.id, 0))
