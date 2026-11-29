"""
Shared async HTTP client and geocoding service.
"""

from __future__ import annotations

import logging

import httpx

from app.constants import (
    CACHE_TTL_GEOCODE,
    COORD_ROUND_DECIMALS,
    GEOCODING_API_URL,
    REVERSE_GEOCODE_API_URL,
)
from app.schemas import GeocodeResult
from app.security import sanitise_string
from app.services.cache import geocode_cache, make_geocode_cache_key

logger = logging.getLogger(__name__)


async def geocode_query(client: httpx.AsyncClient, query: str) -> list[GeocodeResult]:
    """
    Search Open-Meteo Geocoding API for city matches.
    Returns up to 5 results, cached for 24 hours.
    """
    cache_key = make_geocode_cache_key(query)
    cached = geocode_cache.get(cache_key)
    if cached is not None:
        logger.debug("Geocode cache hit for query=%s", query[:50])
        return cached

    params = {"name": query, "count": 5, "language": "en", "format": "json"}
    try:
        resp = await client.get(GEOCODING_API_URL, params=params)
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPError as exc:
        logger.warning("Geocoding API error: %s", exc)
        return []

    results: list[GeocodeResult] = []
    for item in data.get("results", []):
        name = item.get("name", "")
        country = item.get("country", "")
        lat = item.get("latitude")
        lon = item.get("longitude")
        admin1 = item.get("admin1")
        if name and country and lat is not None and lon is not None:
            display_parts = [name]
            if admin1:
                display_parts.append(admin1)
            display_parts.append(country)
            results.append(
                GeocodeResult(
                    name=name,
                    country=country,
                    lat=lat,
                    lon=lon,
                    admin1=admin1,
                    display=", ".join(display_parts),
                )
            )

    geocode_cache.set(cache_key, results, ttl=CACHE_TTL_GEOCODE)
    return results


async def reverse_geocode(client: httpx.AsyncClient, lat: float, lon: float) -> GeocodeResult:
    """
    Turn GPS coordinates into a human-readable place name.
    Uses BigDataCloud's free, key-less reverse-geocode endpoint; if it fails we
    still return a valid result labelled with the coordinates, so the
    "My Location" flow never breaks.
    """
    lat_r = round(lat, COORD_ROUND_DECIMALS)
    lon_r = round(lon, COORD_ROUND_DECIMALS)
    cache_key = f"rev:{lat_r}:{lon_r}"
    cached = geocode_cache.get(cache_key)
    if cached is not None:
        return cached.model_copy(update={"lat": lat, "lon": lon})

    coord_label = f"{lat:.3f}, {lon:.3f}"
    fallback = GeocodeResult(
        name="Your location", country="", lat=lat, lon=lon, display=f"Your location ({coord_label})"
    )

    params = {"latitude": lat, "longitude": lon, "localityLanguage": "en"}
    try:
        resp = await client.get(REVERSE_GEOCODE_API_URL, params=params)
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Reverse geocoding error: %s", exc)
        return fallback

    if not isinstance(data, dict):
        return fallback
    name = sanitise_string(str(data.get("city") or data.get("locality") or ""), 200)
    admin1 = sanitise_string(str(data.get("principalSubdivision") or ""), 200) or None
    country = sanitise_string(str(data.get("countryName") or ""), 100)
    if not name:
        return fallback

    parts = (
        [name] + ([admin1] if admin1 and admin1 != name else []) + ([country] if country else [])
    )
    result = GeocodeResult(
        name=name, country=country, lat=lat, lon=lon, admin1=admin1, display=", ".join(parts)
    )
    geocode_cache.set(cache_key, result, ttl=CACHE_TTL_GEOCODE)
    return result
