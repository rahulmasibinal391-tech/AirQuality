"""
AirWise application factory.
Wires up middleware, routes, shared state.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config import get_settings
from app.constants import HTTP_CONNECT_TIMEOUT, HTTP_MAX_RETRIES, HTTP_TIMEOUT
from app.limiter import limiter
from app.routers import air, chat, plan
from app.security import SecurityHeadersMiddleware, global_exception_handler

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger("airwise")


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create and close shared httpx client."""
    settings = get_settings()
    transport = httpx.AsyncHTTPTransport(retries=HTTP_MAX_RETRIES)
    timeout = httpx.Timeout(timeout=HTTP_TIMEOUT, connect=HTTP_CONNECT_TIMEOUT)
    client = httpx.AsyncClient(
        transport=transport,
        timeout=timeout,
        headers={"User-Agent": "AirWise/1.0 (urban air quality assistant)"},
    )
    app.state.http_client = client
    logger.info(
        "AirWise started (groq_model=%s groq_key_set=%s gemini_model=%s gemini_key_set=%s)",
        settings.groq_model,
        bool(settings.groq_api_key),
        settings.gemini_model,
        bool(settings.gemini_api_key),
    )
    yield
    await client.aclose()
    logger.info("AirWise stopped")


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="AirWise",
        description="Urban Air Quality Assistant — Breathe smarter through smog season.",
        version="1.0.0",
        docs_url="/docs",
        redoc_url=None,
        lifespan=lifespan,
    )

    # Rate limiter state
    app.state.limiter = limiter

    # ---- Middleware (outer-first) ----
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=500)

    # CORS
    allowed_origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
    if not allowed_origins:
        allowed_origins = []  # Same-origin only
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    # ---- Exception handlers ----
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_exception_handler(Exception, global_exception_handler)

    # ---- Routers (AI endpoints get tighter rate limits applied in route decorators) ----
    app.include_router(air.router)
    app.include_router(plan.router)
    app.include_router(chat.router)

    # ---- Static files (SPA) ----
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

    return app


app = create_app()


# ---------------------------------------------------------------------------
# Entry point for direct execution
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    port = int(os.environ.get("PORT", settings.port))
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=port,
        log_level=settings.log_level,
        reload=settings.debug,
    )
