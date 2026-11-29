"""
Shared rate limiter instance (slowapi).
Lives in its own module so routers can decorate endpoints without a circular
import on app.main.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

_settings = get_settings()

limiter = Limiter(key_func=get_remote_address, default_limits=[_settings.rate_limit_general])

#: Tighter per-IP limit for the (expensive) GenAI endpoints.
AI_RATE_LIMIT: str = _settings.rate_limit_ai
