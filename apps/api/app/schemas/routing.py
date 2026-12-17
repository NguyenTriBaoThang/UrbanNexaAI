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
