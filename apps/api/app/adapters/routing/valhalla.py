"""Walking only, against the versioned UrbanNexaAI Valhalla service."""

from datetime import datetime, timezone
from math import ceil, isfinite

import httpx

from app.adapters.routing.provider import (
    NoRouteFound,
    RouteEstimate,
    RoutingProviderError,
    UnsupportedTravelMode,
)

SOURCE = "valhalla_pedestrian"
CREDIT = "Valhalla · © OpenStreetMap contributors"
LICENSE_URL = "https://www.openstreetmap.org/copyright"


def _invalid():
    return RoutingProviderError("Invalid Valhalla response.", code="ROUTING_INVALID_RESPONSE")


def _version(data: dict) -> str:
    version = data.get("network_version")
    if not isinstance(version, str) or not version.strip() or len(version) > 128:
        raise _invalid()
    return version


def _number(value) -> bool:
    return type(value) in (int, float) and isfinite(value)


class ValhallaWalkingProvider:
    def __init__(self, base_url: str, timeout_seconds: float = 4.0):
        self.base_url = base_url.strip().rstrip("/")
        self.timeout = timeout_seconds

    def _request(self, path: str, payload: dict | None = None) -> dict:
        try:
            response = httpx.request(
                "GET" if payload is None else "POST",
                self.base_url + path,
                json=payload,
                timeout=min(1.5, self.timeout) if payload is None else self.timeout,
                trust_env=False,
            )
        except httpx.TimeoutException:
            raise RoutingProviderError("Valhalla timed out.", code="ROUTING_TIMEOUT") from None
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            raise RoutingProviderError("Valhalla is unavailable.") from None
        if response.status_code >= 500:
            raise RoutingProviderError("Valhalla is unavailable.")
        try:
            data = response.json()
        except ValueError:
            raise _invalid() from None
        if not isinstance(data, dict):
            raise _invalid()
        if payload is not None and response.status_code in (400, 404):
            if data.get("error_code") == "OUTSIDE_PILOT":
                raise RoutingProviderError("Outside the walking network.", code="OUTSIDE_PILOT")
            if data.get("error_code") in (170, 171, 442):
                raise NoRouteFound("No connected pedestrian route.", network_version=_version(data))
        if not response.is_success:
            raise RoutingProviderError("Valhalla request failed.")
        return data

    def ready_version(self) -> str | None:
        try:
            data = self._request("/status")
            if data.get("has_tiles") is True and data.get("costing") == "pedestrian":
                return _version(data)
        except RoutingProviderError:
            pass
        return None

    def get_route(self, origin: tuple[float, float], destination: tuple[float, float], mode: str) -> RouteEstimate:
        if mode != "walking":
            raise UnsupportedTravelMode("The Valhalla pilot supports walking only.")
        data = self._request(
            "/route",
            {
                "costing": "pedestrian",
                "locations": [{"lat": lat, "lon": lon} for lat, lon in (origin, destination)],
            },
        )
        version = _version(data)
        try:
            trip = data["trip"]
            summary = trip["summary"]
            km, seconds = summary["length"], summary["time"]
            if trip["units"] != "kilometers" or trip["status"] != 0 or len(trip["legs"]) != 1:
                raise _invalid()
            if not _number(km) or not _number(seconds) or km < 0 or seconds < 0:
                raise _invalid()
            shape = trip["legs"][0]["shape"]
            if shape["type"] != "LineString" or len(shape["coordinates"]) < 2:
                raise _invalid()
            geometry = []
            for lon, lat in shape["coordinates"]:
                if not (_number(lon) and _number(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
                    raise _invalid()
                geometry.append((lat, lon))
            distance_m = round(km * 1000)
        except (KeyError, TypeError, IndexError, ValueError, OverflowError):
            raise _invalid() from None
        return RouteEstimate(
            provider=SOURCE,
            distance_m=distance_m,
            duration_sec=ceil(seconds),
            duration_min=ceil(seconds / 60),
            geometry=geometry,
            network_version=version,
            attribution=CREDIT,
            source_uri=LICENSE_URL,
            eta_source=CREDIT,
            calculated_at=datetime.now(timezone.utc),
        )
