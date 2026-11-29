"""
Pure functions that turn Open-Meteo hourly data into actionable guidance:
the next-24-hour series, the best/worst daytime windows and the short-term trend.
No I/O — everything here is deterministic and unit tested.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from enum import Enum
from typing import Any

from app.constants import (
    DAYTIME_END_HOUR,
    DAYTIME_START_HOUR,
    FORECAST_HOURS,
    OUTDOOR_WINDOW_HOURS,
    TREND_LOOKAHEAD_HOURS,
    TREND_THRESHOLD_AQI,
)
from app.schemas import HourlyPoint, TimeWindow

_HOUR_PREFIX_LEN = 13  # 'YYYY-MM-DDTHH'


class Trend(str, Enum):
    """Direction of air quality over the next few hours."""

    improving = "improving"
    worsening = "worsening"
    stable = "stable"
    unknown = "unknown"


def format_hour(hour: int) -> str:
    """Format a 0–23 hour as a 12-hour label: 0 → '12 AM', 14 → '2 PM'."""
    hour %= 24
    return f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"


def _parse_hour(iso_time: str) -> int | None:
    try:
        return datetime.fromisoformat(iso_time).hour
    except (TypeError, ValueError):
        return None


def _float_at(values: Sequence[object], index: int) -> float | None:
    """Numeric value at ``index`` as float, or ``None`` if missing/non-numeric."""
    value = values[index] if index < len(values) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def build_hourly_forecast(
    air_data: dict[str, Any], current_time: str | None, hours: int = FORECAST_HOURS
) -> list[HourlyPoint]:
    """
    Slice the Open-Meteo hourly arrays into the next ``hours`` hours, starting at
    the current hour (matched on the API's local timestamps).
    """
    hourly = air_data.get("hourly") or {}
    times: list[str] = hourly.get("time") or []
    aqis: list[object] = hourly.get("us_aqi") or []
    pm25s: list[object] = hourly.get("pm2_5") or []

    start = 0
    if current_time:
        prefix = current_time[:_HOUR_PREFIX_LEN]
        start = next((i for i, t in enumerate(times) if t[:_HOUR_PREFIX_LEN] >= prefix), 0)

    return [
        HourlyPoint(
            time=times[i],
            hour=_parse_hour(times[i]) or 0,
            aqi=_float_at(aqis, i),
            pm25=_float_at(pm25s, i),
        )
        for i in range(start, min(start + hours, len(times)))
    ]


def mean_aqi(points: Sequence[HourlyPoint]) -> float | None:
    """Mean AQI of the points that have a value, or ``None`` if none do."""
    values = [p.aqi for p in points if p.aqi is not None]
    return sum(values) / len(values) if values else None


def _is_daytime(point: HourlyPoint) -> bool:
    return DAYTIME_START_HOUR <= point.hour < DAYTIME_END_HOUR


def _make_window(chunk: Sequence[HourlyPoint], avg: float) -> TimeWindow:
    first, last = chunk[0], chunk[-1]
    return TimeWindow(
        start=first.time,
        end=last.time,
        label=f"{format_hour(first.hour)}–{format_hour(last.hour + 1)}",
        avg_aqi=round(avg, 1),
    )


def find_windows(
    points: Sequence[HourlyPoint], size: int = OUTDOOR_WINDOW_HOURS
) -> tuple[TimeWindow | None, TimeWindow | None]:
    """
    Return the (best, worst) ``size``-hour daytime windows by mean AQI.

    Only windows fully inside DAYTIME_START_HOUR..DAYTIME_END_HOUR count, so we
    never recommend going for a walk at 3 AM.
    """
    best: TimeWindow | None = None
    worst: TimeWindow | None = None
    for i in range(len(points) - size + 1):
        chunk = points[i : i + size]
        avg = mean_aqi(chunk)
        if avg is None or not all(_is_daytime(p) for p in chunk):
            continue
        if best is None or avg < best.avg_aqi:
            best = _make_window(chunk, avg)
        if worst is None or avg > worst.avg_aqi:
            worst = _make_window(chunk, avg)
    return best, worst


def compute_trend(current_aqi: float | None, points: Sequence[HourlyPoint]) -> tuple[str, str]:
    """Compare the current AQI with the mean of the next few hours."""
    upcoming = mean_aqi(points[1 : 1 + TREND_LOOKAHEAD_HOURS]) if points else None
    if current_aqi is None or upcoming is None:
        return Trend.unknown.value, ""

    horizon = f"the next {TREND_LOOKAHEAD_HOURS} hours"
    delta = upcoming - current_aqi
    if delta <= -TREND_THRESHOLD_AQI:
        return Trend.improving.value, (
            f"Improving — AQI expected to fall to about {upcoming:.0f} over {horizon}."
        )
    if delta >= TREND_THRESHOLD_AQI:
        return Trend.worsening.value, (
            f"Worsening — AQI expected to rise to about {upcoming:.0f} over {horizon}."
        )
    return Trend.stable.value, f"Stable — AQI expected to stay around {upcoming:.0f} for {horizon}."
