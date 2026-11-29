"""
LLM provider adapters.

Each provider exposes the same tiny async interface (:class:`LLMProvider`), so
the assistant can fail over between Google Gemini and Groq without knowing
which SDK is underneath. SDK clients are created lazily and cached per API key.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from google import genai
from google.genai import types as genai_types
from groq import AsyncGroq

from app.config import Settings
from app.constants import LLM_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMRequest:
    """A provider-agnostic JSON-mode completion request."""

    system_instruction: str
    user_message: str
    temperature: float
    max_output_tokens: int


class LLMProvider(Protocol):
    """Interface implemented by every model backend."""

    @property
    def name(self) -> str:
        """Short identifier, e.g. ``"gemini"``."""
        ...

    @property
    def label(self) -> str:
        """Human-readable name shown in the UI (never contains the key)."""
        ...

    async def complete(self, request: LLMRequest) -> str:
        """Return the raw text (expected to be JSON) produced by the model."""
        ...


# ---------------------------------------------------------------------------
# Google Gemini
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _gemini_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


@dataclass(frozen=True)
class GeminiProvider:
    """Google Gemini via the official ``google-genai`` async client."""

    api_key: str
    model: str
    name: str = "gemini"

    @property
    def label(self) -> str:
        return f"Google Gemini ({self.model})"

    async def complete(self, request: LLMRequest) -> str:
        config_kwargs: dict[str, Any] = {
            "system_instruction": request.system_instruction,
            "temperature": request.temperature,
            "max_output_tokens": request.max_output_tokens,
            "response_mime_type": "application/json",
        }
        # Gemini 2.5 "thinking" adds latency and eats the output budget; plans don't need it.
        with contextlib.suppress(AttributeError, TypeError):
            config_kwargs["thinking_config"] = genai_types.ThinkingConfig(thinking_budget=0)

        response = await asyncio.wait_for(
            _gemini_client(self.api_key).aio.models.generate_content(
                model=self.model,
                contents=request.user_message,
                config=genai_types.GenerateContentConfig(**config_kwargs),
            ),
            timeout=LLM_TIMEOUT_SECONDS,
        )
        return str(response.text or "")


# ---------------------------------------------------------------------------
# Groq (OpenAI-compatible, Llama models)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _groq_client(api_key: str) -> AsyncGroq:
    return AsyncGroq(api_key=api_key)


@dataclass(frozen=True)
class GroqProvider:
    """Groq via its native async client, in JSON-object mode."""

    api_key: str
    model: str
    name: str = "groq"

    @property
    def label(self) -> str:
        return f"Groq ({self.model})"

    async def complete(self, request: LLMRequest) -> str:
        response = await asyncio.wait_for(
            _groq_client(self.api_key).chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": request.system_instruction},
                    {"role": "user", "content": request.user_message},
                ],
                temperature=request.temperature,
                max_tokens=request.max_output_tokens,
                response_format={"type": "json_object"},
            ),
            timeout=LLM_TIMEOUT_SECONDS,
        )
        return str(response.choices[0].message.content or "")


# ---------------------------------------------------------------------------
# Provider selection
# ---------------------------------------------------------------------------


def configured_providers(settings: Settings) -> list[LLMProvider]:
    """
    Return the providers that have an API key, in the configured priority order
    (``AI_PROVIDER_ORDER``, default ``gemini,groq``). Unknown names are ignored.
    """
    available: dict[str, LLMProvider] = {}
    if settings.gemini_api_key:
        available["gemini"] = GeminiProvider(settings.gemini_api_key, settings.gemini_model)
    if settings.groq_api_key:
        available["groq"] = GroqProvider(settings.groq_api_key, settings.groq_model)

    order = [name.strip().lower() for name in settings.ai_provider_order.split(",")]
    ordered = [available[name] for name in order if name in available]
    # Any configured provider missing from the order list still gets used, last.
    ordered += [p for name, p in available.items() if name not in order]
    return ordered
