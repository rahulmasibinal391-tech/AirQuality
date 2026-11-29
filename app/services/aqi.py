"""US EPA AQI categorisation shared by the live snapshot and the rule-based planner."""

from __future__ import annotations

from app.constants import (
    AQI_CATEGORIES,
    AQI_GOOD,
    AQI_MODERATE,
    AQI_SENSITIVE,
    AQI_UNHEALTHY,
    AQI_VERY_UNHEALTHY,
)

# Upper AQI bound (inclusive) → category key, in ascending order.
_AQI_BANDS: tuple[tuple[float, str], ...] = (
    (AQI_GOOD, "good"),
    (AQI_MODERATE, "moderate"),
    (AQI_SENSITIVE, "sensitive"),
    (AQI_UNHEALTHY, "unhealthy"),
    (AQI_VERY_UNHEALTHY, "very_unhealthy"),
)


def aqi_category_key(aqi: float) -> str:
    """Map a US AQI value to its EPA category key."""
    return next((key for upper, key in _AQI_BANDS if aqi <= upper), "hazardous")


def categorise_aqi(aqi: float | None) -> tuple[str, str, str]:
    """Return ``(category_key, label, icon)`` for a US AQI value ('unknown' if None)."""
    if aqi is None:
        return "unknown", "Unknown", "❓"
    key = aqi_category_key(aqi)
    cat = AQI_CATEGORIES.get(key, {})
    return key, cat.get("label", key), cat.get("icon", "")
