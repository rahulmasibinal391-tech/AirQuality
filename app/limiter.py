"""
Shared per-IP rate limiter (slowapi).

Limits are applied explicitly with ``@limiter.limit(...)`` on every API route.
(slowapi's global middleware cannot see routes registered through
``include_router`` in current FastAPI versions, so it would silently skip them.)
Lives in its own module so routers can import it without a circular import.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

_settings = get_settings()

limiter = Limiter(key_func=get_remote_address)

#: Per-IP limit for cheap read endpoints (health, geocoding, air data).
GENERAL_RATE_LIMIT: str = _settings.rate_limit_general

#: Tighter per-IP limit for the expensive GenAI endpoints.
AI_RATE_LIMIT: str = _settings.rate_limit_ai
