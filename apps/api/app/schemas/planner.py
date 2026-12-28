from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.enums import CostBasis, PriceLevel, Trust
from app.schemas.common import POIRead, SourceEvidenceRead
from app.schemas.m5_planner import StopKind, StopReason
from app.schemas.routing import RouteStatus, TravelMode


class PlanRequest(BaseModel):
    planning_style: Literal['balanced', 'budget', 'nearby', 'relaxed', 'interests'] = 'balanced'
    excluded_experience_ids: list[str] = Field(default_factory=list, max_length=100)
    preferred_slot_ids: list[str] = Field(default_factory=list, max_length=6)
    required_slot_id: str | None = Field(default=None, min_length=1, max_length=128)
    require_verified: bool = False
    routing_mode: Literal["configured", "demo"] = "configured"
    start_at: datetime
    end_at: datetime
    group_size: int = Field(ge=1, le=50)
    budget_vnd: int = Field(ge=0)
    # Trips transferred from Chat require a balance. Existing direct requests use C <= B.
    exclusive_budget: bool = False
    transport_mode: TravelMode = "driving"
    intent_weights: dict[str, float] = Field(default_factory=dict, max_length=20)
    locked_experience_ids: list[str] = Field(default_factory=list)
    locked_poi_ids: list[str] = Field(default_factory=list)
    origin_latitude: float | None = Field(default=None, ge=-90, le=90)
    origin_longitude: float | None = Field(default=None, ge=-180, le=180)
    destination_latitude: float | None = Field(default=None, ge=-90, le=90)
    destination_longitude: float | None = Field(default=None, ge=-180, le=180)
    origin_label: str | None = Field(default=None, max_length=200)
    destination_label: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def require_coordinate_pairs(self):
        if set(self.excluded_experience_ids) & set(self.locked_experience_ids):
            raise ValueError('A selected experience cannot also be excluded')
        if (self.origin_latitude is None) != (self.origin_longitude is None):
            raise ValueError("Provide both origin latitude and longitude")
        if (self.destination_latitude is None) != (self.destination_longitude is None):
            raise ValueError("Provide both destination latitude and longitude")
        if (self.origin_latitude is None) != (self.destination_latitude is None):
            raise ValueError("Provide both origin and return-destination coordinates for a round-trip route")
        return self

    @field_validator("start_at", "end_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Datetime must include a timezone offset")
        return value


class RouteLeg(BaseModel):
    from_experience_id: str | None
    to_experience_id: str | None
    # None at the trip's own origin or destination.
    from_stop_id: str | None = None
    to_stop_id: str | None = None
    from_label: str | None = None
    to_label: str | None = None
    distance_m: int
    duration_min: int
    # Absent from snapshots created before M2-02.
    duration_sec: int | None = Field(default=None, ge=0)
    duration_precision: Literal["second", "minute"] | None = None
    status: RouteStatus | None = None
    mode: TravelMode | None = None
    departure_at: datetime | None = None
    departure_applied: bool | None = None
    network_version: str | None = None
    provider: str = "mock"
    is_realtime: bool = False
    eta_source: str = "Mock estimate"
    eta_source_uri: str | None = None
    eta_calculated_at: datetime | None = None
    eta_age_seconds: int | None = Field(default=None, ge=0)
    eta_valid_until: datetime | None = None
    geometry: list[tuple[float, float]] | None = None

    @field_validator("eta_calculated_at", "eta_valid_until", mode="before")
    @classmethod
    def require_aware_eta_times(cls, value):
        if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
            return value.replace(tzinfo=timezone.utc)
        return value


class ItineraryStopRead(BaseModel):
    id: str
    stop_kind: StopKind = "BOOKED_SLOT"
    experience_id: str | None = None  # None on a free visit, like slot_id
    slot_id: str | None = None
    position: int
    name: str
    category: str
    arrival_at: datetime
    start_at: datetime
    end_at: datetime
    duration_min: int
    cost_vnd: int | None = None  # whole group; None when the price is unknown
    cost_basis: CostBasis
    price_level: PriceLevel | None = None
    trust: Trust
    people_count: int | None = None  # visitors who told us about the place
    hours_known: bool
    # These three are for the owner only.
    taste_reasons: list[StopReason] = Field(default_factory=list)
    taste_caution: StopReason | None = None
    diet_note: str | None = None
    locked: bool
    availability_status: str
    availability_known: bool
    data_status: Literal["verified", "stale", "simulated", "unverified"] = "simulated"
    bookable: bool = False
    slot_confirmed_at: datetime | None = None
    slot_expires_at: datetime | None = None
    ranking_score: float | None = None
    ranking_reasons: list[str] = Field(default_factory=list)
    source_evidence: list[SourceEvidenceRead] = Field(default_factory=list)
    slot_source_evidence: list[SourceEvidenceRead] = Field(default_factory=list)
    poi: POIRead

    @field_validator("arrival_at", "start_at", "end_at", "slot_confirmed_at", "slot_expires_at", mode="before")
    @classmethod
    def require_aware_output(cls, value):
        if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
            return value.replace(tzinfo=timezone.utc)
        return value


class Explanation(BaseModel):
    preserved_intents: list[str] = Field(default_factory=list)
    lost_intents: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)
    ranking_model_version: str | None = None
    ranking_source: Literal["rule_baseline", "ml_model", "bootstrap_ml_model"] | None = None
    weather_forecast: dict | None = None
    flood_risk: dict | None = None


class PlanResponse(BaseModel):
    request_id: str
    itinerary_id: str
    data_mode: str = "simulated"
    data_as_of: datetime
    feasibility_status: str
    estimated_cost_vnd: int
    cost_estimated: bool = False  # the total holds a reserve guessed from a price level
    unknown_price_count: int = 0  # stops the total leaves out because nobody knows their price
    total_travel_min: int
    group_size: int = Field(ge=1)
    budget_vnd: int = Field(default=0, ge=0)
    transport_mode: str = "driving"
    intent_weights: dict[str, float] = Field(default_factory=dict)
    completed_at: datetime | None = None
    start_at: datetime | None = None
    return_deadline: datetime | None = None
    estimated_return_at: datetime | None = None
    origin_latitude: float | None = None
    origin_longitude: float | None = None
    origin_label: str | None = None
    destination_latitude: float | None = None
    destination_longitude: float | None = None
    destination_label: str | None = None
    stops: list[ItineraryStopRead]
    routes: list[RouteLeg]
    explanation: Explanation

    @field_validator("data_as_of", mode="before")
    @classmethod
    def require_aware_as_of(cls, value):
        if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
            return value.replace(tzinfo=timezone.utc)
        return value

    @field_validator("start_at", "return_deadline", "estimated_return_at", "completed_at", mode="before")
    @classmethod
    def require_aware_trip_times(cls, value):
        if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
            return value.replace(tzinfo=timezone.utc)
        return value


class ItinerarySuggestion(BaseModel):
    style: str
    relaxed_experience_names: list[str] = Field(default_factory=list)
    relaxed_poi_names: list[str] = Field(default_factory=list)
    recommendation_reason: str | None = Field(default=None, max_length=400)
    ranker_score: float | None = None
    request: PlanRequest
    preview: PlanResponse


class ItinerarySuggestionsResponse(BaseModel):
    options: list[ItinerarySuggestion]
    requested_count: int
    returned_count: int
    ranking_source: Literal['gemini', 'heuristic', 'ranker', 'ranker+gemini'] = 'heuristic'


class ItineraryOptionRank(BaseModel):
    option_id: str = Field(min_length=1, max_length=100)
    reason_vi: str = Field(min_length=1, max_length=400)


class ItineraryRankingResponse(BaseModel):
    ranked_options: list[ItineraryOptionRank] = Field(min_length=1, max_length=5)
class PlanPreviewResponse(BaseModel):
    preview_id: str
    confirmation_token: str
    data_mode: str = "simulated"
    data_as_of: datetime
    feasibility_status: str
    estimated_cost_vnd: int
    cost_estimated: bool = False  # the total holds a reserve guessed from a price level
    unknown_price_count: int = 0  # stops the total leaves out because nobody knows their price
    total_travel_min: int
    group_size: int = Field(ge=1)
    start_at: datetime | None = None
    return_deadline: datetime | None = None
    estimated_return_at: datetime | None = None
    origin_latitude: float | None = None
    origin_longitude: float | None = None
    origin_label: str | None = None
    destination_latitude: float | None = None
    destination_longitude: float | None = None
    destination_label: str | None = None
    stops: list[ItineraryStopRead]
    routes: list[RouteLeg]
    explanation: Explanation

    @field_validator("data_as_of", "start_at", "return_deadline", "estimated_return_at", mode="before")
    @classmethod
    def require_aware_preview_times(cls, value):
        if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
            return value.replace(tzinfo=timezone.utc)
        return value


class PlanConfirmationRequest(BaseModel):
    plan: PlanRequest
    confirmation_token: str = Field(min_length=20, max_length=4096)
