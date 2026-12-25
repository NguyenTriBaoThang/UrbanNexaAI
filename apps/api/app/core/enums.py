from enum import StrEnum
from typing import Literal

INTENT_TAG_ALIASES = {
    "thủ_công": "handicraft",
    "ẩm_thực": "food",
    "văn_hóa": "culture",
    "thư_giãn": "relaxation",
}


def normalize_intent_tag(value: str) -> str:
    return INTENT_TAG_ALIASES.get(value, value)


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    SIMULATED = "simulated"
    # A place known only from visitors' stories: public, never verified.
    COMMUNITY = "community"


class SlotStatus(StrEnum):
    OPEN = "open"
    FULL = "full"
    # Kept for records created by the original project schema.
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    TENTATIVE = "tentative"
    CANCELLED = "cancelled"


class DataMode(StrEnum):
    REAL = "real"
    SIMULATED = "simulated"
    REPLAY = "replay"


class ItineraryStatus(StrEnum):
    CONFIRMED = "confirmed"
    AFFECTED = "affected"
    RE_PLANNED = "re_planned"
    # Lifecycle states used by the existing planner/API.
    DRAFT = "draft"
    FEASIBLE = "feasible"
    TENTATIVE = "tentative"
    ACCEPTED = "accepted"
    INVALIDATED = "invalidated"
    COMPLETED = "completed"


class PriceBasis(StrEnum):
    PER_PERSON = "per_person"
    PER_GROUP = "per_group"


class EntranceAccessType(StrEnum):
    MAIN = "main"
    PEDESTRIAN = "pedestrian"
    DROPOFF = "dropoff"
    WHEELCHAIR = "wheelchair"
    TICKET_GATE = "ticket_gate"


class StopType(StrEnum):
    EXPERIENCE_SLOT = "experience_slot"
    POI_VISIT = "poi_visit"
    TRANSIT_WAYPOINT = "transit_waypoint"


class LegStatus(StrEnum):
    OK = "ok"
    FALLBACK_HAVERSINE = "fallback_haversine"
    UNAVAILABLE = "unavailable"


def enum_values(enum_type: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_type]


# What is known about the price of one stop, and how far to trust a place or an experience.
CostBasis = Literal["listed", "free", "level", "unknown"]
PriceLevel = Literal["binh_dan", "vua", "thoai_mai"]
Trust = Literal["verified", "recheck", "community", "simulated"]
