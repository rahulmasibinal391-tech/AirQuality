"""
Security tests: response headers, CSP, request-size limit, rate-limit
responses, error handling that never leaks internals, and secret hygiene.
"""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from app.config import Settings
from app.constants import MAX_REQUEST_BODY_BYTES
from app.main import create_app
from app.security import CONTENT_SECURITY_POLICY, SECURITY_HEADERS
from app.services.http_json import get_json
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"


@pytest.fixture
def client():
    app = create_app()
    with TestClient(app, raise_server_exceptions=False) as c:
        # Never touch the real network from tests
        app.state.http_client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(200, json={}))
        )
        yield c


class TestHeaders:
    @pytest.mark.parametrize("path", ["/", "/api/health", "/js/main.js"])
    def test_security_headers_on_every_response(self, client, path):
        r = client.get(path)
        for name, value in SECURITY_HEADERS.items():
            assert r.headers[name] == value, name
        assert "server" not in {k.lower() for k in r.headers}

    def test_api_responses_not_cached(self, client):
        assert client.get("/api/health").headers["cache-control"] == "no-store"

    def test_csp_is_strict(self):
        assert "'unsafe-inline'" not in CONTENT_SECURITY_POLICY
        assert "'unsafe-eval'" not in CONTENT_SECURITY_POLICY
        assert "script-src 'self'" in CONTENT_SECURITY_POLICY
        assert "frame-ancestors 'none'" in CONTENT_SECURITY_POLICY
        assert "object-src 'none'" in CONTENT_SECURITY_POLICY
        # No third-party origins at all (fonts are system fonts)
        assert "https://" not in CONTENT_SECURITY_POLICY

    def test_cors_does_not_allow_foreign_origins_by_default(self, client):
        r = client.get("/api/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


class TestRequestLimits:
    def test_oversized_body_rejected(self, client):
        r = client.post(
            "/api/chat",
            content=b"x" * (MAX_REQUEST_BODY_BYTES + 1),
            headers={"Content-Type": "application/json"},
        )
        assert r.status_code == 413
        assert r.json()["error"] == "Request body too large"

    def test_invalid_content_length_rejected(self, client):
        r = client.post("/api/plan", content=b"{}", headers={"Content-Length": "abc"})
        assert r.status_code in (400, 413)

    @pytest.mark.parametrize("path", ["/api/health", "/api/geocode?q=ab", "/api/air?lat=1&lon=1"])
    def test_every_api_route_is_rate_limited(self, client, path):
        codes = []
        for _ in range(40):
            r = client.get(path)
            codes.append(r.status_code)
            if r.status_code == 429:
                assert r.json()["error"].startswith("Too many requests")
                assert r.headers["retry-after"] == "60"
                break
        assert 429 in codes


class TestErrorHandling:
    def test_unhandled_error_does_not_leak_details(self, client):
        with patch(
            "app.routers.air.reverse_geocode", side_effect=RuntimeError("secret internal detail")
        ):
            r = client.get("/api/reverse-geocode?lat=1&lon=1")
        assert r.status_code == 500
        assert "secret internal detail" not in r.text
        assert r.json()["error"] == "Internal server error"

    def test_validation_error_is_422(self, client):
        assert client.get("/api/air?lat=999&lon=0").status_code == 422

    def test_unknown_api_route_is_404(self, client):
        assert client.get("/api/does-not-exist").status_code == 404


class TestUpstreamHelper:
    async def test_network_error_returns_empty_dict(self):
        transport = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("x")))
        async with httpx.AsyncClient(transport=transport) as c:
            assert await get_json(c, "https://x.test", {}, label="t") == {}

    async def test_non_object_json_returns_empty_dict(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json=[1, 2]))
        async with httpx.AsyncClient(transport=transport) as c:
            assert await get_json(c, "https://x.test", {}, label="t") == {}

    async def test_http_error_returns_empty_dict(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(503))
        async with httpx.AsyncClient(transport=transport) as c:
            assert await get_json(c, "https://x.test", {}, label="t") == {}

    async def test_success_returns_object(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True}))
        async with httpx.AsyncClient(transport=transport) as c:
            assert await get_json(c, "https://x.test", {"a": 1}, label="t") == {"ok": True}


class TestSecretHygiene:
    def test_health_never_exposes_keys(self, client):
        settings = Settings(gemini_api_key="SECRET-G", groq_api_key="SECRET-Q")
        with patch("app.routers.air.get_settings", return_value=settings):
            body = client.get("/api/health").json()
        assert body["ai_enabled"] is True
        assert body["ai_providers"] == ["gemini", "groq"]
        assert "SECRET" not in str(body)

    def test_env_file_is_gitignored(self):
        ignored = (ROOT / ".gitignore").read_text().splitlines()
        assert ".env" in ignored

    def test_frontend_never_injects_html(self):
        forbidden = re.compile(
            r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|\beval\("
        )
        for script in (STATIC / "js").glob("*.js"):
            assert not forbidden.search(script.read_text()), script.name

    def test_no_inline_scripts_or_styles(self):
        html = (STATIC / "index.html").read_text()
        assert "<script>" not in html
        assert " style=" not in html
        assert "onclick=" not in html.lower()
