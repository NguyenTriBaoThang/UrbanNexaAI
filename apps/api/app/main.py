import asyncio
import hashlib
import json
import logging
import re
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.llm.provider import LLMNotConfigured, LLMProviderError
from app.api.auth_cookies import ACCESS_NAMES, REFRESH_NAMES, read_cookie
from app.api.guards import public
from app.api.router import register_module_routers
from app.core.client_ip import client_ip, request_scheme
from app.core.config import settings
from app.core.errors import error_response, register_core_exception_handlers
from app.core.feature_flags import feature_flags_snapshot
from app.core.logging import configure_logging
from app.core.observability import metrics_registry, resolve_module_for_path, sanitize_route_template
from app.core.request_context import current_module, current_request_id, current_trace_id, extract_trace_id
from app.services.auth_runtime import token_service
from app.services.prompt_service import InvalidStructuredOutput
from app.services.rate_limit import check_rate_limit

configure_logging(debug_sensitive_logs=settings.observability_debug_sensitive_logs)

@asynccontextmanager
async def lifespan(_: FastAPI):
    token_service()  # fail fast: the RS256 signing key is required in every environment
    from app.services.meshy import worker
    task = asyncio.create_task(worker()) if settings.app_env != "test" else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="UrbanNexaAI API", version="0.1.0", description="UrbanNexaAI: An Intelligent GeoAI Platform for Urban Discovery, Context-Aware Recommendations, and Slot-Aware Itinerary Optimization.", openapi_url="/openapi.json", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Trace-ID", "X-Total-Count", "X-Place-Counts"],
)
_request_logger = logging.getLogger("urbannexa.request")


def _request_log_path(path: str) -> str:
    segments = path.split("/")
    if len(segments) > 3 and segments[:3] == ["", "api", "collaborations"]:
        segments[3] = "[redacted]"
    return "/".join(segments)
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._:-]{1,96}$")


def _client_ip(request: Request) -> str:
    return client_ip(request, settings.trusted_proxy_ips)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    supplied = request.headers.get("X-Request-ID", "")
    request_id = supplied if _REQUEST_ID.fullmatch(supplied) else str(uuid4())
    trace_id = extract_trace_id(
        request.headers.get("X-Trace-ID"),
        request.headers.get("traceparent"),
        request_id,
    )
    module_name = resolve_module_for_path(request.url.path)
    request.state.request_id = request_id
    request.state.trace_id = trace_id
    request.state.module = module_name
    request_context_token = current_request_id.set(request_id)
    trace_context_token = current_trace_id.set(trace_id)
    module_context_token = current_module.set(module_name)
    started = time.perf_counter()
    status_code = 500
    try:
        if settings.rate_limit_enabled and request.url.path not in {"/health", "/ready"} and not request.url.path.startswith(("/docs", "/openapi.json", "/redoc")):
            peer = _client_ip(request)
            client_key = hashlib.sha256(peer.encode("utf-8", errors="replace")).hexdigest()[:24]
            if request.url.path.startswith("/api/auth"):
                category, limit = "auth", settings.rate_limit_auth_per_minute
            elif request.url.path.startswith(("/api/chat", "/api/ai", "/api/assistant")):
                category, limit = "chat", settings.rate_limit_chat_per_minute
            elif request.url.path.startswith(("/api/geocoding", "/api/ml")) or request.url.path in {"/api/itineraries/top5", "/api/itineraries/departure-grid"}:
                category, limit = "costly", settings.rate_limit_costly_per_minute  # spends the Goong quota or CPU
            else:
                category, limit = "general", settings.rate_limit_general_per_minute
            try:
                allowed, remaining = check_rate_limit(f"{settings.rate_limit_prefix}:{category}:{client_key}:{int(time.time()) // 60}", limit)
            except Exception:
                response = JSONResponse(status_code=503, content={"error": {"code": "RATE_LIMIT_STORE_UNAVAILABLE", "message": "Request protection is temporarily unavailable.", "request_id": request_id}})
                response.headers["Retry-After"] = "5"
                response.headers["X-Request-ID"] = request_id
                response.headers["X-Trace-ID"] = trace_id
                status_code = response.status_code
                return response
            if not allowed:
                response = JSONResponse(status_code=429, content={"error": {"code": "RATE_LIMITED", "message": "Too many requests; retry shortly.", "request_id": request_id}})
                response.headers["Retry-After"] = "60"
                response.headers["X-Request-ID"] = request_id
                response.headers["X-Trace-ID"] = trace_id
                status_code = response.status_code
                return response
            request.state.rate_limit_remaining = remaining
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Trace-ID"] = trace_id
        if settings.rate_limit_enabled and hasattr(request.state, "rate_limit_remaining"):
            response.headers["X-RateLimit-Remaining"] = str(request.state.rate_limit_remaining)
        return response
    finally:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        matched_route = getattr(request.scope.get("route"), "path", None)
        safe_path = sanitize_route_template(_request_log_path(request.url.path), matched_route)
        metrics_registry.record(module=module_name, status_code=status_code, duration_ms=duration_ms)
        _request_logger.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "trace_id": trace_id,
                    "module": module_name,
                    "method": request.method,
                    "path": safe_path,
                    "status": status_code,
                    "duration_ms": duration_ms,
                },
                separators=(",", ":"),
            )
        )
        current_module.reset(module_context_token)
        current_trace_id.reset(trace_context_token)
        current_request_id.reset(request_context_token)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Baseline response hardening. Responses under /api/auth carry credentials or recovery codes: never cache them."""
    response = await call_next(request)
    headers = response.headers
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("X-Frame-Options", "DENY")
    headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api/auth"):
        headers["Cache-Control"] = "no-store"
        headers["Pragma"] = "no-cache"
    if settings.is_staging_or_prod and (
        request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    ):
        headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _origin_allowed(request: Request, origin: str) -> bool:
    allowed = {item.rstrip("/") for item in settings.cors_origin_list} | {settings.web_app_url.rstrip("/")}
    if settings.portal_app_url:
        allowed.add(settings.portal_app_url.rstrip("/"))
    if origin.rstrip("/") in allowed:
        return True
    host = request.headers.get("host", "")
    parts = urlsplit(origin)
    # Same origin means same scheme as well as host: http://api.example.com is not https://api.example.com.
    return bool(host) and parts.netloc == host and parts.scheme == request_scheme(request, settings.trusted_proxy_ips)


@app.middleware("http")
async def origin_check_middleware(request: Request, call_next):
    """CSRF defence in depth for cookie-authenticated, state-changing requests (SameSite=Lax is the first layer)."""
    origin = request.headers.get("origin")
    if (request.method in _UNSAFE_METHODS and origin and "authorization" not in request.headers
            and (read_cookie(request, ACCESS_NAMES) or read_cookie(request, REFRESH_NAMES))
            and not _origin_allowed(request, origin)):
        return error_response(request, "CSRF_ORIGIN_MISMATCH", "This request origin is not allowed.", status_code=403)
    return await call_next(request)


register_core_exception_handlers(app)


@app.exception_handler(LLMNotConfigured)
async def llm_not_configured_handler(request: Request, exc: LLMNotConfigured) -> JSONResponse:
    return error_response(request, "LLM_NOT_CONFIGURED", str(exc), status_code=503)


@app.exception_handler(LLMProviderError)
async def llm_provider_error_handler(request: Request, exc: LLMProviderError) -> JSONResponse:
    return error_response(request, "LLM_PROVIDER_ERROR", str(exc), status_code=502)


@app.exception_handler(InvalidStructuredOutput)
async def invalid_output_handler(request: Request, exc: InvalidStructuredOutput) -> JSONResponse:
    return error_response(request, "INVALID_MODEL_OUTPUT", str(exc), status_code=502)


@app.get("/", dependencies=[Depends(public("API information"))])
def root():
    return {
        "name": "UrbanNexaAI API",
        "docs": "/docs",
        "data_mode": "real" if settings.real_data_only else "mixed",
        "features": feature_flags_snapshot(),
    }


register_module_routers(app)
