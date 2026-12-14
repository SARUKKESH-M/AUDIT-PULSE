"""Regression tests for production Google-session access control and hardening."""

from datetime import datetime, timedelta, timezone
import hmac
import logging

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.main import app, lifespan
from app.services import auth_service


def _configure_prod_auth(
    monkeypatch: pytest.MonkeyPatch,
    *,
    session_secret: str = "synthetic-32-plus-byte-session-secret-value",
) -> None:
    """Configure valid production Google authentication settings."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(
        settings,
        "google_client_id",
        "google-client-123.apps.googleusercontent.com",
    )
    monkeypatch.setattr(settings, "session_secret", session_secret)


async def test_valid_google_session_accepted_in_production(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid signed application session Bearer token grants access to protected routes."""
    _configure_prod_auth(monkeypatch)
    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="prod-sub-1",
            email="auditor@example.com",
            name="Auditor",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}

    for path in ("/frameworks", "/dashboard", "/ledger/verify", "/auth/me"):
        response = client.get(path, headers=headers)
        assert response.status_code == 200


async def test_missing_bearer_token_rejected_with_401(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Protected routes return HTTP 401 when Authorization header is absent."""
    assert db_session is not None
    _configure_prod_auth(monkeypatch)

    client = TestClient(app)
    origin = "http://localhost:5173"
    response = client.get("/frameworks", headers={"Origin": origin})

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert response.headers.get("access-control-allow-origin") == origin
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.json() == {
        "error": "Unauthorized",
        "detail": "Valid authentication credentials required.",
        "status_code": 401,
    }


async def test_legacy_demo_key_and_github_token_rejected_with_401(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Legacy static demo keys, malformed headers, and GitHub tokens are rejected."""
    assert db_session is not None
    _configure_prod_auth(monkeypatch)
    monkeypatch.setenv("AUDITPULSE_DEMO_API_KEY", "retired-shared-demo-key")
    monkeypatch.setattr(settings, "github_token", "synthetic-gh-pat-456")

    client = TestClient(app)
    bad_headers = (
        {"Authorization": "Bearer retired-shared-demo-key"},
        {"Authorization": "Bearer wrong-key"},
        {"Authorization": "Bearer synthetic-gh-pat-456"},
        {"Authorization": "Basic c29tZXRoaW5n"},
        {"Authorization": "Bearer "},
    )
    for headers in bad_headers:
        response = client.get("/frameworks", headers=headers)
        assert response.status_code == 401
        assert "synthetic-32-plus-byte-session-secret-value" not in response.text


def test_constant_time_compare_digest_invoked_on_session_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Session signature verification uses hmac.compare_digest rather than plain ==."""
    _configure_prod_auth(monkeypatch)

    calls: list[tuple[bytes, bytes]] = []
    real_compare = hmac.compare_digest

    def _spy_compare(a: bytes, b: bytes) -> bool:
        calls.append((a, b))
        return real_compare(a, b)

    monkeypatch.setattr("app.services.auth_service.hmac.compare_digest", _spy_compare)

    client = TestClient(app)
    resp = client.get(
        "/frameworks",
        headers={"Authorization": "Bearer eyJzaWQiOiJzMSJ9.wrongSigSegment123"},
    )
    assert resp.status_code == 401
    assert len(calls) == 1
    assert calls[0][0] == b"wrongSigSegment123"


def test_health_and_google_auth_endpoints_public_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /health stays public in production for Render health probes."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "session_secret", "")

    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_cors_preflight_allows_authorization_and_rejects_wildcard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OPTIONS preflight works with Authorization header; wildcard origins fail."""
    _configure_prod_auth(monkeypatch)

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


async def test_production_docs_endpoints_not_exposed(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """/docs, /redoc, and /openapi.json return 404 in production even when signed in."""
    _configure_prod_auth(monkeypatch)
    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="docs-sub-1",
            email="docs@example.com",
            name="Docs Check",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}

    for doc_path in ("/docs", "/redoc", "/openapi.json"):
        unauth_resp = client.get(doc_path)
        auth_resp = client.get(doc_path, headers=headers)
        assert unauth_resp.status_code == 404
        assert auth_resp.status_code == 404


async def test_missing_production_google_auth_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production refuses startup and rejects protected requests if Google auth is unset."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "google_client_id", "   ")
    monkeypatch.setattr(settings, "session_secret", "   ")

    with pytest.raises(RuntimeError, match="AUDITPULSE_GOOGLE_CLIENT_ID"):
        async with lifespan(app):
            pass

    client = TestClient(app)
    resp = client.get("/frameworks", headers={"Authorization": "Bearer any"})
    assert resp.status_code == 401


async def test_development_mode_keeps_routes_accessible_without_token(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local development preserves unauthenticated access to API and /docs."""
    assert db_session is not None
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "session_secret", "")

    client = TestClient(app)
    assert client.get("/frameworks").status_code == 200
    assert client.get("/docs").status_code == 200


async def test_session_secret_redacted_from_server_logs(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Configured session_secret is scrubbed from unhandled exception logs."""
    secret = "super-sensitive-32-plus-byte-session-secret"
    _configure_prod_auth(monkeypatch, session_secret=secret)
    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="redact-sub-1",
            email="redact@example.com",
            name="Redact Check",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )

    async def _boom(_session: AsyncSession) -> dict[str, object]:
        raise RuntimeError(f"failed while handling {secret}")

    monkeypatch.setattr("app.main.gather_dashboard", _boom)
    caplog.set_level(logging.ERROR, logger="auditpulse.api")

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard", headers={"Authorization": f"Bearer {token}"})

    assert resp.status_code == 500
    assert secret not in resp.text
    assert secret not in caplog.text
    assert "[REDACTED]" in caplog.text
