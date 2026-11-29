"""
Unit tests: TTL cache behaviour.
"""

import time

from app.services.cache import (
    TTLCache,
    make_air_cache_key,
    make_geocode_cache_key,
    make_plan_cache_key,
)


class TestTTLCache:
    def test_set_and_get(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key", "value")
        assert cache.get("key") == "value"

    def test_miss_returns_none(self):
        cache = TTLCache()
        assert cache.get("nonexistent") is None

    def test_expired_returns_none(self):
        cache = TTLCache(default_ttl=1)
        cache.set("key", "data", ttl=0)
        # TTL 0 means immediately expired
        # We use monotonic, so sleep briefly
        time.sleep(0.05)
        assert cache.get("key") is None

    def test_ttl_not_expired(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key", 42)
        assert cache.get("key") == 42

    def test_delete(self):
        cache = TTLCache()
        cache.set("k", "v")
        cache.delete("k")
        assert cache.get("k") is None

    def test_clear(self):
        cache = TTLCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert cache.get("a") is None
        assert cache.get("b") is None

    def test_len(self):
        cache = TTLCache()
        cache.set("x", 1)
        cache.set("y", 2)
        assert len(cache) == 2

    def test_overwrite(self):
        cache = TTLCache()
        cache.set("k", "old")
        cache.set("k", "new")
        assert cache.get("k") == "new"

    def test_stores_none_value(self):
        cache = TTLCache()
        cache.set("k", None)
        # get returns None for missing too — but set was called
        # We verify it's stored (len would be 1)
        assert len(cache) == 1

    def test_per_entry_ttl(self):
        cache = TTLCache(default_ttl=60)
        cache.set("short", "x", ttl=0)
        cache.set("long", "y", ttl=60)
        time.sleep(0.05)
        assert cache.get("short") is None
        assert cache.get("long") == "y"


class TestCacheKeys:
    def test_air_cache_key_rounds_coordinates(self):
        key1 = make_air_cache_key(28.6123, 77.2456)
        key2 = make_air_cache_key(28.6141, 77.2498)
        assert key1 == key2  # Both round to 28.61, 77.25

    def test_air_cache_key_different_coords(self):
        key1 = make_air_cache_key(28.61, 77.25)
        key2 = make_air_cache_key(19.07, 72.87)
        assert key1 != key2

    def test_geocode_key_case_insensitive(self):
        k1 = make_geocode_cache_key("Delhi")
        k2 = make_geocode_cache_key("delhi")
        assert k1 == k2

    def test_geocode_key_different_queries(self):
        k1 = make_geocode_cache_key("Delhi")
        k2 = make_geocode_cache_key("Mumbai")
        assert k1 != k2

    def test_plan_cache_key_stable(self):
        profile = {"adults": 2, "children": 1, "budget": "medium"}
        k1 = make_plan_cache_key(28.61, 77.25, profile, "family")
        k2 = make_plan_cache_key(28.61, 77.25, profile, "family")
        assert k1 == k2

    def test_plan_cache_key_mode_matters(self):
        profile = {"adults": 2}
        k1 = make_plan_cache_key(28.61, 77.25, profile, "family")
        k2 = make_plan_cache_key(28.61, 77.25, profile, "community")
        assert k1 != k2

    def test_plan_cache_key_coordinates_rounded(self):
        profile = {"adults": 2}
        k1 = make_plan_cache_key(28.6123, 77.2456, profile, "family")
        k2 = make_plan_cache_key(28.6141, 77.2498, profile, "family")
        assert k1 == k2
