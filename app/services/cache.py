"""
In-memory TTL caches with thread-safe access and automatic expiry.

Caches are per-process: on serverless platforms each instance keeps its own
copy, which is fine because every cached value can be re-fetched cheaply.
"""

from __future__ import annotations

import hashlib
import json
import time
from threading import Lock
from typing import Any, Generic, TypeVar

from app.constants import (
    CACHE_TTL_AIR,
    CACHE_TTL_GEOCODE,
    CACHE_TTL_PLAN,
    COORD_ROUND_DECIMALS,
)
from app.schemas import AirPlan, AirSnapshot, GeocodeResult

T = TypeVar("T")


class TTLCache(Generic[T]):
    """Simple typed in-memory TTL cache backed by a dict."""

    def __init__(self, default_ttl: int = 300) -> None:
        self._store: dict[str, tuple[T, float]] = {}
        self._lock = Lock()
        self._default_ttl = default_ttl

    def get(self, key: str) -> T | None:
        """Return the cached value, or ``None`` if missing or expired."""
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if time.monotonic() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: T, ttl: int | None = None) -> None:
        """Store ``value`` for ``ttl`` seconds (defaults to the cache's TTL)."""
        expires_at = time.monotonic() + (ttl if ttl is not None else self._default_ttl)
        with self._lock:
            self._store[key] = (value, expires_at)

    def delete(self, key: str) -> None:
        """Remove a key from the cache if present."""
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        """Remove all entries."""
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)


def _round_coords(lat: float, lon: float) -> tuple[float, float]:
    return round(lat, COORD_ROUND_DECIMALS), round(lon, COORD_ROUND_DECIMALS)


def make_plan_cache_key(lat: float, lon: float, profile_dict: dict[str, Any], mode: str) -> str:
    """Stable SHA-256 key for a plan (coordinates rounded to ~1 km)."""
    lat_r, lon_r = _round_coords(lat, lon)
    profile_str = json.dumps(profile_dict, sort_keys=True, default=str)
    raw = f"{lat_r}:{lon_r}:{profile_str}:{mode}"
    return hashlib.sha256(raw.encode()).hexdigest()


def make_air_cache_key(lat: float, lon: float) -> str:
    """Cache key for an air snapshot (coordinates rounded to ~1 km)."""
    lat_r, lon_r = _round_coords(lat, lon)
    return f"air:{lat_r}:{lon_r}"


def make_reverse_geocode_cache_key(lat: float, lon: float) -> str:
    """Cache key for a reverse-geocoding lookup."""
    lat_r, lon_r = _round_coords(lat, lon)
    return f"rev:{lat_r}:{lon_r}"


def make_geocode_cache_key(query: str) -> str:
    """Case-insensitive hashed key for a geocoding query."""
    return f"geo:{hashlib.sha256(query.lower().encode()).hexdigest()}"


# ---------------------------------------------------------------------------
# Process-wide caches
# ---------------------------------------------------------------------------

geocode_cache: TTLCache[list[GeocodeResult]] = TTLCache(default_ttl=CACHE_TTL_GEOCODE)
reverse_geocode_cache: TTLCache[GeocodeResult] = TTLCache(default_ttl=CACHE_TTL_GEOCODE)
air_cache: TTLCache[AirSnapshot] = TTLCache(default_ttl=CACHE_TTL_AIR)
plan_cache: TTLCache[AirPlan] = TTLCache(default_ttl=CACHE_TTL_PLAN)
