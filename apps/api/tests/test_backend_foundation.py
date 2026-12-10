"""M0-21 Backend foundation tests: DI, module router, error envelope, logging, request_id, pagination, health/ready."""

from __future__ import annotations

import json
import logging
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import (
    PaginationParams,
    get_app_settings,
    get_pagination,
    get_request_id,
)
from app.api.router import MODULE_ROUTERS
from app.core.errors import AppError, register_core_exception_handlers
from app.core.logging import (
    JsonLogFormatter,
    RequestIdLogFilter,
    configure_logging,
    redact_sensitive_text,
)
from app.core.request_context import current_request_id
from app.db.session import get_db
from app.main import app
from app.schemas.common import build_paged_response


def test_module_router_covers_all_modules():
    modules = {mount.module for mount in MODULE_ROUTERS}
    assert modules == {"M0", "M1", "M2", "M3", "M4", "M5"}
    assert len(MODULE_ROUTERS) >= 33


def test_dependency_injection_and_pagination_contract():
    settings_obj = get_app_settings()
    assert settings_obj.default_timezone == "Asia/Ho_Chi_Minh"
    assert settings_obj.spatial_srid == 4326

    mini = FastAPI()

    @mini.get("/items")
    def list_items(page: Annotated[PaginationParams, Depends(get_pagination)]):
        return build_paged_response(
            items=[{"id": "poi-1"}],
            total=1,
            limit=page.limit,
            offset=page.offset,
            next_cursor=page.cursor,
        )

    c = TestClient(mini)
    res = c.get("/items?limit=10&offset=5")
    assert res.status_code == 200
    assert res.json() == {"items": [{"id": "poi-1"}], "total": 1, "limit": 10, "offset": 5, "next_cursor": None}

    bad = c.get("/items?limit=250")
    assert bad.status_code == 422


def test_structured_logging_redaction_and_request_id():
    logger = configure_logging()
    assert logger.name == "urbannexa"
    assert redact_sensitive_text("Authorization: Bearer eyJsecret.abc?token=topsecret&ok=1") == (
        "Authorization: Bearer [REDACTED]?token=[REDACTED]&ok=1"
    )

    formatter = JsonLogFormatter()
    log_filter = RequestIdLogFilter()
    token = current_request_id.set("req-m021-trace")
    try:
        record = logging.LogRecord(
            name="urbannexa.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="token=abc123",
            args=(),
            exc_info=None,
        )
        assert log_filter.filter(record) is True
        parsed = json.loads(formatter.format(record))
        assert parsed["request_id"] == "req-m021-trace"
        assert parsed["message"] == "token=[REDACTED]"
    finally:
        current_request_id.reset(token)


def test_core_error_handlers_and_unhandled_500_envelope():
    mini = FastAPI()
    register_core_exception_handlers(mini)

    @mini.middleware("http")
    async def inject_id(request, call_next):
        request.state.request_id = request.headers.get("X-Request-ID", "generated-id")
        return await call_next(request)

    @mini.get("/domain-err")
    def raise_app_err(req_id: str = Depends(get_request_id)):
        raise AppError(
            "DOMAIN_CONFLICT",
            f"Conflict at {req_id}",
            status_code=409,
            details=[{"field": "slot_id", "message": "full"}],
        )

    @mini.get("/crash")
    def crash():
        raise RuntimeError("secret-db-password-leak")

    c = TestClient(mini, raise_server_exceptions=False)

    r1 = c.get("/domain-err", headers={"X-Request-ID": "m021-err-1"})
    assert r1.status_code == 409
    assert r1.headers["X-Request-ID"] == "m021-err-1"
    assert r1.json() == {
        "error": {
            "code": "DOMAIN_CONFLICT",
            "message": "Conflict at m021-err-1",
            "details": [{"field": "slot_id", "message": "full"}],
            "request_id": "m021-err-1",
        }
    }

    r2 = c.get("/crash", headers={"X-Request-ID": "m021-err-500"})
    assert r2.status_code == 500
    assert r2.headers["X-Request-ID"] == "m021-err-500"
    assert r2.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred.",
            "details": [],
            "request_id": "m021-err-500",
        }
    }
    assert "secret-db-password-leak" not in r2.text


def test_health_and_readiness_dependency_check(client):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok"}

    r = client.get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["database"] == "ok"
    assert body["timezone"] == "Asia/Ho_Chi_Minh"

    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("db down")

    prev_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        down = client.get("/ready", headers={"X-Request-ID": "ready-down-1"})
        assert down.status_code == 503
        assert down.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
        assert down.json()["error"]["request_id"] == "ready-down-1"
    finally:
        if prev_override is not None:
            app.dependency_overrides[get_db] = prev_override
        else:
            app.dependency_overrides.pop(get_db, None)
