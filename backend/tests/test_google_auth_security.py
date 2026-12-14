"""Targeted security regression tests for GA-03A remediation findings."""

from datetime import datetime, timedelta, timezone
import time
from typing import Any

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.main import app, lifespan
from app.models.db import AuthNonce, RedeemedGoogleToken, UserSession
from app.services import auth_service


@pytest.fixture(autouse=True)
def _reset_rate_limiters() -> None:
    """Clear auth and nonce rate limiters before each test."""
    auth_service.auth_rate_limiter.reset()
    auth_service.nonce_rate_limiter.reset()


def _configure_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configure valid production Google auth settings with synthetic values."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(
        settings,
        "google_client_id",
        "google-client-123.apps.googleusercontent.com",
    )
    monkeypatch.setattr(
        settings,
        "session_secret",
        "synthetic-32-plus-byte-session-secret-value",
    )
    monkeypatch.setattr(settings, "demo_api_key", "")


def _claims(nonce: str) -> dict[str, Any]:
    """Return valid synthetic Google ID token claims bound to nonce."""
    return {
        "iss": "https://accounts.google.com",
        "aud": "google-client-123.apps.googleusercontent.com",
        "sub": "google-sub-999",
        "email": "security.test@gmail.com",
        "email_verified": True,
        "name": "Security Test",
        "nonce": nonce,
        "exp": int(time.time()) + 3600,
    }


async def test_replay_protection_rejects_missing_mismatched_expired_reused_nonces(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing, mismatched, expired, and reused nonces are all rejected with 401."""
    _configure_prod(monkeypatch)
    client = TestClient(app)

    # 1. Missing / empty nonce rejected
    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _claims("unused-nonce"),
    )
    missing_resp = client.post("/auth/google", json={"id_token": "tok.missing.nonce"})
    assert missing_resp.status_code == 401

    # 2. Mismatched nonce rejected without consuming valid nonce
    valid_nonce = client.get("/auth/google/nonce").json()["nonce"]
    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _claims("wrong-nonce-claim"),
    )
    mismatch_resp = client.post(
        "/auth/google",
        json={"id_token": "tok.mismatch.nonce", "nonce": valid_nonce},
    )
    assert mismatch_resp.status_code == 401

    # 3. Valid nonce succeeds once, then reuse of same nonce fails
    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _claims(valid_nonce),
    )
    first_ok = client.post(
        "/auth/google",
        json={"id_token": "tok.first.valid", "nonce": valid_nonce},
    )
    assert first_ok.status_code == 200

    reused_nonce_resp = client.post(
        "/auth/google",
        json={"id_token": "tok.second.different", "nonce": valid_nonce},
    )
    assert reused_nonce_resp.status_code == 401

    # 4. Redeemed ID token cannot be replayed even with a fresh nonce
    fresh_nonce = client.get("/auth/google/nonce").json()["nonce"]
    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _claims(fresh_nonce),
    )
    token_replay_resp = client.post(
        "/auth/google",
        json={"id_token": "tok.first.valid", "nonce": fresh_nonce},
    )
    assert token_replay_resp.status_code == 401

    # 5. Expired nonce rejected
    exp_nonce = client.get("/auth/google/nonce").json()["nonce"]
    row = (
        await db_session.execute(select(AuthNonce).where(AuthNonce.nonce == exp_nonce))
    ).scalar_one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    await db_session.commit()

    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _claims(exp_nonce),
    )
    expired_nonce_resp = client.post(
        "/auth/google",
        json={"id_token": "tok.expired.nonce", "nonce": exp_nonce},
    )
    assert expired_nonce_resp.status_code == 401

    # Confirm only 1 session and 1 digested token exist, never raw JWTs
    sessions = (await db_session.execute(select(UserSession))).scalars().all()
    digests = (await db_session.execute(select(RedeemedGoogleToken))).scalars().all()
    assert len(sessions) == 1
    assert len(digests) == 1
    assert digests[0].token_digest != "tok.first.valid"


def test_resolve_client_ip_handles_forged_multiple_malformed_and_local() -> None:
    """Trusted-proxy check prevents X-Forwarded-For spoofing and handles malformed inputs."""
    # Untrusted direct public peer: forged X-Forwarded-For must be ignored
    assert (
        auth_service.resolve_client_ip(
            peer_host="198.51.100.42",
            x_forwarded_for="203.0.113.9",
        )
        == "198.51.100.42"
    )

    # Trusted proxy peer with forged leftmost IP + proxy-appended real client IP
    assert (
        auth_service.resolve_client_ip(
            peer_host="10.24.0.8",
            x_forwarded_for="1.2.3.4, 203.0.113.77",
        )
        == "203.0.113.77"
    )

    # Multi-hop trusted internal proxies (CGNAT + RFC1918): pick first untrusted right-to-left
    assert (
        auth_service.resolve_client_ip(
            peer_host="100.64.5.12",
            x_forwarded_for="8.8.8.8, 198.51.100.99, 10.0.1.4",
        )
        == "198.51.100.99"
    )

    # Malformed forwarded entries safely rejected back to direct peer
    assert (
        auth_service.resolve_client_ip(
            peer_host="10.24.0.8",
            x_forwarded_for="203.0.113.77, not-an-ip",
        )
        == "10.24.0.8"
    )
    assert (
        auth_service.resolve_client_ip(
            peer_host="10.24.0.8",
            x_forwarded_for="",
        )
        == "10.24.0.8"
    )

    # Local dev / TestClient fallback
    assert auth_service.resolve_client_ip(peer_host="127.0.0.1") == "127.0.0.1"
    assert auth_service.resolve_client_ip(peer_host="testclient") == "testclient"
    assert auth_service.resolve_client_ip(peer_host=None) == "unknown"


async def test_forged_xff_cannot_bypass_rate_limit_in_api(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Changing X-Forwarded-For from an untrusted peer does not bypass /auth/google rate limits."""
    assert db_session is not None
    _configure_prod(monkeypatch)
    monkeypatch.setattr(auth_service.auth_rate_limiter, "max_requests", 2)
    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _claims("unused"),
    )

    client = TestClient(app)
    for idx in range(2):
        resp = client.post(
            "/auth/google",
            json={"id_token": "tok", "nonce": "missing"},
            headers={"X-Forwarded-For": f"203.0.113.{idx + 10}"},
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/auth/google",
        json={"id_token": "tok", "nonce": "missing"},
        headers={"X-Forwarded-For": "203.0.113.250"},
    )
    assert blocked.status_code == 429


@pytest.mark.parametrize(
    "bad_token",
    [
        "eyJhIjoxfQ.ü",           # non-ASCII signature segment
        "ü.abcdef123456",         # non-ASCII payload segment
        "not!valid!b64.also!bad", # invalid base64url chars
        "single_segment_only",    # missing segment
        ".onlysig",               # empty payload segment
        "onlypayload.",           # empty signature segment
        "part1.part2.part3",      # extra segment
    ],
)
async def test_malformed_and_non_ascii_bearer_tokens_return_401(
    bad_token: str,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-ASCII and malformed Bearer tokens always raise 401 rather than 500."""
    _configure_prod(monkeypatch)

    with pytest.raises(auth_service.AuthVerificationError):
        await auth_service.verify_session_token(bad_token, db_session)

    with pytest.raises(auth_service.AuthVerificationError):
        await auth_service.authenticate_bearer_token(f"Bearer {bad_token}", db_session)

    # Simulate Uvicorn decoding raw HTTP header bytes (latin-1) into ASGI scope
    sent_messages: list[dict[str, Any]] = []
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/frameworks",
        "raw_path": b"/frameworks",
        "query_string": b"",
        "headers": [
            (b"host", b"testserver"),
            (b"authorization", f"Bearer {bad_token}".encode("latin-1")),
        ],
        "client": ("127.0.0.1", 54321),
        "server": ("testserver", 80),
    }

    async def _receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def _send(message: dict[str, Any]) -> None:
        sent_messages.append(message)

    await app(scope, _receive, _send)
    start_msg = next(m for m in sent_messages if m["type"] == "http.response.start")
    assert start_msg["status"] == 401


async def test_session_secret_minimum_strength_enforced_in_config_and_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Short or low-entropy AUDITPULSE_SESSION_SECRET fails closed without leaking value."""
    weak_short = "too-short-secret-123"
    weak_repeated = "a" * 40

    for weak in (weak_short, weak_repeated):
        with pytest.raises(ValidationError) as exc_info:
            Settings(
                _env_file=None,
                environment="production",
                google_client_id="cid-123",
                session_secret=weak,
            )
        assert weak not in str(exc_info.value)

        monkeypatch.setattr(settings, "environment", "production")
        monkeypatch.setattr(settings, "google_client_id", "cid-123")
        monkeypatch.setattr(settings, "session_secret", weak)
        monkeypatch.setattr(settings, "demo_api_key", "")
        with pytest.raises(auth_service.AuthConfigurationError) as boot_exc:
            async with lifespan(app):
                pass
        assert weak not in str(boot_exc.value)


async def test_nonce_and_session_serialize_explicit_utc_timezone(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both DB records and API JSON responses always carry explicit UTC timezone info."""
    _configure_prod(monkeypatch)
    record = await auth_service.create_login_nonce(db_session)
    assert record.created_at.tzinfo == timezone.utc
    assert record.expires_at.tzinfo == timezone.utc
    delta_seconds = (record.expires_at - datetime.now(timezone.utc)).total_seconds()
    assert 240 <= delta_seconds <= 310

    client = TestClient(app)
    nonce_resp = client.get("/auth/google/nonce")
    assert nonce_resp.status_code == 200
    nonce_payload = nonce_resp.json()
    raw_nonce_exp = nonce_payload["expires_at"]
    assert raw_nonce_exp.endswith("Z") or raw_nonce_exp.endswith("+00:00")
    parsed_nonce_exp = datetime.fromisoformat(raw_nonce_exp)
    assert parsed_nonce_exp.tzinfo is not None
    assert (parsed_nonce_exp - datetime.now(timezone.utc)).total_seconds() > 240

    monkeypatch.setattr(
        auth_service.google_id_token,
        "verify_oauth2_token",
        lambda _t, _r, _a: _claims(nonce_payload["nonce"]),
    )
    login_resp = client.post(
        "/auth/google",
        json={"id_token": "tok.utc.check", "nonce": nonce_payload["nonce"]},
    )
    assert login_resp.status_code == 200
    raw_session_exp = login_resp.json()["expires_at"]
    assert raw_session_exp.endswith("Z") or raw_session_exp.endswith("+00:00")
    parsed_session_exp = datetime.fromisoformat(raw_session_exp)
    assert parsed_session_exp.tzinfo is not None
    assert parsed_session_exp > datetime.now(timezone.utc)
