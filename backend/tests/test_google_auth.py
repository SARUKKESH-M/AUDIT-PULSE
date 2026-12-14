"""Regression tests for Google ID-token verification and HMAC session handling."""

from datetime import datetime, timedelta, timezone
import logging
import time
from typing import Any

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.main import app, lifespan
from app.models.db import RedeemedGoogleToken, UserSession
from app.services import auth_service


@pytest.fixture(autouse=True)
def _reset_auth_rate_limiters() -> None:
    """Clear sliding-window login and nonce buckets before each test."""
    auth_service.auth_rate_limiter.reset()
    auth_service.nonce_rate_limiter.reset()


def _configure_prod_google(
    monkeypatch: pytest.MonkeyPatch,
    *,
    client_id: str = "google-client-123.apps.googleusercontent.com",
    session_secret: str = "synthetic-session-signing-secret-value",
) -> None:
    """Configure isolated production Google auth settings without real secrets."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "google_client_id", client_id)
    monkeypatch.setattr(settings, "session_secret", session_secret)
    monkeypatch.setattr(settings, "session_ttl_seconds", 3600)


def _valid_claims(nonce: str = "test-nonce", **overrides: Any) -> dict[str, Any]:
    """Build synthetic verified Google ID token claims."""
    claims: dict[str, Any] = {
        "iss": "https://accounts.google.com",
        "aud": "google-client-123.apps.googleusercontent.com",
        "sub": "google-user-sub-001",
        "email": "any.user@gmail.com",
        "email_verified": True,
        "name": "Any Verified User",
        "picture": "https://example.com/avatar.png",
        "nonce": nonce,
        "exp": int(time.time()) + 3600,
    }
    claims.update(overrides)
    return claims


def _issue_nonce(client: TestClient) -> str:
    """Fetch a fresh server-issued login nonce via GET /auth/google/nonce."""
    resp = client.get("/auth/google/nonce")
    assert resp.status_code == 200
    nonce = str(resp.json()["nonce"])
    assert len(nonce) >= 32
    return nonce


async def test_valid_google_id_token_issues_session_and_authorizes_routes(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Any verified Google account can log in, hit protected APIs, and avoid storing raw ID token."""
    _configure_prod_google(monkeypatch)
    raw_google_jwt = "synthetic.google.id.token.value"
    client = TestClient(app)
    nonce = _issue_nonce(client)

    def _fake_verify(token: str, _req: Any, audience: str) -> dict[str, Any]:
        assert token == raw_google_jwt
        assert audience == "google-client-123.apps.googleusercontent.com"
        return _valid_claims(nonce=nonce, email="arbitrary.person@customdomain.org")

    monkeypatch.setattr(auth_service.google_id_token, "verify_oauth2_token", _fake_verify)

    login_resp = client.post(
        "/auth/google",
        json={"id_token": raw_google_jwt, "nonce": nonce},
    )

    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["token_type"] == "bearer"
    session_token = body["access_token"]
    assert session_token != raw_google_jwt
    assert raw_google_jwt not in login_resp.text
    assert body["user"]["email"] == "arbitrary.person@customdomain.org"
    assert body["user"]["auth_type"] == "google"

    rows = (await db_session.execute(select(UserSession))).scalars().all()
    assert len(rows) == 1
    assert rows[0].email == "arbitrary.person@customdomain.org"
    assert rows[0].revoked is False
    assert rows[0].session_id != raw_google_jwt

    redeemed = (await db_session.execute(select(RedeemedGoogleToken))).scalars().all()
    assert len(redeemed) == 1
    assert redeemed[0].token_digest != raw_google_jwt

    auth_headers = {"Authorization": f"Bearer {session_token}"}
    me_resp = client.get("/auth/me", headers=auth_headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "arbitrary.person@customdomain.org"

    fw_resp = client.get("/frameworks", headers=auth_headers)
    assert fw_resp.status_code == 200
    assert client.get("/docs", headers=auth_headers).status_code == 404


async def test_invalid_google_signature_rejected(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tokens failing Google cryptographic verification return HTTP 401."""
    assert db_session is not None
    _configure_prod_google(monkeypatch)
    client = TestClient(app)
    nonce = _issue_nonce(client)

    def _bad_sig(_token: str, _req: Any, _aud: str) -> dict[str, Any]:
        raise ValueError("Invalid token signature")

    monkeypatch.setattr(auth_service.google_id_token, "verify_oauth2_token", _bad_sig)

    resp = client.post(
        "/auth/google",
        json={"id_token": "tampered.google.jwt", "nonce": nonce},
    )
    assert resp.status_code == 401
    assert (await db_session.execute(select(UserSession))).scalars().all() == []


@pytest.mark.parametrize(
    ("claim_overrides", "description"),
    [
        ({"exp": int(time.time()) - 10}, "expired token"),
        ({"aud": "different-client-id.apps.googleusercontent.com"}, "wrong audience"),
        ({"iss": "https://evil.example.com"}, "invalid issuer"),
        ({"email_verified": False}, "unverified email"),
    ],
)
async def test_invalid_google_claims_rejected(
    claim_overrides: dict[str, Any],
    description: str,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expired, wrong-audience, wrong-issuer, and unverified Google tokens fail with 401."""
    assert db_session is not None and description
    _configure_prod_google(monkeypatch)
    client = TestClient(app)
    nonce = _issue_nonce(client)

    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _valid_claims(nonce=nonce, **claim_overrides),
    )

    resp = client.post("/auth/google", json={"id_token": "synthetic.jwt", "nonce": nonce})
    assert resp.status_code == 401
    assert (await db_session.execute(select(UserSession))).scalars().all() == []


async def test_missing_google_configuration_fails_closed(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing Google settings fail closed on startup and return 503 on /auth/google."""
    assert db_session is not None
    _configure_prod_google(
        monkeypatch,
        client_id="",
        session_secret="synthetic-session-signing-secret-value",
    )

    with pytest.raises(RuntimeError, match="AUDITPULSE_GOOGLE_CLIENT_ID"):
        async with lifespan(app):
            pass

    client = TestClient(app)
    nonce = _issue_nonce(client)
    resp = client.post(
        "/auth/google",
        json={"id_token": "synthetic.jwt", "nonce": nonce},
    )
    assert resp.status_code == 503

    monkeypatch.setattr(settings, "google_client_id", "cid-only")
    monkeypatch.setattr(settings, "session_secret", "")
    with pytest.raises(RuntimeError, match="AUDITPULSE_SESSION_SECRET"):
        async with lifespan(app):
            pass


async def test_session_tampering_expiration_revocation_and_logout(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tampered, expired, revoked, and logged-out session tokens all return HTTP 401."""
    _configure_prod_google(monkeypatch)
    client = TestClient(app)

    nonce1 = _issue_nonce(client)
    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _valid_claims(nonce=nonce1),
    )

    login_resp = client.post(
        "/auth/google",
        json={"id_token": "good.google.jwt.one", "nonce": nonce1},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    payload_b64, sig_b64 = token.split(".")

    # 1. Tampered signature rejected
    flipped = ("A" if sig_b64[0] != "A" else "B") + sig_b64[1:]
    tampered_resp = client.get(
        "/frameworks",
        headers={"Authorization": f"Bearer {payload_b64}.{flipped}"},
    )
    assert tampered_resp.status_code == 401

    # 2. Logout revokes session immediately
    logout_resp = client.post(
        "/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json() == {"logged_out": True}

    after_logout = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert after_logout.status_code == 401
    assert (
        client.get("/frameworks", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )

    # 3. Expired session rejected
    nonce2 = _issue_nonce(client)
    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _valid_claims(nonce=nonce2),
    )
    login2 = client.post(
        "/auth/google",
        json={"id_token": "good.google.jwt.two", "nonce": nonce2},
    )
    assert login2.status_code == 200
    token2 = login2.json()["access_token"]
    row = (
        await db_session.execute(
            select(UserSession).order_by(UserSession.id.desc())
        )
    ).scalars().first()
    assert row is not None
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    await db_session.commit()

    expired_resp = client.get(
        "/frameworks",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert expired_resp.status_code == 401


async def test_google_login_rate_limiting(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Excessive /auth/google requests trigger HTTP 429 with Retry-After."""
    assert db_session is not None
    _configure_prod_google(monkeypatch)
    monkeypatch.setattr(auth_service.auth_rate_limiter, "max_requests", 3)

    client = TestClient(app)
    for idx in range(3):
        nonce = _issue_nonce(client)
        monkeypatch.setattr(
            auth_service.google_id_token,
            "verify_oauth2_token",
            lambda _t, _r, _a, n=nonce: _valid_claims(nonce=n),
        )
        ok_resp = client.post(
            "/auth/google",
            json={"id_token": f"good.google.jwt.{idx}", "nonce": nonce},
        )
        assert ok_resp.status_code == 200

    nonce_over = _issue_nonce(client)
    limited = client.post(
        "/auth/google",
        json={"id_token": "good.google.jwt.over", "nonce": nonce_over},
    )
    assert limited.status_code == 429
    assert int(limited.headers.get("retry-after", "0")) >= 1


async def test_legacy_demo_key_rejected_while_health_and_preflight_work(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Legacy static demo keys are rejected; /health and CORS OPTIONS stay accessible."""
    assert db_session is not None
    _configure_prod_google(monkeypatch)
    monkeypatch.setenv("AUDITPULSE_DEMO_API_KEY", "retired-static-demo-key")

    client = TestClient(app)
    assert client.get("/health").status_code == 200

    origin = "http://localhost:5173"
    preflight = client.options(
        "/auth/google",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200

    legacy_headers = {"Authorization": "Bearer retired-static-demo-key"}
    assert client.get("/frameworks", headers=legacy_headers).status_code == 401
    assert client.get("/auth/me", headers=legacy_headers).status_code == 401
    assert client.get("/dashboard", headers=legacy_headers).status_code == 401


async def test_session_secret_redacted_in_logs_and_settings_validation(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """AUDITPULSE_SESSION_SECRET is scrubbed from logs and validated positive TTL."""
    secret = "synthetic-session-secret-never-leak"
    _configure_prod_google(monkeypatch, session_secret=secret)
    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="log-sub-1",
            email="logs@example.com",
            name="Log Tester",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )

    async def _boom(_session: AsyncSession) -> dict[str, object]:
        raise RuntimeError(f"boom with {secret}")

    monkeypatch.setattr("app.main.gather_dashboard", _boom)
    caplog.set_level(logging.ERROR, logger="auditpulse.api")

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 500
    assert secret not in resp.text
    assert secret not in caplog.text
    assert "[REDACTED]" in caplog.text

    with pytest.raises(ValueError, match="session_ttl_seconds"):
        Settings(_env_file=None, session_ttl_seconds=0)
