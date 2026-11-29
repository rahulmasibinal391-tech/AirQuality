"""
Air quality and geocoding endpoints.
GET /api/health
GET /api/geocode?q=
GET /api/reverse-geocode?lat=&lon=
GET /api/air?lat=&lon=&has_sensitivity=
"""

from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, Query, Request

from app.config import get_settings
from app.limiter import GENERAL_RATE_LIMIT, limiter
from app.schemas import AirSnapshot, ErrorResponse, GeocodeResult, HealthResponse
from app.services.air_data import fetch_air_snapshot
from app.services.geocode import geocode_query, reverse_geocode
from app.services.llm_providers import configured_providers

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["air"])


def _get_client(request: Request) -> httpx.AsyncClient:
    """Extract shared httpx client from app state."""
    client: httpx.AsyncClient = request.app.state.http_client
    return client


@router.get("/health", response_model=HealthResponse, summary="Health check")
@limiter.limit(GENERAL_RATE_LIMIT)
async def health(request: Request) -> HealthResponse:
    """Return service status and which AI providers are configured (never the keys)."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service="AirWise",
        ai_enabled=settings.ai_enabled,
        ai_providers=[p.name for p in configured_providers(settings)],
    )


@router.get(
    "/geocode",
    response_model=list[GeocodeResult],
    summary="Geocode a city name",
    responses={422: {"model": ErrorResponse}},
)
@limiter.limit(GENERAL_RATE_LIMIT)
async def geocode(
    request: Request,
    q: str = Query(..., min_length=1, max_length=200, description="City/area search query"),
    client: httpx.AsyncClient = Depends(_get_client),
) -> list[GeocodeResult]:
    """Search for city locations using Open-Meteo Geocoding API."""
    query = q.strip()
    if not query:
        return []
    return await geocode_query(client, query)


@router.get(
    "/reverse-geocode",
    response_model=GeocodeResult,
    summary="Convert GPS coordinates to a place name",
    responses={422: {"model": ErrorResponse}},
)
@limiter.limit(GENERAL_RATE_LIMIT)
async def reverse(
    request: Request,
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    client: httpx.AsyncClient = Depends(_get_client),
) -> GeocodeResult:
    """Used by the 'My Location' button so users see their real city name."""
    return await reverse_geocode(client, lat, lon)


@router.get(
    "/air",
    response_model=AirSnapshot,
    summary="Get live air quality snapshot + 24 h forecast",
    responses={422: {"model": ErrorResponse}},
)
@limiter.limit(GENERAL_RATE_LIMIT)
async def air_snapshot(
    request: Request,
    lat: float = Query(..., ge=-90.0, le=90.0, description="Latitude"),
    lon: float = Query(..., ge=-180.0, le=180.0, description="Longitude"),
    has_sensitivity: bool = Query(
        default=False, description="Whether user has health sensitivities"
    ),
    client: httpx.AsyncClient = Depends(_get_client),
) -> AirSnapshot:
    """Fetch current air quality, hourly forecast and weather for the given coordinates."""
    return await fetch_air_snapshot(client, lat, lon, has_sensitivity)
