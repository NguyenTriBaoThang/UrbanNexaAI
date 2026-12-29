"""In-process telemetry: module mapping, p95 latencies, error rates, and retention (M0-28)."""

from __future__ import annotations

import math
import re
import threading
import time
from collections import deque
from dataclasses import dataclass

from app.core.config import settings

MODULES_ORDER = ("M0", "M1", "M2", "M3", "M4", "M5")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)


def resolve_module_for_path(path: str) -> str:
    """Map an API request path deterministically to M0-M5 module ownership."""
    clean = path.split("?", 1)[0]
    if clean.startswith(("/api/routing", "/api/geocoding")):
        return "M2"
    if clean.startswith(("/api/chat", "/api/assistant", "/api/ai", "/api/ml", "/api/recommendations")):
        return "M3"
    if clean.startswith(("/api/journey", "/api/landmarks", "/api/meshy", "/api/models-3d")):
        return "M4"
    if clean.startswith(
        (
            "/api/itineraries",
            "/api/planner",
            "/api/trips",
            "/api/bookings",
            "/api/payments",
            "/api/collaborations",
            "/api/provider",
            "/api/operator",
            "/api/public/quotes",
        )
    ):
        return "M5"
    if clean.startswith(
        (
            "/api/pois",
            "/api/experiences",
            "/api/experience-search",
            "/api/partners",
            "/api/admin",
            "/api/place-imports",
            "/api/place-reviews",
            "/api/reviews",
            "/api/bot",
        )
    ):
        return "M1"
    return "M0"


def sanitize_route_template(path: str, matched_route_path: str | None = None) -> str:
    """Return bounded route label without collaboration tokens, query strings, or entity IDs."""
    if matched_route_path:
        return matched_route_path
    segments = path.split("?", 1)[0].split("/")
    if len(segments) > 3 and segments[:3] == ["", "api", "collaborations"]:
        segments[3] = "[redacted]"
    normalized = ["{id}" if (seg and (_UUID_RE.fullmatch(seg) or seg.isdigit())) else seg for seg in segments]
    return "/".join(normalized)


def compute_percentile(sorted_values: list[float], q: float) -> float:
    """Compute percentile ``q`` (0..1) via linear interpolation on pre-sorted latency samples."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    pos = (len(sorted_values) - 1) * min(max(q, 0.0), 1.0)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round(sorted_values[lo], 2)
    interpolated = sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)
    return round(interpolated, 2)


@dataclass(frozen=True, slots=True)
class _MetricSample:
    ts: float
    module: str
    status: int
    duration_ms: float


class MetricsRegistry:
    """Bounded thread-safe sliding-window HTTP latency (p50/p95/p99) and error-rate tracker."""

    def __init__(self, maxlen: int = 4096) -> None:
        self._lock = threading.Lock()
        self._samples: deque[_MetricSample] = deque(maxlen=maxlen)
        self._total_requests = 0
        self._total_4xx = 0
        self._total_5xx = 0

    def reset(self) -> None:
        with self._lock:
            self._samples.clear()
            self._total_requests = 0
            self._total_4xx = 0
            self._total_5xx = 0

    def record(self, *, module: str, status_code: int, duration_ms: float, now_ts: float | None = None) -> None:
        ts = time.time() if now_ts is None else now_ts
        with self._lock:
            self._total_requests += 1
            if 400 <= status_code < 500:
                self._total_4xx += 1
            elif status_code >= 500:
                self._total_5xx += 1
            self._samples.append(
                _MetricSample(
                    ts=ts,
                    module=module if module in MODULES_ORDER else "M0",
                    status=status_code,
                    duration_ms=max(0.0, float(duration_ms)),
                )
            )

    def _summarize(self, rows: list[_MetricSample]) -> dict:
        count = len(rows)
        if count == 0:
            return {
                "requests": 0,
                "errors_4xx": 0,
                "errors_5xx": 0,
                "server_error_rate": 0.0,
                "total_error_rate": 0.0,
                "latency_ms": {"avg": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0},
            }
        err_4xx = sum(1 for item in rows if 400 <= item.status < 500)
        err_5xx = sum(1 for item in rows if item.status >= 500)
        durations = sorted(item.duration_ms for item in rows)
        return {
            "requests": count,
            "errors_4xx": err_4xx,
            "errors_5xx": err_5xx,
            "server_error_rate": round(err_5xx / count, 4),
            "total_error_rate": round((err_4xx + err_5xx) / count, 4),
            "latency_ms": {
                "avg": round(sum(durations) / count, 2),
                "p50": compute_percentile(durations, 0.50),
                "p95": compute_percentile(durations, 0.95),
                "p99": compute_percentile(durations, 0.99),
                "max": round(durations[-1], 2),
            },
        }

    def snapshot(self, *, window_seconds: int = 900, now_ts: float | None = None) -> dict:
        cutoff = (time.time() if now_ts is None else now_ts) - max(1, window_seconds)
        with self._lock:
            rows = [item for item in self._samples if item.ts >= cutoff]
            totals = (self._total_requests, self._total_4xx, self._total_5xx)
        overall = self._summarize(rows)
        by_module = {mod: self._summarize([item for item in rows if item.module == mod]) for mod in MODULES_ORDER}
        return {
            "window_seconds": window_seconds,
            "requests_total_lifetime": totals[0],
            "errors_4xx_lifetime": totals[1],
            "errors_5xx_lifetime": totals[2],
            **overall,
            "by_module": by_module,
            "privacy_policy": {
                "log_gps_coordinates": settings.observability_debug_sensitive_logs,
                "log_raw_prompts": settings.observability_debug_sensitive_logs,
            },
            "retention_policy": {
                "application_logs_days": settings.log_retention_days,
                "metrics_rollup_days": settings.metrics_retention_days,
                "audit_logs_days": settings.audit_log_retention_days,
                "trace_metadata_days": 14,
            },
        }

    def render_prometheus(self, *, window_seconds: int = 900, now_ts: float | None = None) -> str:
        snap = self.snapshot(window_seconds=window_seconds, now_ts=now_ts)
        lines = [
            "# HELP urbannexa_http_requests_total Total HTTP requests processed in memory lifetime",
            "# TYPE urbannexa_http_requests_total counter",
            f"urbannexa_http_requests_total {snap['requests_total_lifetime']}",
            "# HELP urbannexa_http_errors_5xx_total Total HTTP 5xx server errors",
            "# TYPE urbannexa_http_errors_5xx_total counter",
            f"urbannexa_http_errors_5xx_total {snap['errors_5xx_lifetime']}",
            "# HELP urbannexa_http_server_error_rate Sliding-window 5xx error ratio",
            "# TYPE urbannexa_http_server_error_rate gauge",
            f"urbannexa_http_server_error_rate {snap['server_error_rate']}",
            "# HELP urbannexa_http_request_duration_ms Sliding-window latency percentiles in ms",
            "# TYPE urbannexa_http_request_duration_ms gauge",
            f'urbannexa_http_request_duration_ms{{quantile="0.50"}} {snap["latency_ms"]["p50"]}',
            f'urbannexa_http_request_duration_ms{{quantile="0.95"}} {snap["latency_ms"]["p95"]}',
            f'urbannexa_http_request_duration_ms{{quantile="0.99"}} {snap["latency_ms"]["p99"]}',
            "# HELP urbannexa_module_p95_ms Sliding-window p95 latency per M0-M5 module",
            "# TYPE urbannexa_module_p95_ms gauge",
        ]
        for mod, stats in snap["by_module"].items():
            lines.append(f'urbannexa_module_p95_ms{{module="{mod}"}} {stats["latency_ms"]["p95"]}')
        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
