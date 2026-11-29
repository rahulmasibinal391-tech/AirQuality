"""
Application configuration loaded from environment variables.
Never log or expose these values to clients.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.constants import (
    DEFAULT_AI_PROVIDER_ORDER,
    GEMINI_DEFAULT_MODEL,
    GROQ_DEFAULT_MODEL,
    RATE_LIMIT_AI,
    RATE_LIMIT_GENERAL,
)


class Settings(BaseSettings):
    """All configuration knobs for AirWise."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Gemini
    gemini_api_key: str = Field(default="", description="Google Gemini API key")
    gemini_model: str = Field(default=GEMINI_DEFAULT_MODEL, description="Gemini model name")

    # Groq (optional secondary provider)
    groq_api_key: str = Field(default="", description="Groq API key")
    groq_model: str = Field(default=GROQ_DEFAULT_MODEL, description="Groq model name")

    # Failover order for the AI providers that have keys, e.g. "gemini,groq"
    ai_provider_order: str = Field(
        default=DEFAULT_AI_PROVIDER_ORDER,
        description="Comma-separated provider priority (gemini, groq)",
    )

    @property
    def ai_enabled(self) -> bool:
        """True when at least one AI provider has an API key."""
        return bool(self.gemini_api_key or self.groq_api_key)

    # Server
    host: str = Field(default="0.0.0.0", description="Bind host")
    port: int = Field(default=8000, description="Bind port (overridden by $PORT)")
    debug: bool = Field(default=False, description="Enable debug mode")
    log_level: str = Field(default="info", description="Uvicorn log level")

    # CORS — comma-separated list of allowed origins; empty → same-origin only
    allowed_origins: str = Field(
        default="",
        description="Comma-separated allowed CORS origins; empty = same-origin only",
    )

    # Rate limiting
    rate_limit_general: str = Field(
        default=RATE_LIMIT_GENERAL,
        description="General rate limit (e.g. 30/minute)",
    )
    rate_limit_ai: str = Field(
        default=RATE_LIMIT_AI,
        description="AI endpoint rate limit (e.g. 10/minute)",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
