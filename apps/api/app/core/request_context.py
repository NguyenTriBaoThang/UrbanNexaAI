"""Async-safe request correlation, distributed trace ID, and module attribution context (M0-28)."""

from __future__ import annotations

import re
from contextvars import ContextVar
from uuid import uuid4

current_request_id: ContextVar[str | None] = ContextVar("current_request_id", default=None)
current_trace_id: ContextVar[str | None] = ContextVar("current_trace_id", default=None)
current_module: ContextVar[str | None] = ContextVar("current_module", default=None)

_SAFE_TRACE_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_W3C_TRACEPARENT = re.compile(r"^[0-9a-f]{2}-([0-9a-f]{32})-[0-9a-f]{16}-[0-9a-f]{2}$", re.IGNORECASE)


def extract_trace_id(
    supplied_trace_id: str | None,
    supplied_traceparent: str | None,
    fallback_request_id: str | None = None,
) -> str:
    """Resolve trace ID from X-Trace-ID, W3C traceparent, fallback request ID, or generate a 32-hex trace ID."""
    candidate = (supplied_trace_id or "").strip()
    if candidate and _SAFE_TRACE_ID.fullmatch(candidate):
        return candidate
    if supplied_traceparent:
        match = _W3C_TRACEPARENT.fullmatch(supplied_traceparent.strip())
        if match and match.group(1) != "0" * 32:
            return match.group(1).lower()
    if fallback_request_id and _SAFE_TRACE_ID.fullmatch(fallback_request_id):
        return fallback_request_id
    return uuid4().hex
