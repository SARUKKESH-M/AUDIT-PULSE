"""Application configuration loaded from environment variables or .env."""

import ipaddress
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BACKEND_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_DEV_ENVIRONMENTS = frozenset({"development", "dev", "local", "test"})
MIN_SESSION_SECRET_BYTES = 32
MIN_SESSION_SECRET_UNIQUE_BYTES = 8
DEFAULT_TRUSTED_PROXY_CIDRS: list[str] = [
    "127.0.0.1/32",
    "::1/128",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "100.64.0.0/10",
]


class Settings(BaseSettings):
    """Runtime settings for the AuditPulse backend service.

    Trust score weights default to 0.40/0.30/0.20/0.10 and should sum to 1.0.
    """

    app_name: str = "AuditPulse"
    app_version: str = "0.1.0"
    environment: str = "development"
    database_url: str = f"sqlite+aiosqlite:///{(DATA_DIR / 'auditpulse.db').as_posix()}"
    github_token: str = Field(default="", repr=False)
    demo_api_key: str = Field(default="", repr=False)
    google_client_id: str = ""
    session_secret: str = Field(default="", repr=False)
    session_ttl_seconds: int = 28800
    nonce_ttl_seconds: int = 300
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    trusted_proxy_cidrs: list[str] = list(DEFAULT_TRUSTED_PROXY_CIDRS)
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

    @field_validator("session_ttl_seconds", "nonce_ttl_seconds")
    @classmethod
    def _validate_positive_ttl(cls, value: int) -> int:
        """Require a positive lifetime for sessions and login nonces."""
        if value <= 0:
            raise ValueError("session_ttl_seconds and nonce_ttl_seconds must be positive.")
        return value

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def _validate_trusted_proxy_cidrs(cls, value: list[str]) -> list[str]:
        """Validate CIDR syntax for trusted reverse-proxy ranges."""
        for cidr in value:
            ipaddress.ip_network(cidr.strip(), strict=False)
        return value

    @model_validator(mode="after")
    def _validate_production_session_secret(self) -> "Settings":
        """Enforce >=32 bytes of non-trivial session secret in non-dev modes."""
        if self.environment.strip().lower() in _DEV_ENVIRONMENTS:
            return self
        stripped = self.session_secret.strip()
        if not stripped:
            return self
        secret_bytes = stripped.encode("utf-8")
        if (
            len(secret_bytes) < MIN_SESSION_SECRET_BYTES
            or len(set(secret_bytes)) < MIN_SESSION_SECRET_UNIQUE_BYTES
        ):
            raise ValueError(
                "AUDITPULSE_SESSION_SECRET must contain at least 32 bytes "
                "of random material in production."
            )
        return self

    model_config = SettingsConfigDict(
        env_prefix="AUDITPULSE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )


settings = Settings()

