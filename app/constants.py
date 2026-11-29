"""
App-wide constants — no magic numbers in business logic.
"""

from typing import Final

# ---------------------------------------------------------------------------
# AQI bands  (US AQI scale)
# ---------------------------------------------------------------------------

AQI_GOOD: Final[int] = 50
AQI_MODERATE: Final[int] = 100
AQI_SENSITIVE: Final[int] = 150
AQI_UNHEALTHY: Final[int] = 200
AQI_VERY_UNHEALTHY: Final[int] = 300
# > 300 → Hazardous

AQI_CATEGORIES = {
    "good": {"label": "Good", "icon": "✅", "color": "#22c55e", "text_class": "cat-good"},
    "moderate": {
        "label": "Moderate",
        "icon": "🟡",
        "color": "#eab308",
        "text_class": "cat-moderate",
    },
    "sensitive": {
        "label": "Unhealthy for Sensitive Groups",
        "icon": "🟠",
        "color": "#f97316",
        "text_class": "cat-sensitive",
    },
    "unhealthy": {
        "label": "Unhealthy",
        "icon": "🔴",
        "color": "#ef4444",
        "text_class": "cat-unhealthy",
    },
    "very_unhealthy": {
        "label": "Very Unhealthy",
        "icon": "🟣",
        "color": "#a855f7",
        "text_class": "cat-very-unhealthy",
    },
    "hazardous": {
        "label": "Hazardous",
        "icon": "⚫",
        "color": "#78350f",
        "text_class": "cat-hazardous",
    },
}

# ---------------------------------------------------------------------------
# Health-safety thresholds
# ---------------------------------------------------------------------------

HEALTH_WARNING_AQI: Final[int] = 200  # Always show warning
HEALTH_WARNING_SENSITIVE_AQI: Final[int] = 100  # Show warning for sensitive groups

# ---------------------------------------------------------------------------
# HTTP client timeouts (seconds)
# ---------------------------------------------------------------------------

HTTP_TIMEOUT: Final[float] = 10.0
HTTP_CONNECT_TIMEOUT: Final[float] = 5.0
HTTP_MAX_RETRIES: Final[int] = 2

# ---------------------------------------------------------------------------
# Cache TTLs (seconds)
# ---------------------------------------------------------------------------

CACHE_TTL_GEOCODE: Final[int] = 86_400  # 24 hours
CACHE_TTL_AIR: Final[int] = 300  # 5 minutes — keeps the dashboard near real-time
CACHE_TTL_PLAN: Final[int] = 600  # 10 minutes

# ---------------------------------------------------------------------------
# Coordinate rounding for cache keys
# ---------------------------------------------------------------------------

COORD_ROUND_DECIMALS: Final[int] = 2  # ~1 km granularity

# ---------------------------------------------------------------------------
# Generative AI (Gemini primary, Groq secondary)
# ---------------------------------------------------------------------------

GEMINI_DEFAULT_MODEL: Final[str] = "gemini-2.5-flash"
GROQ_DEFAULT_MODEL: Final[str] = "llama-3.3-70b-versatile"
DEFAULT_AI_PROVIDER_ORDER: Final[str] = "gemini,groq"

PLAN_TEMPERATURE: Final[float] = 0.3
PLAN_MAX_OUTPUT_TOKENS: Final[int] = 4096
CHAT_TEMPERATURE: Final[float] = 0.5
CHAT_MAX_OUTPUT_TOKENS: Final[int] = 1024
LLM_TIMEOUT_SECONDS: Final[float] = 25.0
MAX_ANSWER_CHARS: Final[int] = 2000

# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

RATE_LIMIT_GENERAL: Final[str] = "30/minute"
RATE_LIMIT_AI: Final[str] = "10/minute"
RATE_LIMIT_RETRY_AFTER_SECONDS: Final[int] = 60
MAX_REQUEST_BODY_BYTES: Final[int] = 64 * 1024  # 64 KB — chat payloads are a few KB

# ---------------------------------------------------------------------------
# Input size limits
# ---------------------------------------------------------------------------

MAX_QUERY_LEN: Final[int] = 200
MAX_QUESTION_LEN: Final[int] = 500
MAX_ADULTS: Final[int] = 20
MAX_CHILDREN: Final[int] = 20
MAX_ELDERLY: Final[int] = 20

# ---------------------------------------------------------------------------
# External API endpoints
# ---------------------------------------------------------------------------

GEOCODING_API_URL: Final[str] = "https://geocoding-api.open-meteo.com/v1/search"
AIR_QUALITY_API_URL: Final[str] = "https://air-quality-api.open-meteo.com/v1/air-quality"
FORECAST_API_URL: Final[str] = "https://api.open-meteo.com/v1/forecast"
REVERSE_GEOCODE_API_URL: Final[str] = "https://api.bigdatacloud.net/data/reverse-geocode-client"
GEOCODE_MAX_RESULTS: Final[int] = 5

# ---------------------------------------------------------------------------
# Real-time forecast analysis
# ---------------------------------------------------------------------------

FORECAST_HOURS: Final[int] = 24  # Hours of hourly forecast exposed to the UI
OUTDOOR_WINDOW_HOURS: Final[int] = 2  # Length of the recommended outdoor window
DAYTIME_START_HOUR: Final[int] = 6  # Only recommend outdoor windows 06:00–21:00
DAYTIME_END_HOUR: Final[int] = 21
TREND_LOOKAHEAD_HOURS: Final[int] = 3  # Hours ahead used to compute the trend
TREND_THRESHOLD_AQI: Final[float] = 10.0  # Change in AQI considered meaningful
CLIENT_REFRESH_SECONDS: Final[int] = 300  # Suggested auto-refresh interval for the UI

# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

MAX_CHAT_HISTORY: Final[int] = 6
