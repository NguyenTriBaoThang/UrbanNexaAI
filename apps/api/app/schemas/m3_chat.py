"""Canonical M3 AI Chat, Hybrid Retrieval, Grounding & Tool Orchestration Schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import CostBasis, PriceLevel, Trust
from app.schemas.ai import FixedVisit
from app.schemas.m5_planner import ActivityRole, LocalText, M5PlanCandidate, M5ReplanDiff, StopReason, StructuredTripRequest, TripTaste
from app.schemas.routing import TravelMode

M3IntentType = Literal[
    "discovery",
    "route",
    "plan",
    "compare",
    "edit",
    "time_prediction",
    "departure",
    "delay",
    "booking_inquiry",
    "out_of_scope",
]


class IntentDecomposition(BaseModel):
    primary_intent: M3IntentType
    intents: list[M3IntentType] = Field(min_length=1)
    topic: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    actions: list[str] = Field(default_factory=list)


class ExtractedSlots(BaseModel):
    fixed_visit: FixedVisit | None = None
    trip_date: date | None = None
    start_time: str | None = None
    end_time: str | None = None
    group_size: int | None = Field(default=None, ge=1, le=50)
    budget_vnd: int | None = Field(default=None, ge=0)
    budget_per_person_ambiguous: bool = False
    budget_per_person_value: int | None = None
    travel_mode: TravelMode | None = None
    travel_mode_confirmed: bool = False
    intent_weights: dict[str, float] = Field(default_factory=dict)
    taste: TripTaste | None = None  # None until the visitor says something about it
    must_visit_names: list[str] = Field(default_factory=list)
    prefer_names: list[str] = Field(default_factory=list)
    must_visit_poi_ids: list[str] = Field(default_factory=list)
    prefer_poi_ids: list[str] = Field(default_factory=list)
    slot_lock_hints: list[str] = Field(default_factory=list)
    buffer_min: int | None = Field(default=None, ge=0, le=240)
    require_wheelchair: bool | None = None
    dietary_tags: list[str] = Field(default_factory=list)
    indoor_only_if_rain: bool | None = None
    delay_min: int | None = Field(default=None, ge=0, le=360)
    query_time: str | None = None
    departure_place: str | None = None
    prefer_indoor_if_rain: bool = False
    activity_roles: list[ActivityRole] = Field(default_factory=list, max_length=4)
    origin_text: str | None = None
    destination_text: str | None = None
    contradictions: list[str] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)


class ClarificationChip(BaseModel):
    field: str
    label: str
    value: Any
    input_type: Literal["chip", "date", "time_range", "number", "money", "mode"] = "chip"


class POIEvidenceCard(BaseModel):
    poi_id: str
    legacy_trip_place_id: int | None = None
    name: str
    branch_label: str | None = None
    category: str
    district: str | None = None
    ward: str | None = None
    address: str = ""
    latitude: float
    longitude: float
    entrance_id: str | None = None
    entrance_label: str | None = None
    price_vnd: int | None = None
    price_unknown: bool = False
    cost_basis: CostBasis = "unknown"
    price_level: PriceLevel | None = None  # all that is known when the basis is "level"; `price_vnd` stays None
    opening_hours: str | None = None
    open_state: str = "unknown"
    verified_at: datetime | None = None
    source_url: str | None = None
    confidence: Literal["high", "medium", "low"] = "medium"
    verification_status: str = "verified"
    trust: Trust = "recheck"
    people_count: int | None = None  # visitors who told us about the place
    taste_reasons: list[StopReason] = Field(default_factory=list, max_length=2)
    taste_caution: StopReason | None = None
    diet_note: str | None = None
    unknown_flags: list[str] = Field(default_factory=list)
    rank_score: float = 0.0
    rank_reasons: list[str] = Field(default_factory=list)
    distance_m: int | None = None
    eta_sec: int | None = None
    rating_avg: float | None = None
    rating_count: int = 0


class M3RouteCard(BaseModel):
    origin_label: str
    destination_label: str
    origin_poi_id: str | None = None
    destination_poi_id: str | None = None
    entrance_id: str | None = None
    travel_mode: TravelMode
    departure_at: datetime
    distance_m: int | None = None
    duration_sec: int | None = None
    status: str = "ok"
    is_estimated: bool = False
    polyline: list[tuple[float, float]] | None = None
    network_version: str = "v1"


class M3TimePositionCard(BaseModel):
    query_time: str
    status: str
    label: str
    latitude: float | None = None
    longitude: float | None = None
    plan_id: str | None = None
    plan_version: int | None = None
    uncertainty_note: str = "Vị trí và thời điểm là ước tính theo lịch trình và ETA, không phải GPS thời gian thực."


class M3BookingPreviewCard(BaseModel):
    slot_id: str
    experience_id: str
    poi_id: str
    poi_name: str
    experience_name: str
    slot_start_at: datetime
    slot_end_at: datetime
    remaining_seats: int | None = None
    slot_version: int = 1
    amount_vnd: int = 0
    requires_user_confirmation: bool = True
    disclaimer: str = "AI không tự đặt chỗ, hủy chỗ hoặc thanh toán. Hãy bấm xác nhận để giữ chỗ 15 phút."


class GroundingReport(BaseModel):
    is_grounded: bool = True
    grounded_claim_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    checked_claims: int = 0
    unsupported_claims: list[str] = Field(default_factory=list)


class M3ConciergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=1500)
    conversation_id: str | None = Field(default=None, max_length=64)
    language: Literal["vi", "en"] = "vi"
    origin_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    origin_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    origin_label: str | None = Field(default=None, max_length=200)
    selected_poi_id: str | None = Field(default=None, max_length=120)
    selected_plan_id: str | None = Field(default=None, max_length=120)
    selected_plan_version: int | None = Field(default=None, ge=1)
    completed_stop_ids: list[str] = Field(default_factory=list)
    use_preferences: bool = True


class M3ConciergeResponse(BaseModel):
    conversation_id: str
    request_revision: int
    assistant_mode: Literal["openai_compatible", "gemini_compatible", "qwen_compatible", "local_fallback", "mock_offline"]
    prompt_version: str | None = None
    fallback_version: str | None = None
    intent: IntentDecomposition
    reply: str
    extracted_slots: ExtractedSlots
    structured_request: StructuredTripRequest | None = None
    assumptions: list[LocalText] = Field(default_factory=list)  # what `structured_request` holds that the visitor never said
    clarification_question: str | None = None
    clarification_chips: list[ClarificationChip] = Field(default_factory=list)
    poi_cards: list[POIEvidenceCard] = Field(default_factory=list)
    route_card: M3RouteCard | None = None
    plan_previews: list[M5PlanCandidate] = Field(default_factory=list)
    fewer_than_five_reason: str | None = None
    notices: list[LocalText] = Field(default_factory=list)  # what the planner says about the plans as a whole
    edit_diff_preview: M5ReplanDiff | None = None
    requires_edit_confirmation: bool = False
    time_position_card: M3TimePositionCard | None = None
    departure_suggestion: dict[str, Any] | None = None
    booking_preview_cards: list[M3BookingPreviewCard] = Field(default_factory=list)
    selection_event: dict[str, Any] | None = None
    tools_invoked: list[str] = Field(default_factory=list)
    grounding: GroundingReport = Field(default_factory=GroundingReport)
    security_flagged: bool = False
    latency_ms: float = 0.0


class M3ConversationStateResponse(BaseModel):
    conversation_id: str
    request_revision: int
    structured_request: dict[str, Any] | None = None
    extracted_slots: dict[str, Any] = Field(default_factory=dict)
    selected_poi_id: str | None = None
    selected_entrance_id: str | None = None
    selected_plan_id: str | None = None
    selected_plan_version: int | None = None
    completed_stop_ids: list[str] = Field(default_factory=list)
    turn_count: int = 0
    expires_at: datetime


class M3UserPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opt_out: bool = False
    preferred_intents: list[str] = Field(default_factory=list, max_length=10)
    must_tags: list[str] = Field(default_factory=list, max_length=10)
    prefer_tags: list[str] = Field(default_factory=list, max_length=15)
    dietary_tags: list[str] = Field(default_factory=list, max_length=10)
    require_wheelchair: bool = False
    default_travel_mode: TravelMode | None = None


class M3RetrievalSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    mode: Literal["lexical", "semantic", "hybrid"] = "hybrid"
    category: str | None = None
    taste: TripTaste | None = None  # ranks the places; `likes` also leaves out those that serve none of them
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_m: int = Field(default=5000, ge=200, le=30000)
    must_visit_poi_ids: list[str] = Field(default_factory=list)
    max_budget_vnd: int | None = Field(default=None, ge=0)
    party_size: int | None = Field(default=None, ge=1, le=50)
    open_at: datetime | None = None
    indoor_only: bool = False
    limit: int = Field(default=5, ge=1, le=20)


class M3RetrievalSearchResponse(BaseModel):
    mode: Literal["lexical", "semantic", "hybrid"]
    semantic_backend: str
    total_candidates: int
    items: list[POIEvidenceCard]


class M3ConfirmEditRequest(BaseModel):
    expected_revision: int = Field(ge=1)
    confirm: bool = True


class M3ConfirmBookingRequest(BaseModel):
    plan_id: str
    idempotency_key: str = Field(min_length=8, max_length=128)
    confirm_hold: bool = True
    expected_slot_versions: dict[str, int] = Field(default_factory=dict)
