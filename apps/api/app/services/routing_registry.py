"""M2-05 & M2-24: Routing provider capability registry, circuit breaker, retries, and telemetry."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from app.adapters.routing.goong import GOONG_ATTRIBUTION, GOONG_DIRECTIONS_DOCS
from app.adapters.routing.provider import (
    RouteEstimate,
    RoutingProviderError,
    UnsupportedTravelMode,
)
from app.adapters.routing.valhalla import CREDIT as VALHALLA_CREDIT
from app.adapters.routing.valhalla import LICENSE_URL as VALHALLA_LICENSE_URL
from app.adapters.routing.valhalla import SOURCE as VALHALLA_SOURCE
from app.core.config import settings

T = TypeVar("T")

TRANSIENT_ERROR_CODES = frozenset({"ROUTING_TIMEOUT", "ROUTING_PROVIDER_ERROR"})
NON_RETRYABLE_ERROR_CODES = frozenset(
    {
        "ROUTING_QUOTA_EXCEEDED",
        "ROUTING_ACCESS_DENIED",
        "ROUTING_INVALID_REQUEST",
        "ROUTING_INVALID_RESPONSE",
        "ROUTING_NOT_CONFIGURED",
        "NO_ROUTE",
        "UNSUPPORTED_TRAVEL_MODE",
        "OUTSIDE_PILOT",
        "NETWORK_VERSION_UNAVAILABLE",
    }
)


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    provider_id: str
    supported_modes: tuple[str, ...]
    supports_matrix: bool
    supports_maneuvers: bool
    supports_departure_time: bool
    is_realtime: bool
    estimated_cost_per_call: float
    attribution: str | None
    source_uri: str | None


PROVIDER_CAPABILITIES: dict[str, ProviderCapabilities] = {
    "goong_directions_v2": ProviderCapabilities(
        provider_id="goong_directions_v2",
        supported_modes=("motorcycle", "car", "driving"),
        supports_matrix=False,
        supports_maneuvers=True,
        supports_departure_time=False,
        is_realtime=False,
        estimated_cost_per_call=1.0,
        attribution=GOONG_ATTRIBUTION,
        source_uri=GOONG_DIRECTIONS_DOCS,
    ),
    VALHALLA_SOURCE: ProviderCapabilities(
        provider_id=VALHALLA_SOURCE,
        supported_modes=("walking",),
        supports_matrix=True,
        supports_maneuvers=True,
        supports_departure_time=False,
        is_realtime=False,
        estimated_cost_per_call=0.0,
        attribution=VALHALLA_CREDIT,
        source_uri=VALHALLA_LICENSE_URL,
    ),
    "mock": ProviderCapabilities(
        provider_id="mock",
        supported_modes=("walking", "bicycling", "driving", "motorcycle", "car", "transit"),
        supports_matrix=False,
        supports_maneuvers=False,
        supports_departure_time=False,
        is_realtime=False,
        estimated_cost_per_call=0.0,
        attribution="Mock straight-line estimate",
        source_uri=None,
    ),
}

# Strict mode compatibility map: walking MUST NEVER fall back to motorized modes.
MODE_PROVIDER_COMPATIBILITY: dict[str, tuple[str, ...]] = {
    "walking": (VALHALLA_SOURCE,),
    "motorcycle": ("goong_directions_v2",),
    "car": ("goong_directions_v2",),
    "driving": ("goong_directions_v2",),
    "bicycling": (),
    "transit": (),
}


def compatible_providers_for_mode(mode: str, *, allow_mock: bool = False) -> tuple[str, ...]:
    base = MODE_PROVIDER_COMPATIBILITY.get(mode, ())
    if allow_mock and mode in PROVIDER_CAPABILITIES["mock"].supported_modes:
        return (*base, "mock")
    return base


def mode_is_compatible(provider_id: str, mode: str) -> bool:
    cap = PROVIDER_CAPABILITIES.get(provider_id)
    return cap is not None and mode in cap.supported_modes


def select_provider_id(
    mode: str,
    *,
    configured_primary: str,
    has_goong_key: bool,
    walking_ready: bool,
    allow_mock: bool,
) -> tuple[str | None, str | None]:
    """Select a strictly mode-compatible provider without falling back walking to driving."""
    if mode not in MODE_PROVIDER_COMPATIBILITY:
        return None, "UNSUPPORTED_TRAVEL_MODE"
    if configured_primary == "mock":
        if allow_mock:
            return "mock", None
        return None, "ROUTING_NOT_CONFIGURED"
    if mode == "walking":
        if walking_ready:
            return VALHALLA_SOURCE, None
        return None, "UNSUPPORTED_TRAVEL_MODE"
    if mode in {"motorcycle", "car", "driving"}:
        if configured_primary == "goong" and has_goong_key:
            return "goong_directions_v2", None
        return None, "ROUTING_NOT_CONFIGURED"
    return None, "UNSUPPORTED_TRAVEL_MODE"


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    pos = (len(sorted_vals) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo), 2)


class CircuitBreaker:
    """Thread-safe closed/open/half_open breaker for a single routing provider."""

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 30.0) -> None:
        self.failure_threshold = max(1, failure_threshold)
        self.cooldown_seconds = max(1.0, cooldown_seconds)
        self._lock = threading.Lock()
        self._state = "closed"
        self._failures = 0
        self._opened_at = 0.0
        self._last_error: str | None = None

    def allow_request(self) -> tuple[bool, int | None]:
        with self._lock:
            if self._state == "closed":
                return True, None
            if self._state == "open":
                elapsed = time.monotonic() - self._opened_at
                if elapsed >= self.cooldown_seconds:
                    self._state = "half_open"
                    return True, None
                retry_after = max(1, math.ceil(self.cooldown_seconds - elapsed))
                return False, retry_after
            # half_open lets a single probe through
            return True, None

    def record_success(self) -> None:
        with self._lock:
            self._state = "closed"
            self._failures = 0
            self._last_error = None

    def record_failure(self, code: str) -> None:
        if code not in TRANSIENT_ERROR_CODES:
            return
        with self._lock:
            self._failures += 1
            self._last_error = code
            if self._state == "half_open" or self._failures >= self.failure_threshold:
                self._state = "open"
                self._opened_at = time.monotonic()

    def reset(self) -> None:
        with self._lock:
            self._state = "closed"
            self._failures = 0
            self._opened_at = 0.0
            self._last_error = None

    def snapshot(self) -> dict:
        with self._lock:
            remaining = 0
            if self._state == "open":
                remaining = max(0, math.ceil(self.cooldown_seconds - (time.monotonic() - self._opened_at)))
            return {
                "state": self._state,
                "consecutive_failures": self._failures,
                "last_error_code": self._last_error,
                "retry_after_sec": remaining if self._state == "open" else None,
            }


class ProviderTelemetry:
    """In-process per-provider routing telemetry (latency p50/p95, errors, cache, cost units)."""

    def __init__(self, maxlen: int = 2048) -> None:
        self._lock = threading.Lock()
        self._latencies: dict[str, deque[float]] = {}
        self._counts: dict[str, dict[str, int]] = {}
        self._errors: dict[str, dict[str, int]] = {}

    def _bucket(self, provider_id: str) -> dict[str, int]:
        return self._counts.setdefault(
            provider_id,
            {
                "requests": 0,
                "successes": 0,
                "errors": 0,
                "retries": 0,
                "circuit_open_rejects": 0,
                "cache_hits": 0,
                "cache_misses": 0,
                "quota_pauses": 0,
            },
        )

    def record_cache(self, provider_id: str, hit: bool) -> None:
        with self._lock:
            bucket = self._bucket(provider_id)
            bucket["cache_hits" if hit else "cache_misses"] += 1

    def record_call(
        self,
        provider_id: str,
        *,
        duration_ms: float,
        ok: bool,
        error_code: str | None = None,
        retries: int = 0,
    ) -> None:
        with self._lock:
            bucket = self._bucket(provider_id)
            bucket["requests"] += 1
            bucket["retries"] += max(0, retries)
            if ok:
                bucket["successes"] += 1
            else:
                bucket["errors"] += 1
                code = error_code or "ROUTING_PROVIDER_ERROR"
                if code == "ROUTING_QUOTA_EXCEEDED":
                    bucket["quota_pauses"] += 1
                errs = self._errors.setdefault(provider_id, {})
                errs[code] = errs.get(code, 0) + 1
            samples = self._latencies.setdefault(provider_id, deque(maxlen=2048))
            samples.append(max(0.0, float(duration_ms)))

    def record_circuit_reject(self, provider_id: str) -> None:
        with self._lock:
            bucket = self._bucket(provider_id)
            bucket["circuit_open_rejects"] += 1

    def reset(self) -> None:
        with self._lock:
            self._latencies.clear()
            self._counts.clear()
            self._errors.clear()

    def snapshot(self) -> dict[str, dict]:
        with self._lock:
            provider_ids = sorted(set(PROVIDER_CAPABILITIES) | set(self._counts))
            out: dict[str, dict] = {}
            for pid in provider_ids:
                counts = dict(self._bucket(pid))
                lat_sorted = sorted(self._latencies.get(pid, ()))
                cap = PROVIDER_CAPABILITIES.get(pid)
                unit_cost = cap.estimated_cost_per_call if cap else 0.0
                out[pid] = {
                    **counts,
                    "error_codes": dict(self._errors.get(pid, {})),
                    "latency_ms": {
                        "p50": _percentile(lat_sorted, 0.50),
                        "p95": _percentile(lat_sorted, 0.95),
                        "max": round(lat_sorted[-1], 2) if lat_sorted else 0.0,
                        "sample_size": len(lat_sorted),
                    },
                    "estimated_cost_units": round(counts["requests"] * unit_cost, 2),
                    "circuit_breaker": get_circuit_breaker(pid).snapshot(),
                }
            return out


_BREAKERS: dict[str, CircuitBreaker] = {}
_BREAKERS_LOCK = threading.Lock()
routing_telemetry = ProviderTelemetry()


def get_circuit_breaker(provider_id: str) -> CircuitBreaker:
    with _BREAKERS_LOCK:
        breaker = _BREAKERS.get(provider_id)
        if breaker is None:
            breaker = CircuitBreaker(
                failure_threshold=settings.routing_circuit_failure_threshold,
                cooldown_seconds=settings.routing_circuit_cooldown_seconds,
            )
            _BREAKERS[provider_id] = breaker
        return breaker


def reset_routing_runtime_state() -> None:
    """Clear breakers and telemetry counters (useful for deterministic unit tests)."""
    with _BREAKERS_LOCK:
        for breaker in _BREAKERS.values():
            breaker.reset()
        _BREAKERS.clear()
    routing_telemetry.reset()


def execute_with_resilience(
    provider_id: str,
    fn: Callable[[], T],
    *,
    max_attempts: int | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """Execute one provider call guarded by circuit breaker and bounded transient retries."""
    breaker = get_circuit_breaker(provider_id)
    allowed, retry_after = breaker.allow_request()
    if not allowed:
        routing_telemetry.record_circuit_reject(provider_id)
        raise RoutingProviderError(
            "Routing provider circuit is temporarily open.",
            code="ROUTING_CIRCUIT_OPEN",
            retry_after_sec=retry_after,
        )

    attempts = max(1, max_attempts if max_attempts is not None else settings.routing_retry_max_attempts)
    started = time.perf_counter()
    last_error: RoutingProviderError | None = None

    for attempt in range(1, attempts + 1):
        try:
            result = fn()
            duration_ms = (time.perf_counter() - started) * 1000.0
            breaker.record_success()
            routing_telemetry.record_call(provider_id, duration_ms=duration_ms, ok=True, retries=attempt - 1)
            return result
        except UnsupportedTravelMode:
            duration_ms = (time.perf_counter() - started) * 1000.0
            routing_telemetry.record_call(
                provider_id,
                duration_ms=duration_ms,
                ok=False,
                error_code="UNSUPPORTED_TRAVEL_MODE",
                retries=attempt - 1,
            )
            raise
        except RoutingProviderError as error:
            last_error = error
            if error.code in NON_RETRYABLE_ERROR_CODES or error.code not in TRANSIENT_ERROR_CODES or attempt == attempts:
                duration_ms = (time.perf_counter() - started) * 1000.0
                breaker.record_failure(error.code)
                routing_telemetry.record_call(
                    provider_id,
                    duration_ms=duration_ms,
                    ok=False,
                    error_code=error.code,
                    retries=attempt - 1,
                )
                raise
            sleep_fn(0.05 * attempt)

    assert last_error is not None
    raise last_error


def capabilities_registry_snapshot() -> list[dict]:
    return [
        {
            "provider_id": cap.provider_id,
            "supported_modes": list(cap.supported_modes),
            "supports_matrix": cap.supports_matrix,
            "supports_maneuvers": cap.supports_maneuvers,
            "supports_departure_time": cap.supports_departure_time,
            "is_realtime": cap.is_realtime,
            "estimated_cost_per_call": cap.estimated_cost_per_call,
            "attribution": cap.attribution,
            "source_uri": cap.source_uri,
            "circuit_breaker": get_circuit_breaker(cap.provider_id).snapshot(),
        }
        for cap in PROVIDER_CAPABILITIES.values()
    ]


__all__ = [
    "MODE_PROVIDER_COMPATIBILITY",
    "PROVIDER_CAPABILITIES",
    "CircuitBreaker",
    "ProviderCapabilities",
    "ProviderTelemetry",
    "RouteEstimate",
    "capabilities_registry_snapshot",
    "compatible_providers_for_mode",
    "execute_with_resilience",
    "get_circuit_breaker",
    "mode_is_compatible",
    "reset_routing_runtime_state",
    "routing_telemetry",
    "select_provider_id",
]
