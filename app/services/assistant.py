"""
AirWise assistant: personalised plans and follow-up chat.

Builds prompts from live air data, asks each configured LLM provider in turn
(Gemini → Groq by default) and validates the answer. If every provider fails,
it falls back to the deterministic rule-based planner, so users always get
guidance built from real-time data.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TypeVar

from pydantic import ValidationError

from app.config import get_settings
from app.constants import (
    CHAT_MAX_OUTPUT_TOKENS,
    CHAT_TEMPERATURE,
    MAX_ANSWER_CHARS,
    PLAN_MAX_OUTPUT_TOKENS,
    PLAN_TEMPERATURE,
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
from app.services.llm_providers import LLMProvider, LLMRequest, configured_providers
from app.services.model_output import extract_json_object, sanitise_tree, strip_html
from app.services.prompts import build_chat_prompt, build_plan_prompt

logger = logging.getLogger(__name__)

RULES_ENGINE = "rules"

T = TypeVar("T")


class AIUnavailableError(RuntimeError):
    """Raised when no configured provider produced a usable answer."""


async def _first_valid(request: LLMRequest, parse: Callable[[str], T]) -> tuple[T, LLMProvider]:
    """
    Try each provider in priority order and return the first answer that
    ``parse`` accepts. ``parse`` raises ``ValueError``/``ValidationError`` to reject.
    """
    providers = configured_providers(get_settings())
    if not providers:
        raise AIUnavailableError("No AI provider configured")

    failures: list[str] = []
    for provider in providers:
        try:
            raw = await provider.complete(request)
            return parse(raw), provider
        except (ValueError, ValidationError) as exc:
            failures.append(f"{provider.name}: invalid output ({type(exc).__name__})")
        except Exception as exc:
            failures.append(f"{provider.name}: {type(exc).__name__}")
        logger.warning("AI provider failed — %s", failures[-1])
    raise AIUnavailableError("; ".join(failures))


def _parse_plan(mode: PlanMode) -> Callable[[str], AirPlan]:
    def parse(raw: str) -> AirPlan:
        data = extract_json_object(raw)
        if data is None:
            raise ValueError("Model returned non-JSON response")
        clean = sanitise_tree(data)
        if not isinstance(clean, dict):  # pragma: no cover - sanitise_tree preserves dicts
            raise ValueError("Model JSON is not an object")
        return AirPlan.model_validate(
            {
                **clean,
                "is_community_mode": mode == PlanMode.community,
                "is_fallback": False,
                "fallback_reason": None,
            }
        )

    return parse


def _parse_chat(raw: str) -> ChatResponse:
    data = extract_json_object(raw)
    if data is None or "answer" not in data:
        answer = strip_html(raw)
        if not answer:
            raise ValueError("Empty model response")
        return ChatResponse(answer=answer[:MAX_ANSWER_CHARS])
    return ChatResponse(
        answer=strip_html(str(data["answer"]))[:MAX_ANSWER_CHARS],
        is_off_topic=bool(data.get("is_off_topic", False)),
    )


async def generate_plan(
    location: LocationInfo,
    snapshot: AirSnapshot,
    profile: LifestyleProfile,
    mode: PlanMode,
) -> AirPlan:
    """Generate a personalised plan; never raises (falls back to rules)."""
    system_instruction, user_message = build_plan_prompt(location, snapshot, profile, mode)
    request = LLMRequest(system_instruction, user_message, PLAN_TEMPERATURE, PLAN_MAX_OUTPUT_TOKENS)
    try:
        plan, provider = await _first_valid(request, _parse_plan(mode))
    except AIUnavailableError as exc:
        fallback = build_fallback_plan(snapshot, profile, mode)
        fallback.generated_by = RULES_ENGINE
        if configured_providers(get_settings()):
            fallback.fallback_reason = (
                "AI service temporarily unavailable. Showing rule-based guidance "
                "built from live air data."
            )
            logger.warning("All AI providers failed for plan: %s", exc)
        return fallback

    plan.generated_by = provider.label
    return plan


async def generate_chat_response(
    question: str,
    location: LocationInfo,
    snapshot: AirSnapshot,
    profile: LifestyleProfile,
    plan_summary: str | None,
    history: list[ChatTurn] | None = None,
) -> ChatResponse:
    """Answer a follow-up question; never raises (falls back to rules)."""
    system_instruction, user_message = build_chat_prompt(
        question, location, snapshot, profile, plan_summary, history or []
    )
    request = LLMRequest(system_instruction, user_message, CHAT_TEMPERATURE, CHAT_MAX_OUTPUT_TOKENS)
    try:
        answer, provider = await _first_valid(request, _parse_chat)
    except AIUnavailableError:
        return ChatResponse(
            answer=build_fallback_answer(question, snapshot, profile),
            is_fallback=True,
            generated_by=RULES_ENGINE,
        )
    answer.generated_by = provider.label
    return answer
