"""
In-memory TTL cache with thread-safe reads and automatic expiry.
Supports keyed lookups by string key.
"""

from __future__ import annotations

import hashlib
import time
from threading import Lock
from typing import Any


class TTLCache:
    """Simple in-memory TTL cache backed by a dict."""

    def __init__(self, default_ttl: int = 300) -> None:
        self._store: dict[str, tuple[Any, float]] = {}
        self._lock = Lock()
        self._default_ttl = default_ttl

    def get(self, key: str) -> Any | None:
        """Return cached value or None if missing/expired."""
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if time.monotonic() > expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """Store value with TTL (seconds)."""
        ttl = ttl if ttl is not None else self._default_ttl
        expires_at = time.monotonic() + ttl
        with self._lock:
            self._store[key] = (value, expires_at)

    def delete(self, key: str) -> None:
        """Remove a key from cache."""
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        """Clear all entries."""
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        return len(self._store)


def make_plan_cache_key(lat: float, lon: float, profile_dict: dict, mode: str) -> str:
    """
    Create a stable hash key for the plan cache.
    Rounds coordinates to 2 decimal places (~1 km granularity).
    """
    lat_r = round(lat, 2)
    lon_r = round(lon, 2)
    # Sort dict for stability
    profile_str = str(sorted(profile_dict.items()))
    raw = f"{lat_r}:{lon_r}:{profile_str}:{mode}"
    return hashlib.sha256(raw.encode()).hexdigest()


def make_air_cache_key(lat: float, lon: float) -> str:
    """Round coordinates and return cache key."""
    from app.constants import COORD_ROUND_DECIMALS

    lat_r = round(lat, COORD_ROUND_DECIMALS)
    lon_r = round(lon, COORD_ROUND_DECIMALS)
    return f"air:{lat_r}:{lon_r}"


def make_geocode_cache_key(query: str) -> str:
    """Lowercase and hash geocode query."""
    return f"geo:{hashlib.sha256(query.lower().encode()).hexdigest()}"


# ---------------------------------------------------------------------------
# Global singleton caches
# ---------------------------------------------------------------------------

geocode_cache = TTLCache(default_ttl=86_400)
air_cache = TTLCache(default_ttl=900)
plan_cache = TTLCache(default_ttl=600)
