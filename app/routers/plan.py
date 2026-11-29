"""
Plan generation endpoint.
POST /api/plan
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request

from app.constants import CACHE_TTL_PLAN
from app.limiter import AI_RATE_LIMIT, limiter
from app.schemas import AirPlan, ErrorResponse, PlanRequest
from app.services.air_data import fetch_air_snapshot
from app.services.assistant import generate_plan
from app.services.cache import make_plan_cache_key, plan_cache

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["plan"])


@router.post(
    "/plan",
    response_model=AirPlan,
    summary="Generate personalised air quality plan",
    responses={422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
@limiter.limit(AI_RATE_LIMIT)
async def create_plan(body: PlanRequest, request: Request) -> AirPlan:
    """
    Generate a personalised plan for the given location, lifestyle profile and mode.
    Always based on the *current* air snapshot: the cache key includes the live AQI
    category and observation hour, so the plan regenerates when conditions change.
    """
    client = request.app.state.http_client

    has_sensitivity = any(s.value != "none" for s in body.profile.health_sensitivities)
    snapshot = await fetch_air_snapshot(
        client, body.location.lat, body.location.lon, has_sensitivity
    )

    cache_key = make_plan_cache_key(
        body.location.lat,
        body.location.lon,
        body.profile.model_dump(mode="json"),
        f"{body.mode.value}:{snapshot.aqi_category}:{(snapshot.observed_at or '')[:13]}",
    )
    cached = plan_cache.get(cache_key)
    if cached is not None:
        logger.debug("Plan cache hit")
        return cached

    plan = await generate_plan(body.location, snapshot, body.profile, body.mode)
    plan_cache.set(cache_key, plan, ttl=CACHE_TTL_PLAN)
    return plan
