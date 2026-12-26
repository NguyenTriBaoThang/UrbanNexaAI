from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt

from app.core.enums import SlotStatus
from app.models.entities import POI
from app.repositories.experience_repository import ExperienceRepository
from app.repositories.catalog_capacity import held_seats_by_slot, remaining_seats
from app.schemas.common import ExperienceRead, ORMModel, POIRead, SlotRead
from app.services.place_facts import without_fees, without_hours


def _catalogue_read[Model: ORMModel](schema: type[Model], row: object, **computed: object) -> Model:
    """Validate the final public fields once, without reading replaced ORM relationships."""
    missing = object()
    for name in schema.model_fields:
        if name in computed:
            continue
        value = getattr(row, name, missing)
        if value is not missing:
            computed[name] = value
    return schema.model_validate(computed)


def place_read(repository: ExperienceRepository, poi: POI, **computed: object) -> POIRead:
    """Public view of a place, the same wherever it is shown: how far to trust it, and no opening hours whose source lapsed."""
    if poi.verification_status == "community":
        computed["data_status"] = "unverified"
    if repository.hours_expired(poi):
        computed |= {"opening_hours": None, "details": without_hours(poi.details or {})}
    computed["ticket_price_vnd"] = repository.ticket_price(poi)
    if poi.ticket_price_vnd is not None:
        # Older texts may name another price, and must not come back when the approved one lapses.
        computed |= {"ticket_info": None, "details": without_fees(computed.get("details", poi.details) or {})}
    return _catalogue_read(POIRead, poi, trust=repository.trust(poi), **computed)


def _upcoming(slots):
    """Drop slots that have already started; they cannot be booked and must not be offered as 'upcoming'."""
    now = datetime.now(timezone.utc)
    return [slot for slot in slots if slot.start_at.replace(tzinfo=slot.start_at.tzinfo or timezone.utc) > now]


class ExperienceService:
    def __init__(self, repository: ExperienceRepository):
        self.repository = repository

    def list(
        self,
        intent: str | None = None,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
        group_size: int | None = None,
        max_price: int | None = None,
        topic: str | None = None,
        is_indoor: bool | None = None,
        query: str | None = None,
        max_distance_km: float | None = None,
        center_latitude: float | None = None,
        center_longitude: float | None = None,
        slot_id: str | None = None,
        district: str | None = None,
        verified_only: bool = False,
        poi_id: str | None = None,
        total_budget_vnd: int | None = None,
    ):
        if start_at:
            start_at = start_at.astimezone(timezone.utc)
        if end_at:
            end_at = end_at.astimezone(timezone.utc)
        # The catalogue only offers upcoming slots. Filter before loading their
        # evidence, while keeping cards with no slots for an unfiltered visit.
        now = datetime.now(timezone.utc)
        items = self.repository.list_experiences(
            intent=intent,
            max_price=max_price,
            district=district,
            slot_start_at=max(now, start_at) if start_at else now,
            slot_end_at=end_at,
        )
        held = held_seats_by_slot(self.repository.db, (
            slot.id for item in items for slot in item.slots
            if slot.start_at.replace(tzinfo=slot.start_at.tzinfo or timezone.utc) > now
        ))
        result: list[ExperienceRead] = []
        for item in items:
            if verified_only and item.verification_status != "verified":
                continue
            if poi_id and item.poi_id != poi_id:
                continue
            if total_budget_vnd is not None:
                cost = item.price_vnd * (group_size or 1) if item.price_basis == "per_person" else item.price_vnd
                if cost > total_budget_vnd:
                    continue
            if topic and topic.casefold() not in " ".join(item.intent_tags or []).casefold() and topic.casefold() not in item.poi.category.casefold():
                continue
            if is_indoor is not None and item.is_indoor != is_indoor:
                continue
            if query:
                searchable = " ".join((item.name, item.title, item.description, item.poi.name, item.poi.district or "", item.poi.address, *(item.intent_tags or []))).casefold()
                if query.casefold() not in searchable:
                    continue
            if max_distance_km is not None:
                if center_latitude is None or center_longitude is None:
                    continue
                dlat = radians(item.poi.latitude - center_latitude)
                dlon = radians(item.poi.longitude - center_longitude)
                lat1, lat2 = radians(center_latitude), radians(item.poi.latitude)
                a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
                distance_km = 6371.0 * 2 * asin(sqrt(min(1.0, a)))
                if distance_km > max_distance_km:
                    continue
            slots = [slot for slot in item.slots if slot.status not in {
                SlotStatus.FULL.value, SlotStatus.UNAVAILABLE.value, SlotStatus.CANCELLED.value,
            } and remaining_seats(slot, held) != 0]
            if item.verification_status == "verified":
                slots = [slot for slot in slots if slot.status in {SlotStatus.OPEN.value, SlotStatus.AVAILABLE.value}
                         and self.repository.is_fresh_slot(slot)]
            slots = _upcoming(slots)
            if start_at:
                slots = [slot for slot in slots if slot.start_at.replace(tzinfo=slot.start_at.tzinfo or start_at.tzinfo) >= start_at]
            if end_at:
                slots = [slot for slot in slots if slot.end_at.replace(tzinfo=slot.end_at.tzinfo or end_at.tzinfo) <= end_at]
            if group_size:
                slots = [slot for slot in slots if (free := remaining_seats(slot, held)) is None or free >= group_size]
            if slot_id:
                slots = [slot for slot in slots if slot.id == slot_id]
            if (start_at or end_at or group_size or slot_id) and not slots:
                continue
            result.append(self.serialize(item, slots, item.verification_status == "verified", held))
        stats = self.repository.review_stats([item.id for item in result])
        return [item.model_copy(update={"rating_count": stats[item.id][0], "rating_average": stats[item.id][1]}) if item.id in stats else item for item in result]

    def get(self, experience_id: str) -> ExperienceRead | None:
        item = self.repository.get_experience(experience_id)
        if item is None:
            return None
        held = held_seats_by_slot(self.repository.db, (slot.id for slot in item.slots))
        slots = [slot for slot in item.slots if slot.status not in {
            SlotStatus.FULL.value, SlotStatus.UNAVAILABLE.value, SlotStatus.CANCELLED.value,
        } and remaining_seats(slot, held) != 0]
        if item.verification_status == "verified":
            slots = [slot for slot in slots if slot.status in {SlotStatus.OPEN.value, SlotStatus.AVAILABLE.value}
                     and self.repository.is_fresh_slot(slot)]
        slots = _upcoming(slots)
        experience = self.serialize(item, slots, item.verification_status == "verified", held)
        stats = self.repository.review_stats([item.id])
        if item.id in stats:
            experience = experience.model_copy(update={"rating_count": stats[item.id][0], "rating_average": stats[item.id][1]})
        return experience

    def serialize(self, item, slots, is_real: bool, held: dict[str, int] | None = None) -> ExperienceRead:
        mode = "real" if is_real else "simulated"
        held = held or {}
        poi = place_read(
            self.repository,
            item.poi,
            data_mode=mode,
            source_evidence=self.repository.source_evidence("poi", item.poi.id, item.poi.data_revision) if is_real else [],
        )
        slot_reads = [
            _catalogue_read(
                SlotRead,
                slot,
                data_mode=mode,
                available_remaining=remaining_seats(slot, held),
                source_evidence=self.repository.source_evidence("slot", slot.id, slot.version) if is_real else [],
            )
            for slot in slots
        ]
        return _catalogue_read(
            ExperienceRead,
            item,
            poi=poi,
            slots=slot_reads,
            data_mode=mode,
            provider_name=item.provider.name if item.provider else None,
            provider_slug=item.provider.slug if item.provider else None,
            source_evidence=self.repository.source_evidence("experience", item.id, item.data_revision) if is_real else [],
        )
