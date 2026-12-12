"""Smoke tests for root and health endpoints."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_returns_project_info() -> None:
    """GET / returns 200 with project metadata and docs link."""
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "AuditPulse"
    assert "docs" in payload


def test_health_is_ok() -> None:
    """GET /health returns 200 with ok status."""
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"

