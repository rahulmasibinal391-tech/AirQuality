"""
Tests for the AI layer: provider selection, Gemini → Groq failover, output
validation and the rule-based fallback. All SDK calls are mocked.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.config import Settings
from app.schemas import (
    AirSnapshot,
    HealthSensitivity,
    LifestyleProfile,
    LocationInfo,
    PlanMode,
)
from app.services import assistant, llm_providers
from app.services.fallback_planner import build_fallback_plan
from app.services.llm_providers import (
    GeminiProvider,
    GroqProvider,
    LLMRequest,
    configured_providers,
)

LOCATION = LocationInfo(name="Hubli", country="India", lat=15.36, lon=75.12)
SNAPSHOT = AirSnapshot(lat=15.36, lon=75.12, aqi=120, aqi_category="sensitive")
PROFILE = LifestyleProfile(
    adults=2,
    children=1,
    elderly=0,
    health_sensitivities=[HealthSensitivity.asthma],
    commute_mode="two_wheeler",
    home_type="apartment",
    has_air_purifier=False,
    cooking_fuel="lpg",
    heating_method="none",
    budget_level="medium",
)
REQUEST = LLMRequest("system", "user", 0.3, 100)


def _valid_plan_json() -> str:
    plan = build_fallback_plan(SNAPSHOT, PROFILE, PlanMode.family)
    return json.dumps(
        plan.model_dump(
            mode="json",
            exclude={"is_fallback", "fallback_reason", "is_community_mode", "generated_by"},
        )
    )


class FakeProvider:
    """In-memory provider used to exercise the failover logic."""

    def __init__(self, name: str, *, reply: str | None = None, error: Exception | None = None):
        self.name = name
        self.label = f"Fake {name}"
        self._reply = reply
        self._error = error
        self.calls = 0

    async def complete(self, request: LLMRequest) -> str:
        self.calls += 1
        if self._error is not None:
            raise self._error
        return self._reply or ""


def _use(*providers: FakeProvider):
    return patch.object(assistant, "configured_providers", return_value=list(providers))


# ---------------------------------------------------------------------------
# Provider selection
# ---------------------------------------------------------------------------


class TestConfiguredProviders:
    def test_none_without_keys(self):
        assert configured_providers(Settings(gemini_api_key="", groq_api_key="")) == []

    def test_default_order_is_gemini_then_groq(self):
        names = [
            p.name for p in configured_providers(Settings(gemini_api_key="g", groq_api_key="q"))
        ]
        assert names == ["gemini", "groq"]

    def test_custom_order(self):
        s = Settings(gemini_api_key="g", groq_api_key="q", ai_provider_order="groq, gemini")
        assert [p.name for p in configured_providers(s)] == ["groq", "gemini"]

    def test_provider_missing_from_order_is_appended(self):
        s = Settings(gemini_api_key="g", groq_api_key="q", ai_provider_order="groq")
        assert [p.name for p in configured_providers(s)] == ["groq", "gemini"]

    def test_unknown_names_ignored(self):
        s = Settings(gemini_api_key="", groq_api_key="q", ai_provider_order="openai,groq")
        assert [p.name for p in configured_providers(s)] == ["groq"]

    def test_ai_enabled_flag(self):
        assert Settings(gemini_api_key="", groq_api_key="q").ai_enabled is True
        assert Settings(gemini_api_key="", groq_api_key="").ai_enabled is False

    def test_labels_never_contain_key(self):
        for p in configured_providers(Settings(gemini_api_key="SECRET1", groq_api_key="SECRET2")):
            assert "SECRET" not in p.label


# ---------------------------------------------------------------------------
# Provider adapters (SDKs mocked)
# ---------------------------------------------------------------------------


class TestAdapters:
    async def test_gemini_adapter_uses_json_mode(self):
        fake_client = MagicMock()
        fake_client.aio.models.generate_content = AsyncMock(
            return_value=SimpleNamespace(text='{"a":1}')
        )
        with patch.object(llm_providers, "_gemini_client", return_value=fake_client):
            out = await GeminiProvider("k", "gemini-2.5-flash").complete(REQUEST)
        assert out == '{"a":1}'
        config = fake_client.aio.models.generate_content.call_args.kwargs["config"]
        assert config.response_mime_type == "application/json"

    async def test_groq_adapter_uses_json_mode(self):
        message = SimpleNamespace(content='{"b":2}')
        fake_client = MagicMock()
        fake_client.chat.completions.create = AsyncMock(
            return_value=SimpleNamespace(choices=[SimpleNamespace(message=message)])
        )
        with patch.object(llm_providers, "_groq_client", return_value=fake_client):
            out = await GroqProvider("k", "llama").complete(REQUEST)
        assert out == '{"b":2}'
        kwargs = fake_client.chat.completions.create.call_args.kwargs
        assert kwargs["response_format"] == {"type": "json_object"}
        assert kwargs["messages"][0]["role"] == "system"

    async def test_groq_adapter_handles_empty_content(self):
        message = SimpleNamespace(content=None)
        fake_client = MagicMock()
        fake_client.chat.completions.create = AsyncMock(
            return_value=SimpleNamespace(choices=[SimpleNamespace(message=message)])
        )
        with patch.object(llm_providers, "_groq_client", return_value=fake_client):
            assert await GroqProvider("k", "llama").complete(REQUEST) == ""

    def test_real_sdk_clients_construct(self):
        llm_providers._gemini_client.cache_clear()
        llm_providers._groq_client.cache_clear()
        assert llm_providers._gemini_client("test-key") is llm_providers._gemini_client("test-key")
        assert llm_providers._groq_client("test-key") is not None


# ---------------------------------------------------------------------------
# Plan generation + failover
# ---------------------------------------------------------------------------


class TestPlanFailover:
    async def test_first_provider_success(self):
        gemini, groq = FakeProvider("gemini", reply=_valid_plan_json()), FakeProvider("groq")
        with _use(gemini, groq):
            plan = await assistant.generate_plan(LOCATION, SNAPSHOT, PROFILE, PlanMode.family)
        assert plan.is_fallback is False
        assert plan.generated_by == "Fake gemini"
        assert groq.calls == 0

    async def test_fails_over_to_second_provider(self):
        gemini = FakeProvider("gemini", error=TimeoutError())
        groq = FakeProvider("groq", reply=_valid_plan_json())
        with _use(gemini, groq):
            plan = await assistant.generate_plan(LOCATION, SNAPSHOT, PROFILE, PlanMode.community)
        assert plan.generated_by == "Fake groq"
        assert plan.is_community_mode is True
        assert gemini.calls == groq.calls == 1

    async def test_invalid_json_fails_over(self):
        bad = FakeProvider("gemini", reply="sorry, no JSON here")
        good = FakeProvider("groq", reply=_valid_plan_json())
        with _use(bad, good):
            plan = await assistant.generate_plan(LOCATION, SNAPSHOT, PROFILE, PlanMode.family)
        assert plan.generated_by == "Fake groq"

    async def test_schema_violation_fails_over(self):
        bad = FakeProvider("gemini", reply='{"daily_routines": "not an object"}')
        with _use(bad):
            plan = await assistant.generate_plan(LOCATION, SNAPSHOT, PROFILE, PlanMode.family)
        assert plan.is_fallback is True

    async def test_all_fail_returns_rules_plan(self):
        with _use(
            FakeProvider("gemini", error=RuntimeError("x")),
            FakeProvider("groq", error=ImportError()),
        ):
            plan = await assistant.generate_plan(LOCATION, SNAPSHOT, PROFILE, PlanMode.family)
        assert plan.is_fallback is True
        assert plan.generated_by == "rules"
        assert "temporarily unavailable" in (plan.fallback_reason or "")

    async def test_no_providers_returns_rules_plan(self):
        with _use():
            plan = await assistant.generate_plan(LOCATION, SNAPSHOT, PROFILE, PlanMode.family)
        assert plan.is_fallback is True
        assert "No AI provider" in (plan.fallback_reason or "")

    async def test_model_html_is_stripped(self):
        data = json.loads(_valid_plan_json())
        data["potential_impact"]["top_actions"][0] = "<script>x</script>Open windows"
        with _use(FakeProvider("gemini", reply=json.dumps(data))):
            plan = await assistant.generate_plan(LOCATION, SNAPSHOT, PROFILE, PlanMode.family)
        assert plan.potential_impact.top_actions[0] == "xOpen windows"


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------


class TestChat:
    @pytest.mark.parametrize(
        ("reply", "expected", "off_topic"),
        [
            ('{"answer": "<b>Wear</b> an N95", "is_off_topic": false}', "Wear an N95", False),
            (
                '{"answer": "I only answer air questions", "is_off_topic": true}',
                "I only answer air questions",
                True,
            ),
            ("Plain text answer", "Plain text answer", False),
        ],
    )
    async def test_chat_parsing(self, reply, expected, off_topic):
        with _use(FakeProvider("gemini", reply=reply)):
            r = await assistant.generate_chat_response(
                "mask?", LOCATION, SNAPSHOT, PROFILE, None, []
            )
        assert r.answer == expected
        assert r.is_off_topic is off_topic
        assert r.generated_by == "Fake gemini"

    async def test_empty_answer_fails_over(self):
        with _use(
            FakeProvider("gemini", reply="  "), FakeProvider("groq", reply='{"answer": "ok"}')
        ):
            r = await assistant.generate_chat_response("q", LOCATION, SNAPSHOT, PROFILE, None)
        assert r.answer == "ok" and r.generated_by == "Fake groq"

    async def test_chat_all_fail_uses_rules(self):
        with _use(FakeProvider("gemini", error=RuntimeError())):
            r = await assistant.generate_chat_response(
                "Which mask?", LOCATION, SNAPSHOT, PROFILE, None
            )
        assert r.is_fallback is True and r.generated_by == "rules"
        assert "N95" in r.answer

    async def test_answer_is_truncated(self):
        long = json.dumps({"answer": "a" * 5000})
        with _use(FakeProvider("gemini", reply=long)):
            r = await assistant.generate_chat_response("q", LOCATION, SNAPSHOT, PROFILE, None)
        assert len(r.answer) == 2000


# ---------------------------------------------------------------------------
# Forecast helpers (pure)
# ---------------------------------------------------------------------------


class TestForecastHelpers:
    @pytest.mark.parametrize(
        ("hour", "label"),
        [(0, "12 AM"), (11, "11 AM"), (12, "12 PM"), (23, "11 PM"), (24, "12 AM")],
    )
    def test_format_hour(self, hour, label):
        from app.services.forecast import format_hour

        assert format_hour(hour) == label

    def test_booleans_are_not_aqi_values(self):
        from app.services.forecast import build_hourly_forecast

        data = {"hourly": {"time": ["2026-11-28T10:00"], "us_aqi": [True], "pm2_5": ["12"]}}
        point = build_hourly_forecast(data, None)[0]
        assert point.aqi is None and point.pm25 is None

    def test_bad_timestamp_hour_defaults_to_zero(self):
        from app.services.forecast import build_hourly_forecast

        point = build_hourly_forecast({"hourly": {"time": ["not-a-date"], "us_aqi": [10]}}, None)[0]
        assert point.hour == 0
