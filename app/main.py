"""
AirWise application factory.
Wires up middleware, routes, shared state.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded

from app.config import get_settings
from app.constants import HTTP_CONNECT_TIMEOUT, HTTP_MAX_RETRIES, HTTP_TIMEOUT
from app.limiter import limiter
from app.routers import air, chat, plan
from app.security import (
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    global_exception_handler,
    rate_limit_handler,
)
from app.services.llm_providers import configured_providers

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger("airwise")

STATIC_DIR = Path(__file__).resolve().parent / "static"


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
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
    providers = [p.name for p in configured_providers(settings)] or ["rules-only"]
    logger.info("AirWise started (AI providers: %s)", ", ".join(providers))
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
    app.add_middleware(RequestSizeLimitMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=500)

    # CORS
    # Empty list → same-origin only
    allowed_origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    # ---- Exception handlers ----
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)
    app.add_exception_handler(Exception, global_exception_handler)

    # ---- Routers (each route declares its own rate limit; see app/limiter.py) ----
    app.include_router(air.router)
    app.include_router(plan.router)
    app.include_router(chat.router)

    # ---- Static files (SPA) ----
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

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
