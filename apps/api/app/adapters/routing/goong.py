from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from hashlib import sha256
from html import unescape
from math import ceil, isfinite
import re
from threading import Lock
from time import monotonic
from typing import Any

import httpx

from app.adapters.routing.provider import (
    NoRouteFound,
    RouteEstimate,
    RoutingConfigurationError,
    RoutingProviderError,
    UnsupportedTravelMode,
)

GOONG_ATTRIBUTION = "Goong Directions"
GOONG_DIRECTIONS_DOCS = "https://help.goong.io/kb/rest-api-v2/directions-rest-api-v2/directions-v2/"
GOONG_GEOCODE_DOCS = "https://help.goong.io/kb/rest-api-v2/geocode-rest-api-v2/geocode-v2/"


class _QuotaWindow:
    """A shared pause after an explicit quota response, never an automatic retry."""

    def __init__(self):
        self._until = 0.0
        self._lock = Lock()

    def remaining(self, pause: int = 0) -> int:
        with self._lock:
            now = monotonic()
            if pause:
                self._until = max(self._until, now + pause)
            return max(0, ceil(round(self._until - now, 6)))


@lru_cache(maxsize=128)
def _quota_window(base_url: str, key_digest: bytes) -> _QuotaWindow:
    # The cache key contains a digest, never the REST key itself.
    return _QuotaWindow()


def _retry_seconds(value: str | None) -> int:
    if value:
        try:
            delay = (
                int(value)
                if value.isdecimal()
                else ceil((parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
            )
            if delay >= 0:
                return max(1, min(delay, 2**31 - 1))
        except (TypeError, ValueError, OverflowError):
            pass
    return 60


def _quota_error(seconds: int) -> RoutingProviderError:
    return RoutingProviderError(
        "Goong request limit reached. Try again later.",
        code="ROUTING_QUOTA_EXCEEDED",
        retry_after_sec=seconds,
    )


def _check_response(status: int, body: dict, quota: _QuotaWindow, retry_after: str | None) -> None:
    error = body.get("error")
    code = error.get("code") if isinstance(error, dict) else error
    # Interpret only known values. Arbitrary upstream strings can contain credentials.
    tokens = {
        str(v).strip().upper().replace(" ", "_") for v in (code, body.get("status"), body.get("code")) if v is not None
    }
    if status == 429 or tokens & {
        "429",
        "OVER_RATE_LIMIT",
        "OVER_QUERY_LIMIT",
        "OVER_DAILY_LIMIT",
        "RATE_LIMIT_EXCEEDED",
        "QUOTA_EXCEEDED",
        "RESOURCE_EXHAUSTED",
    }:
        raise _quota_error(quota.remaining(_retry_seconds(retry_after)))
    if status in {401, 403} or tokens & {
        "401",
        "403",
        "REQUEST_DENIED",
        "PERMISSION_DENIED",
        "API_KEY_INVALID",
        "INVALID_API_KEY",
        "UNAUTHENTICATED",
    }:
        raise RoutingProviderError("Goong denied access. Check REST key permissions.", code="ROUTING_ACCESS_DENIED")
    if status in {408, 504} or tokens & {"408", "504", "TIMEOUT", "DEADLINE_EXCEEDED"}:
        raise RoutingProviderError("Goong request timed out.", code="ROUTING_TIMEOUT")
    if status in {400, 422} or tokens & {"400", "422", "INVALID_REQUEST", "INVALID_ARGUMENT"}:
        raise RoutingProviderError("Goong rejected the request.", code="ROUTING_INVALID_REQUEST")
    if not 200 <= status < 300 or error or tokens - {"OK", "ZERO_RESULTS", "200", "0"}:
        raise RoutingProviderError("Goong could not process the request.")


def request_goong_json(
    base_url: str,
    path: str,
    params: dict[str, str | int],
    api_key: str | None,
    timeout_seconds: float,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Send one server-side Goong request for Directions, geocoding or the legacy matrix."""
    key = (api_key or "").strip()
    if not key:
        raise RoutingConfigurationError("Goong is selected but GOONG_API_KEY is not configured.")
    base_url = base_url.rstrip("/")
    try:
        url = httpx.URL(base_url)
    except httpx.InvalidURL:
        raise RoutingConfigurationError("Invalid Goong API base URL.") from None
    if url.scheme != "https" or not url.host or url.userinfo or url.query or url.fragment:
        raise RoutingConfigurationError("Use an HTTPS Goong base URL without credentials, query or fragment.")
    if not isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise RoutingConfigurationError("Goong timeout must be finite and positive.")
    quota = _quota_window(str(url), sha256(key.encode()).digest())
    remaining = quota.remaining()
    if remaining:
        raise _quota_error(remaining)
    try:
        get = client.get if client is not None else httpx.get
        response = get(f"{base_url}{path}", params={**params, "api_key": key}, timeout=timeout_seconds)
    except httpx.TimeoutException:
        raise RoutingProviderError("Goong request timed out.", code="ROUTING_TIMEOUT") from None
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        raise RoutingProviderError("Goong transport failed.") from None
    try:
        body = response.json()
    except (ValueError, RecursionError):
        body = None
    # A 429 or 403 can have an empty, HTML or JSON error body.
    _check_response(
        response.status_code, body if isinstance(body, dict) else {}, quota, response.headers.get("retry-after")
    )
    if not isinstance(body, dict):
        raise RoutingProviderError("Goong returned invalid JSON.", code="ROUTING_INVALID_RESPONSE")
    return body


def decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode a Google-compatible encoded polyline into (latitude, longitude) pairs."""
    coordinates: list[tuple[float, float]] = []
    index = lat = lon = 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            result = shift = 0
            while True:
                if index >= len(encoded):
                    raise ValueError("Truncated encoded polyline")
                value = ord(encoded[index]) - 63
                index += 1
                if not 0 <= value <= 63 or shift > 25:
                    raise ValueError("Invalid encoded polyline character")
                result |= (value & 0x1F) << shift
                shift += 5
                if value < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        if abs(lat) > 9_000_000 or abs(lon) > 18_000_000:
            raise ValueError("Polyline outside WGS84 bounds")
        coordinates.append((lat / 100_000.0, lon / 100_000.0))
    return coordinates


@dataclass(frozen=True)
class AddressCandidate:
    formatted_address: str
    latitude: float
    longitude: float
    place_id: str | None


@dataclass(frozen=True)
class AddressResolution:
    results: list[AddressCandidate]
    resolved_at: datetime
    valid_until: datetime
    provider: str = "goong_geocode_v2"
    source_uri: str = GOONG_GEOCODE_DOCS


class GoongDirectionsProvider:
    """Goong Directions v2, with a short TTL cache for repeated planner candidates."""

    _vehicles = {
        "car": "car",
        "driving": "car",
        "motorcycle": "bike",
    }

    def __init__(
        self,
        api_key: str | None,
        base_url: str = "https://rsapi.goong.io",
        eta_ttl_seconds: int = 300,
        timeout_seconds: float = 8.0,
    ):
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.eta_ttl_seconds = max(30, eta_ttl_seconds)
        self.timeout_seconds = timeout_seconds
        # Credentials and base URLs can differ across tests, tenants, or live
        # configuration reloads. A per-provider cache cannot leak one config's
        # route result into another provider instance.
        self._route_cache: dict[tuple, RouteEstimate] = {}

    def _request_json(self, path: str, params: dict[str, str | int]) -> dict[str, Any]:
        return request_goong_json(self.base_url, path, params, self.api_key, self.timeout_seconds)

    def get_route(self, origin: tuple[float, float], destination: tuple[float, float], mode: str) -> RouteEstimate:
        vehicle = self._vehicles.get(mode)
        if vehicle is None:
            raise UnsupportedTravelMode(
                f"Goong Directions v2 does not support the configured '{mode}' profile. Choose motorcycle or car; walking requires a supported routing provider."
            )
        origin = (float(origin[0]), float(origin[1]))
        destination = (float(destination[0]), float(destination[1]))
        now = datetime.now(timezone.utc)
        if round(origin[0], 5) == round(destination[0], 5) and round(origin[1], 5) == round(destination[1], 5):
            return RouteEstimate(
                distance_m=0,
                duration_min=0,
                duration_sec=0,
                provider="goong_directions_v2",
                is_realtime=False,
                eta_source="Goong Directions (cùng tọa độ)",
                calculated_at=now,
                valid_until=now + timedelta(seconds=self.eta_ttl_seconds),
                source_uri=GOONG_DIRECTIONS_DOCS,
                attribution=GOONG_ATTRIBUTION,
                geometry=[[origin[0], origin[1]]],
            )

        key = (round(origin[0], 6), round(origin[1], 6), round(destination[0], 6), round(destination[1], 6), vehicle)
        cached = self._route_cache.get(key)
        if cached and cached.valid_until and cached.valid_until > now:
            return cached

        body = self._request_json(
            "/v2/direction",
            {
                "origin": f"{origin[0]},{origin[1]}",
                "destination": f"{destination[0]},{destination[1]}",
                "vehicle": vehicle,
                "alternatives": "false",
            },
        )
        status = str(body.get("status", "OK")).upper()
        if status == "ZERO_RESULTS":
            raise NoRouteFound("Goong could not find a route for this leg.")
        if status != "OK":
            raise RoutingProviderError("Goong returned an unexpected Directions status.")
        routes = body.get("routes")
        if not isinstance(routes, list):
            raise RoutingProviderError("Goong omitted the routes list.", code="ROUTING_INVALID_RESPONSE")
        if not routes:
            raise NoRouteFound("Goong could not find a route for this leg.")
        legs = routes[0].get("legs") if isinstance(routes[0], dict) else None
        if not isinstance(legs, list) or not legs:
            raise RoutingProviderError("Goong omitted the route leg.", code="ROUTING_INVALID_RESPONSE")
        try:
            distance = legs[0]["distance"]["value"]
            duration = legs[0]["duration"]["value"]
            if any(type(v) not in (int, float) or not isfinite(v) or v < 0 for v in (distance, duration)):
                raise ValueError
        except (KeyError, TypeError, ValueError, OverflowError):
            raise RoutingProviderError("Invalid Goong distance or duration.", code="ROUTING_INVALID_RESPONSE") from None

        overview = routes[0].get("overview_polyline")
        encoded_geometry = overview.get("points") if isinstance(overview, dict) else None
        try:
            geometry = (
                decode_polyline(encoded_geometry) if isinstance(encoded_geometry, str) and encoded_geometry else None
            )
        except ValueError:
            geometry = None
        if geometry and len(geometry) < 2:
            geometry = None

        maneuvers: list[dict[str, Any]] = []
        raw_steps = legs[0].get("steps")
        if isinstance(raw_steps, list):
            for step in raw_steps:
                if not isinstance(step, dict):
                    continue
                raw_html = step.get("html_instructions") or step.get("instructions") or ""
                clean_text = " ".join(unescape(re.sub(r"<[^>]+>", " ", str(raw_html))).split())
                if self.api_key and self.api_key in clean_text:
                    continue
                s_dist = (step.get("distance") or {}).get("value") if isinstance(step.get("distance"), dict) else None
                s_dur = (step.get("duration") or {}).get("value") if isinstance(step.get("duration"), dict) else None
                s_loc = step.get("start_location")
                loc_pair = None
                if isinstance(s_loc, dict) and type(s_loc.get("lat")) in (int, float) and type(s_loc.get("lng")) in (int, float):
                    if isfinite(s_loc["lat"]) and isfinite(s_loc["lng"]):
                        loc_pair = [float(s_loc["lng"]), float(s_loc["lat"])]
                if clean_text:
                    maneuvers.append(
                        {
                            "instruction": clean_text[:300],
                            "distance_m": round(s_dist) if type(s_dist) in (int, float) and isfinite(s_dist) and s_dist >= 0 else None,
                            "duration_sec": ceil(s_dur) if type(s_dur) in (int, float) and isfinite(s_dur) and s_dur >= 0 else None,
                            "maneuver_type": str(step.get("maneuver") or "continue")[:64],
                            "street_name": str(step.get("name") or "")[:160] or None,
                            "location": loc_pair,
                        }
                    )

        estimate = RouteEstimate(
            distance_m=round(distance),
            # Round up: hard return-deadline checks must not underestimate seconds.
            duration_min=max(1, ceil(duration / 60)),
            duration_sec=ceil(duration),
            provider="goong_directions_v2",
            is_realtime=False,
            eta_source="Goong Directions API v2 (provider ETA; not live traffic)",
            calculated_at=now,
            valid_until=now + timedelta(seconds=self.eta_ttl_seconds),
            source_uri=GOONG_DIRECTIONS_DOCS,
            attribution=GOONG_ATTRIBUTION,
            geometry=geometry,
            maneuvers=tuple(maneuvers),
        )
        self._route_cache[key] = estimate
        return estimate


class GoongGeocodingProvider(GoongDirectionsProvider):
    """Forward geocoding for a traveler-entered address; no key is sent to the browser."""

    def __init__(
        self,
        api_key: str | None,
        base_url: str = "https://rsapi.goong.io",
        cache_ttl_seconds: int = 86400,
        timeout_seconds: float = 8.0,
    ):
        super().__init__(api_key, base_url, timeout_seconds=timeout_seconds)
        self.cache_ttl_seconds = max(60, cache_ttl_seconds)
        self._geocode_cache: dict[tuple[str, int], AddressResolution] = {}

    def forward(self, address: str, limit: int = 5) -> AddressResolution:
        query = " ".join(address.split())
        cache_key = (query.casefold(), limit)
        now = datetime.now(timezone.utc)
        cached = self._geocode_cache.get(cache_key)
        if cached and cached.valid_until > now:
            return cached

        body = self._request_json("/v2/geocode", {"address": query, "limit": limit})
        status = str(body.get("status", "OK")).upper()
        if status not in {"OK", "ZERO_RESULTS"}:
            raise RoutingProviderError("Goong returned an unexpected geocoding status.")
        raw_results = [] if status == "ZERO_RESULTS" else body.get("results")
        if not isinstance(raw_results, list):
            raise RoutingProviderError("Goong omitted the geocoding results.", code="ROUTING_INVALID_RESPONSE")
        results: list[AddressCandidate] = []
        for item in raw_results[:limit]:
            if not isinstance(item, dict):
                continue
            geometry = item.get("geometry")
            location = geometry.get("location") if isinstance(geometry, dict) else None
            try:
                latitude, longitude = float(location["lat"]), float(location["lng"])
                name = item.get("formatted_address") or item.get("name")
                label = name.strip() if isinstance(name, str) else ""
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if not label or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                continue
            place_id = item.get("place_id")
            if not isinstance(place_id, str):
                place_id = None
            if self.api_key and (self.api_key in label or self.api_key in (place_id or "")):
                raise RoutingProviderError("Unsafe geocoding response.", code="ROUTING_INVALID_RESPONSE")
            results.append(AddressCandidate(label, latitude, longitude, place_id))
        if raw_results and not results:
            raise RoutingProviderError("Invalid geocoding results.", code="ROUTING_INVALID_RESPONSE")

        resolution = AddressResolution(
            results=results,
            resolved_at=now,
            valid_until=now + timedelta(seconds=self.cache_ttl_seconds),
        )
        self._geocode_cache[cache_key] = resolution
        return resolution
