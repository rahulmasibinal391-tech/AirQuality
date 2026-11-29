"""
Chat endpoint.
POST /api/chat
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request

from app.limiter import AI_RATE_LIMIT, limiter
from app.schemas import ChatRequest, ChatResponse, ErrorResponse
from app.services.assistant import generate_chat_response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Follow-up chat about the air quality plan",
    responses={422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
@limiter.limit(AI_RATE_LIMIT)
async def chat(body: ChatRequest, request: Request) -> ChatResponse:
    """
    Answer a follow-up question about the user's air quality plan.
    Uses the live air data, forecast, profile and recent turns as context.
    Strictly on-topic: air quality, health protection, sustainability.
    """
    return await generate_chat_response(
        question=body.question,
        location=body.location,
        snapshot=body.air_snapshot,
        profile=body.profile,
        plan_summary=body.plan_summary,
        history=body.history,
    )
