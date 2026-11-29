"""
Geocoding service: city search (Open-Meteo) and reverse geocoding (BigDataCloud).
Both are key-less public APIs; results are cached for 24 hours.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.constants import GEOCODE_MAX_RESULTS, GEOCODING_API_URL, REVERSE_GEOCODE_API_URL
from app.schemas import GeocodeResult
from app.security import sanitise_string
from app.services.cache import (
    geocode_cache,
    make_geocode_cache_key,
    make_reverse_geocode_cache_key,
    reverse_geocode_cache,
)
from app.services.http_json import get_json

logger = logging.getLogger(__name__)


def _display_name(*parts: str | None) -> str:
    """Join non-empty, de-duplicated place-name parts: 'City, State, Country'."""
    seen: list[str] = []
    for part in parts:
        if part and part not in seen:
            seen.append(part)
    return ", ".join(seen)


def _parse_search_result(item: dict[str, Any]) -> GeocodeResult | None:
    name, country = item.get("name"), item.get("country")
    lat, lon = item.get("latitude"), item.get("longitude")
    if not (name and country) or lat is None or lon is None:
        return None
    admin1 = item.get("admin1")
    return GeocodeResult(
        name=name,
        country=country,
        lat=lat,
        lon=lon,
        admin1=admin1,
        display=_display_name(name, admin1, country),
    )


async def geocode_query(client: httpx.AsyncClient, query: str) -> list[GeocodeResult]:
    """Search for places matching ``query``; returns up to 5 results."""
    cache_key = make_geocode_cache_key(query)
    cached = geocode_cache.get(cache_key)
    if cached is not None:
        return cached

    data = await get_json(
        client,
        GEOCODING_API_URL,
        {"name": query, "count": GEOCODE_MAX_RESULTS, "language": "en", "format": "json"},
        label="Geocoding",
    )
    items = data.get("results") or []
    results = [r for r in (_parse_search_result(i) for i in items if isinstance(i, dict)) if r]
    if data:
        geocode_cache.set(cache_key, results)
    return results


async def reverse_geocode(client: httpx.AsyncClient, lat: float, lon: float) -> GeocodeResult:
    """
    Turn GPS coordinates into a human-readable place name.

    Never fails: if the lookup errors or finds no city, the result is labelled
    with the coordinates, so the "My Location" flow always works.
    """
    cache_key = make_reverse_geocode_cache_key(lat, lon)
    cached = reverse_geocode_cache.get(cache_key)
    if cached is not None:
        return cached.model_copy(update={"lat": lat, "lon": lon})

    data = await get_json(
        client,
        REVERSE_GEOCODE_API_URL,
        {"latitude": lat, "longitude": lon, "localityLanguage": "en"},
        label="Reverse geocoding",
    )
    name = sanitise_string(str(data.get("city") or data.get("locality") or ""), 200)
    if not name:
        return GeocodeResult(
            name="Your location",
            country="",
            lat=lat,
            lon=lon,
            display=f"Your location ({lat:.3f}, {lon:.3f})",
        )

    admin1 = sanitise_string(str(data.get("principalSubdivision") or ""), 200) or None
    country = sanitise_string(str(data.get("countryName") or ""), 100)
    result = GeocodeResult(
        name=name,
        country=country,
        lat=lat,
        lon=lon,
        admin1=admin1,
        display=_display_name(name, admin1, country),
    )
    reverse_geocode_cache.set(cache_key, result)
    return result
