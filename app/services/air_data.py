"""
Air quality and weather data service.

Fetches the Open-Meteo Air Quality and Forecast APIs concurrently and assembles
an :class:`AirSnapshot` with a plain-language summary, health warning, 24-hour
forecast, best/worst windows and trend.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

import httpx

from app.constants import (
    AIR_QUALITY_API_URL,
    CACHE_TTL_AIR,
    CLIENT_REFRESH_SECONDS,
    FORECAST_API_URL,
    HEALTH_WARNING_AQI,
    HEALTH_WARNING_SENSITIVE_AQI,
)
from app.schemas import AirSnapshot
from app.services.aqi import aqi_category_key, categorise_aqi
from app.services.cache import air_cache, make_air_cache_key
from app.services.forecast import build_hourly_forecast, compute_trend, find_windows
from app.services.http_json import QueryValue, get_json

logger = logging.getLogger(__name__)


_SUMMARY_BY_CATEGORY: dict[str, str] = {
    "good": "Air quality is good today — a great day for outdoor activities.",
    "moderate": "Air quality is moderate. Generally fine, though unusually sensitive people may notice mild effects.",
    "sensitive": "Air quality is unhealthy for sensitive groups. People with asthma, heart conditions, or similar issues should limit prolonged outdoor exposure.",
    "unhealthy": "Air quality is unhealthy. Everyone should limit prolonged outdoor activity and keep windows closed during peak hours.",
    "very_unhealthy": "Air quality is very unhealthy. Stay indoors as much as possible, wear a well-fitted N95/FFP2 mask outdoors, and keep children and elderly indoors.",
    "hazardous": "Air quality is hazardous. Avoid going outdoors. Run air purifiers on max, seal gaps around windows and doors, and seek medical advice for any respiratory symptoms.",
}

CALM_WIND_KMH = 5.0
STRONG_WIND_KMH = 20.0


def _weather_note(temperature: float | None, wind_speed: float | None) -> str:
    notes: list[str] = []
    if temperature is not None:
        notes.append(f"Temperature is {temperature:.0f}°C")
    if wind_speed is not None and wind_speed < CALM_WIND_KMH:
        notes.append("winds are calm (pollutants may accumulate)")
    elif wind_speed is not None and wind_speed > STRONG_WIND_KMH:
        notes.append("strong winds may help disperse pollutants")
    return f"{'; '.join(notes)}." if notes else ""


def _build_plain_summary(snapshot: AirSnapshot) -> str:
    """Plain-language 'what this means today' summary built from live data."""
    if snapshot.aqi is None:
        return "Air quality data is currently unavailable."

    parts = [
        _SUMMARY_BY_CATEGORY[aqi_category_key(snapshot.aqi)],
        _weather_note(snapshot.temperature, snapshot.wind_speed),
        snapshot.trend_message,
    ]
    if snapshot.best_window is not None:
        parts.append(
            f"Cleanest time to be outside in the next 24 h: {snapshot.best_window.label}"
            f" (AQI about {snapshot.best_window.avg_aqi:.0f})."
        )
    return " ".join(p for p in parts if p)


def _build_health_warning(
    snapshot: AirSnapshot,
    has_sensitivity: bool,
) -> tuple[bool, str]:
    """Determine if a health warning should be shown and what message to display."""
    aqi = snapshot.aqi
    if aqi is None:
        return False, ""
    if aqi > HEALTH_WARNING_AQI:
        return (
            True,
            (
                f"⚠️ AQI {aqi:.0f} — HEALTH ALERT: Air quality is severely polluted. "
                "Wear a well-fitted N95 or FFP2 mask outdoors. Avoid all outdoor exercise. "
                "Keep windows closed during 6–10 AM and 6–9 PM peak pollution hours. "
                "Run air purifiers continuously. Consult a doctor if you experience "
                "coughing, wheezing, chest tightness, or difficulty breathing."
            ),
        )
    if has_sensitivity and aqi > HEALTH_WARNING_SENSITIVE_AQI:
        return (
            True,
            (
                f"⚠️ AQI {aqi:.0f} — CAUTION for sensitive groups: Air quality may affect "
                "people with asthma, heart conditions, or during pregnancy. "
                "Wear an N95/FFP2 mask for outdoor trips. Limit prolonged outdoor activity. "
                "Keep rescue inhalers or medication accessible. "
                "Consult your doctor if symptoms worsen."
            ),
        )
    return False, ""


def _with_warning(snapshot: AirSnapshot, has_sensitivity: bool) -> AirSnapshot:
    """Return a copy with the per-request health warning applied (never mutates cache)."""
    copy = snapshot.model_copy(deep=True)
    warn, warn_msg = _build_health_warning(copy, has_sensitivity)
    copy.health_warning = warn
    copy.health_warning_message = warn_msg
    return copy


async def fetch_air_snapshot(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    has_sensitivity: bool = False,
) -> AirSnapshot:
    """
    Fetch live air quality, hourly forecast and weather concurrently.
    Returns a cached snapshot if available (5 min TTL).
    """
    cache_key = make_air_cache_key(lat, lon)
    cached = air_cache.get(cache_key)
    if cached is not None:
        logger.debug("Air data cache hit for lat=%s lon=%s", lat, lon)
        return _with_warning(cached, has_sensitivity)

    air_params: dict[str, QueryValue] = {
        "latitude": lat,
        "longitude": lon,
        "current": "pm2_5,pm10,us_aqi,nitrogen_dioxide,ozone",
        "hourly": "us_aqi,pm2_5",
        "forecast_days": 2,
        "timezone": "auto",
    }
    wx_params: dict[str, QueryValue] = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,wind_speed_10m,relative_humidity_2m",
        "timezone": "auto",
    }

    air_data, wx_data = await asyncio.gather(
        get_json(client, AIR_QUALITY_API_URL, air_params, label="Air quality"),
        get_json(client, FORECAST_API_URL, wx_params, label="Weather"),
    )

    air_current = air_data.get("current") or {}
    wx_current = wx_data.get("current") or {}

    aqi_raw = air_current.get("us_aqi")
    aqi = float(aqi_raw) if aqi_raw is not None else None

    cat_key, cat_label, cat_icon = categorise_aqi(aqi)

    observed_at = air_current.get("time")
    hourly = build_hourly_forecast(air_data, observed_at)
    best, worst = find_windows(hourly)
    trend, trend_msg = compute_trend(aqi, hourly)

    snapshot = AirSnapshot(
        lat=lat,
        lon=lon,
        aqi=aqi,
        aqi_category=cat_key,
        aqi_label=cat_label,
        aqi_icon=cat_icon,
        pm25=air_current.get("pm2_5"),
        pm10=air_current.get("pm10"),
        nitrogen_dioxide=air_current.get("nitrogen_dioxide"),
        ozone=air_current.get("ozone"),
        temperature=wx_current.get("temperature_2m"),
        wind_speed=wx_current.get("wind_speed_10m"),
        humidity=wx_current.get("relative_humidity_2m"),
        is_fallback=not air_current,
        observed_at=observed_at,
        fetched_at=datetime.now(UTC).isoformat(timespec="seconds"),
        timezone=air_data.get("timezone"),
        trend=trend,
        trend_message=trend_msg,
        hourly_forecast=hourly,
        best_window=best,
        worst_window=worst,
        refresh_seconds=CLIENT_REFRESH_SECONDS,
    )
    snapshot.plain_summary = _build_plain_summary(snapshot)

    # Only cache successful fetches, so a transient outage doesn't stick for 5 minutes
    if air_current:
        air_cache.set(cache_key, snapshot, ttl=CACHE_TTL_AIR)
    return _with_warning(snapshot, has_sensitivity)
