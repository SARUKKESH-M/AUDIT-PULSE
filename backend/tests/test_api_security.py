"""Regression tests for production error sanitization and security response headers."""

from datetime import datetime, timedelta, timezone
import logging

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.main import app
from app.services import auth_service


async def _create_prod_auth_headers(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, str]:
    """Configure production Google auth settings and issue a test session header."""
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
    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="api-sec-sub",
            email="apisec@example.com",
            name="API Sec",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    return {"Authorization": f"Bearer {token}"}


def _assert_security_headers(headers: dict[str, str] | object) -> None:
    """Verify baseline security headers exist without an intrusive CSP header."""
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" not in headers


async def test_production_exception_sanitized_and_logs_redacted(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Production 500 responses hide exception types, paths, SQL details, and secrets."""
    assert db_session is not None
    secret_token = "synthetic-test-token-value"
    fake_ghp = "ghp_ExampleFakeToken1234567890"
    auth_headers = await _create_prod_auth_headers(db_session, monkeypatch)
    monkeypatch.setattr(settings, "github_token", secret_token)

    async def _boom(_session: AsyncSession) -> dict[str, object]:
        raise RuntimeError(
            f"SELECT * FROM checks failed at C:/private/secret.db "
            f"with token={secret_token} and {fake_ghp}"
        )

    monkeypatch.setattr("app.main.gather_dashboard", _boom)
    caplog.set_level(logging.ERROR, logger="auditpulse.api")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get(
        "/dashboard",
        headers=auth_headers,
    )

    assert response.status_code == 500
    _assert_security_headers(response.headers)
    assert response.json() == {
        "error": "InternalServerError",
        "detail": "An internal server error occurred.",
        "status_code": 500,
    }
    raw_body = response.text
    for sensitive in (
        "RuntimeError",
        "SELECT * FROM",
        "secret.db",
        secret_token,
        fake_ghp,
        "Traceback",
    ):
        assert sensitive not in raw_body

    assert "[REDACTED]" in caplog.text
    assert secret_token not in caplog.text
    assert fake_ghp not in caplog.text


async def test_development_exception_preserves_debug_details(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Development mode preserves exception class and message inside ErrorResponse."""
    assert db_session is not None
    monkeypatch.setattr(settings, "environment", "development")

    async def _boom(_session: AsyncSession) -> dict[str, object]:
        raise ValueError("debug failure in dashboard service")

    monkeypatch.setattr("app.main.gather_dashboard", _boom)

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/dashboard")

    assert response.status_code == 500
    _assert_security_headers(response.headers)
    assert response.json() == {
        "error": "ValueError",
        "detail": "debug failure in dashboard service",
        "status_code": 500,
    }


async def test_http_and_validation_errors_preserved_in_production(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production sanitization does not break HTTPException or 422 validation errors."""
    auth_headers = await _create_prod_auth_headers(db_session, monkeypatch)
    client = TestClient(app)

    not_found_resp = client.post(
        "/checks/99999/approve",
        json={"approver": "auditor", "decision": "approved", "comment": ""},
        headers=auth_headers,
    )
    assert not_found_resp.status_code == 400
    assert not_found_resp.json() == {
        "error": "HTTPException",
        "detail": "check 99999 not found",
        "status_code": 400,
    }
    _assert_security_headers(not_found_resp.headers)

    validation_resp = client.post(
        "/ledger/append",
        json={},
        headers=auth_headers,
    )
    assert validation_resp.status_code == 422
    assert "detail" in validation_resp.json()
    _assert_security_headers(validation_resp.headers)


async def test_security_headers_present_on_api_responses(
    db_session: AsyncSession,
) -> None:
    """Baseline security headers are attached consistently to successful endpoints."""
    assert db_session is not None
    client = TestClient(app)

    for path in ("/", "/health", "/ledger", "/dashboard"):
        response = client.get(path)
        assert response.status_code == 200
        _assert_security_headers(response.headers)


def test_cors_behavior_preserved_with_security_headers() -> None:
    """CORS headers and preflight responses still work alongside security headers."""
    client = TestClient(app)
    origin = "http://localhost:5173"

    get_resp = client.get("/health", headers={"Origin": origin})
    assert get_resp.status_code == 200
    assert get_resp.headers.get("access-control-allow-origin") == origin
    _assert_security_headers(get_resp.headers)

    preflight = client.options(
        "/health",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == origin
    _assert_security_headers(preflight.headers)


async def test_cors_exposes_content_disposition_on_report_endpoints(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CORS responses expose Content-Disposition so cross-origin clients can read filenames."""
    from app.services.evaluator import evaluate_evidence
    from app.services.github_adapter import collect_evidence_for_framework
    from app.services.rule_parser import load_rulepack

    await load_rulepack(db_session, "iso27001.yaml")
    evidence_list = await collect_evidence_for_framework(
        db_session, "test/cors-repo", "ISO27001"
    )
    run_id = evidence_list[0].run_id
    await evaluate_evidence(db_session, run_id)

    auth_headers = await _create_prod_auth_headers(db_session, monkeypatch)
    origin = "http://localhost:5173"
    client = TestClient(app)

    for ext in ("csv", "pdf"):
        resp = client.get(
            f"/reports/audit.{ext}?run_id={run_id}",
            headers={**auth_headers, "Origin": origin},
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == origin
        exposed = resp.headers.get("access-control-expose-headers", "")
        assert "Content-Disposition" in exposed
        assert f"auditpulse_{run_id}.{ext}" in resp.headers.get(
            "content-disposition", ""
        )
        _assert_security_headers(resp.headers)
