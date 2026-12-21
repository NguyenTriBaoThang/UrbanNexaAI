from datetime import datetime, timezone
from typing import Literal

from app.core.catalog_sync import get_catalog_sync_state

from fastapi import APIRouter, Depends, HTTPException, Path as ApiPath, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.adapters.routing.provider import RoutingProviderError
from app.api.dependencies import get_db
from app.api.guards import public, require, require_user
from app.api.permissions import P
from app.api.routing_errors import routing_http_error
from app.core.config import settings
from app.models.entities import User
from app.schemas.geocoding import GeocodeResponse
from app.schemas.routing import (
    CorridorSearchRequest,
    CorridorSearchResponse,
    DepartureWindowRequest,
    DepartureWindowResponse,
    DetailedRouteRequest,
    DetailedRouteResult,
    EntranceSelectionRequest,
    EntranceSelectionResult,
    EVEstimateRequest,
    GpsDelayReplanRequest,
    GpsDelayReplanResponse,
    GpsTripUploadRequest,
    InsertionCostRequest,
    InsertionCostResponse,
    InvalidationEventRequest,
    InvalidationEventResponse,
    MatrixRequest,
    MatrixResult,
    RouteRequest,
    RouteResult,
    RoutingContextSnapshot,
    SimulatedPositionRequest,
    SimulatedPositionResponse,
)
from app.services.integration_config import IntegrationSecretConfigurationError, resolve_integration_value
from app.services.routing_cache import process_invalidation_event, routing_cache
from app.services.routing_context import (
    estimate_ev_trip,
    fetch_routing_context,
    get_road_trip_corridor,
)
from app.services.routing_corridor import (
    build_gps_delay_replan,
    compute_insertion_cost,
    evaluate_departure_windows,
    search_corridor_pois,
    simulate_position_at_time,
)
from app.services.routing_entrances import select_entrance_for_poi
from app.services.routing_gps_eval import (
    delete_gps_trip_records,
    get_gps_dataset_manifest_summary,
    record_gps_trip,
)
from app.services.routing_matrix import compute_directed_matrix
from app.services.routing_registry import capabilities_registry_snapshot, routing_telemetry
from app.services.routing_service import (
    make_geocoding_provider,
    make_routing_provider,
    resolve_detailed_route,
    resolve_route,
    walking_provider,
)

router = APIRouter(prefix="/api", tags=["routing and geocoding"])


class RoutePoint(BaseModel):
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class RoadRouteRequest(BaseModel):
    origin: RoutePoint
    destination: RoutePoint
    mode: Literal["motorcycle", "car"] = "motorcycle"


@router.post("/routing/route", response_model=RouteResult)
def route(
    body: RouteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Resolve one directed leg. Check status before using its distance, ETA or geometry."""
    return resolve_route(body, db)


@router.post("/routing/route/detailed", response_model=DetailedRouteResult)
def detailed_route(
    body: DetailedRouteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Resolve one directed leg with entrance selection, endpoint check, maneuvers, cache status, and context."""
    return resolve_detailed_route(body, db)


@router.post("/routing/matrix", response_model=MatrixResult)
def route_matrix(
    body: MatrixRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Compute an asymmetric origin x destination matrix keeping exact input axis ID order."""
    try:
        return compute_directed_matrix(body, db)
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "MATRIX_LIMIT_EXCEEDED", "message": str(error)},
        ) from error


@router.post("/routing/entrances/select", response_model=EntranceSelectionResult)
def select_entrance(
    body: EntranceSelectionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Select an entrance by travel mode, opening hours, and accessibility with explicit fallback warning."""
    return select_entrance_for_poi(
        db,
        body.poi_id,
        body.mode,
        at_time=body.at_time,
        require_wheelchair=body.require_wheelchair,
        explicit_entrance_id=body.explicit_entrance_id,
        snap_threshold_m=body.snap_threshold_m,
    )


@router.post("/routing/corridor/search", response_model=CorridorSearchResponse)
def corridor_search(
    body: CorridorSearchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Find reachable POIs inside a route polyline buffer and rank strictly by routed detour."""
    return search_corridor_pois(body, db)


@router.post("/routing/insertion-cost", response_model=InsertionCostResponse)
def insertion_cost(
    body: InsertionCostRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Compute exact directed detour delta tau(i,p)+tau(p,j)-tau(i,j), wait, and downstream impact."""
    return compute_insertion_cost(body, db)


@router.post("/routing/position/simulate", response_model=SimulatedPositionResponse)
def simulate_position(
    body: SimulatedPositionRequest,
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Interpolate travelling, waiting, or visiting estimated position along a schedule."""
    return simulate_position_at_time(body)


@router.post("/routing/departure-windows", response_model=DepartureWindowResponse)
def departure_windows(
    body: DepartureWindowRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Evaluate a bounded grid of departure times against stop windows, deadline, and budget."""
    try:
        return evaluate_departure_windows(body, db)
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_DEPARTURE_WINDOW", "message": str(error)},
        ) from error


@router.post("/routing/replan/gps-delay", response_model=GpsDelayReplanResponse)
def gps_delay_replan(
    body: GpsDelayReplanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Compute remaining legs from consented GPS or manual position without mutating completed stops."""
    result = build_gps_delay_replan(body, db)
    if result.status == "consent_required":
        raise HTTPException(
            status_code=403,
            detail={"code": "GPS_CONSENT_REQUIRED", "message": "Explicit consent is required to use live GPS."},
        )
    return result


@router.get(
    "/routing/context",
    response_model=RoutingContextSnapshot,
    dependencies=[Depends(public("weather, air quality, and honest traffic/flood status snapshot"))],
)
def routing_context(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
):
    """Return weather/AQI/traffic/flood context with explicit source, expiry, and unknown defaults."""
    return fetch_routing_context(latitude, longitude)


@router.get("/routing/telemetry")
def routing_telemetry_snapshot(_principal=Depends(require(P.OPS_READ))):
    """Per-provider routing latency, error codes, cache hit/miss, cost units, and circuit state."""
    return {
        "cache": routing_cache.stats(),
        "providers": routing_telemetry.snapshot(),
        "registry": capabilities_registry_snapshot(),
    }


@router.post("/routing/invalidation/events", response_model=InvalidationEventResponse)
def ingest_invalidation_event(
    body: InvalidationEventRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.ADMIN_SYSTEM)),
):
    """Idempotently consume PoiPublished, EntranceChanged, or GraphVersionUpdated events."""
    return process_invalidation_event(db, body)


@router.get(
    "/routing/extensions/road-trip",
    dependencies=[Depends(public("conditional P2 road-trip corridor reference scaffold"))],
)
def road_trip_corridor():
    """Return the conditional P2 TP.HCM-Da Lat corridor reference scaffold."""
    return get_road_trip_corridor()


@router.post(
    "/routing/extensions/ev-estimate",
    dependencies=[Depends(public("conditional P2 EV energy estimator with insufficient-data guard"))],
)
def ev_estimate(body: EVEstimateRequest):
    """Illustrative EV consumption estimator that never promises live charger availability."""
    return estimate_ev_trip(body)


@router.get("/routing/gps-dataset/manifest")
def gps_dataset_manifest(_principal=Depends(require(P.OPS_READ))):
    """Return anonymized GPS evaluation dataset manifest, baseline ETA metrics, and ML gate status."""
    return get_gps_dataset_manifest_summary()


@router.post("/routing/gps-dataset/records", status_code=201)
def upload_gps_trip_record(
    body: GpsTripUploadRequest,
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Accept a single consented anonymized trip observation without logging raw GPS."""
    try:
        return record_gps_trip(body)
    except PermissionError as error:
        raise HTTPException(
            status_code=403,
            detail={"code": "GPS_CONSENT_REQUIRED", "message": "Consent is required before storing trip metrics."},
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_TRIP_OBSERVATION", "message": str(error)},
        ) from error


@router.delete("/routing/gps-dataset/records/{trip_hash}")
def delete_gps_trip_record(
    trip_hash: str = ApiPath(min_length=8, max_length=64, pattern=r"^[a-f0-9]+$"),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Delete anonymized GPS evaluation records matching the supplied trip hash."""
    removed = delete_gps_trip_records(trip_hash)
    return {"trip_hash": trip_hash, "deleted_count": removed}


@router.post("/routing/road")
def road_route(
    body: RoadRouteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    try:
        route_est = make_routing_provider(db).get_route(
            (body.origin.lat, body.origin.lon), (body.destination.lat, body.destination.lon), body.mode
        )
        if route_est.provider != "goong_directions_v2" or not route_est.geometry:
            raise RoutingProviderError("Road geometry unavailable")
    except (RoutingProviderError, IntegrationSecretConfigurationError) as error:
        retry = getattr(error, "retry_after_sec", None)
        raise HTTPException(
            503,
            "Không lấy được tuyến đường Goong. Không vẽ đường nối thẳng thay thế.",
            headers={"Retry-After": str(retry)} if retry else None,
        ) from error
    return {
        "provider": route_est.provider,
        "mode": body.mode,
        "attribution": route_est.attribution,
        "source_uri": route_est.source_uri,
        "coordinates": [[lon, lat] for lat, lon in route_est.geometry],
        "distance_m": route_est.distance_m,
        "duration_min": route_est.duration_min,
        "is_realtime": route_est.is_realtime,
    }


@router.get("/routing/capabilities", dependencies=[Depends(public("routing provider capabilities"))])
def routing_capabilities(db: Session = Depends(get_db)):
    try:
        routing_provider = (resolve_integration_value(db, "routing", "provider") or "goong").strip().lower()
        geocoding_provider = (resolve_integration_value(db, "routing", "geocoding_provider") or "goong").strip().lower()
        goong_api_key = (resolve_integration_value(db, "routing", "goong_api_key") or "").strip()
    except IntegrationSecretConfigurationError as error:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "ROUTING_CONFIGURATION_UNAVAILABLE",
                "message": "Routing integration settings are unavailable.",
            },
        ) from error
    modes = {
        "mock": ["walking", "bicycling", "driving", "motorcycle", "car", "transit"],
        "goong": ["motorcycle", "car"],
    }.get(routing_provider, [])
    walking = walking_provider() if routing_provider == "goong" else None
    graph = walking.ready_version() if walking else None
    if graph:
        # An active local graph works without a Goong credential.
        modes = [*modes, "walking"] if goong_api_key else ["walking"]
    mock_allowed = not settings.real_data_only
    sync_state = get_catalog_sync_state(db)
    configured = (
        bool(graph)
        or (routing_provider == "mock" and mock_allowed)
        or (routing_provider == "goong" and bool(goong_api_key))
    )
    return {
        "provider": "valhalla" if graph and not goong_api_key else routing_provider,
        "configured": configured,
        "supported_modes": modes,
        "walking_network_version": graph,
        "eta_is_realtime": False,
        "geocoding_provider": geocoding_provider,
        "geocoding_configured": geocoding_provider == "goong" and bool(goong_api_key),
        "mock_allowed": mock_allowed,
        "data_mode": "real" if settings.real_data_only else "mixed",
        "providers": capabilities_registry_snapshot(),
        "catalog_version": sync_state["catalog_version"],
        "active_boundary_version": sync_state["active_boundary_version"],
    }


@router.get(
    "/geocoding/forward",
    response_model=GeocodeResponse,
    dependencies=[Depends(public("address lookup; relies on rate limiting"))],
)
def forward_geocode(address: str = Query(min_length=3, max_length=300), db: Session = Depends(get_db)):
    try:
        result = make_geocoding_provider(db).forward(address)
    except RoutingProviderError as error:
        raise routing_http_error(error, geocoding=True) from error

    now = datetime.now(timezone.utc)
    resolved_at = result.resolved_at
    if resolved_at.tzinfo is None:
        resolved_at = resolved_at.replace(tzinfo=timezone.utc)
    return {
        "query": address,
        "provider": result.provider,
        "source_uri": result.source_uri,
        "resolved_at": resolved_at,
        "valid_until": result.valid_until,
        "age_seconds": max(0, int((now - resolved_at).total_seconds())),
        "results": [candidate.__dict__ for candidate in result.results],
    }
