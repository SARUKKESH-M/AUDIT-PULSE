"""Application configuration loaded from environment variables or .env."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BACKEND_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Runtime settings for the AuditPulse backend service.

    Trust score weights default to 0.40/0.30/0.20/0.10 and should sum to 1.0.
    """

    app_name: str = "AuditPulse"
    app_version: str = "0.1.0"
    environment: str = "development"
    database_url: str = f"sqlite+aiosqlite:///{(DATA_DIR / 'auditpulse.db').as_posix()}"
    github_token: str = ""
    demo_api_key: str = ""
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    trust_weight_compliance: float = 0.40
    trust_weight_ledger: float = 0.30
    trust_weight_approvals: float = 0.20
    trust_weight_freshness: float = 0.10

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_origin(cls, value: list[str]) -> list[str]:
        """Disallow wildcard origins when credentialed CORS is enabled."""
        if any(origin.strip() == "*" for origin in value):
            raise ValueError(
                "Wildcard '*' origin is not permitted in cors_origins."
            )
        return value

    model_config = SettingsConfigDict(
        env_prefix="AUDITPULSE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

