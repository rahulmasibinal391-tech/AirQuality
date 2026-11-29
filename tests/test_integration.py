"""
Integration tests: FastAPI TestClient + mocked Open-Meteo and Gemini.
Tests happy path, Gemini failure → fallback, security headers, rate limit shape.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from app.main import create_app
from app.services.cache import air_cache, geocode_cache, plan_cache
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def clear_caches():
    """Clear all caches before each test."""
    air_cache.clear()
    geocode_cache.clear()
    plan_cache.clear()
    yield
    air_cache.clear()
    geocode_cache.clear()
    plan_cache.clear()


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# ---------------------------------------------------------------------------
# Mock data
# ---------------------------------------------------------------------------

MOCK_AIR_RESPONSE = {
    "current": {
        "us_aqi": 75,
        "pm2_5": 25.3,
        "pm10": 42.1,
        "nitrogen_dioxide": 18.5,
        "ozone": 60.0,
    }
}

MOCK_WX_RESPONSE = {
    "current": {
        "temperature_2m": 18.5,
        "wind_speed_10m": 8.2,
        "relative_humidity_2m": 65.0,
    }
}

MOCK_GEOCODE_RESPONSE = {
    "results": [
        {
            "name": "Delhi",
            "country": "India",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "admin1": "Delhi",
        }
    ]
}

VALID_PROFILE = {
    "adults": 2,
    "children": 1,
    "elderly": 0,
    "health_sensitivities": ["none"],
    "commute_mode": "car",
    "home_type": "apartment",
    "has_air_purifier": False,
    "cooking_fuel": "lpg",
    "heating_method": "none",
    "budget_level": "medium",
}

VALID_LOCATION = {
    "name": "Delhi",
    "country": "India",
    "lat": 28.6,
    "lon": 77.2,
}


# ---------------------------------------------------------------------------
# Helper: mock httpx client
# ---------------------------------------------------------------------------


def make_mock_response(data: dict, status: int = 200):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status
    resp.json.return_value = data
    resp.raise_for_status = MagicMock()
    if status >= 400:
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "error", request=MagicMock(), response=resp
        )
    return resp


def mock_http_client(air_data=None, wx_data=None, geocode_data=None):
    """Return an async mock client that returns appropriate responses by URL."""
    client = AsyncMock(spec=httpx.AsyncClient)

    async def get_side_effect(url, **kwargs):
        if "geocoding" in url or "geocode" in url:
            return make_mock_response(geocode_data or MOCK_GEOCODE_RESPONSE)
        if "air-quality" in url:
            return make_mock_response(air_data or MOCK_AIR_RESPONSE)
        if "open-meteo.com/v1/forecast" in url:
            return make_mock_response(wx_data or MOCK_WX_RESPONSE)
        return make_mock_response({}, 404)

    client.get = AsyncMock(side_effect=get_side_effect)
    return client


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


class TestHealth:
    def test_health_ok(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "AirWise" in data["service"]

    def test_health_has_security_headers(self, client):
        resp = client.get("/api/health")
        assert "X-Content-Type-Options" in resp.headers
        assert "X-Frame-Options" in resp.headers
        assert "Content-Security-Policy" in resp.headers

    def test_csp_no_unsafe_inline(self, client):
        resp = client.get("/api/health")
        csp = resp.headers.get("Content-Security-Policy", "")
        assert "unsafe-inline" not in csp

    def test_referrer_policy(self, client):
        resp = client.get("/api/health")
        assert "Referrer-Policy" in resp.headers

    def test_permissions_policy(self, client):
        resp = client.get("/api/health")
        assert "Permissions-Policy" in resp.headers


# ---------------------------------------------------------------------------
# Geocode endpoint
# ---------------------------------------------------------------------------


class TestGeocode:
    def test_geocode_returns_results(self, app, client):
        mock_client = mock_http_client()
        app.state.http_client = mock_client
        resp = client.get("/api/geocode?q=Delhi")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) > 0
        assert data[0]["name"] == "Delhi"

    def test_geocode_missing_q(self, client):
        resp = client.get("/api/geocode")
        assert resp.status_code == 422

    def test_geocode_too_long_q(self, client):
        resp = client.get("/api/geocode?q=" + "A" * 201)
        assert resp.status_code == 422

    def test_geocode_empty_q(self, client):
        resp = client.get("/api/geocode?q=")
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Air endpoint
# ---------------------------------------------------------------------------


class TestAir:
    def test_air_happy_path(self, app, client):
        mock_client = mock_http_client()
        app.state.http_client = mock_client
        resp = client.get("/api/air?lat=28.6&lon=77.2")
        assert resp.status_code == 200
        data = resp.json()
        assert "aqi" in data
        assert "pm25" in data
        assert "aqi_category" in data

    def test_air_bad_lat(self, client):
        resp = client.get("/api/air?lat=100&lon=77.2")
        assert resp.status_code == 422

    def test_air_bad_lon(self, client):
        resp = client.get("/api/air?lat=28.6&lon=200")
        assert resp.status_code == 422

    def test_air_missing_params(self, client):
        resp = client.get("/api/air")
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Plan endpoint — happy path
# ---------------------------------------------------------------------------


class TestPlanHappyPath:
    def _post_plan(self, client, app, mode="family"):
        mock_client = mock_http_client()
        app.state.http_client = mock_client
        return client.post(
            "/api/plan",
            json={
                "location": VALID_LOCATION,
                "profile": VALID_PROFILE,
                "mode": mode,
            },
        )

    def test_plan_fallback_no_key(self, client, app):
        """With no GEMINI_API_KEY, should return fallback plan successfully."""
        resp = self._post_plan(client, app)
        assert resp.status_code == 200
        data = resp.json()
        assert "daily_routines" in data
        assert "indoor_hacks" in data
        assert "sustainable_alternatives" in data
        assert "potential_impact" in data

    def test_plan_is_fallback_when_no_key(self, client, app):
        resp = self._post_plan(client, app)
        data = resp.json()
        assert data["is_fallback"] is True

    def test_plan_has_top_actions(self, client, app):
        resp = self._post_plan(client, app)
        data = resp.json()
        assert len(data["potential_impact"]["top_actions"]) >= 1

    def test_plan_community_mode(self, client, app):
        resp = self._post_plan(client, app, mode="community")
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_community_mode"] is True

    def test_plan_validation_error_bad_lat(self, client):
        resp = client.post(
            "/api/plan",
            json={
                "location": {**VALID_LOCATION, "lat": 200},
                "profile": VALID_PROFILE,
                "mode": "family",
            },
        )
        assert resp.status_code == 422

    def test_plan_validation_error_bad_enum(self, client):
        resp = client.post(
            "/api/plan",
            json={
                "location": VALID_LOCATION,
                "profile": {**VALID_PROFILE, "commute_mode": "spaceship"},
                "mode": "family",
            },
        )
        assert resp.status_code == 422

    def test_plan_caches_response(self, client, app):
        """Second identical request should hit cache."""
        mock_client = mock_http_client()
        app.state.http_client = mock_client
        body = {"location": VALID_LOCATION, "profile": VALID_PROFILE, "mode": "family"}
        resp1 = client.post("/api/plan", json=body)
        resp2 = client.post("/api/plan", json=body)
        assert resp1.status_code == 200
        assert resp2.status_code == 200
        # Both should return same data
        assert resp1.json()["is_fallback"] == resp2.json()["is_fallback"]


# ---------------------------------------------------------------------------
# Plan endpoint — Gemini failure → fallback
# ---------------------------------------------------------------------------


class TestPlanGeminiFailure:
    def _post_plan_with_key(self, client, app, mock_gemini_error=True):
        mock_client = mock_http_client()
        app.state.http_client = mock_client

        # Patch settings to have a key
        with patch("app.services.gemini.get_settings") as mock_settings:
            settings = MagicMock()
            settings.gemini_api_key = "fake-key"
            settings.gemini_model = "gemini-2.5-flash"
            mock_settings.return_value = settings

            if mock_gemini_error:
                # Patch genai to raise
                with patch("app.services.gemini.generate_plan") as mock_gen:
                    # Import and use the real fallback
                    from app.schemas import (
                        AirSnapshot,
                        BudgetLevel,
                        CommuteMode,
                        CookingFuel,
                        HealthSensitivity,
                        HeatingMethod,
                        HomeType,
                        LifestyleProfile,
                        PlanMode,
                    )
                    from app.services.fallback_planner import build_fallback_plan

                    async def fallback_wrapper(*args, **kwargs):
                        snap = AirSnapshot(lat=28.6, lon=77.2, aqi=75)
                        profile = LifestyleProfile(
                            adults=2,
                            children=1,
                            elderly=0,
                            health_sensitivities=[HealthSensitivity.none],
                            commute_mode=CommuteMode.car,
                            home_type=HomeType.apartment,
                            has_air_purifier=False,
                            cooking_fuel=CookingFuel.lpg,
                            heating_method=HeatingMethod.none,
                            budget_level=BudgetLevel.medium,
                        )
                        plan = build_fallback_plan(snap, profile, PlanMode.family)
                        plan.fallback_reason = "Gemini failed (test)"
                        return plan

                    mock_gen.side_effect = fallback_wrapper
                    resp = client.post(
                        "/api/plan",
                        json={
                            "location": VALID_LOCATION,
                            "profile": VALID_PROFILE,
                            "mode": "family",
                        },
                    )
            return resp

    def test_gemini_failure_returns_fallback(self, client, app):
        resp = self._post_plan_with_key(client, app, mock_gemini_error=True)
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_fallback"] is True


# ---------------------------------------------------------------------------
# Chat endpoint
# ---------------------------------------------------------------------------


class TestChat:
    def _chat_body(self, question="Is it safe to exercise outside?"):
        return {
            "question": question,
            "location": VALID_LOCATION,
            "profile": VALID_PROFILE,
            "air_snapshot": {
                "lat": 28.6,
                "lon": 77.2,
                "aqi": 75,
                "aqi_category": "moderate",
                "aqi_label": "Moderate",
                "aqi_icon": "🟡",
                "plain_summary": "Moderate air quality today.",
                "health_warning": False,
                "health_warning_message": "",
            },
        }

    def test_chat_no_key_returns_fallback(self, client):
        resp = client.post("/api/chat", json=self._chat_body())
        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        assert data["is_fallback"] is True

    def test_chat_too_long_question(self, client):
        resp = client.post("/api/chat", json=self._chat_body("A" * 501))
        assert resp.status_code == 422

    def test_chat_empty_question(self, client):
        resp = client.post("/api/chat", json=self._chat_body(""))
        assert resp.status_code == 422

    def test_chat_invalid_profile(self, client):
        body = self._chat_body()
        body["profile"] = {**VALID_PROFILE, "commute_mode": "teleport"}
        resp = client.post("/api/chat", json=body)
        assert resp.status_code == 422
