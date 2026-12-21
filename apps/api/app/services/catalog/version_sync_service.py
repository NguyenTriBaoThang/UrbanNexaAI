"""Catalog & boundary version synchronization and M2-M5 staleness hooks (M1-63).

Lives strictly in the `catalog` domain (depends only on `core` models) while recording
version epochs and marking downstream M5 `Itinerary` rows referencing mutated POIs or
boundary versions as `affected` without ever cancelling traveler `Booking` records.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.catalog_sync import bump_catalog_epoch, get_catalog_sync_state
from app.core.enums import ItineraryStatus
from app.models.entities import AuditLog, Booking, Itinerary, ItineraryStop


def _now() -> datetime:
    return datetime.now(timezone.utc)


def notify_catalog_version_change(
    db: Session,
    *,
    reason: str,
    boundary_version: str | None = None,
    changed_poi_ids: list[str] | None = None,
    actor_id: str | None = None,
) -> dict[str, Any]:
    """Invalidate M1/M2-M5 caches cleanly and flag affected itineraries stale while preserving bookings."""
    epoch = bump_catalog_epoch(boundary_version)

    now = _now()
    changed_set = set(changed_poi_ids or [])

    # Discover all open/planned/confirmed itineraries (never touch completed/invalidated ones)
    candidate_itins = db.scalars(
        select(Itinerary).where(
            ~Itinerary.status.in_(
                (ItineraryStatus.COMPLETED.value, ItineraryStatus.INVALIDATED.value)
            )
        )
    ).all()

    affected_ids: list[str] = []
    if candidate_itins:
        itin_ids = [it.id for it in candidate_itins]
        stops = db.scalars(
            select(ItineraryStop).where(ItineraryStop.itinerary_id.in_(itin_ids))
        ).all()
        stops_by_itin: dict[str, list[ItineraryStop]] = {}
        for st in stops:
            stops_by_itin.setdefault(st.itinerary_id, []).append(st)

        state_ver = get_catalog_sync_state(db)["catalog_version"]
        for it in candidate_itins:
            it_stops = stops_by_itin.get(it.id, [])
            it_poi_ids = {s.poi_id for s in it_stops if s.poi_id}
            # Affected if ANY stop POI was updated/moved/merged OR if boundary_version changed
            touches_changed_poi = bool(changed_set and (it_poi_ids & changed_set))
            boundary_shifted = bool(
                boundary_version
                and it.constraints
                and it.constraints.get("boundary_version")
                and it.constraints.get("boundary_version") != boundary_version
            )
            if not (touches_changed_poi or boundary_shifted or (boundary_version and not changed_set and it_stops)):
                continue

            constraints = dict(it.constraints or {})
            if "route_snapshot" in constraints:
                constraints["route_snapshot"] = None
            constraints["route_stale"] = True
            constraints["stale_reason"] = reason
            constraints["stale_at"] = now.isoformat()
            if boundary_version:
                constraints["stale_boundary_version"] = boundary_version
            reason_codes = list(constraints.get("reason_codes") or [])
            if "STALE_CATALOG_DATA" not in reason_codes:
                reason_codes.append("STALE_CATALOG_DATA")
            constraints["reason_codes"] = reason_codes

            it.constraints = constraints
            it.data_version = state_ver
            if it.status in {
                ItineraryStatus.CONFIRMED.value,
                ItineraryStatus.ACCEPTED.value,
                ItineraryStatus.FEASIBLE.value,
                ItineraryStatus.DRAFT.value,
                ItineraryStatus.TENTATIVE.value,
                ItineraryStatus.RE_PLANNED.value,
            }:
                it.status = ItineraryStatus.AFFECTED.value
            affected_ids.append(it.id)

    preserved_bookings = 0
    if affected_ids:
        preserved_bookings = (
            db.scalar(
                select(func.count(Booking.id)).where(
                    Booking.itinerary_id.in_(affected_ids),
                    ~Booking.status.in_(("cancelled", "expired", "rejected")),
                )
            )
            or 0
        )

    db.add(
        AuditLog(
            id=str(uuid4()),
            actor_id=actor_id,
            action="catalog.version_invalidated",
            target_type="catalog",
            target_id=boundary_version or "global",
            details={
                "reason": reason,
                "boundary_version": boundary_version,
                "changed_poi_count": len(changed_set),
                "affected_itinerary_ids": affected_ids,
                "preserved_active_bookings": int(preserved_bookings),
                "cache_epoch": epoch,
            },
            created_at=now,
        )
    )
    db.flush()
    return {
        "cache_epoch": epoch,
        "boundary_version": boundary_version,
        "affected_itinerary_ids": affected_ids,
        "preserved_active_bookings": int(preserved_bookings),
    }
