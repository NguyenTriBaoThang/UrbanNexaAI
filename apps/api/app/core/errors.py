"""Canonical FastAPI error envelope and exception handlers for UrbanNexaAI."""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.auth import AuthError
from app.core.request_context import current_request_id, current_trace_id

_error_logger = logging.getLogger("urbannexa.errors")


class AppError(Exception):
    """Structured domain exception serialized via the canonical ErrorEnvelope."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        diagnostics: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []
        self.headers = headers
        self.diagnostics = diagnostics


def resolve_request_id(request: Request) -> str:
    """Read request correlation ID from request state, ContextVar, or generate UUIDv4."""
    return getattr(request.state, "request_id", None) or current_request_id.get() or str(uuid4())


def resolve_trace_id(request: Request) -> str:
    """Read trace correlation ID from request state, ContextVar, or request ID."""
    return getattr(request.state, "trace_id", None) or current_trace_id.get() or resolve_request_id(request)


def build_error_payload(
    request_id: str,
    code: str,
    message: str,
    details: list[Any] | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "details": details or [],
        "request_id": request_id,
    }
    if diagnostics:
        error["diagnostics"] = diagnostics
    return {"error": error}


def error_response(
    request: Request,
    code: str,
    message: str,
    details: list[Any] | None = None,
    status_code: int = 400,
    headers: dict[str, str] | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> JSONResponse:
    request_id = resolve_request_id(request)
    trace_id = resolve_trace_id(request)
    response_headers = dict(headers) if headers else {}
    response_headers.setdefault("X-Request-ID", request_id)
    response_headers.setdefault("X-Trace-ID", trace_id)
    return JSONResponse(
        status_code=status_code,
        headers=response_headers,
        content=build_error_payload(
            request_id=request_id,
            code=code,
            message=message,
            details=details,
            diagnostics=diagnostics,
        ),
    )


def register_core_exception_handlers(app: FastAPI) -> None:
    """Attach canonical M0 Core error handlers keeping module dependencies pure."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return error_response(
            request,
            exc.code,
            exc.message,
            details=exc.details,
            status_code=exc.status_code,
            headers=exc.headers,
            diagnostics=exc.diagnostics,
        )

    @app.exception_handler(AuthError)
    async def auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
        return error_response(
            request,
            exc.code,
            exc.message,
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        return error_response(
            request,
            detail.get("code", "HTTP_ERROR"),
            detail.get("message", str(exc.detail)),
            status_code=exc.status_code,
            diagnostics=detail.get("diagnostics"),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"field": ".".join(str(part) for part in err["loc"]), "message": err["msg"]} for err in exc.errors()]
        return error_response(request, "VALIDATION_ERROR", "Request validation failed.", details, 422)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = resolve_request_id(request)
        _error_logger.exception(
            "Unhandled exception on %s %s (request_id=%s)", request.method, request.url.path, request_id
        )
        return error_response(
            request,
            "INTERNAL_SERVER_ERROR",
            "An unexpected error occurred.",
            status_code=500,
        )
