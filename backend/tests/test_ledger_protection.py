"""Regression tests for tamper endpoint protection and ledger shutdown lifecycle."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.ledger import get_ledger
from app.main import app, lifespan
from app.services import auth_service


async def test_tamper_endpoint_blocked_in_production(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /ledger/tamper/{seq} returns 403 and leaves ledger intact in production."""
    ledger = get_ledger()
    ledger.append("check", "c-prod-0", {"status": "pass"})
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
            subject="ledger-test-sub",
            email="ledger@example.com",
            name="Ledger Test",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    auth_headers = {"Authorization": f"Bearer {token}"}

    client = TestClient(app)
    response = client.post("/ledger/tamper/0", headers=auth_headers)

    assert response.status_code == 403
    assert response.json() == {
        "error": "HTTPException",
        "detail": "Tamper demo endpoint is disabled in production.",
        "status_code": 403,
    }

    verify_response = client.get("/ledger/verify", headers=auth_headers)
    assert verify_response.status_code == 200
    assert verify_response.json()["ok"] is True


def test_tamper_endpoint_allowed_in_development(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /ledger/tamper/{seq} remains available in development mode."""
    ledger = get_ledger()
    ledger.append("check", "c-dev-0", {"status": "pass"})
    monkeypatch.setattr(settings, "environment", "development")

    client = TestClient(app)
    response = client.post("/ledger/tamper/0")

    assert response.status_code == 200
    payload = response.json()
    assert payload["seq"] == 0
    assert payload["verify_after"]["ok"] is False


async def test_ledger_closed_during_app_shutdown(db_session: AsyncSession) -> None:
    """App lifespan closes the ledger file handle when the application shuts down."""
    assert db_session is not None
    ledger = get_ledger()
    with TestClient(app) as client:
        append_resp = client.post(
            "/ledger/append",
            json={
                "payload_type": "check",
                "payload_id": "c-shutdown-0",
                "payload": {"status": "pass"},
            },
        )
        assert append_resp.status_code == 200
        assert ledger._file_handle is not None

    assert ledger._file_handle is None


async def test_ledger_closed_when_lifespan_raises() -> None:
    """Ledger file handle is still closed if an exception occurs before shutdown."""
    ledger = get_ledger()
    with pytest.raises(RuntimeError, match="simulated failure"):
        async with lifespan(app):
            ledger.append("check", "c-err-0", {"status": "pass"})
            assert ledger._file_handle is not None
            raise RuntimeError("simulated failure")

    assert ledger._file_handle is None


async def test_ledger_verify_works_after_normal_operations(db_session: AsyncSession) -> None:
    """GET /ledger/verify reports clean integrity after normal appends and reads."""
    assert db_session is not None
    client = TestClient(app)
    for idx in range(3):
        resp = client.post(
            "/ledger/append",
            json={
                "payload_type": "check",
                "payload_id": f"c-norm-{idx}",
                "payload": {"seq_item": idx, "status": "pass"},
            },
        )
        assert resp.status_code == 200

    verify_resp = client.get("/ledger/verify")
    assert verify_resp.status_code == 200
    data = verify_resp.json()
    assert data["ok"] is True
    assert data["entry_count"] == 3
    assert data["errors"] == []
