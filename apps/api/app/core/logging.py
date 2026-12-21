"""Structured JSON logging, trace correlation, and PII/GPS/prompt redaction (M0-21, M0-28)."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from app.core.request_context import current_module, current_request_id, current_trace_id

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE)
_SECRET_QUERY_RE = re.compile(r"((?:token|key|secret|password)=)[^&\s]+", re.IGNORECASE)
_GPS_JSON_RE = re.compile(
    r'("(?:latitude|longitude|lat|lon|lng|user_lat|user_lon|origin_latitude|origin_longitude|'
    r'destination_latitude|destination_longitude)"\s*:\s*)-?\d+(?:\.\d+)?',
    re.IGNORECASE,
)
_GPS_KV_RE = re.compile(r"\b(latitude|longitude|lat|lon|lng|user_lat|user_lon)=-?\d+(?:\.\d+)?", re.IGNORECASE)
_WKT_POINT_RE = re.compile(r"POINT\s*\(\s*-?\d+(?:\.\d+)?\s+-?\d+(?:\.\d+)?\s*\)", re.IGNORECASE)
_PROMPT_JSON_RE = re.compile(
    r'("(?:prompt|raw_prompt|user_prompt|user_message|chat_message|raw_query|system_prompt)"\s*:\s*)"(?:\\.|[^"\\])*"',
    re.IGNORECASE,
)
_PROMPT_KV_RE = re.compile(r"\b(prompt|raw_prompt|user_prompt|chat_message|raw_query)=[^&\s]+", re.IGNORECASE)

_GPS_FIELD_NAMES = frozenset(
    {
        "lat",
        "lon",
        "lng",
        "latitude",
        "longitude",
        "user_lat",
        "user_lon",
        "origin_latitude",
        "origin_longitude",
        "destination_latitude",
        "destination_longitude",
        "gps",
        "coordinates",
    }
)
_PROMPT_FIELD_NAMES = frozenset(
    {
        "prompt",
        "raw_prompt",
        "user_prompt",
        "user_message",
        "chat_message",
        "raw_query",
        "system_prompt",
    }
)
_SECRET_FIELD_NAMES = frozenset({"password", "token", "secret", "api_key", "authorization"})


def redact_sensitive_text(value: str, *, redact_pii: bool = True) -> str:
    """Mask bearer tokens, secret query strings, GPS coordinates, and prompt bodies before logging."""
    masked = _BEARER_RE.sub(r"\1[REDACTED]", value)
    masked = _SECRET_QUERY_RE.sub(r"\1[REDACTED]", masked)
    if redact_pii:
        masked = _GPS_JSON_RE.sub(r'\1"[REDACTED_GPS]"', masked)
        masked = _GPS_KV_RE.sub(r"\1=[REDACTED_GPS]", masked)
        masked = _WKT_POINT_RE.sub("POINT([REDACTED_GPS])", masked)
        masked = _PROMPT_JSON_RE.sub(r'\1"[REDACTED_PROMPT]"', masked)
        masked = _PROMPT_KV_RE.sub(r"\1=[REDACTED_PROMPT]", masked)
    return masked


def sanitize_log_payload(payload: dict[str, Any], *, redact_pii: bool = True) -> dict[str, Any]:
    """Strip or redact sensitive GPS, prompt, and secret fields recursively from structured log objects."""
    sanitized: dict[str, Any] = {}
    for key, val in payload.items():
        lowered = key.lower()
        if lowered in _SECRET_FIELD_NAMES:
            sanitized[key] = "[REDACTED]"
        elif redact_pii and lowered in _GPS_FIELD_NAMES:
            sanitized[key] = "[REDACTED_GPS]"
        elif redact_pii and lowered in _PROMPT_FIELD_NAMES:
            sanitized[key] = "[REDACTED_PROMPT]"
        elif isinstance(val, dict):
            sanitized[key] = sanitize_log_payload(val, redact_pii=redact_pii)
        elif isinstance(val, str):
            sanitized[key] = redact_sensitive_text(val, redact_pii=redact_pii)
        else:
            sanitized[key] = val
    return sanitized


class RequestIdLogFilter(logging.Filter):
    """Attach active ``request_id``, ``trace_id``, and ``module`` context variables to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = current_request_id.get() or "-"
        record.trace_id = current_trace_id.get() or record.request_id
        record.module_name = current_module.get() or "core"
        return True


class JsonLogFormatter(logging.Formatter):
    """Emit compact single-line JSON records suitable for container log aggregation."""

    def __init__(self, *, redact_pii: bool = True) -> None:
        super().__init__()
        self.redact_pii = redact_pii

    def format(self, record: logging.LogRecord) -> str:
        req_id = getattr(record, "request_id", None) or current_request_id.get() or "-"
        trace_id = getattr(record, "trace_id", None) or current_trace_id.get() or req_id
        module_name = getattr(record, "module_name", None) or current_module.get() or "core"
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": req_id,
            "trace_id": trace_id,
            "module": module_name,
            "message": redact_sensitive_text(record.getMessage(), redact_pii=self.redact_pii),
        }
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(
                self.formatException(record.exc_info), redact_pii=self.redact_pii
            )
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def _skip_httpx_key_urls(record: logging.LogRecord) -> bool:
    # HTTPX INFO records include the entire URL. Drop these before other loggers
    # can capture query credentials, even when verbose application logs are enabled.
    return "api_key=" not in record.getMessage().lower()


def configure_logging(level: int | str = logging.INFO, *, debug_sensitive_logs: bool = False) -> logging.Logger:
    """Idempotently attach structured JSON formatting, trace filter, and default PII redaction."""
    logging.getLogger("httpx").addFilter(_skip_httpx_key_urls)
    logger = logging.getLogger("urbannexa")
    logger.setLevel(level)
    if not any(getattr(handler, "_urbannexa_configured", False) for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler._urbannexa_configured = True  # type: ignore[attr-defined]
        handler.setFormatter(JsonLogFormatter(redact_pii=not debug_sensitive_logs))
        handler.addFilter(RequestIdLogFilter())
        logger.addHandler(handler)
    return logger
