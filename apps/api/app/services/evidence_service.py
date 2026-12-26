from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.types import to_local_datetime
from app.models.entities import Evidence, Experience, ExperienceSlot, POI
from app.services.catalog_h3_geometry import spatial_columns


REQUIRED_FIELDS = {
    "poi": {"name", "address", "latitude", "longitude", "category"},
    "experience": {"title", "description", "primary_intent", "intent_tags", "is_hands_on", "duration_min", "price_vnd", "price_basis"},
    "slot": {"start_at", "end_at", "capacity_total", "available_reported", "status"},
}
OPTIONAL_FIELDS = {"poi": {"ticket_price_vnd", "opening_hours"}}  # a source may prove these; approval of the place does not need them
TARGET_MODELS = {"poi": POI, "experience": Experience, "slot": ExperienceSlot}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def target_revision(target_type: str, target: POI | Experience | ExperienceSlot) -> int:
    return target.version if target_type == "slot" else target.data_revision


def get_target(db: Session, target_type: str, target_id: str):
    model = TARGET_MODELS.get(target_type)
    return db.get(model, target_id) if model else None


def is_current_and_unexpired(evidence: Evidence, now: datetime | None = None) -> bool:
    now = now or utc_now()
    if not evidence.expires_at or not evidence.observed_at:
        return False
    observed_at = evidence.observed_at
    expires_at = evidence.expires_at
    valid_from = evidence.valid_from
    # SQLite may return naive datetimes for timezone-aware columns.
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=timezone.utc)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if valid_from and valid_from.tzinfo is None:
        valid_from = valid_from.replace(tzinfo=timezone.utc)
    return observed_at <= now and expires_at > now and (valid_from is None or valid_from <= now)


def current_verified_evidence(
    db: Session, target_type: str, target_id: str, revision: int | None = None,
) -> list[Evidence]:
    query = select(Evidence).where(
        Evidence.target_type == target_type,
        Evidence.target_id == target_id,
        Evidence.verification_status == "verified",
    )
    if revision is not None:
        query = query.where(Evidence.target_revision == revision)
    return [item for item in db.scalars(query.order_by(Evidence.observed_at.desc())).all() if is_current_and_unexpired(item)]


def covered_fields(evidence_items: list[Evidence]) -> set[str]:
    return {field for evidence in evidence_items for field in (evidence.fields_covered or [])}


def proven_fields(target: POI | Experience | ExperienceSlot, evidence_items: list[Evidence]) -> set[str]:
    """Fields the sources vouch for as the target stands now. A source that states values covers one only while the target holds it."""
    def holds(evidence: Evidence, field: str) -> bool:
        proposed = evidence.proposed_values or {}
        return field not in proposed or proposed[field] == getattr(target, field)

    return {field for evidence in evidence_items for field in (evidence.fields_covered or []) if holds(evidence, field)}


def outdated_fields(db: Session, poi: POI, evidence: Evidence) -> set[str]:
    """Fields where the source would replace what a current approved source stated on a later day.

    Such a source counts even when the place no longer holds its value; one that states no values vouches for the place's own.
    """
    newer = [
        item for item in current_verified_evidence(db, "poi", poi.id, poi.data_revision)
        if to_local_datetime(item.observed_at) > to_local_datetime(evidence.observed_at)
    ]
    proposed = evidence.proposed_values or {}
    return {
        field for item in newer for field in (item.fields_covered or [])
        if proposed.get(field) not in (None, (item.proposed_values or {}).get(field, getattr(poi, field, None)))
    }


def provable_fields(evidence: Evidence) -> set[str]:
    """Fields the source may cover. An optional one needs the value it states: covering it alone would revive an old value."""
    proposed = evidence.proposed_values or {}
    optional = OPTIONAL_FIELDS.get(evidence.target_type, set())
    return REQUIRED_FIELDS.get(evidence.target_type, set()) | {field for field in optional if proposed.get(field) is not None}


def apply_proposed_values(poi: POI, evidence: Evidence) -> None:
    """Write what an approved source states into its place.

    `data_revision` stays: the other sources still describe this place. A value of None means the source does not state it.
    """
    allowed = (REQUIRED_FIELDS["poi"] | OPTIONAL_FIELDS["poi"]) & set(evidence.fields_covered or [])
    values = {field: value for field, value in (evidence.proposed_values or {}).items() if field in allowed and value is not None}
    for field, value in values.items():
        setattr(poi, field, value)
    if "opening_hours" in values:
        poi.structured_hours = {}  # older structured hours would win over the approved ones
    if values.keys() & {"latitude", "longitude"}:
        for column, value in spatial_columns(poi.latitude, poi.longitude).items():
            setattr(poi, column, value)


def entity_is_operationally_verified(
    db: Session,
    target_type: str,
    target,
    evidence_items: list[Evidence] | None = None,
) -> bool:
    if target is None or getattr(target, "verification_status", None) != "verified":
        return False
    revision = target_revision(target_type, target)
    evidence = evidence_items if evidence_items is not None else current_verified_evidence(db, target_type, target.id, revision)
    return REQUIRED_FIELDS[target_type].issubset(proven_fields(target, evidence))


def slot_is_operationally_verified(
    db: Session,
    slot: ExperienceSlot,
    evidence_items: list[Evidence] | None = None,
) -> bool:
    evidence = evidence_items if evidence_items is not None else current_verified_evidence(db, "slot", slot.id, slot.version)
    if not REQUIRED_FIELDS["slot"].issubset(covered_fields(evidence)) or not slot.expires_at or not slot.confirmed_at:
        return False
    expires_at = slot.expires_at
    confirmed_at = slot.confirmed_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if confirmed_at.tzinfo is None:
        confirmed_at = confirmed_at.replace(tzinfo=timezone.utc)
    now = utc_now()
    return confirmed_at <= now and expires_at > now


def evidence_summary(evidence: Evidence) -> dict:
    return {
        "id": evidence.id,
        "source_uri": evidence.source_uri,
        "source_type": evidence.source_type,
        "source_label": evidence.source_label,
        "license": evidence.license,
        "fields_covered": evidence.fields_covered or [],
        "observed_at": evidence.observed_at,
        "expires_at": evidence.expires_at,
        "verification_status": evidence.verification_status,
        "target_type": evidence.target_type,
    }
