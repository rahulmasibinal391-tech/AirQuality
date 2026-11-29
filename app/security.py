"""
Security layer: output sanitisation, HTTP security headers, request-size
limiting and error handlers that never leak internals.
"""

from __future__ import annotations

import logging
import re
from typing import Final

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.constants import MAX_REQUEST_BODY_BYTES, RATE_LIMIT_RETRY_AFTER_SECONDS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sanitisation
# ---------------------------------------------------------------------------

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(text: str) -> str:
    """Remove all HTML tags from a string and trim whitespace."""
    return _HTML_TAG_RE.sub("", text).strip()


def sanitise_string(value: str, max_length: int = 500) -> str:
    """Strip HTML and truncate to ``max_length`` characters."""
    return strip_html(value)[:max_length]


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------

CONTENT_SECURITY_POLICY: Final[str] = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "font-src 'self'",
        "img-src 'self' data:",
        "connect-src 'self'",
        "manifest-src 'self'",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
    ]
)

SECURITY_HEADERS: Final[dict[str, str]] = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": (
        "geolocation=(self), camera=(), microphone=(), payment=(), usb=(), "
        "accelerometer=(), gyroscope=(), magnetometer=(), browsing-topics=()"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Permitted-Cross-Domain-Policies": "none",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Add strict security headers to every response.

    The CSP allows only same-origin scripts, styles and API calls; the frontend
    has no inline scripts or styles, so no ``unsafe-inline`` is needed.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith("/api/"):
            # Live data must never be served stale from an intermediary cache
            response.headers["Cache-Control"] = "no-store"
        # Don't advertise the server stack (MutableHeaders has no .pop()).
        if "server" in response.headers:
            del response.headers["server"]
        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject request bodies larger than ``MAX_REQUEST_BODY_BYTES`` with HTTP 413."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        declared = request.headers.get("content-length")
        if declared is not None and (
            not declared.isdigit() or int(declared) > MAX_REQUEST_BODY_BYTES
        ):
            return JSONResponse(
                status_code=413,
                content={"error": "Request body too large", "detail": None},
            )
        return await call_next(request)


# ---------------------------------------------------------------------------
# Error handlers (no stack traces leaked)
# ---------------------------------------------------------------------------


async def rate_limit_handler(request: Request, exc: Exception) -> Response:
    """Friendly, consistent JSON for HTTP 429 responses."""
    if isinstance(exc, RateLimitExceeded):
        logger.info("Rate limit exceeded on %s", request.url.path)
    return JSONResponse(
        status_code=429,
        content={
            "error": "Too many requests. Please wait a minute and try again.",
            "detail": None,
        },
        headers={"Retry-After": str(RATE_LIMIT_RETRY_AFTER_SECONDS)},
    )


async def global_exception_handler(request: Request, exc: Exception) -> Response:
    """Return a generic 500 JSON body; details go to the server log only."""
    logger.error("Unhandled %s on %s", type(exc).__name__, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": "An unexpected error occurred."},
    )
