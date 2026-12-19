"""M2 routing contracts. All durations here are seconds, all distances are metres."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Latitude = Annotated[float, Field(strict=True, ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180, allow_inf_nan=False)]
Quantity = Annotated[int, Field(strict=True, ge=0)]
TravelMode = Literal["motorcycle", "car", "driving", "walking", "bicycling", "transit"]
RouteStatus = Literal["ok", "fallback_haversine", "unreachable", "unavailable"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RouteEndpoint(Contract):
    model_config = ConfigDict(
        json_schema_extra={
            "anyOf": [
                {
                    "required": ["entrance_id"],
                    "properties": {
                        "entrance_id": {"type": "string"},
                        "latitude": {"type": "null"},
                        "longitude": {"type": "null"},
                    },
                },
                {
                    "required": ["latitude", "longitude"],
                    "properties": {
                        "latitude": {"type": "number"},
                        "longitude": {"type": "number"},
                    },
                },
            ],
        }
    )
    id: Identifier | None = None
    entrance_id: Identifier | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def validate_location(self) -> Self:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude")
        if self.latitude is None and self.entrance_id is None:
            raise ValueError("A point needs coordinates or an entrance_id")
        return self


class MatrixEndpoint(RouteEndpoint):
    id: Identifier


class RoutingContext(Contract):
    mode: TravelMode = Field(validation_alias=AliasChoices("mode", "travel_mode"))
    departure_at: AwareDatetime
    network_version: Identifier | None = Field(default=None, description="Requested network revision, if known.")

    @field_validator("departure_at", mode="before")
    @classmethod
    def require_iso_timestamp(cls, value):
        if not isinstance(value, datetime) and not (isinstance(value, str) and "T" in value.upper()):
            raise ValueError("Use an ISO 8601 timestamp with a UTC offset")
        return value


class RouteRequest(RoutingContext):
    origin: RouteEndpoint
    destination: RouteEndpoint


class MatrixRequest(RoutingContext):
    origins: list[MatrixEndpoint] = Field(min_length=1)
    destinations: list[MatrixEndpoint] = Field(min_length=1)

    @field_validator("origins", "destinations")
    @classmethod
    def unique_ids(cls, points: list[MatrixEndpoint]) -> list[MatrixEndpoint]:
        if len({p.id for p in points}) != len(points):
            raise ValueError("Duplicate point id on the same matrix axis")
        return points


class RouteGeometry(Contract):
    """GeoJSON positions are [longitude, latitude], in travel order."""

    type: Literal["LineString"]
    coordinates: list[tuple[Longitude, Latitude]] = Field(min_length=2)


def _metrics_schema(*, with_geometry: bool = False) -> dict:
    available = {"distance_m": {"type": "integer"}, "duration_sec": {"type": "integer"}}
    missing = {"distance_m": {"type": "null"}, "duration_sec": {"type": "null"}}
    if with_geometry:
        available["duration_precision"] = {"type": "string"}
        missing["duration_precision"] = {"type": "null"}
        missing["geometry"] = {"type": "null"}
    conditions = {
        "if": {"properties": {"status": {"enum": ["ok", "fallback_haversine"]}}},
        "then": {"properties": available},
        "else": {"properties": missing},
    }
    if with_geometry:
        conditions["then"]["if"] = {"properties": {"status": {"const": "fallback_haversine"}}}
        conditions["then"]["then"] = {"properties": {"geometry": {"type": "null"}}}
    return conditions


class RouteMetrics(Contract):
    model_config = ConfigDict(json_schema_extra=_metrics_schema())
    status: RouteStatus
    distance_m: Quantity | None = Field(description="Distance in metres, null for a failed leg.")
    duration_sec: Quantity | None = Field(
        validation_alias=AliasChoices("duration_sec", "duration_s"),
        description="Estimated travel time in seconds, null for a failed leg.",
    )

    @model_validator(mode="after")
    def validate_metrics(self) -> Self:
        available = self.status in ("ok", "fallback_haversine")
        if (self.distance_m is not None) != available or (self.duration_sec is not None) != available:
            raise ValueError("Provide both metrics for usable legs and neither for failed legs")
        return self


class RouteResult(RouteMetrics, RouteRequest):
    model_config = ConfigDict(json_schema_extra=_metrics_schema(with_geometry=True))
    source: Identifier
    network_version: Identifier | None = Field(description="Actual graph revision, null if unknown.")
    geometry: RouteGeometry | None
    reason_code: Identifier | None = None
    retry_after_sec: int | None = Field(default=None, ge=1, description="Remaining quota pause in seconds.")
    attribution: Identifier | None = Field(default=None, description="Display credit for the routing provider.")
    source_uri: str | None = Field(default=None, description="Public provider documentation, without credentials.")
    duration_precision: Literal["second", "minute"] | None
    is_realtime: bool
    departure_applied: bool = Field(description="True only if the provider used the requested departure time.")

    @model_validator(mode="after")
    def validate_geometry(self) -> Self:
        if (self.duration_sec is None) != (self.duration_precision is None):
            raise ValueError("Specify the precision of each available ETA")
        if self.status != "ok" and self.geometry is not None:
            raise ValueError("Only a routed leg can carry road geometry")
        return self


class MatrixCell(RouteMetrics):
    origin_id: Identifier
    destination_id: Identifier


class MatrixResult(RoutingContext):
    network_version: Identifier | None = Field(description="Actual graph revision, null if unknown.")
    cells: list[MatrixCell] = Field(min_length=1)

    @field_validator("cells")
    @classmethod
    def unique_pairs(cls, cells: list[MatrixCell]) -> list[MatrixCell]:
        if len({(c.origin_id, c.destination_id) for c in cells}) != len(cells):
            raise ValueError("Duplicate directed matrix cell")
        return cells


# ---------------------------------------------------------------------------
# M2-05 .. M2-24 extended contracts (additive; M2-02 schemas above stay intact)
# ---------------------------------------------------------------------------


class RouteManeuver(Contract):
    instruction: str
    distance_m: Quantity | None = None
    duration_sec: Quantity | None = None
    maneuver_type: str = "continue"
    street_name: str | None = None
    location: tuple[Longitude, Latitude] | None = None


class EndpointCheck(Contract):
    origin_offset_m: float | None = Field(default=None, ge=0)
    destination_offset_m: float | None = Field(default=None, ge=0)
    threshold_m: float = Field(gt=0)
    within_threshold: bool = True
    warnings: list[str] = Field(default_factory=list)


class EntranceSelectionRequest(Contract):
    poi_id: Identifier
    mode: TravelMode
    at_time: AwareDatetime | None = None
    require_wheelchair: bool = False
    explicit_entrance_id: Identifier | None = None
    snap_threshold_m: float | None = Field(default=None, gt=0, le=500)


class EntranceSelectionResult(Contract):
    poi_id: Identifier
    entrance_id: Identifier | None = None
    access_type: str | None = None
    label: str | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    used_poi_center_fallback: bool = False
    warning: str | None = None
    status: Literal["ok", "fallback_center", "unavailable"] = "ok"
    snap_distance_m: float | None = Field(default=None, ge=0)
    within_snap_threshold: bool = True


class RoutingContextSnapshot(Contract):
    status: Literal["ok", "unknown", "stale"]
    source: str | None = None
    observed_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    is_realtime: bool = False
    weather: dict | None = None
    air_quality: dict | None = None
    traffic: dict = Field(
        default_factory=lambda: {
            "status": "unknown",
            "source": None,
            "is_realtime": False,
            "reason": "NO_LICENSED_TRAFFIC_FEED",
        }
    )
    flood: dict = Field(
        default_factory=lambda: {
            "status": "unknown",
            "risk_state": "unknown",
            "is_realtime": False,
        }
    )


class ETAInterval(Contract):
    point_eta_sec: Quantity | None = None
    p10_sec: Quantity | None = None
    p50_sec: Quantity | None = None
    p90_sec: Quantity | None = None
    calibrated: bool = False
    coverage: float | None = None
    mean_width_sec: float | None = None
    scenario: str = "dry_baseline"
    note: str = "Insufficient field GPS samples for calibrated intervals."


class DetailedRouteRequest(RouteRequest):
    require_wheelchair: bool = False
    include_maneuvers: bool = True
    include_context: bool = True
    snap_threshold_m: float | None = Field(default=None, gt=0, le=500)


class DetailedRouteResult(Contract):
    route: RouteResult
    maneuvers: list[RouteManeuver] = Field(default_factory=list)
    origin_entrance: EntranceSelectionResult | None = None
    destination_entrance: EntranceSelectionResult | None = None
    endpoint_check: EndpointCheck | None = None
    cache_status: Literal["hit", "miss", "bypass"] = "bypass"
    stale: bool = False
    warnings: list[str] = Field(default_factory=list)
    context: RoutingContextSnapshot | None = None
    eta_interval: ETAInterval | None = None


class CorridorSearchRequest(RoutingContext):
    origin: RouteEndpoint
    destination: RouteEndpoint
    polyline: RouteGeometry | None = None
    buffer_m: float = Field(default=350.0, gt=0, le=5000)
    max_candidates: int = Field(default=12, ge=1, le=50)
    categories: list[str] = Field(default_factory=list)
    max_price_vnd: int | None = Field(default=None, ge=0)
    visit_duration_min: int = Field(default=30, ge=0, le=480)


class CorridorCandidate(Contract):
    poi_id: Identifier
    name: str
    category: str
    latitude: Latitude
    longitude: Longitude
    entrance_id: Identifier | None = None
    used_poi_center_fallback: bool = False
    spatial_distance_m: float
    h3_r9: str | None = None
    detour_distance_m: int
    detour_duration_sec: int
    total_impact_sec: int
    leg_to_poi_status: RouteStatus
    leg_from_poi_status: RouteStatus


class ExcludedCorridorCandidate(Contract):
    poi_id: Identifier
    name: str
    spatial_distance_m: float
    reason: str


class CorridorSearchResponse(Contract):
    mode: TravelMode
    network_version: str | None = None
    spatial_index_mode: Literal["h3_r9", "approx_grid_fallback"]
    h3_cells: list[str] = Field(default_factory=list)
    base_route_status: RouteStatus
    base_duration_sec: int | None = None
    base_distance_m: int | None = None
    candidates: list[CorridorCandidate] = Field(default_factory=list)
    excluded: list[ExcludedCorridorCandidate] = Field(default_factory=list)
    truncated: bool = False


class InsertionCostRequest(RoutingContext):
    from_point: RouteEndpoint
    to_point: RouteEndpoint
    candidate_poi: RouteEndpoint
    visit_duration_sec: int = Field(default=1800, ge=0, le=28800)
    candidate_open_at: AwareDatetime | None = None
    candidate_close_at: AwareDatetime | None = None
    downstream_deadline_at: AwareDatetime | None = None


class InsertionCostResponse(Contract):
    status: Literal["ok", "unreachable", "unavailable"]
    reason_code: str | None = None
    direct_leg: RouteResult
    leg_to_poi: RouteResult
    leg_from_poi: RouteResult
    haversine_delta_m: int | None = None
    delta_distance_m: int | None = None
    delta_travel_sec: int | None = None
    wait_sec: int = 0
    visit_duration_sec: int = 0
    downstream_shift_sec: int | None = None
    total_impact_sec: int | None = None
    estimated_arrival_at_candidate: AwareDatetime | None = None
    estimated_arrival_at_destination: AwareDatetime | None = None
    downstream_feasible: bool | None = None


class SimulationStop(Contract):
    stop_id: Identifier
    latitude: Latitude
    longitude: Longitude
    arrive_at: AwareDatetime
    visit_start_at: AwareDatetime
    visit_end_at: AwareDatetime


class SimulationLeg(Contract):
    leg_order: int = Field(ge=0)
    from_stop_id: Identifier
    to_stop_id: Identifier
    departure_at: AwareDatetime
    arrival_at: AwareDatetime
    geometry: RouteGeometry


class SimulatedPositionRequest(Contract):
    at_time: AwareDatetime
    stops: list[SimulationStop] = Field(min_length=1)
    legs: list[SimulationLeg] = Field(default_factory=list)


class SimulatedPositionResponse(Contract):
    at_time: AwareDatetime
    state: Literal["before_start", "travelling", "waiting", "visiting", "completed", "unavailable"]
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    is_estimated: bool = True
    active_stop_id: str | None = None
    active_leg_order: int | None = None
    progress_ratio: float | None = Field(default=None, ge=0, le=1)


class DepartureWindowStop(Contract):
    id: Identifier
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    entrance_id: Identifier | None = None
    visit_duration_sec: int = Field(default=1800, ge=0, le=28800)
    open_at: AwareDatetime | None = None
    close_at: AwareDatetime | None = None
    cost_vnd: int = Field(default=0, ge=0)


class DepartureWindowRequest(Contract):
    mode: TravelMode
    window_start: AwareDatetime
    window_end: AwareDatetime
    step_minutes: int = Field(default=30, ge=5, le=180)
    max_departures: int = Field(default=12, ge=1, le=24)
    deadline_at: AwareDatetime | None = None
    max_budget_vnd: int | None = Field(default=None, ge=0)
    network_version: Identifier | None = None
    stops: list[DepartureWindowStop] = Field(min_length=2)


class DepartureWindowCandidate(Contract):
    departure_at: AwareDatetime
    estimated_finish_at: AwareDatetime | None = None
    total_distance_m: int | None = None
    total_travel_sec: int | None = None
    total_wait_sec: int = 0
    total_cost_vnd: int = 0
    feasible: bool
    reason_code: str | None = None


class DepartureWindowResponse(Contract):
    mode: TravelMode
    network_version: str | None = None
    is_guarantee: bool = False
    search_truncated: bool = False
    evaluated_departures: int
    candidates: list[DepartureWindowCandidate] = Field(default_factory=list)


class GpsDelayReplanRequest(Contract):
    itinerary_id: Identifier | None = None
    input_source: Literal["gps", "manual"]
    consent_granted: bool = False
    current_position: RouteEndpoint
    current_time: AwareDatetime
    mode: TravelMode
    completed_stop_ids: list[Identifier] = Field(default_factory=list)
    remaining_stops: list[DepartureWindowStop] = Field(min_length=1)
    planned_next_arrival_at: AwareDatetime | None = None
    network_version: Identifier | None = None


class GpsDelayReplanResponse(Contract):
    status: Literal["ok", "consent_required", "unavailable"]
    reason_code: str | None = None
    input_source: Literal["gps", "manual"]
    preserved_completed_stop_ids: list[str] = Field(default_factory=list)
    delay_sec: int | None = None
    remaining_legs: list[RouteResult] = Field(default_factory=list)
    m5_replan_payload: dict | None = None


class InvalidationEventRequest(Contract):
    event_id: Identifier
    event_type: Literal["PoiPublished", "EntranceChanged", "GraphVersionUpdated"]
    poi_id: Identifier | None = None
    entrance_id: Identifier | None = None
    old_network_version: Identifier | None = None
    new_network_version: Identifier | None = None


class InvalidationEventResponse(Contract):
    event_id: str
    event_type: str
    duplicate_ignored: bool
    cache_entries_invalidated: int
    affected_itinerary_ids: list[str] = Field(default_factory=list)
    stale_flagged: bool


class GpsTripUploadRequest(Contract):
    trip_key: Identifier
    consent_granted: bool
    mode: TravelMode
    departure_at: AwareDatetime
    arrival_at: AwareDatetime
    predicted_duration_sec: int = Field(gt=0)
    distance_m: int = Field(ge=0)
    provider: Identifier
    network_version: Identifier | None = None
    weather_condition: str | None = None
    road_type: str | None = None
    device_label: str | None = Field(default=None, max_length=64)
    waypoints: list[tuple[Longitude, Latitude]] = Field(default_factory=list, max_length=500)


class EVEstimateRequest(Contract):
    distance_m: int = Field(ge=0, le=2_000_000)
    battery_kwh: float = Field(default=60.0, gt=0, le=300)
    current_soc_pct: float = Field(default=80.0, ge=0, le=100)
    consumption_kwh_per_100km: float = Field(default=16.5, gt=0, le=100)
    connector_type: Literal["CCS2", "Type2", "GB/T", "VinFast"] = "CCS2"
