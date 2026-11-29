"""
AI service: Groq (primary) / Gemini (secondary) with validation and fallback.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from functools import lru_cache
from typing import Any

from app.config import get_settings
from app.constants import (
    GROQ_MAX_OUTPUT_TOKENS,
    GROQ_TEMPERATURE,
    GROQ_TIMEOUT_SECONDS,
    GEMINI_MAX_OUTPUT_TOKENS,
    GEMINI_TEMPERATURE,
    GEMINI_TIMEOUT_SECONDS,
)
from app.schemas import (
    AirPlan,
    AirSnapshot,
    ChatResponse,
    ChatTurn,
    LifestyleProfile,
    LocationInfo,
    PlanMode,
)
from app.services.fallback_planner import build_fallback_answer, build_fallback_plan
from app.services.prompts import build_chat_prompt, build_plan_prompt

logger = logging.getLogger(__name__)

_STRIP_HTML_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    """Remove any HTML tags from a string."""
    return _STRIP_HTML_RE.sub("", text).strip()


def _sanitise_dict(obj: Any) -> Any:
    """Recursively strip HTML from all string values in a dict/list structure."""
    if isinstance(obj, str):
        return _strip_html(obj)
    if isinstance(obj, list):
        return [_sanitise_dict(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _sanitise_dict(v) for k, v in obj.items()}
    return obj


def _extract_json(text: str) -> dict | None:
    """
    Extract the first JSON object from a model response.
    Handles cases where the model wraps JSON in markdown code fences.
    """
    # Remove markdown fences
    text = re.sub(r"```(?:json)?\s*", "", text)
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find a JSON object via regex
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return None


# ---------------------------------------------------------------------------
# Groq client (OpenAI-compatible)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _get_groq_client(api_key: str) -> Any:
    """Create (once per key) and reuse the Groq client."""
    from groq import Groq
    return Groq(api_key=api_key)


async def _call_groq(
    system_instruction: str,
    user_message: str,
    *,
    temperature: float,
    max_output_tokens: int,
) -> str:
    """
    Call Groq asynchronously with a hard timeout.
    Uses the synchronous client in a thread to avoid blocking the event loop.
    """
    settings = get_settings()
    client = _get_groq_client(settings.groq_api_key)

    def _sync_call() -> str:
        response = client.chat.completions.create(
            model=settings.groq_model,
            messages=[
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_message},
            ],
            temperature=temperature,
            max_tokens=max_output_tokens,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or ""

    return await asyncio.wait_for(
        asyncio.get_event_loop().run_in_executor(None, _sync_call),
        timeout=GROQ_TIMEOUT_SECONDS,
    )


# ---------------------------------------------------------------------------
# Gemini client (kept as optional secondary)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _get_genai_client(api_key: str) -> Any:
    """Create (once per key) and reuse the Gemini client."""
    from google import genai
    return genai.Client(api_key=api_key)


async def _call_gemini(
    system_instruction: str,
    user_message: str,
    *,
    temperature: float,
    max_output_tokens: int,
) -> str:
    """Call Gemini asynchronously in JSON mode with a hard timeout."""
    import contextlib
    from google.genai import types as genai_types

    settings = get_settings()
    client = _get_genai_client(settings.gemini_api_key)

    config_kwargs: dict[str, Any] = {
        "system_instruction": system_instruction,
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
        "response_mime_type": "application/json",
    }
    with contextlib.suppress(AttributeError, TypeError):
        config_kwargs["thinking_config"] = genai_types.ThinkingConfig(thinking_budget=0)

    response = await asyncio.wait_for(
        client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=user_message,
            config=genai_types.GenerateContentConfig(**config_kwargs),
        ),
        timeout=GEMINI_TIMEOUT_SECONDS,
    )
    return response.text or ""


# ---------------------------------------------------------------------------
# Unified caller — picks Groq first, then Gemini, then fallback
# ---------------------------------------------------------------------------

async def _call_ai(
    system_instruction: str,
    user_message: str,
    *,
    temperature: float,
    max_output_tokens: int,
) -> str:
    """Call whichever AI backend is configured. Groq takes priority."""
    settings = get_settings()

    if settings.groq_api_key:
        return await _call_groq(
            system_instruction,
            user_message,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

    if settings.gemini_api_key:
        return await _call_gemini(
            system_instruction,
            user_message,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

    raise RuntimeError("No AI API key configured")


def _has_ai_key() -> bool:
    """Return True if any AI API key is set."""
    settings = get_settings()
    return bool(settings.groq_api_key or settings.gemini_api_key)


def _ai_label() -> str:
    """Human-readable label of the active AI backend."""
    settings = get_settings()
    if settings.groq_api_key:
        return f"Groq ({settings.groq_model})"
    if settings.gemini_api_key:
        return f"Gemini ({settings.gemini_model})"
    return "none"


# ---------------------------------------------------------------------------
# Public API — unchanged signatures
# ---------------------------------------------------------------------------

async def generate_plan(
    location: LocationInfo,
    snapshot: AirSnapshot,
    profile: LifestyleProfile,
    mode: PlanMode,
) -> AirPlan:
    """
    Generate a personalised air quality plan via AI.
    Falls back to the rule-based plan on any failure.
    """
    if not _has_ai_key():
        logger.info("No AI API key configured; using fallback planner")
        return build_fallback_plan(snapshot, profile, mode)

    system_instruction, user_message = build_plan_prompt(location, snapshot, profile, mode)

    try:
        raw_text = await _call_ai(
            system_instruction,
            user_message,
            temperature=GROQ_TEMPERATURE,
            max_output_tokens=GROQ_MAX_OUTPUT_TOKENS,
        )
        parsed = _extract_json(raw_text)
        if parsed is None:
            raise ValueError("Model returned non-JSON response")

        sanitised = _sanitise_dict(parsed)
        return AirPlan.model_validate(
            {
                **sanitised,
                "is_community_mode": (mode == PlanMode.community),
                "is_fallback": False,
                "fallback_reason": None,
            }
        )

    except Exception as exc:  # noqa: BLE001 — any model failure must degrade gracefully
        logger.warning("%s plan generation failed: %s — using fallback", _ai_label(), type(exc).__name__)
        fallback = build_fallback_plan(snapshot, profile, mode)
        fallback.fallback_reason = (
            "AI service temporarily unavailable. Showing rule-based guidance "
            f"built from live air data. ({type(exc).__name__})"
        )
        return fallback


async def generate_chat_response(
    question: str,
    location: LocationInfo,
    snapshot: AirSnapshot,
    profile: LifestyleProfile,
    plan_summary: str | None,
    history: list[ChatTurn] | None = None,
) -> ChatResponse:
    """
    Generate a follow-up chat answer via AI.
    Falls back to a data-driven rule-based answer on any failure.
    """
    if not _has_ai_key():
        return ChatResponse(
            answer=build_fallback_answer(question, snapshot, profile), is_fallback=True
        )

    system_instruction, user_message = build_chat_prompt(
        question, location, snapshot, profile, plan_summary, history or []
    )

    try:
        raw_text = await _call_ai(
            system_instruction, user_message, temperature=0.5, max_output_tokens=1024
        )
        parsed = _extract_json(raw_text)
        if parsed and isinstance(parsed, dict) and "answer" in parsed:
            answer = _strip_html(str(parsed.get("answer", "")))[:2000]
            is_off_topic = bool(parsed.get("is_off_topic", False))
            return ChatResponse(answer=answer, is_off_topic=is_off_topic)
        return ChatResponse(answer=_strip_html(raw_text)[:2000])

    except Exception as exc:  # noqa: BLE001
        logger.warning("%s chat failed: %s", _ai_label(), type(exc).__name__)
        return ChatResponse(
            answer=build_fallback_answer(question, snapshot, profile), is_fallback=True
        )
