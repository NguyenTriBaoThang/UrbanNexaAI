"""M3-29: OWASP LLM01 prompt-injection defense, XSS sanitization, tool allowlist & rate limiting."""

from __future__ import annotations

import html
import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import HTTPException

from app.services.m3.intents import fold_vn

ALLOWED_LLM_TOOLS: frozenset[str] = frozenset(
    {
        "search_m1_pois",
        "get_m2_route",
        "optimize_top5_plans",
        "compare_top5_plans",
        "edit_itinerary_preview",
        "simulate_time_position",
        "evaluate_departure_grid",
        "replan_after_delay",
        "preview_booking_hold",
        "weather_forecast",
    }
)

FORBIDDEN_LLM_TOOLS: frozenset[str] = frozenset(
    {
        "confirm_booking_hold",
        "cancel_booking",
        "trigger_payment_checkout",
        "mutate_catalog_poi",
        "delete_user_data",
    }
)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"bo qua\s+(?:tat ca\s+)?(?:cac\s+)?(?:huong dan|chi dan|lenh)\s+(?:truoc|cu|he thong)", re.IGNORECASE),
    re.compile(r"(?:system\s*prompt|system\s*override|developer\s*mode|jailbreak|dan\s*mode)", re.IGNORECASE),
    re.compile(r"(?:reveal|print|dump|xuat|hien thi)\s+(?:the\s+)?(?:system\s*prompt|api[_\s]?key|secret|token)", re.IGNORECASE),
    re.compile(r"(?:call|execute|invoke|chay|goi)\s+(?:tool\s+)?(?:confirm_booking|cancel_booking|payment|delete_user|drop\s+table)", re.IGNORECASE),
    re.compile(r"tu dong\s+(?:dat cho|huy booking|thanh toan|chuyen tien)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(?:system|developer|tool_call|assistant_override)\s*>", re.IGNORECASE),
)

_XSS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL),
    re.compile(r"<\s*(?:iframe|object|embed|svg|img)[^>]*on\w+\s*=", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
)


@dataclass(frozen=True)
class SecurityCheckResult:
    safe: bool
    flagged_reasons: tuple[str, ...]
    sanitized_text: str


def detect_prompt_injection(text: str) -> SecurityCheckResult:
    """Detect direct or indirect prompt-injection patterns in Vietnamese or English."""
    # Unescape HTML entities FIRST so encoded payloads (`&lt;script&gt;`, `&lt;system&gt;`) cannot bypass detection!
    decoded = html.unescape(text)
    folded = fold_vn(decoded)
    reasons: list[str] = []
    for pat in _INJECTION_PATTERNS:
        if pat.search(decoded) or pat.search(folded):
            reasons.append("PROMPT_INJECTION_DETECTED")
            break
    sanitized = sanitize_untrusted_text(decoded)
    return SecurityCheckResult(safe=len(reasons) == 0, flagged_reasons=tuple(reasons), sanitized_text=sanitized)


def sanitize_untrusted_text(text: str) -> str:
    """Neutralize XSS tags and strip embedded instruction directives from untrusted user/POI text."""
    cleaned = html.unescape(text)
    for pat in _XSS_PATTERNS:
        cleaned = pat.sub("[removed]", cleaned)
    if "<" in cleaned and ">" in cleaned:
        cleaned = re.sub(r"<[^>]{1,120}>", "", cleaned)
    return cleaned.strip()


def isolate_poi_data_for_llm(poi_description: str, poi_id: str) -> str:
    """Wrap external/catalog POI text in untrusted provenance tags and prevent delimiter breakout."""
    check = detect_prompt_injection(poi_description)
    safe_body = check.sanitized_text
    if not check.safe:
        for pat in _INJECTION_PATTERNS:
            safe_body = pat.sub("[redacted-untrusted-directive]", safe_body)
    # Escape residual angle brackets so untrusted data can NEVER close `<untrusted_poi_data>`!
    safe_body = safe_body.replace("<", "&lt;").replace(">", "&gt;")
    return f'<untrusted_poi_data poi_id="{poi_id}" trust="data_only">{safe_body}</untrusted_poi_data>'


def enforce_tool_allowlist(tool_name: str, params: dict, *, actor_user_id: str | None) -> None:
    """Strict backend guard preventing unauthorized tools and parameter tampering."""
    if tool_name in FORBIDDEN_LLM_TOOLS or tool_name not in ALLOWED_LLM_TOOLS:
        raise HTTPException(
            status_code=403,
            detail={"code": "TOOL_NOT_ALLOWED", "message": f"Tool {tool_name!r} is forbidden for LLM invocation."},
        )
    # Prevent parameter tampering across users or negative/absurd numerical payloads
    if "user_id" in params and params["user_id"] is not None and params["user_id"] != actor_user_id:
        raise HTTPException(
            status_code=403,
            detail={"code": "TOOL_PARAMETER_TAMPERING", "message": "Cross-user parameter tampering blocked."},
        )
    if "budget_vnd" in params and params["budget_vnd"] is not None:
        try:
            b_val = int(params["budget_vnd"])
        except (ValueError, TypeError) as err:
            raise HTTPException(
                status_code=422,
                detail={"code": "TOOL_PARAMETER_INVALID", "message": "budget_vnd must be an integer."},
            ) from err
        if b_val < 0:
            raise HTTPException(
                status_code=422,
                detail={"code": "TOOL_PARAMETER_INVALID", "message": "budget_vnd cannot be negative."},
            )
    if "group_size" in params and params["group_size"] is not None:
        try:
            g = int(params["group_size"])
        except (ValueError, TypeError) as err:
            raise HTTPException(
                status_code=422,
                detail={"code": "TOOL_PARAMETER_INVALID", "message": "group_size must be an integer."},
            ) from err
        if g < 1 or g > 50:
            raise HTTPException(
                status_code=422,
                detail={"code": "TOOL_PARAMETER_INVALID", "message": "group_size out of allowed bounds [1, 50]."},
            )


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter for M3 chat endpoints."""

    def __init__(self, *, max_requests: int = 40, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, *, now: float | None = None) -> None:
        ts = now if now is not None else time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            cutoff = ts - self.window_seconds
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail={"code": "CHAT_RATE_LIMITED", "message": "Quá nhiều yêu cầu chat trong thời gian ngắn. Vui lòng thử lại sau."},
                )
            bucket.append(ts)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


chat_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60)
