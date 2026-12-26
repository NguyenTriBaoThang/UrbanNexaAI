from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import settings
from app.core.enums import Trust
from app.core.pilot_area import PILOT_DISTRICT
from app.models.entities import POI, Evidence, Experience, ExperienceReview, ExperienceSlot, POIAlias, Provider
from app.models.insight_entities import PlaceInsight
from app.services.evidence_service import (
    entity_is_operationally_verified,
    evidence_summary,
    is_current_and_unexpired,
    slot_is_operationally_verified,
    target_revision,
    utc_now,
)
from app.services.place_facts import PlacePrice, experience_trust, hours_expired, once_sourced, place_price, place_trust, ticket_price
from app.services.place_insights import bookable_statuses, schedulable, visible_poi_statuses
from app.services.pilot_area import (
    is_pilot_district,
    is_pilot_location,
    pilot_district_sql_filter,
)


class ExperienceRepository:
    def __init__(self, db: Session):
        self.db = db
        self._approved_cache: dict[tuple[str, str], list[Evidence]] = {}  # sources approved now or before, lapsed ones included
        self._insight_cache: dict[str, PlaceInsight | None] = {}

    def list_experiences(
        self,
        intent: str | None = None,
        max_price: int | None = None,
        district: str | None = None,
        slot_start_at: datetime | None = None,
        slot_end_at: datetime | None = None,
    ) -> list[Experience]:
        slot_criteria = []
        if slot_start_at is not None:
            slot_criteria.append(ExperienceSlot.start_at >= slot_start_at)
        if slot_end_at is not None:
            slot_criteria.append(ExperienceSlot.end_at <= slot_end_at)
        slot_loader = selectinload(Experience.slots.and_(*slot_criteria)) if slot_criteria else selectinload(Experience.slots)

        # A suspended partner's experiences disappear from the public catalog until it is reactivated.
        query = (
            select(Experience)
            .join(POI)
            .join(Provider, Experience.provider_id == Provider.id)
            .where(Provider.is_active.is_(True))
            .options(joinedload(Experience.poi), slot_loader)
        )
        query = query.where(Experience.verification_status.in_(bookable_statuses()), schedulable())
        if max_price is not None:
            query = query.where(Experience.price_vnd <= max_price)
        if district:
            query = query.where(pilot_district_sql_filter() if district == PILOT_DISTRICT else self._district_filter(district))
        if slot_criteria:
            query = query.execution_options(populate_existing=True)
        items = list(self.db.scalars(query.order_by(Experience.name)).unique())
        items = [item for item in self.public_experiences(items) if self._matches_district(item.poi, district)]
        if intent:
            items = [item for item in items if intent in (item.intent_tags or [])]
        return items

    def review_stats(self, experience_ids: list[str]) -> dict[str, tuple[int, float]]:
        """Published-review count and average rating per experience, in one query."""
        if not experience_ids:
            return {}
        rows = self.db.execute(select(ExperienceReview.experience_id, func.count(ExperienceReview.id), func.avg(ExperienceReview.rating)).where(
            ExperienceReview.experience_id.in_(experience_ids), ExperienceReview.status == "published",
        ).group_by(ExperienceReview.experience_id)).all()
        return {experience_id: (count, round(float(average), 1)) for experience_id, count, average in rows}

    def get_experience(self, experience_id: str) -> Experience | None:
        item = self.db.scalar(
            select(Experience)
            .join(POI)
            .join(Provider, Experience.provider_id == Provider.id)
            .where(
                Provider.is_active.is_(True),
                Experience.id == experience_id,
                Experience.verification_status.in_(bookable_statuses()),
                schedulable(),
            )
            .options(joinedload(Experience.poi), selectinload(Experience.slots))
        )
        if item is None:
            return None
        self._prime_caches(experiences=[item])
        return item if self.is_public(item) else None

    def list_pois(self, district: str | None = None) -> list[POI]:
        allowed_statuses = visible_poi_statuses()
        query = select(POI).where(POI.verification_status.in_(allowed_statuses), POI.catalog_status == "published")
        if district:
            query = query.where(pilot_district_sql_filter() if district == PILOT_DISTRICT else self._district_filter(district))
        items = list(self.db.scalars(query.order_by(POI.name)))
        self._prime_caches(pois=items)
        return [item for item in items if self._matches_district(item, district) and self._is_listable(item)]

    @staticmethod
    def _matches_district(poi: POI, district: str | None) -> bool:
        if not district:
            return True
        if district == PILOT_DISTRICT:
            # Catalog-imported district labels are not trusted for pilot scoping.
            return is_pilot_location(poi.latitude, poi.longitude)
        return is_pilot_district(poi.district)

    def get_poi(self, poi_id: str) -> POI | None:
        allowed_statuses = visible_poi_statuses()
        item = self.db.scalar(
            select(POI).where(
                POI.id == poi_id,
                POI.catalog_status == "published",
                POI.verification_status.in_(allowed_statuses),
            )
        )
        if item is None:
            alias_row = self.db.scalar(
                select(POIAlias).where(POIAlias.alias_value == poi_id, POIAlias.is_active.is_(True))
            )
            if alias_row is not None:
                item = self.db.scalar(
                    select(POI).where(
                        POI.id == alias_row.poi_id,
                        POI.catalog_status == "published",
                        POI.verification_status.in_(allowed_statuses),
                    )
                )
        if item is not None:
            self._prime_caches(pois=[item])
        if item is None or not self._is_listable(item):
            return None
        return item

    def _is_listable(self, poi: POI) -> bool:
        """An approved place needs a source, lapsed or not, or visitor stories. The queries already chose the statuses."""
        if poi.verification_status != "verified":
            return True
        return self.insight(poi.id) is not None or once_sourced(poi, self._approved("poi", poi.id))

    def insight(self, poi_id: str) -> PlaceInsight | None:
        """Visitor stories of the place, unless they were withdrawn."""
        if poi_id not in self._insight_cache:
            row = self.db.get(PlaceInsight, poi_id)
            self._insight_cache[poi_id] = row if row and row.active else None
        return self._insight_cache[poi_id]

    def trust(self, poi: POI) -> Trust:
        return place_trust(poi, self.insight(poi.id), self._approved("poi", poi.id), utc_now())

    def experience_trust(self, experience: Experience) -> Trust:
        return experience_trust(experience, self._approved("experience", experience.id), utc_now())

    def price(self, poi: POI) -> PlacePrice:
        return place_price(poi, self.insight(poi.id), self._approved("poi", poi.id), utc_now())

    def ticket_price(self, poi: POI) -> int | None:
        return ticket_price(poi, self._approved("poi", poi.id), utc_now())

    def hours_expired(self, poi: POI) -> bool:
        return hours_expired(poi, self._approved("poi", poi.id), utc_now())

    def list_slots(self, experience_id: str, start_at: datetime | None = None, end_at: datetime | None = None) -> list[ExperienceSlot]:
        query = select(ExperienceSlot).where(ExperienceSlot.experience_id == experience_id).order_by(ExperienceSlot.start_at)
        if start_at:
            query = query.where(ExperienceSlot.start_at >= start_at)
        if end_at:
            query = query.where(ExperienceSlot.end_at <= end_at)
        items = list(self.db.scalars(query))
        experience = self.db.get(Experience, experience_id)
        if experience and (settings.real_data_only or experience.verification_status == "verified"):
            items = [slot for slot in items if self.is_fresh_slot(slot)]
        return items

    def source_evidence(self, target_type: str, target_id: str, revision: int) -> list[dict]:
        return [evidence_summary(item) for item in self._current(target_type, target_id, revision)]

    def is_public(self, item: Experience) -> bool:
        """The experience itself must be approved; its place must be approved or told about by visitors."""
        if item.verification_status == "simulated" and item.poi.verification_status == "simulated":
            return not settings.real_data_only
        return self._is_verified("experience", item) and self.can_host_bookings(item.poi)

    def public_experiences(self, items: list[Experience]) -> list[Experience]:
        """Those of the given experiences that are public, with their sources loaded in one go."""
        self._prime_caches(experiences=items)
        return [item for item in items if self.is_public(item)]

    def can_host_bookings(self, poi: POI) -> bool:
        """An approved experience may be booked here. This does not mean the place itself is verified."""
        return poi.catalog_status == "published" and (poi.verification_status == "community" or self._is_verified("poi", poi))

    def booking_refusal(self, experience: Experience, slot: ExperienceSlot) -> tuple[str, str] | None:
        """Why seats of this slot cannot be held now, as (code, message). Every way to hold seats asks here."""
        if not experience.provider or not experience.provider.is_active:
            return "PROVIDER_UNAVAILABLE", "Cơ sở hiện không thể nhận yêu cầu."
        if not self._is_verified("experience", experience) or not self.can_host_bookings(experience.poi):
            return "CATALOG_NOT_VERIFIED", "Trải nghiệm hoặc địa điểm này hiện chưa đủ điều kiện nhận đặt chỗ."
        if slot.status != "open" or slot.start_at.replace(tzinfo=slot.start_at.tzinfo or timezone.utc) <= utc_now():
            return "SLOT_NOT_BOOKABLE", "Ca này không còn mở để giữ chỗ."
        if slot.available_reported is None or not self.is_fresh_slot(slot):
            return "CAPACITY_NOT_CONFIRMED", "Sức chứa của ca chưa được cơ sở xác nhận còn hiệu lực."
        return None

    def is_fresh_slot(self, slot: ExperienceSlot) -> bool:
        return slot_is_operationally_verified(self.db, slot, self._current("slot", slot.id, slot.version))

    def _approved(self, target_type: str, target_id: str) -> list[Evidence]:
        key = (target_type, target_id)
        if key not in self._approved_cache:
            self._load_approved(target_type, [target_id])
        return self._approved_cache[key]

    def _current(self, target_type: str, target_id: str, revision: int) -> list[Evidence]:
        return [row for row in self._approved(target_type, target_id) if row.verification_status == "verified" and row.target_revision == revision and is_current_and_unexpired(row)]

    def _is_verified(self, target_type: str, target) -> bool:
        current = self._current(target_type, target.id, target_revision(target_type, target))
        return entity_is_operationally_verified(self.db, target_type, target, current)

    def _load_approved(self, target_type: str, target_ids: list[str]) -> None:
        self._approved_cache |= {(target_type, target_id): [] for target_id in target_ids}
        for row in self.db.scalars(select(Evidence).where(
            Evidence.target_type == target_type,
            Evidence.target_id.in_(target_ids),
            or_(Evidence.verification_status == "verified", Evidence.verified_at.is_not(None)),
        ).order_by(Evidence.observed_at.desc())):
            self._approved_cache[(target_type, row.target_id)].append(row)

    def _prime_caches(
        self,
        *,
        experiences: list[Experience] | None = None,
        pois: list[POI] | None = None,
    ) -> None:
        targets: dict[str, set[str]] = {"poi": {poi.id for poi in pois or []}, "experience": set(), "slot": set()}
        for experience in experiences or []:
            targets["poi"].add(experience.poi_id)
            targets["experience"].add(experience.id)
            targets["slot"].update(slot.id for slot in experience.slots)

        for target_type, target_ids in targets.items():
            ids = list(target_ids)
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                self._load_approved(target_type, chunk)
                if target_type == "poi":
                    self._insight_cache |= dict.fromkeys(chunk)
                    self._insight_cache |= {row.poi_id: row for row in self.db.scalars(
                        select(PlaceInsight).where(PlaceInsight.poi_id.in_(chunk), PlaceInsight.active.is_(True)))}

    @staticmethod
    def _district_filter(district: str):
        normalized = " ".join(district.casefold().replace(".", " ").split())
        if normalized in {"quận 1", "quan 1", "district 1", "q 1", "q1"}:
            # Use exact district-number boundaries so "Quận 10" is never treated as Quận 1.
            return or_(
                POI.district.in_(["Quận 1", "quan 1", "District 1", "Q1", "Q.1"]),
                POI.district.startswith("Quận 1,"),
                POI.district.startswith("Quận 1 "),
                POI.district.startswith("District 1,"),
                POI.district.startswith("District 1 "),
            )
        return func.lower(POI.district).contains(normalized)
