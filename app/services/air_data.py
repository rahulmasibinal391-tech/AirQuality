"""
Air quality and weather data service.
Concurrently fetches Open-Meteo Air Quality + Forecast APIs.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

import httpx

from app.constants import (
    AIR_QUALITY_API_URL,
    AQI_CATEGORIES,
    AQI_GOOD,
    AQI_MODERATE,
    AQI_SENSITIVE,
    AQI_UNHEALTHY,
    AQI_VERY_UNHEALTHY,
    CACHE_TTL_AIR,
    CLIENT_REFRESH_SECONDS,
    DAYTIME_END_HOUR,
    DAYTIME_START_HOUR,
    FORECAST_API_URL,
    FORECAST_HOURS,
    HEALTH_WARNING_AQI,
    HEALTH_WARNING_SENSITIVE_AQI,
    OUTDOOR_WINDOW_HOURS,
    TREND_LOOKAHEAD_HOURS,
    TREND_THRESHOLD_AQI,
)
from app.schemas import AirSnapshot, HourlyPoint, TimeWindow
from app.services.cache import air_cache, make_air_cache_key

logger = logging.getLogger(__name__)


def categorise_aqi(aqi: float | None) -> tuple[str, str, str]:
    """
    Return (category_key, label, icon) for a US AQI value.
    Returns 'unknown' category if aqi is None.
    """
    if aqi is None:
        return "unknown", "Unknown", "❓"
    if aqi <= AQI_GOOD:
        key = "good"
    elif aqi <= AQI_MODERATE:
        key = "moderate"
    elif aqi <= AQI_SENSITIVE:
        key = "sensitive"
    elif aqi <= AQI_UNHEALTHY:
        key = "unhealthy"
    elif aqi <= AQI_VERY_UNHEALTHY:
        key = "very_unhealthy"
    else:
        key = "hazardous"
    cat = AQI_CATEGORIES.get(key, {})
    return key, cat.get("label", key), cat.get("icon", "")


def _build_plain_summary(snapshot: AirSnapshot) -> str:
    """Generate a plain-language 'what this means today' sentence."""
    aqi = snapshot.aqi
    label = snapshot.aqi_label or "Unknown"
    temp = snapshot.temperature
    wind = snapshot.wind_speed

    if aqi is None:
        return "Air quality data is currently unavailable."

    if aqi <= AQI_GOOD:
        base = f"Air quality is {label.lower()} today — a great day for outdoor activities."
    elif aqi <= AQI_MODERATE:
        base = f"Air quality is {label.lower()}. Generally fine, though unusually sensitive people may notice mild effects."
    elif aqi <= AQI_SENSITIVE:
        base = "Air quality is unhealthy for sensitive groups. People with asthma, heart conditions, or similar issues should limit prolonged outdoor exposure."
    elif aqi <= AQI_UNHEALTHY:
        base = f"Air quality is {label.lower()}. Everyone should limit prolonged outdoor activity and keep windows closed during peak hours."
    elif aqi <= AQI_VERY_UNHEALTHY:
        base = "Air quality is very unhealthy. Stay indoors as much as possible, wear a well-fitted N95/FFP2 mask outdoors, and keep children and elderly indoors."
    else:
        base = "Air quality is hazardous. Avoid going outdoors. Run air purifiers on max, seal gaps around windows and doors, and seek medical advice for any respiratory symptoms."

    extras = []
    if temp is not None:
        extras.append(f"Temperature is {temp:.0f}°C")
    if wind is not None:
        if wind < 5:
            extras.append("winds are calm (pollutants may accumulate)")
        elif wind > 20:
            extras.append("strong winds may help disperse pollutants")
    if extras:
        base += " " + "; ".join(extras) + "."
    if snapshot.trend_message:
        base += " " + snapshot.trend_message
    if snapshot.best_window is not None:
        base += (
            f" Cleanest time to be outside in the next 24 h: {snapshot.best_window.label}"
            f" (AQI about {snapshot.best_window.avg_aqi:.0f})."
        )
    return base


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


# ---------------------------------------------------------------------------
# Real-time forecast analysis (pure functions — unit tested)
# ---------------------------------------------------------------------------


def _hour_of(iso_time: str) -> int:
    """Extract the hour from an Open-Meteo local ISO timestamp ('2026-11-28T14:00')."""
    try:
        return datetime.fromisoformat(iso_time).hour
    except (TypeError, ValueError):
        return 0


def _fmt_hour(iso_time: str) -> str:
    """'2026-11-28T14:00' → '2 PM'."""
    try:
        dt = datetime.fromisoformat(iso_time)
    except (TypeError, ValueError):
        return iso_time
    h = dt.hour % 12 or 12
    return f"{h} {'AM' if dt.hour < 12 else 'PM'}"


def build_hourly_forecast(
    air_data: dict, current_time: str | None, hours: int = FORECAST_HOURS
) -> list[HourlyPoint]:
    """
    Slice the Open-Meteo hourly arrays into the next `hours` hours,
    starting at the current hour (matched on the API's local timestamps).
    """
    hourly = air_data.get("hourly") or {}
    times: list = hourly.get("time") or []
    aqis: list = hourly.get("us_aqi") or []
    pm25s: list = hourly.get("pm2_5") or []
    if not times:
        return []

    start_idx = 0
    if current_time:
        current_hour_prefix = current_time[:13]  # 'YYYY-MM-DDTHH'
        for i, t in enumerate(times):
            if t[:13] >= current_hour_prefix:
                start_idx = i
                break

    points: list[HourlyPoint] = []
    for i in range(start_idx, min(start_idx + hours, len(times))):
        aqi = aqis[i] if i < len(aqis) else None
        pm = pm25s[i] if i < len(pm25s) else None
        points.append(
            HourlyPoint(
                time=times[i],
                hour=_hour_of(times[i]),
                aqi=float(aqi) if aqi is not None else None,
                pm25=float(pm) if pm is not None else None,
            )
        )
    return points


def _window_avg(points: list[HourlyPoint]) -> float | None:
    vals = [p.aqi for p in points if p.aqi is not None]
    return sum(vals) / len(vals) if vals else None


def find_windows(
    points: list[HourlyPoint], size: int = OUTDOOR_WINDOW_HOURS
) -> tuple[TimeWindow | None, TimeWindow | None]:
    """
    Return (best, worst) `size`-hour windows within daytime hours, by mean AQI.
    Only windows fully inside DAYTIME_START_HOUR..DAYTIME_END_HOUR are considered,
    so we never recommend going for a walk at 3 AM.
    """
    best: TimeWindow | None = None
    worst: TimeWindow | None = None
    for i in range(0, len(points) - size + 1):
        chunk = points[i : i + size]
        if not all(DAYTIME_START_HOUR <= p.hour < DAYTIME_END_HOUR for p in chunk):
            continue
        avg = _window_avg(chunk)
        if avg is None:
            continue
        end_label = _fmt_hour(chunk[-1].time)
        # End label is the end of the last hour
        try:
            end_dt = datetime.fromisoformat(chunk[-1].time)
            end_h = (end_dt.hour + 1) % 24
            end_label = f"{end_h % 12 or 12} {'AM' if end_h < 12 else 'PM'}"
        except ValueError:
            pass
        window = TimeWindow(
            start=chunk[0].time,
            end=chunk[-1].time,
            label=f"{_fmt_hour(chunk[0].time)}–{end_label}",
            avg_aqi=round(avg, 1),
        )
        if best is None or avg < best.avg_aqi:
            best = window
        if worst is None or avg > worst.avg_aqi:
            worst = window
    return best, worst


def compute_trend(current_aqi: float | None, points: list[HourlyPoint]) -> tuple[str, str]:
    """Compare current AQI with the mean of the next few hours."""
    if current_aqi is None or not points:
        return "unknown", ""
    ahead = points[1 : 1 + TREND_LOOKAHEAD_HOURS]
    avg = _window_avg(ahead)
    if avg is None:
        return "unknown", ""
    delta = avg - current_aqi
    if delta <= -TREND_THRESHOLD_AQI:
        return (
            "improving",
            f"Improving — AQI expected to fall to about {avg:.0f} over the next {TREND_LOOKAHEAD_HOURS} hours.",
        )
    if delta >= TREND_THRESHOLD_AQI:
        return (
            "worsening",
            f"Worsening — AQI expected to rise to about {avg:.0f} over the next {TREND_LOOKAHEAD_HOURS} hours.",
        )
    return (
        "stable",
        f"Stable — AQI expected to stay around {avg:.0f} for the next {TREND_LOOKAHEAD_HOURS} hours.",
    )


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

    air_params = {
        "latitude": lat,
        "longitude": lon,
        "current": "pm2_5,pm10,us_aqi,nitrogen_dioxide,ozone",
        "hourly": "us_aqi,pm2_5",
        "forecast_days": 2,
        "timezone": "auto",
    }
    wx_params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,wind_speed_10m,relative_humidity_2m",
        "timezone": "auto",
    }

    async def _get(url: str, params: dict, label: str) -> dict:
        try:
            r = await client.get(url, params=params)
            r.raise_for_status()
            data = r.json()
            return data if isinstance(data, dict) else {}
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("%s API error: %s", label, exc)
            return {}

    air_data, wx_data = await asyncio.gather(
        _get(AIR_QUALITY_API_URL, air_params, "Air quality"),
        _get(FORECAST_API_URL, wx_params, "Weather"),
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
