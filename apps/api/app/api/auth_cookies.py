"""Cookie names and flags for the access/refresh tokens.

Over HTTPS (or in any non-development environment) the cookies use the ``__Host-`` / ``__Secure-`` prefixes, which
the browser only accepts when ``Secure`` is set. Plain-HTTP development uses the unprefixed names.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import Request, Response
from starlette.requests import HTTPConnection

from app.core.config import settings

ACCESS_NAMES = ("__Host-le_at", "le_at")
REFRESH_NAMES = ("__Secure-le_rt", "le_rt")
REFRESH_PATH = "/api"


def is_secure(request: HTTPConnection) -> bool:
    return request.url.scheme in {"https", "wss"} or settings.app_env.lower() not in {"development", "test"}


def cookie_name(request: HTTPConnection, names: tuple[str, str]) -> str:
    # Browsers share cookies across localhost ports. Both local proxies preserve
    # Host, including the port, even on reloads and GETs without an Origin.
    name = names[0] if is_secure(request) else names[1]
    if settings.app_env.lower() in {"development", "test"}:
        portal_port = urlsplit(settings.portal_app_url).port or 8081
        if request.headers.get("host", "").endswith(f":{portal_port}"):
            return name.replace("le_", "le_portal_", 1)
    return name


def read_cookie(request: HTTPConnection, names: tuple[str, str]) -> str | None:
    """Never fall back to another app's cookie or to the unprefixed name over TLS."""
    return request.cookies.get(cookie_name(request, names)) or None


def set_auth_cookies(response: Response, request: Request, issued) -> None:
    secure = is_secure(request)
    access_name = cookie_name(request, ACCESS_NAMES)
    refresh_name = cookie_name(request, REFRESH_NAMES)
    common = {"httponly": True, "secure": secure, "samesite": "lax"}
    response.set_cookie(access_name, issued.access_token, max_age=max(1, int(issued.access_expires_at - time.time())), path="/", **common)
    if issued.refresh_token and issued.refresh_expires_at:
        seconds = int((issued.refresh_expires_at - datetime.now(timezone.utc)).total_seconds())
        response.set_cookie(refresh_name, issued.refresh_token, max_age=max(1, seconds), path=REFRESH_PATH, **common)


def clear_auth_cookies(response: Response, request: Request) -> None:
    secure = is_secure(request)
    common = {"httponly": True, "secure": secure, "samesite": "lax"}
    access_name = cookie_name(request, ACCESS_NAMES)
    refresh_name = cookie_name(request, REFRESH_NAMES)
    response.delete_cookie(access_name, path="/", **common)
    response.delete_cookie(refresh_name, path=REFRESH_PATH, **common)
