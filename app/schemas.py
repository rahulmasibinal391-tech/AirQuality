"""
Pydantic v2 request/response models with strict validation.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class HealthSensitivity(str, Enum):
    asthma = "asthma"
    heart_condition = "heart_condition"
    pregnancy = "pregnancy"
    none = "none"


class CommuteMode(str, Enum):
    car = "car"
    two_wheeler = "two_wheeler"
    public_transport = "public_transport"
    walk_cycle = "walk_cycle"
    work_from_home = "work_from_home"


class HomeType(str, Enum):
    apartment = "apartment"
    house = "house"


class CookingFuel(str, Enum):
    lpg = "lpg"
    induction = "induction"
    wood_biomass = "wood_biomass"


class HeatingMethod(str, Enum):
    none = "none"
    electric = "electric"
    wood_coal = "wood_coal"


class BudgetLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class PlanMode(str, Enum):
    family = "family"
    community = "community"


class EffortLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class CostLevel(str, Enum):
    free = "free"
    low = "low"
    medium = "medium"
    high = "high"


class ConfidenceLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


# ---------------------------------------------------------------------------
# Shared sub-models
# ---------------------------------------------------------------------------


class LocationInfo(BaseModel):
    """Geocoded location details."""

    name: str = Field(..., min_length=1, max_length=200)
    country: str = Field(default="", max_length=100)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    admin1: str | None = Field(default=None, max_length=200)


class LifestyleProfile(BaseModel):
    """User household and lifestyle profile — not persisted."""

    adults: int = Field(..., ge=0, le=20)
    children: int = Field(..., ge=0, le=20)
    elderly: int = Field(..., ge=0, le=20)
    health_sensitivities: list[HealthSensitivity] = Field(..., min_length=1, max_length=5)
    commute_mode: CommuteMode
    home_type: HomeType
    has_air_purifier: bool
    cooking_fuel: CookingFuel
    heating_method: HeatingMethod
    budget_level: BudgetLevel

    @field_validator("health_sensitivities")
    @classmethod
    def deduplicate_sensitivities(cls, v: list[HealthSensitivity]) -> list[HealthSensitivity]:
        """Remove duplicates while preserving order."""
        return list(dict.fromkeys(v))


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class GeocodeRequest(BaseModel):
    q: str = Field(..., min_length=1, max_length=200)


class AirRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)


class PlanRequest(BaseModel):
    location: LocationInfo
    profile: LifestyleProfile
    mode: PlanMode = PlanMode.family


class ChatTurn(BaseModel):
    """A previous chat exchange, sent back by the client for context."""

    role: str = Field(..., pattern="^(user|assistant)$")
    text: str = Field(..., min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    location: LocationInfo
    profile: LifestyleProfile
    air_snapshot: AirSnapshot
    plan_summary: str | None = Field(default=None, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=6)


# ---------------------------------------------------------------------------
# Air snapshot models
# ---------------------------------------------------------------------------


class HourlyPoint(BaseModel):
    """One hour of forecast data."""

    time: str
    hour: int = Field(..., ge=0, le=23)
    aqi: float | None = None
    pm25: float | None = None


class TimeWindow(BaseModel):
    """A contiguous forecast window (e.g. best time to go outside)."""

    start: str
    end: str
    label: str
    avg_aqi: float


class AirSnapshot(BaseModel):
    """Live air quality + weather snapshot."""

    lat: float
    lon: float
    location_name: str = ""
    aqi: float | None = None
    aqi_category: str = ""
    aqi_label: str = ""
    aqi_icon: str = ""
    pm25: float | None = None
    pm10: float | None = None
    nitrogen_dioxide: float | None = None
    ozone: float | None = None
    temperature: float | None = None
    wind_speed: float | None = None
    humidity: float | None = None
    plain_summary: str = ""
    health_warning: bool = False
    health_warning_message: str = ""
    is_fallback: bool = False
    # ---- Real-time fields ----
    observed_at: str | None = None  # Local time of the measurement (from Open-Meteo)
    fetched_at: str | None = None  # UTC ISO time the server fetched the data
    timezone: str | None = None
    trend: str = "unknown"  # improving | worsening | stable | unknown
    trend_message: str = ""
    hourly_forecast: list[HourlyPoint] = Field(default_factory=list)
    best_window: TimeWindow | None = None
    worst_window: TimeWindow | None = None
    refresh_seconds: int = 300


# ---------------------------------------------------------------------------
# Plan models
# ---------------------------------------------------------------------------


class Suggestion(BaseModel):
    action: str = Field(..., max_length=500)
    impact: str = Field(..., max_length=500)
    impact_estimate: str = Field(..., max_length=300)
    effort: EffortLevel
    cost: CostLevel
    confidence: ConfidenceLevel


class DailyRoutines(BaseModel):
    morning: list[Suggestion]
    afternoon: list[Suggestion]
    evening: list[Suggestion]
    best_outdoor_time: str = Field(..., max_length=300)
    school_commute_advice: str = Field(..., max_length=500)


class IndoorHacks(BaseModel):
    ventilation_timing: Suggestion
    fixes: list[Suggestion]
    cooking_tips: list[Suggestion]
    purifier_guidance: Suggestion | None = None


class SustainableAlternatives(BaseModel):
    transport: list[Suggestion]
    cooking: list[Suggestion]
    heating: list[Suggestion]
    community_actions: list[Suggestion]


class PotentialImpact(BaseModel):
    exposure_reduction_estimate: str = Field(..., max_length=300)
    co2_pm_avoided_estimate: str = Field(..., max_length=300)
    top_actions: list[str] = Field(..., max_length=5)


class AirPlan(BaseModel):
    daily_routines: DailyRoutines
    indoor_hacks: IndoorHacks
    sustainable_alternatives: SustainableAlternatives
    potential_impact: PotentialImpact
    is_community_mode: bool = False
    is_fallback: bool = False
    fallback_reason: str | None = None
    generated_by: str = "rules"  # e.g. "Google Gemini (gemini-2.5-flash)" or "rules"


# ---------------------------------------------------------------------------
# Chat response model
# ---------------------------------------------------------------------------


class ChatResponse(BaseModel):
    answer: str = Field(..., max_length=2000)
    is_off_topic: bool = False
    is_fallback: bool = False
    generated_by: str = "rules"


class HealthResponse(BaseModel):
    """Service health. Exposes provider names only — never keys."""

    status: str
    service: str
    ai_enabled: bool
    ai_providers: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Generic error model
# ---------------------------------------------------------------------------


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None


# ---------------------------------------------------------------------------
# Geocode result
# ---------------------------------------------------------------------------


class GeocodeResult(BaseModel):
    name: str
    country: str
    lat: float
    lon: float
    admin1: str | None = None
    display: str = ""


ChatRequest.model_rebuild()
