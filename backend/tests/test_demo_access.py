"""Regression tests for shared demo access key protection in production."""

import hmac
import logging

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.main import app, lifespan


async def test_valid_demo_key_accepted_in_production(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid Authorization: Bearer <key> grants access to protected API routes."""
    assert db_session is not None
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "synthetic-demo-key-123")

    client = TestClient(app)
    headers = {"Authorization": "Bearer synthetic-demo-key-123"}

    for path in ("/frameworks", "/dashboard", "/ledger/verify"):
        response = client.get(path, headers=headers)
        assert response.status_code == 200


async def test_missing_demo_key_rejected_with_401(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Protected routes return HTTP 401 when Authorization header is absent."""
    assert db_session is not None
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "synthetic-demo-key-123")

    client = TestClient(app)
    origin = "http://localhost:5173"
    response = client.get("/frameworks", headers={"Origin": origin})

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.headers.get("access-control-allow-origin") == origin
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.json() == {
        "error": "Unauthorized",
        "detail": "Valid demo access key required.",
        "status_code": 401,
    }


async def test_incorrect_key_and_github_token_rejected_with_401(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Incorrect keys, malformed headers, and AUDITPULSE_GITHUB_TOKEN are rejected."""
    assert db_session is not None
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "synthetic-demo-key-123")
    monkeypatch.setattr(settings, "github_token", "synthetic-gh-pat-456")

    client = TestClient(app)
    bad_headers = (
        {"Authorization": "Bearer wrong-key"},
        {"Authorization": "Bearer synthetic-gh-pat-456"},
        {"Authorization": "Basic c29tZXRoaW5n"},
        {"Authorization": "Bearer "},
    )
    for headers in bad_headers:
        response = client.get("/frameworks", headers=headers)
        assert response.status_code == 401
        assert "synthetic-demo-key-123" not in response.text


def test_constant_time_compare_digest_invoked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Token verification uses hmac.compare_digest rather than plain ==."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "constant-time-secret")

    calls: list[tuple[bytes, bytes]] = []
    real_compare = hmac.compare_digest

    def _spy_compare(a: bytes, b: bytes) -> bool:
        calls.append((a, b))
        return real_compare(a, b)

    monkeypatch.setattr("app.services.auth_service.hmac.compare_digest", _spy_compare)

    client = TestClient(app)
    resp = client.get(
        "/frameworks",
        headers={"Authorization": "Bearer wrong-attempt"},
    )
    assert resp.status_code == 401
    assert len(calls) == 1
    assert calls[0] == (b"wrong-attempt", b"constant-time-secret")


def test_health_endpoint_remains_public_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /health stays public in production for Render health probes."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "")

    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_cors_preflight_allows_authorization_and_rejects_wildcard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OPTIONS preflight works with Authorization header; wildcard origins fail."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "synthetic-demo-key-123")

    client = TestClient(app)
    origin = "http://localhost:5173"
    preflight = client.options(
        "/frameworks",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == origin
    allowed_headers = preflight.headers.get("access-control-allow-headers", "").lower()
    assert "authorization" in allowed_headers

    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(_env_file=None, cors_origins=["*"])


def test_production_docs_endpoints_not_exposed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """/docs, /redoc, and /openapi.json return 404 in production even with key."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "synthetic-demo-key-123")

    client = TestClient(app)
    headers = {"Authorization": "Bearer synthetic-demo-key-123"}

    for doc_path in ("/docs", "/redoc", "/openapi.json"):
        unauth_resp = client.get(doc_path)
        auth_resp = client.get(doc_path, headers=headers)
        assert unauth_resp.status_code == 404
        assert auth_resp.status_code == 404


async def test_missing_production_demo_key_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production refuses startup and rejects protected requests if key is empty."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", "   ")

    with pytest.raises(RuntimeError, match="AUDITPULSE_DEMO_API_KEY"):
        async with lifespan(app):
            pass

    client = TestClient(app)
    resp = client.get("/frameworks", headers={"Authorization": "Bearer any"})
    assert resp.status_code == 401


async def test_development_mode_keeps_routes_accessible_without_key(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local development preserves unauthenticated access to API and /docs."""
    assert db_session is not None
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "demo_api_key", "")

    client = TestClient(app)
    assert client.get("/frameworks").status_code == 200
    assert client.get("/docs").status_code == 200


async def test_demo_key_redacted_from_server_logs(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Configured demo key is scrubbed from unhandled exception logs."""
    assert db_session is not None
    demo_key = "super-sensitive-demo-access-key"
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_api_key", demo_key)

    async def _boom(_session: AsyncSession) -> dict[str, object]:
        raise RuntimeError(f"failed while handling {demo_key}")

    monkeypatch.setattr("app.main.gather_dashboard", _boom)
    caplog.set_level(logging.ERROR, logger="auditpulse.api")

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard", headers={"Authorization": f"Bearer {demo_key}"})

    assert resp.status_code == 500
    assert demo_key not in resp.text
    assert demo_key not in caplog.text
    assert "[REDACTED]" in caplog.text
