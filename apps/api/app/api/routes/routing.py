from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.adapters.routing.provider import RoutingProviderError
from app.api.dependencies import get_db
from app.api.guards import public, require_user
from app.api.permissions import P
from app.api.routing_errors import routing_http_error
from app.core.config import settings
from app.models.entities import User
from app.schemas.geocoding import GeocodeResponse
from app.schemas.routing import RouteRequest, RouteResult
from app.services.integration_config import IntegrationSecretConfigurationError, resolve_integration_value
from app.services.routing_service import make_geocoding_provider, make_routing_provider, resolve_route, walking_provider

router = APIRouter(prefix="/api", tags=["routing and geocoding"])


class RoutePoint(BaseModel):
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class RoadRouteRequest(BaseModel):
    origin: RoutePoint
    destination: RoutePoint
    mode: Literal['motorcycle', 'car'] = 'motorcycle'


@router.post("/routing/route", response_model=RouteResult)
def route(
    body: RouteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user(P.TRIP_USE)),
):
    """Resolve one directed leg. Check status before using its distance, ETA or geometry."""
    return resolve_route(body, db)


@router.post('/routing/road')
def road_route(body: RoadRouteRequest, db: Session = Depends(get_db),
               user: User = Depends(require_user(P.TRIP_USE))):
    try:
        route = make_routing_provider(db).get_route(
            (body.origin.lat, body.origin.lon), (body.destination.lat, body.destination.lon), body.mode)
        if route.provider != 'goong_directions_v2' or not route.geometry:
            raise RoutingProviderError('Road geometry unavailable')
    except (RoutingProviderError, IntegrationSecretConfigurationError) as error:
        retry = getattr(error, "retry_after_sec", None)
        raise HTTPException(
            503, "Không lấy được tuyến đường Goong. Không vẽ đường nối thẳng thay thế.",
            headers={"Retry-After": str(retry)} if retry else None,
        ) from error
    return {'provider': route.provider, 'mode': body.mode,
            'attribution': route.attribution, 'source_uri': route.source_uri,
            'coordinates': [[lon, lat] for lat, lon in route.geometry],
            'distance_m': route.distance_m, 'duration_min': route.duration_min,
            'is_realtime': route.is_realtime}


@router.get("/routing/capabilities", dependencies=[Depends(public('routing provider capabilities'))])
def routing_capabilities(db: Session = Depends(get_db)):
    try:
        routing_provider = (resolve_integration_value(db, "routing", "provider") or "goong").strip().lower()
        geocoding_provider = (resolve_integration_value(db, "routing", "geocoding_provider") or "goong").strip().lower()
        goong_api_key = (resolve_integration_value(db, "routing", "goong_api_key") or "").strip()
    except IntegrationSecretConfigurationError as error:
        raise HTTPException(
            status_code=503,
            detail={"code": "ROUTING_CONFIGURATION_UNAVAILABLE", "message": "Routing integration settings are unavailable."},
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
    configured = bool(graph) or (routing_provider == "mock" and mock_allowed) or (
        routing_provider == "goong" and bool(goong_api_key)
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
    }


@router.get("/geocoding/forward", response_model=GeocodeResponse, dependencies=[Depends(public('address lookup; relies on rate limiting'))])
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
