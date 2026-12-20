"""M5-07: Shared slot inventory service used consistently by planner, replanning, and bookings."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.entities import ExperienceSlot
from app.repositories.catalog_capacity import held_seats_by_slot, remaining_seats


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


@dataclass(frozen=True)
class SlotInventoryState:
    slot_id: str
    status: str
    capacity_total: int | None
    available_reported: int | None
    active_holds: int
    remaining_available: int | None
    version: int
    expires_at: datetime | None
    is_expired: bool

    def can_accommodate(self, party_size: int) -> tuple[bool, str | None]:
        if self.status in {"cancelled", "full", "unavailable"}:
            return False, f"SLOT_STATUS_{self.status.upper()}"
        if self.is_expired:
            return False, "SLOT_EXPIRED"
        if self.remaining_available is not None and self.remaining_available < party_size:
            return False, "SLOT_CAPACITY_INSUFFICIENT"
        return True, None


class SharedInventoryService:
    """Single source of truth for slot seat availability without double-subtraction."""

    def __init__(self, db: Session | None = None, *, static_states: dict[str, SlotInventoryState] | None = None):
        self.db = db
        self._static = dict(static_states or {})

    def snapshot_for_slots(
        self,
        slots: list[ExperienceSlot],
        *,
        now: datetime | None = None,
    ) -> dict[str, SlotInventoryState]:
        """Load active non-expired holds once and compute remaining seats without double-counting."""
        check_now = _aware(now) or datetime.now(timezone.utc)
        slot_ids = [slot.id for slot in slots]
        holds = held_seats_by_slot(self.db, slot_ids, check_now) if (self.db is not None and slot_ids) else {}
        result: dict[str, SlotInventoryState] = {}
        for slot in slots:
            exp_at = _aware(slot.expires_at)
            is_expired = exp_at is not None and exp_at <= check_now
            held = int(holds.get(slot.id, 0))
            rem = remaining_seats(slot, holds)
            result[slot.id] = SlotInventoryState(
                slot_id=slot.id,
                status=slot.status,
                capacity_total=slot.capacity_total,
                available_reported=slot.available_reported,
                active_holds=held,
                remaining_available=rem,
                version=int(slot.version or 1),
                expires_at=exp_at,
                is_expired=is_expired,
            )
        return result

    def check_slot(
        self,
        slot_id: str,
        party_size: int,
        *,
        already_allocated_in_plan: dict[str, int] | None = None,
        snapshot: dict[str, SlotInventoryState] | None = None,
        now: datetime | None = None,
    ) -> tuple[bool, str | None, SlotInventoryState | None]:
        """Verify whether `party_size` seats remain on `slot_id` accounting for same-plan reuse."""
        state = (snapshot or {}).get(slot_id) or self._static.get(slot_id)
        if state is None and self.db is not None:
            slot = self.db.get(ExperienceSlot, slot_id)
            if slot is None:
                return False, "SLOT_NOT_FOUND", None
            state = self.snapshot_for_slots([slot], now=now).get(slot_id)
        if state is None:
            return False, "SLOT_NOT_FOUND", None

        ok, reason = state.can_accommodate(party_size)
        if not ok:
            return False, reason, state

        prior_used = int((already_allocated_in_plan or {}).get(slot_id, 0))
        if prior_used > 0:
            if state.remaining_available is None or state.remaining_available < prior_used + party_size:
                return False, "SLOT_CAPACITY_INSUFFICIENT", state
        return True, None, state
