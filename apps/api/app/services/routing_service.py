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
from app.schemas.routing import (
    DetailedRouteRequest,
    DetailedRouteResult,
    RouteEndpoint,
    RouteGeometry,
    RouteManeuver,
    RouteRequest,
    RouteResult,
)
from app.services.integration_config import IntegrationSecretConfigurationError, resolve_integration_value
from app.services.place_insights import visible_poi_statuses
from app.services.routing_cache import (
    build_route_cache_key,
    departure_time_bucket,
    endpoint_cache_token,
    entrance_version_for,
    routing_cache,
    ttl_for_provider,
)
from app.services.routing_context import fetch_routing_context
from app.services.routing_entrances import select_entrance_for_poi, validate_polyline_endpoints
from app.services.routing_gps_eval import compute_eta_interval
from app.services.routing_registry import (
    execute_with_resilience,
    routing_telemetry,
    select_provider_id,
)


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


def _coordinates(point: RouteEndpoint, db: Session | None) -> tuple[float, float] | None:
    if point.entrance_id is None:
        return point.latitude, point.longitude
    if db is None:
        return None
    # M2-02 accepts an explicit active entrance only. It never chooses a different
    # entrance or falls back to the POI centre.
    visible = visible_poi_statuses()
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


def _poi_id_for_entrance(db: Session | None, entrance_id: str | None) -> str | None:
    if db is None or not entrance_id:
        return None
    row = db.get(POIEntrance, entrance_id)
    return row.poi_id if row is not None else None


def _failed(
    request: RouteRequest,
    reason: str,
    *,
    unreachable: bool = False,
    retry_after_sec: int | None = None,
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


def _active_provider_label(db: Session | None, mode: str) -> str:
    try:
        primary = (resolve_integration_value(db, "routing", "provider") or settings.routing_provider).strip().lower()
    except IntegrationSecretConfigurationError:
        return "unknown"
    if primary == "mock":
        return "mock"
    if mode == "walking" and walking_provider() is not None:
        return WALKING_SOURCE
    if primary == "goong":
        return "goong_directions_v2"
    return primary


def resolve_route(
    request: RouteRequest,
    db: Session | None,
    *,
    use_cache: bool = True,
    include_maneuvers: bool = False,
) -> RouteResult:
    result, _maneuvers, _cache_status = _resolve_route_internal(
        request,
        db,
        use_cache=use_cache,
        include_maneuvers=include_maneuvers,
    )
    return result


def _resolve_route_internal(
    request: RouteRequest,
    db: Session | None,
    *,
    use_cache: bool = True,
    include_maneuvers: bool = False,
) -> tuple[RouteResult, list[RouteManeuver], str]:
    start = _coordinates(request.origin, db)
    end = _coordinates(request.destination, db)
    if start is None or end is None:
        return _failed(request, "ENTRANCE_UNAVAILABLE"), [], "bypass"

    provider_id = _active_provider_label(db, request.mode)
    bucket = departure_time_bucket(request.departure_at)
    orig_ent_ver = entrance_version_for(db, request.origin.entrance_id)
    dest_ent_ver = entrance_version_for(db, request.destination.entrance_id)
    cache_key = build_route_cache_key(
        origin_token=endpoint_cache_token(request.origin, start),
        destination_token=endpoint_cache_token(request.destination, end),
        mode=request.mode,
        departure_bucket=bucket,
        provider=provider_id,
        network_version=request.network_version,
        origin_entrance_version=orig_ent_ver,
        destination_entrance_version=dest_ent_ver,
    )

    # Check cache only when the caller asks for cached results and doesn't need fresh maneuver payload loss.
    if use_cache and not include_maneuvers:
        cached = routing_cache.get(cache_key)
        if cached is not None:
            routing_telemetry.record_cache(provider_id, hit=True)
            try:
                cached_res = RouteResult.model_validate(
                    {
                        **cached["result"],
                        "origin": request.origin.model_dump(),
                        "destination": request.destination.model_dump(),
                        "departure_at": request.departure_at.isoformat(),
                    }
                )
                cached_maneuvers = [RouteManeuver.model_validate(m) for m in cached.get("maneuvers", [])]
                return cached_res, cached_maneuvers, "hit"
            except ValidationError:
                pass
        routing_telemetry.record_cache(provider_id, hit=False)

    # Enforce strict mode compatibility before hitting external providers (M2-05).
    try:
        primary = (resolve_integration_value(db, "routing", "provider") or settings.routing_provider).strip().lower()
        goong_key = (resolve_integration_value(db, "routing", "goong_api_key") or "").strip()
    except IntegrationSecretConfigurationError:
        return _failed(request, "ROUTING_NOT_CONFIGURED"), [], "bypass"

    selected, reject_reason = select_provider_id(
        request.mode,
        configured_primary=primary,
        has_goong_key=bool(goong_key),
        walking_ready=walking_provider() is not None,
        allow_mock=not settings.real_data_only,
    )
    if selected is None and request.mode == "walking" and primary == "goong":
        # M2-04/M2-05: Never fall back walking to Goong driving/motorcycle.
        return _failed(request, reject_reason or "UNSUPPORTED_TRAVEL_MODE"), [], "bypass"

    attempts = 1 if settings.app_env.lower() == "test" else settings.routing_retry_max_attempts
    try:
        service = RoutingService(db=db)
        estimate = execute_with_resilience(
            provider_id,
            lambda: service.get_route(start, end, request.mode, include_maneuvers=include_maneuvers),
            max_attempts=attempts,
        )
        result = route_result(request, estimate)
    except UnsupportedTravelMode:
        return _failed(request, "UNSUPPORTED_TRAVEL_MODE"), [], "miss"
    except NoRouteFound as error:
        if request.network_version and request.network_version != error.network_version:
            return _failed(request, "NETWORK_VERSION_UNAVAILABLE"), [], "miss"
        return _failed(request, "NO_ROUTE", unreachable=True, network_version=error.network_version), [], "miss"
    except RoutingConfigurationError:
        return _failed(request, "ROUTING_NOT_CONFIGURED"), [], "miss"
    except RoutingProviderError as error:
        return _failed(request, error.code, retry_after_sec=error.retry_after_sec), [], "miss"
    except ValidationError:
        return _failed(request, "ROUTING_PROVIDER_ERROR"), [], "miss"

    maneuvers = [
        RouteManeuver(
            instruction=str(m.get("instruction") or ""),
            distance_m=m.get("distance_m"),
            duration_sec=m.get("duration_sec"),
            maneuver_type=str(m.get("maneuver_type") or "continue"),
            street_name=m.get("street_name"),
            location=tuple(m["location"]) if isinstance(m.get("location"), (list, tuple)) and len(m["location"]) == 2 else None,
        )
        for m in estimate.maneuvers
        if m.get("instruction")
    ]

    if use_cache and result.status in {"ok", "fallback_haversine"}:
        tags: set[str] = {f"provider:{provider_id}"}
        if result.network_version:
            tags.add(f"net:{result.network_version}")
        for ent_id in (request.origin.entrance_id, request.destination.entrance_id):
            if ent_id:
                tags.add(f"ent:{ent_id}")
                poi_id = _poi_id_for_entrance(db, ent_id)
                if poi_id:
                    tags.add(f"poi:{poi_id}")
        routing_cache.set(
            cache_key,
            {
                "result": result.model_dump(mode="json"),
                "maneuvers": [m.model_dump(mode="json") for m in maneuvers],
            },
            ttl_seconds=ttl_for_provider(result.source),
            tags=tags,
        )

    return result, maneuvers, "miss" if use_cache else "bypass"


def resolve_detailed_route(request: DetailedRouteRequest, db: Session) -> DetailedRouteResult:
    """M2-06/M2-07/M2-09/M2-21: Resolve route with entrance resolution, endpoint checks, maneuvers & context."""
    warnings: list[str] = []
    origin_ent = None
    dest_ent = None
    origin_ep = request.origin
    dest_ep = request.destination

    if request.origin.id and not request.origin.entrance_id:
        cand_ent = select_entrance_for_poi(
            db,
            request.origin.id,
            request.mode,
            at_time=request.departure_at,
            require_wheelchair=request.require_wheelchair,
            snap_threshold_m=request.snap_threshold_m,
        )
        if cand_ent.warning != "POI_UNAVAILABLE":
            origin_ent = cand_ent
            if origin_ent.warning:
                warnings.append(origin_ent.warning)
            if origin_ent.latitude is not None and origin_ent.longitude is not None:
                origin_ep = RouteEndpoint(
                    id=request.origin.id,
                    entrance_id=origin_ent.entrance_id,
                    latitude=origin_ent.latitude,
                    longitude=origin_ent.longitude,
                )

    if request.destination.id and not request.destination.entrance_id:
        cand_ent = select_entrance_for_poi(
            db,
            request.destination.id,
            request.mode,
            at_time=request.departure_at,
            require_wheelchair=request.require_wheelchair,
            snap_threshold_m=request.snap_threshold_m,
        )
        if cand_ent.warning != "POI_UNAVAILABLE":
            dest_ent = cand_ent
            if dest_ent.warning:
                warnings.append(dest_ent.warning)
            if dest_ent.latitude is not None and dest_ent.longitude is not None:
                dest_ep = RouteEndpoint(
                    id=request.destination.id,
                    entrance_id=dest_ent.entrance_id,
                    latitude=dest_ent.latitude,
                    longitude=dest_ent.longitude,
                )

    base_req = RouteRequest(
        origin=origin_ep,
        destination=dest_ep,
        mode=request.mode,
        departure_at=request.departure_at,
        network_version=request.network_version,
    )
    res, maneuvers, cache_status = _resolve_route_internal(
        base_req,
        db,
        use_cache=True,
        include_maneuvers=request.include_maneuvers,
    )

    origin_coords = _coordinates(origin_ep, db)
    dest_coords = _coordinates(dest_ep, db)
    endpoint_check = None
    if origin_coords and dest_coords and res.status == "ok":
        endpoint_check = validate_polyline_endpoints(
            origin_coords,
            dest_coords,
            list(res.geometry.coordinates) if res.geometry else None,
            threshold_m=request.snap_threshold_m,
        )
        warnings.extend(endpoint_check.warnings)

    context = None
    if request.include_context and origin_coords:
        context = fetch_routing_context(origin_coords[0], origin_coords[1])

    stale = bool(
        request.network_version and res.network_version and request.network_version != res.network_version
    )
    return DetailedRouteResult(
        route=res,
        maneuvers=maneuvers if request.include_maneuvers else [],
        origin_entrance=origin_ent,
        destination_entrance=dest_ent,
        endpoint_check=endpoint_check,
        cache_status=cache_status,  # type: ignore[arg-type]
        stale=stale,
        warnings=sorted(set(warnings)),
        context=context,
        eta_interval=compute_eta_interval(res.duration_sec),
    )


class _NoProvider:
    """In place of a provider that cannot be set up. It fails when asked, like one that is down, so a saved trip can still open."""

    def __init__(self, reason: str):
        self.reason = reason

    def get_route(self, origin: tuple[float, float], destination: tuple[float, float], mode: str) -> RouteEstimate:
        raise RoutingConfigurationError(self.reason)


class RoutingService:
    def __init__(self, provider: RoutingProvider | None = None, db: Session | None = None):
        try:
            self.provider = provider or make_routing_provider(db)
        except RoutingConfigurationError as error:
            self.provider = _NoProvider(str(error))
        # Explicitly injected providers (including planner demos) keep their own behavior.
        self.walking = (
            walking_provider() if provider is None and isinstance(self.provider, GoongDirectionsProvider) else None
        )

    def get_route(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        mode: str,
        *,
        include_maneuvers: bool = False,
    ) -> RouteEstimate:
        if mode == "walking" and self.walking is not None:
            return self.walking.get_route(origin, destination, mode, include_maneuvers=include_maneuvers)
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
