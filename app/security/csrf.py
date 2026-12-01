"""
app/security/csrf.py – CSRF protection for HttpOnly cookie authentication.

Combines:
1. Strict Origin / Referer validation against configured frontend origins and
   the backend's own origin.
2. Double-submit CSRF token validation (cookie ``nexusrag_csrf_token`` must match
   ``X-CSRF-Token`` header using constant-time comparison) on all state-changing
   requests (POST, PUT, PATCH, DELETE) except explicitly exempted public widget
   endpoints.
"""

from __future__ import annotations

import hmac
import secrets
from urllib.parse import urlparse

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.config import get_settings

STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Public widget endpoints run on third-party customer websites and do not use
# dashboard authentication cookies.
CSRF_EXEMPT_EXACT_PATHS = frozenset({
    "/api/v1/widget/chat",
})


def generate_csrf_token() -> str:
    """Generate a URL-safe random token for CSRF double-submit verification."""
    return secrets.token_urlsafe(32)


def _normalize_origin(raw: str) -> str:
    parsed = urlparse(raw.strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _is_csrf_exempt(path: str) -> bool:
    normalized = path.rstrip("/") or "/"
    if normalized in CSRF_EXEMPT_EXACT_PATHS:
        return True
    if not normalized.startswith("/api/v1"):
        return True
    return False


def _allowed_request_origins(request: Request) -> set[str]:
    settings = get_settings()
    allowed = {
        _normalize_origin(origin)
        for origin in settings.ALLOWED_CORS_ORIGINS
        if _normalize_origin(origin)
    }
    host = request.headers.get("host")
    if host:
        scheme = request.url.scheme or "http"
        allowed.add(f"{scheme.lower()}://{host.lower()}")
    return allowed


def _forbidden(detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_403_FORBIDDEN,
        content={"detail": detail},
    )


class CSRFMiddleware(BaseHTTPMiddleware):
    """
    Rejects cross-site state-changing requests missing a valid origin or
    matching double-submit CSRF cookie/header pair.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        settings = get_settings()
        if not settings.CSRF_PROTECTION_ENABLED:
            return await call_next(request)

        if request.method.upper() not in STATE_CHANGING_METHODS:
            return await call_next(request)

        if _is_csrf_exempt(request.url.path):
            return await call_next(request)

        allowed_origins = _allowed_request_origins(request)
        origin_header = request.headers.get("origin")
        referer_header = request.headers.get("referer")

        if origin_header is not None:
            normalized_origin = _normalize_origin(origin_header)
            if not normalized_origin or normalized_origin not in allowed_origins:
                return _forbidden("Origin not allowed by CSRF policy")
        elif referer_header is not None:
            normalized_referer = _normalize_origin(referer_header)
            if not normalized_referer or normalized_referer not in allowed_origins:
                return _forbidden("Referer not allowed by CSRF policy")

        csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
        csrf_header = request.headers.get(settings.CSRF_HEADER_NAME)
        if not csrf_cookie or not csrf_header:
            return _forbidden("Missing CSRF token")

        if not hmac.compare_digest(csrf_cookie, csrf_header):
            return _forbidden("Invalid CSRF token")

        return await call_next(request)
