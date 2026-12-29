"""Canonical M5 (and shared M3) schemas for Slot-Aware Multi-Objective Top-5 Optimization."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, computed_field, field_validator, model_validator

from app.core.enums import CostBasis, PriceLevel, Trust
from app.schemas.routing import TravelMode
from app.services.place_insights import LABELS


ActivityRole = Literal["an_sang", "an_trua", "an_toi", "trien_lam"]
StopKind = Literal["FREE_VISIT", "BOOKED_SLOT"]
SearchStatus = Literal[
    "optimal_or_exhaustive",
    "beam_complete",
    "beam_expanded",
    "complete_proven_infeasible",
    "search_limit_reached",
]
SolverMode = Literal["beam", "greedy", "exhaustive", "baseline"]


class GeoPoint(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    label: str | None = Field(default=None, max_length=200)
    poi_id: str | None = Field(default=None, max_length=120)
    entrance_id: str | None = Field(default=None, max_length=120)


class SlotLock(BaseModel):
    poi_id: str | None = Field(default=None, max_length=120)
    experience_id: str | None = Field(default=None, max_length=120)
    slot_id: str = Field(min_length=1, max_length=120)


# Interests offered beside the "gu" labels; no visitor story carries them.
EXTRA_LIKES = {"handicraft", "relaxation"}
_TASTE_CODES = {
    group: {code.split(":")[1] for code in LABELS if code.startswith(f"{group}:")} | (EXTRA_LIKES if group == "gu" else set())
    for group in ("ai", "gu", "la", "kk", "ngai")
}


class TripTaste(BaseModel):
    """What the visitor told us about themselves. Every field is optional and holds label ids without their group."""

    companions: str | None = None
    likes: list[str] = Field(default_factory=list, max_length=len(_TASTE_CODES["gu"]))
    identity: str | None = None
    vibe: list[str] = Field(default_factory=list, max_length=len(_TASTE_CODES["kk"]))
    avoid: list[str] = Field(default_factory=list, max_length=len(_TASTE_CODES["ngai"]))
    vegetarian: bool = False
    pace: Literal["thong_tha", "vua", "day"] = "vua"

    @model_validator(mode="after")
    def known_codes(self):
        for group, codes in {
            "ai": [self.companions], "gu": self.likes, "la": [self.identity], "kk": self.vibe, "ngai": self.avoid,
        }.items():
            for code in codes:
                if code is not None and code not in _TASTE_CODES[group]:
                    raise ValueError(f"Unknown taste code: {group}:{code}")
        self.likes, self.vibe, self.avoid = (list(dict.fromkeys(codes)) for codes in (self.likes, self.vibe, self.avoid))
        return self

    def is_set(self) -> bool:
        """True once anything besides the pace was answered."""
        return any((self.companions, self.likes, self.identity, self.vibe, self.avoid, self.vegetarian))


class StructuredTripRequest(BaseModel):
    """Canonical trip request shared by M3 AI Chat, Planner Form, and M5 Top-5 Optimizer."""

    model_config = ConfigDict(extra="ignore")

    origin: GeoPoint
    destination: GeoPoint
    start_at: datetime
    end_at: datetime
    group_size: int = Field(ge=1, le=50)
    budget_vnd: int = Field(ge=0)
    travel_mode: TravelMode = "motorcycle"
    intent_weights: dict[str, float] = Field(default_factory=dict, max_length=20)
    taste: TripTaste | None = None
    must_visit_poi_ids: list[str] = Field(default_factory=list, max_length=12)
    must_visit_experience_ids: list[str] = Field(default_factory=list, max_length=12)
    prefer_poi_ids: list[str] = Field(default_factory=list, max_length=20)
    prefer_experience_ids: list[str] = Field(default_factory=list, max_length=20)
    locked_slots: list[SlotLock] = Field(default_factory=list, max_length=12)
    excluded_poi_ids: list[str] = Field(default_factory=list, max_length=100)
    excluded_experience_ids: list[str] = Field(default_factory=list, max_length=100)
    buffer_min: int = Field(default=0, ge=0, le=240)
    require_wheelchair: bool = False
    require_verified: bool = False
    indoor_only_if_rain: bool = False
    prefer_indoor: bool = False
    activity_roles: list[ActivityRole] = Field(default_factory=list, max_length=4)
    dietary_tags: list[str] = Field(default_factory=list, max_length=12)
    max_stops: int = Field(default=5, ge=1, le=8)
    min_stops: int = Field(default=1, ge=1, le=8)
    radius_m: int = Field(default=6000, ge=500, le=50000)
    solver_mode: SolverMode = "beam"
    beam_width: int = Field(default=64, ge=4, le=512)
    quality_delta: float = Field(default=0.08, ge=0.0, le=1.0)
    mmr_lambda: float = Field(default=0.8, ge=0.0, le=1.0)
    time_budget_ms: int = Field(default=2500, ge=50, le=30000)
    seed: int = Field(default=42)
    verify_final_routes: bool = True
    request_revision: int = Field(default=1, ge=1)
    # When the last main meal before this trip ended, and whether it must stay in the plan. Set by a replan, never sent or stored.
    _last_meal: tuple[datetime | None, bool] = PrivateAttr(default=(None, False))

    @field_validator("start_at", "end_at")
    @classmethod
    def require_tz_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Datetime must include a timezone offset")
        return value

    @model_validator(mode="after")
    def validate_constraints(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be strictly after start_at")
        horizon_min = (self.end_at - self.start_at).total_seconds() / 60.0
        if self.buffer_min >= horizon_min:
            raise ValueError("buffer_min must be smaller than the trip duration")
        if self.min_stops > self.max_stops:
            raise ValueError("min_stops cannot exceed max_stops")
        if set(self.must_visit_poi_ids) & set(self.excluded_poi_ids):
            raise ValueError("A POI cannot be both must_visit and excluded")
        if set(self.must_visit_experience_ids) & set(self.excluded_experience_ids):
            raise ValueError("An experience cannot be both must_visit and excluded")
        for key, weight in self.intent_weights.items():
            if weight < 0:
                raise ValueError(f"intent_weights[{key!r}] must be non-negative")
        return self

    @property
    def last_meal(self) -> tuple[datetime | None, bool]:
        return self._last_meal

    def after_meal(self, end_at: datetime) -> StructuredTripRequest:
        """The same request for a traveler who left a main meal at `end_at`. That meal can no longer be dropped."""
        request = self.model_copy()
        request._last_meal = (end_at, True)
        return request

    def has_taste(self) -> bool:
        return self.taste is not None and self.taste.is_set()

    def normalized_intent_weights(self) -> dict[str, float]:
        if self.taste and self.taste.likes:
            return dict.fromkeys(self.taste.likes, 1.0 / len(self.taste.likes))
        positive = {k: float(v) for k, v in self.intent_weights.items() if float(v) > 0}
        if not positive:
            return {"general": 1.0}
        total = sum(positive.values())
        return {k: v / total for k, v in positive.items()}

    def horizon_sec(self) -> int:
        return max(1, int(round((self.end_at - self.start_at).total_seconds())))


class LocalText(BaseModel):
    code: str
    vi: str
    en: str


class StopReason(LocalText):
    source: Literal["ke", "suy", "catalog"]  # said by visitors, inferred from their stories, or known from the catalog


class M5Stop(BaseModel):
    stop_id: str
    order: int = Field(ge=1)
    stop_kind: StopKind
    poi_id: str
    poi_name: str
    category: str = "sightseeing"
    latitude: float
    longitude: float
    entrance_id: str | None = None
    entrance_label: str | None = None
    experience_id: str | None = None
    experience_name: str | None = None
    slot_id: str | None = None
    slot_version: int | None = None
    arrival_at: datetime
    service_start_at: datetime
    departure_at: datetime
    travel_sec_from_prev: int = Field(ge=0)
    wait_sec: int = Field(ge=0)
    service_duration_sec: int = Field(ge=0)
    cost_vnd: int | None = Field(default=None, ge=0)  # whole group; None when the price is unknown
    cost_unknown: bool = False
    cost_basis: CostBasis = "unknown"
    price_level: PriceLevel | None = None
    is_must: bool = False
    is_locked_slot: bool = False
    is_indoor: bool = True
    availability_status: str = "open"
    remaining_seats: int | None = None
    data_version: str = "v1"
    verification_status: str = "verified"
    trust: Trust = "recheck"
    people_count: int | None = None  # visitors who told us about the place
    hours_known: bool = False
    taste_reasons: list[StopReason] = Field(default_factory=list, max_length=2)
    taste_caution: StopReason | None = None  # something the visitor asked to avoid
    diet_note: str | None = None
    reasons: list[str] = Field(default_factory=list)
    source_url: str | None = None
    verified_at: datetime | None = None

    @model_validator(mode="after")
    def validate_stop_kind(self):
        if self.stop_kind == "BOOKED_SLOT" and (not self.slot_id or not self.experience_id):
            raise ValueError("BOOKED_SLOT stop requires non-null slot_id and experience_id")
        return self


class M5Leg(BaseModel):
    leg_id: str
    leg_order: int = Field(ge=1)
    from_id: str
    to_id: str
    from_label: str | None = None
    to_label: str | None = None
    from_entrance_id: str | None = None
    to_entrance_id: str | None = None
    travel_mode: TravelMode
    departure_at: datetime
    distance_m: int | None = Field(default=None, ge=0)
    duration_sec: int = Field(ge=0)
    status: str = "ok"
    is_estimated: bool = False
    polyline: list[tuple[float, float]] | None = None
    network_version: str = "v1"


class UtilityBreakdown(BaseModel):
    formula_version: str = "m5-utility-v1"
    fit_score: float = Field(ge=0.0, le=1.0)
    travel_efficiency: float = Field(ge=0.0, le=1.0)
    budget_efficiency: float | None = Field(default=None, ge=0.0, le=1.0)
    wait_efficiency: float = Field(ge=0.0, le=1.0)
    weights_used: dict[str, float]
    coverage_by_group: dict[str, float] = Field(default_factory=dict)
    total_utility: float = Field(ge=0.0, le=1.0)
    note: str = "Configurable multi-objective scalarization; weights are transparent parameters, not global optima."


class M5PlanCandidate(BaseModel):
    plan_id: str
    version: int = 1
    rank: int = Field(ge=1)
    canonical_signature: str
    stops: list[M5Stop]
    legs: list[M5Leg]
    total_cost_vnd: int = Field(ge=0)
    total_travel_sec: int = Field(ge=0)
    total_wait_sec: int = Field(ge=0)
    total_service_sec: int = Field(ge=0)
    estimated_return_at: datetime
    buffer_min: int = Field(default=0, ge=0)
    utility: UtilityBreakdown
    mmr_score: float | None = None
    max_jaccard_to_prior: float = Field(default=0.0, ge=0.0, le=1.0)
    pareto_nondominated: bool = True
    strengths: list[str] = Field(default_factory=list)
    trade_offs: list[str] = Field(default_factory=list)
    confidence_level: Literal["high", "medium", "low"] = "medium"
    preview_disclaimer: str = (
        "Đây là phương án dự kiến (preview), chưa giữ chỗ và không cam kết còn chỗ cho đến khi xác nhận giữ ca."
    )
    is_booking_confirmed: bool = False
    route_verified: bool = False
    data_version: str = "v1"
    network_version: str = "v1"
    confirmation_token: str | None = None

    @computed_field
    @property
    def cost_estimated(self) -> bool:
        """The total holds a reserve guessed from a price level."""
        return any(stop.cost_basis == "level" for stop in self.stops)

    @computed_field
    @property
    def unknown_price_count(self) -> int:
        """Stops the total leaves out because nobody knows their price."""
        return sum(stop.cost_basis == "unknown" for stop in self.stops)


class CandidateDiagnostic(BaseModel):
    poi_id: str
    experience_id: str | None = None
    slot_id: str | None = None
    reason_code: str
    detail: str


class M5Top5Response(BaseModel):
    request_id: str
    request_revision: int = 1
    solver_mode: SolverMode
    search_status: SearchStatus
    requested_count: int = 5
    returned_count: int = Field(ge=0, le=5)
    fewer_than_five_reason: str | None = None
    plans: list[M5PlanCandidate] = Field(default_factory=list)
    notices: list[LocalText] = Field(default_factory=list)
    infeasibility_reasons: list[str] = Field(default_factory=list)
    candidate_diagnostics: list[CandidateDiagnostic] = Field(default_factory=list)
    evaluated_candidates_count: int = 0
    feasible_pool_count: int = 0
    pareto_front_count: int = 0
    dominated_filtered_count: int = 0
    elapsed_ms: float = 0.0
    data_version: str = "v1"
    network_version: str = "v1"
    selection_event: dict[str, Any] | None = None


class M5SelectHoldRequest(BaseModel):
    plan: M5PlanCandidate
    trip_request: StructuredTripRequest
    idempotency_key: str = Field(min_length=8, max_length=128)
    expected_data_version: str | None = None
    expected_slot_versions: dict[str, int] = Field(default_factory=dict)
    confirm_hold: bool = True


class M5HoldResultItem(BaseModel):
    booking_id: str
    slot_id: str
    experience_id: str
    quantity: int
    amount_vnd: int
    status: str
    hold_expires_at: datetime | None = None
    slot_version: int


class M5SelectHoldResponse(BaseModel):
    itinerary_id: str
    plan_id: str
    itinerary_version: int
    idempotency_key: str
    reused_existing: bool = False
    holds: list[M5HoldResultItem] = Field(default_factory=list)
    data_version: str
    network_version: str
    selection_event: dict[str, Any]


class M5ReplanRequest(BaseModel):
    current_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    current_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    current_time: datetime | None = None
    delay_min: int = Field(default=0, ge=0, le=360)
    completed_stop_ids: list[str] = Field(default_factory=list)
    locked_slot_ids: list[str] = Field(default_factory=list)
    add_must_poi_ids: list[str] = Field(default_factory=list)
    remove_poi_ids: list[str] = Field(default_factory=list)
    new_budget_vnd: int | None = Field(default=None, ge=0)
    new_end_at: datetime | None = None
    apply_changes: bool = False

    @field_validator("current_time", "new_end_at")
    @classmethod
    def ensure_tz(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            return value.replace(tzinfo=timezone.utc)
        return value


class M5ReplanDiff(BaseModel):
    preserved_completed_stop_ids: list[str] = Field(default_factory=list)
    preserved_booked_slot_ids: list[str] = Field(default_factory=list)
    added_poi_ids: list[str] = Field(default_factory=list)
    removed_poi_ids: list[str] = Field(default_factory=list)
    retimed_stop_ids: list[str] = Field(default_factory=list)
    cost_delta_vnd: int | None = 0  # None: a price in either plan is unknown or only estimated
    travel_delta_sec: int = 0
    return_time_delta_min: int = 0
    reasons: list[str] = Field(default_factory=list)


class M5ReplanResponse(BaseModel):
    itinerary_id: str
    base_version: int
    new_version: int | None = None
    applied: bool = False
    feasible: bool = True
    preview_plan: M5PlanCandidate | None = None
    diff: M5ReplanDiff
    infeasibility_reasons: list[str] = Field(default_factory=list)
    notices: list[LocalText] = Field(default_factory=list)


class M5DepartureGridRequest(BaseModel):
    trip_request: StructuredTripRequest
    earliest_departure: datetime
    latest_departure: datetime
    step_min: int = Field(default=15, ge=5, le=60)

    @field_validator("earliest_departure", "latest_departure")
    @classmethod
    def require_tz(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Datetime must include a timezone offset")
        return value


class M5DepartureGridEntry(BaseModel):
    departure_at: datetime
    feasible: bool
    total_utility: float | None = None
    total_wait_sec: int | None = None
    total_travel_sec: int | None = None
    estimated_return_at: datetime | None = None
    infeasibility_reasons: list[str] = Field(default_factory=list)


class M5DepartureGridResponse(BaseModel):
    entries: list[M5DepartureGridEntry]
    best_grid_departure: datetime | None = None
    latest_feasible_departure: datetime | None = None
    is_grid_search_only: bool = True
    disclaimer: str = (
        "Kết quả chỉ đánh giá trên lưới giờ rời rạc đã cấu hình, không khẳng định cực trị chính xác toàn cục."
    )


class M5EtaUncertaintyRequest(BaseModel):
    plan: M5PlanCandidate
    trip_request: StructuredTripRequest
    scenario_multipliers: list[float] = Field(default_factory=lambda: [0.95, 1.0, 1.08, 1.15, 1.25])
    calibration_passed: bool = False
    calibration_sample_count: int = 0


class M5EtaUncertaintyResponse(BaseModel):
    probability_on_time: float | None = None
    display_probability: bool = False
    recommended_buffer_min: int
    feasible_scenarios: int
    total_scenarios: int
    calibration_status: Literal["calibrated", "uncalibrated_buffer_fallback"]
    disclaimer: str


class M5RoadTripStopSpec(BaseModel):
    poi_id: str
    name: str
    chainage_km: float = Field(ge=0.0)
    day_index: int = Field(ge=1, le=14)
    duration_min: int = Field(ge=10, le=600)
    cost_vnd: int = Field(ge=0)
    utility_score: float = Field(ge=0.0, le=1.0)
    is_lodging: bool = False


class M5RoadTripRequest(BaseModel):
    corridor_id: str = "hcmc-dalat-ql20"
    total_days: int = Field(default=2, ge=1, le=7)
    shared_budget_vnd: int = Field(ge=0)
    daily_time_budget_min: int = Field(default=480, ge=60, le=960)
    avg_speed_kmh: float = Field(default=50.0, gt=5.0, le=120.0)
    candidates: list[M5RoadTripStopSpec] = Field(default_factory=list)


class M5RoadTripResponse(BaseModel):
    corridor_id: str
    algorithm: Literal["S-CDP"] = "S-CDP"
    enabled_for_production: bool = False
    pilot_accepted: bool = False
    selected_stops: list[M5RoadTripStopSpec]
    total_cost_vnd: int
    total_utility: float
    lodging_nights_covered: int
    disclaimer: str


class M5EvLegSpec(BaseModel):
    from_label: str
    to_label: str
    distance_km: float = Field(ge=0.0)
    charger_available_kwh: float | None = Field(default=None, ge=0.0)
    charger_power_kw: float | None = Field(default=None, gt=0.0)
    charger_plug: str | None = None
    charger_verified: bool = False
    meal_available_during_charge: bool = False


class M5EvPlanRequest(BaseModel):
    battery_capacity_kwh: float = Field(default=60.0, gt=10.0)
    initial_soc_pct: float = Field(default=80.0, ge=5.0, le=100.0)
    min_soc_pct: float = Field(default=15.0, ge=5.0, le=50.0)
    consumption_kwh_per_km: float = Field(default=0.18, gt=0.05, le=1.0)
    vehicle_plug: str = "CCS2"
    legs: list[M5EvLegSpec]


class M5EvLegResult(BaseModel):
    from_label: str
    to_label: str
    arrival_soc_pct: float
    charged_kwh: float = 0.0
    charge_duration_min: int = 0
    departure_soc_pct: float
    feasible: bool
    meal_during_charge_verified: bool = False
    reason: str | None = None


class M5EvPlanResponse(BaseModel):
    feasible: bool
    live_charger_status_supported: bool = False
    legs: list[M5EvLegResult]
    final_soc_pct: float
    disclaimer: str
