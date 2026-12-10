"""Structured JSON logging and request correlation context for UrbanNexaAI."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

from app.core.request_context import current_request_id

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE)
_SECRET_QUERY_RE = re.compile(r"((?:token|key|secret|password)=)[^&\s]+", re.IGNORECASE)


def redact_sensitive_text(value: str) -> str:
    """Mask bearer tokens or credential query strings before writing log output."""
    masked = _BEARER_RE.sub(r"\1[REDACTED]", value)
    return _SECRET_QUERY_RE.sub(r"\1[REDACTED]", masked)


class RequestIdLogFilter(logging.Filter):
    """Attach the active ``X-Request-ID`` context variable to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = current_request_id.get() or "-"
        return True


class JsonLogFormatter(logging.Formatter):
    """Emit compact single-line JSON records suitable for container log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", current_request_id.get() or "-"),
            "message": redact_sensitive_text(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def configure_logging(level: int | str = logging.INFO) -> logging.Logger:
    """Idempotently attach structured JSON formatting and request_id filter to ``urbannexa`` logger."""
    logger = logging.getLogger("urbannexa")
    logger.setLevel(level)
    if not any(getattr(handler, "_urbannexa_configured", False) for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler._urbannexa_configured = True  # type: ignore[attr-defined]
        handler.setFormatter(JsonLogFormatter())
        handler.addFilter(RequestIdLogFilter())
        logger.addHandler(handler)
    return logger
