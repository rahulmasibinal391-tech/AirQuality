"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from app.limiter import limiter
from app.services.cache import air_cache, geocode_cache, plan_cache, reverse_geocode_cache

_ALL_CACHES = (air_cache, geocode_cache, reverse_geocode_cache, plan_cache)


@pytest.fixture(autouse=True)
def _isolate_state() -> Iterator[None]:
    """Give every test empty caches and a fresh rate-limit budget."""
    for cache in _ALL_CACHES:
        cache.clear()
    limiter.reset()
    yield
    for cache in _ALL_CACHES:
        cache.clear()
