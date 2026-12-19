from datetime import datetime, timezone

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.routing.goong import GoongDirectionsProvider, GoongGeocodingProvider
from app.adapters.routing.provider import (
    MockRoutingProvider,
    NoRouteFound,
    RouteEstimate,
    RoutingConfigurationError,
    RoutingProvider,
    RoutingProviderError,
    UnsupportedTravelMode,
)
from app.adapters.routing.valhalla import SOURCE as WALKING_SOURCE
from app.adapters.routing.valhalla import ValhallaWalkingProvider
from app.core.config import settings
from app.models.entities import POI, POIEntrance
from app.schemas.routing import RouteEndpoint, RouteGeometry, RouteRequest, RouteResult
from app.services.integration_config import IntegrationSecretConfigurationError, resolve_integration_value


def make_routing_provider(db: Session | None = None) -> RoutingProvider:
    try:
        provider_name = (
            (resolve_integration_value(db, "routing", "provider") or settings.routing_provider).strip().lower()
        )
        if provider_name == "mock":
            if settings.real_data_only:
                raise RoutingConfigurationError("Mock routing is disabled while REAL_DATA_ONLY is enabled.")
            return MockRoutingProvider()
        if provider_name == "goong":
            return GoongDirectionsProvider(
                resolve_integration_value(db, "routing", "goong_api_key"),
                base_url=resolve_integration_value(db, "routing", "goong_api_base_url") or settings.goong_api_base_url,
                eta_ttl_seconds=settings.goong_eta_ttl_seconds,
                timeout_seconds=settings.goong_timeout_seconds,
            )
    except IntegrationSecretConfigurationError as error:
        raise RoutingConfigurationError("Routing integration configuration is unavailable.") from error
    raise RoutingConfigurationError(f"Unsupported ROUTING_PROVIDER '{provider_name}'.")


def walking_provider() -> ValhallaWalkingProvider | None:
    url = (settings.valhalla_base_url or "").strip()
    return ValhallaWalkingProvider(url, settings.valhalla_timeout_seconds) if url else None


def routing_reason(provider: str) -> str:
    if provider == WALKING_SOURCE:
        return "VALHALLA_ROUTING"
    return "MOCK_ROUTING" if provider == "mock" else "GOONG_ROUTING"


def make_geocoding_provider(db: Session | None = None) -> GoongGeocodingProvider:
    try:
        provider_name = (
            (resolve_integration_value(db, "routing", "geocoding_provider") or settings.geocoding_provider)
            .strip()
            .lower()
        )
        if provider_name != "goong":
            raise RoutingConfigurationError(f"Unsupported GEOCODING_PROVIDER '{provider_name}'.")
        return GoongGeocodingProvider(
            resolve_integration_value(db, "routing", "goong_api_key"),
            base_url=resolve_integration_value(db, "routing", "goong_api_base_url") or settings.goong_api_base_url,
            cache_ttl_seconds=settings.geocode_cache_ttl_seconds,
            timeout_seconds=settings.goong_timeout_seconds,
        )
    except IntegrationSecretConfigurationError as error:
        raise RoutingConfigurationError("Geocoding integration configuration is unavailable.") from error


def _coordinates(point: RouteEndpoint, db: Session) -> tuple[float, float] | None:
    if point.entrance_id is None:
        return point.latitude, point.longitude
    # M2-02 accepts an explicit active entrance only. It never chooses a different
    # entrance or falls back to the POI centre.
    visible = ["verified"] if settings.real_data_only else ["verified", "simulated"]
    entrance = db.scalar(
        select(POIEntrance)
        .join(POI)
        .where(
            POIEntrance.id == point.entrance_id,
            POIEntrance.active.is_(True),
            POI.verification_status.in_(visible),
        )
    )
    if entrance is None:
        return None
    coords = (entrance.latitude, entrance.longitude)
    if point.latitude is not None and coords != (point.latitude, point.longitude):
        return None
    return coords


def _failed(
    request: RouteRequest, reason: str, *, unreachable: bool = False, retry_after_sec: int | None = None,
    network_version: str | None = None,
) -> RouteResult:
    return RouteResult(
        origin=request.origin,
        destination=request.destination,
        mode=request.mode,
        departure_at=request.departure_at,
        network_version=network_version,
        source="routing",
        status="unreachable" if unreachable else "unavailable",
        reason_code=reason,
        retry_after_sec=retry_after_sec,
        distance_m=None,
        duration_sec=None,
        duration_precision=None,
        geometry=None,
        is_realtime=False,
        departure_applied=False,
    )


def route_result(request: RouteRequest, estimate: RouteEstimate) -> RouteResult:
    """Adapt the legacy provider once for road consumers and planner snapshots."""
    if request.network_version and request.network_version != estimate.network_version:
        return _failed(request, "NETWORK_VERSION_UNAVAILABLE")
    fallback = estimate.provider == "mock"
    geometry = None
    if not fallback and estimate.geometry and len(estimate.geometry) >= 2:
        geometry = RouteGeometry(
            type="LineString",
            coordinates=[(lon, lat) for lat, lon in estimate.geometry],
        )
    precise = estimate.duration_sec is not None
    return RouteResult(
        origin=request.origin,
        destination=request.destination,
        mode=request.mode,
        departure_at=request.departure_at,
        network_version=estimate.network_version,
        status="fallback_haversine" if fallback else "ok",
        source=estimate.provider,
        attribution=estimate.attribution,
        source_uri=estimate.source_uri,
        distance_m=estimate.distance_m,
        duration_sec=estimate.travel_seconds,
        duration_precision="second" if precise else "minute",
        geometry=geometry,
        is_realtime=estimate.is_realtime,
        departure_applied=False,
    )


def resolve_route(request: RouteRequest, db: Session) -> RouteResult:
    start = _coordinates(request.origin, db)
    end = _coordinates(request.destination, db)
    if start is None or end is None:
        return _failed(request, "ENTRANCE_UNAVAILABLE")
    try:
        estimate = RoutingService(db=db).get_route(start, end, request.mode)
        return route_result(request, estimate)
    except UnsupportedTravelMode:
        return _failed(request, "UNSUPPORTED_TRAVEL_MODE")
    except NoRouteFound as error:
        if request.network_version and request.network_version != error.network_version:
            return _failed(request, "NETWORK_VERSION_UNAVAILABLE")
        return _failed(request, "NO_ROUTE", unreachable=True, network_version=error.network_version)
    except RoutingConfigurationError:
        return _failed(request, "ROUTING_NOT_CONFIGURED")
    except RoutingProviderError as error:
        return _failed(request, error.code, retry_after_sec=error.retry_after_sec)
    except ValidationError:
        return _failed(request, "ROUTING_PROVIDER_ERROR")


class RoutingService:
    def __init__(self, provider: RoutingProvider | None = None, db: Session | None = None):
        self.provider = provider or make_routing_provider(db)
        # Explicitly injected providers (including planner demos) keep their own behavior.
        self.walking = (
            walking_provider() if provider is None and isinstance(self.provider, GoongDirectionsProvider) else None
        )

    def get_route(self, origin: tuple[float, float], destination: tuple[float, float], mode: str) -> RouteEstimate:
        if mode == "walking" and self.walking is not None:
            return self.walking.get_route(origin, destination, mode)
        return self.provider.get_route(origin, destination, mode)

    @staticmethod
    def eta_metadata(estimate: RouteEstimate, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        calculated_at = estimate.calculated_at or now
        if calculated_at.tzinfo is None:
            calculated_at = calculated_at.replace(tzinfo=timezone.utc)
        valid_until = estimate.valid_until
        if valid_until and valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        return {
            "provider": estimate.provider,
            "is_realtime": estimate.is_realtime,
            "eta_source": estimate.eta_source,
            "eta_source_uri": estimate.source_uri,
            "eta_calculated_at": calculated_at,
            "eta_age_seconds": max(0, int((now - calculated_at).total_seconds())),
            "eta_valid_until": valid_until,
            "geometry": estimate.geometry,
        }

    def planner_leg(
        self,
        estimate: RouteEstimate,
        mode: str,
        departure_at: datetime,
        origin: tuple[float, float],
        destination: tuple[float, float],
    ) -> dict:
        """Keep the planner's minute/lat-lon fields alongside the canonical metrics."""
        request = RouteRequest(
            origin=RouteEndpoint(latitude=origin[0], longitude=origin[1]),
            destination=RouteEndpoint(latitude=destination[0], longitude=destination[1]),
            mode=mode,
            departure_at=departure_at,
        )
        result = route_result(request, estimate)
        return {
            **self.eta_metadata(estimate),
            "distance_m": result.distance_m,
            "duration_min": estimate.duration_min,
            "duration_sec": result.duration_sec,
            "duration_precision": result.duration_precision,
            "mode": result.mode,
            "departure_at": result.departure_at.isoformat(),
            "departure_applied": result.departure_applied,
            "status": result.status,
            "network_version": result.network_version,
            "provider": result.source,
        }
