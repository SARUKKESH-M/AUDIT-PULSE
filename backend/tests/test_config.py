"""Regression tests for Settings environment prefix and .env loading."""

from pathlib import Path

import pytest

from app.core.config import Settings

_ENV_KEYS = (
    "AUDITPULSE_ENVIRONMENT",
    "AUDITPULSE_GITHUB_TOKEN",
    "AUDITPULSE_DATABASE_URL",
    "AUDITPULSE_CORS_ORIGINS",
    "AUDITPULSE_TRUST_WEIGHT_COMPLIANCE",
    "AUDITPULSE_TRUST_WEIGHT_LEDGER",
    "AUDITPULSE_TRUST_WEIGHT_APPROVALS",
    "AUDITPULSE_TRUST_WEIGHT_FRESHNESS",
)


def test_settings_defaults_without_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings falls back to expected defaults when AUDITPULSE_* vars are unset."""
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)

    loaded = Settings(_env_file=None)
    assert loaded.app_name == "AuditPulse"
    assert loaded.app_version == "0.1.0"
    assert loaded.environment == "development"
    assert loaded.github_token == ""
    assert loaded.database_url.startswith("sqlite+aiosqlite:///")
    assert loaded.cors_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]
    assert loaded.trust_weight_compliance == 0.40
    assert loaded.trust_weight_ledger == 0.30
    assert loaded.trust_weight_approvals == 0.20
    assert loaded.trust_weight_freshness == 0.10


def test_settings_loads_auditpulse_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings reads all AUDITPULSE_* environment variables."""
    monkeypatch.setenv("AUDITPULSE_ENVIRONMENT", "production")
    monkeypatch.setenv("AUDITPULSE_GITHUB_TOKEN", "dummy-test-token")
    monkeypatch.setenv(
        "AUDITPULSE_DATABASE_URL",
        "sqlite+aiosqlite:///./data/custom_test.db",
    )
    monkeypatch.setenv("AUDITPULSE_CORS_ORIGINS", '["https://app.example.com"]')
    monkeypatch.setenv("AUDITPULSE_TRUST_WEIGHT_COMPLIANCE", "0.5")
    monkeypatch.setenv("AUDITPULSE_TRUST_WEIGHT_LEDGER", "0.25")
    monkeypatch.setenv("AUDITPULSE_TRUST_WEIGHT_APPROVALS", "0.15")
    monkeypatch.setenv("AUDITPULSE_TRUST_WEIGHT_FRESHNESS", "0.1")

    loaded = Settings(_env_file=None)
    assert loaded.environment == "production"
    assert loaded.github_token == "dummy-test-token"
    assert loaded.database_url == "sqlite+aiosqlite:///./data/custom_test.db"
    assert loaded.cors_origins == ["https://app.example.com"]
    assert loaded.trust_weight_compliance == 0.5
    assert loaded.trust_weight_ledger == 0.25
    assert loaded.trust_weight_approvals == 0.15
    assert loaded.trust_weight_freshness == 0.1


def test_settings_loads_prefixed_dotenv_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings reads AUDITPULSE_* values from a temporary .env file."""
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "AUDITPULSE_ENVIRONMENT=production",
                "AUDITPULSE_GITHUB_TOKEN=synthetic-dotenv-token",
                "AUDITPULSE_DATABASE_URL=sqlite+aiosqlite:///./data/dotenv.db",
                "AUDITPULSE_TRUST_WEIGHT_COMPLIANCE=0.45",
            ]
        ),
        encoding="utf-8",
    )

    loaded = Settings(_env_file=env_file)
    assert loaded.environment == "production"
    assert loaded.github_token == "synthetic-dotenv-token"
    assert loaded.database_url == "sqlite+aiosqlite:///./data/dotenv.db"
    assert loaded.trust_weight_compliance == 0.45
