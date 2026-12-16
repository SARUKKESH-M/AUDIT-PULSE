"""Application configuration loaded from environment variables or .env."""

import ipaddress
from pathlib import Path
from urllib.parse import urlparse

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
    google_client_id: str = ""
    session_secret: str = Field(default="", repr=False)
    session_ttl_seconds: int = 28800
    nonce_ttl_seconds: int = 300
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    trusted_proxy_cidrs: list[str] = list(DEFAULT_TRUSTED_PROXY_CIDRS)
    storage_backend: str = "local"
    r2_endpoint: str = ""
    r2_bucket_name: str = ""
    r2_access_key_id: str = Field(default="", repr=False)
    r2_secret_access_key: str = Field(default="", repr=False)
    r2_region: str = "auto"
    supabase_storage_endpoint: str = ""
    supabase_storage_bucket_name: str = ""
    supabase_storage_region: str = ""
    supabase_storage_access_key_id: str = Field(default="", repr=False)
    supabase_storage_secret_access_key: str = Field(default="", repr=False)
    clamav_host: str = "127.0.0.1"
    clamav_port: int = 3310
    clamav_socket: str = ""
    clamav_connect_timeout_seconds: float = 5.0
    clamav_scan_timeout_seconds: float = 30.0
    scan_callback_secret: str = Field(default="", repr=False)
    scan_callback_max_skew_seconds: int = 300
    scan_dispatch_enabled: bool = False
    github_actions_repo: str = ""
    github_actions_workflow_id: str = "clamav-scan.yml"
    github_actions_ref: str = "main"
    github_actions_token: str = Field(default="", repr=False)
    scan_job_lease_seconds: int = 120
    scan_job_max_attempts: int = 3
    admin_bootstrap_email: str = Field(default="", repr=False)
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

    @field_validator("clamav_port")
    @classmethod
    def _validate_clamav_port(cls, value: int) -> int:
        """Require a valid TCP port for ClamAV daemon connectivity."""
        if not 1 <= value <= 65535:
            raise ValueError("clamav_port must be between 1 and 65535.")
        return value

    @field_validator(
        "clamav_connect_timeout_seconds",
        "clamav_scan_timeout_seconds",
    )
    @classmethod
    def _validate_positive_scan_floats(cls, value: float) -> float:
        """Require positive timeout intervals for ClamAV scanning."""
        if value <= 0:
            raise ValueError("ClamAV timeout intervals must be positive.")
        return value

    @field_validator(
        "scan_job_lease_seconds",
        "scan_job_max_attempts",
        "scan_callback_max_skew_seconds",
    )
    @classmethod
    def _validate_positive_scan_ints(cls, value: int) -> int:
        """Require positive lease, retry, and callback clock-skew limits."""
        if value <= 0:
            raise ValueError(
                "scan_job_lease_seconds, scan_job_max_attempts, and "
                "scan_callback_max_skew_seconds must be positive."
            )
        return value

    @field_validator("github_actions_repo")
    @classmethod
    def _validate_github_actions_repo(cls, value: str) -> str:
        """Validate optional owner/repo format for GitHub Actions workflow dispatch."""
        clean = value.strip()
        if not clean:
            return ""
        parts = clean.split("/")
        if len(parts) != 2 or not parts[0] or not parts[1] or any(ch.isspace() for ch in clean):
            raise ValueError("github_actions_repo must be formatted as 'owner/repo'.")
        return clean

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def _validate_trusted_proxy_cidrs(cls, value: list[str]) -> list[str]:
        """Validate CIDR syntax for trusted reverse-proxy ranges."""
        for cidr in value:
            ipaddress.ip_network(cidr.strip(), strict=False)
        return value

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        """Restrict database URLs to supported SQLite or PostgreSQL schemes."""
        clean = value.strip()
        supported_prefixes = (
            "sqlite+aiosqlite://",
            "postgresql+asyncpg://",
            "postgresql://",
            "postgres://",
        )
        if not clean.startswith(supported_prefixes):
            raise ValueError(
                "database_url must use sqlite+aiosqlite://, postgresql+asyncpg://, "
                "postgresql://, or postgres://."
            )
        return clean

    @field_validator("storage_backend")
    @classmethod
    def _validate_storage_backend(cls, value: str) -> str:
        """Accept only 'local', 'r2', or 'supabase' document storage backends."""
        normalized = value.strip().lower()
        if normalized not in ("local", "r2", "supabase"):
            raise ValueError("storage_backend must be 'local', 'r2', or 'supabase'.")
        return normalized

    @staticmethod
    def _validate_s3_endpoint(value: str, field_name: str) -> str:
        """Validate S3-compatible endpoint URL syntax and reject embedded credentials."""
        clean = value.strip().rstrip("/")
        if not clean:
            return ""
        parsed = urlparse(clean)
        if parsed.scheme not in ("https", "http") or not parsed.netloc:
            raise ValueError(f"{field_name} must be a valid HTTP(S) URL.")
        if parsed.username or parsed.password:
            raise ValueError(f"{field_name} must not contain embedded credentials.")
        return clean

    @field_validator("r2_endpoint")
    @classmethod
    def _validate_r2_endpoint(cls, value: str) -> str:
        """Validate R2 endpoint URL syntax and reject embedded credentials."""
        return cls._validate_s3_endpoint(value, "r2_endpoint")

    @field_validator("supabase_storage_endpoint")
    @classmethod
    def _validate_supabase_storage_endpoint(cls, value: str) -> str:
        """Validate Supabase Storage S3 endpoint URL syntax and reject embedded credentials."""
        return cls._validate_s3_endpoint(value, "supabase_storage_endpoint")

    @field_validator("supabase_storage_region")
    @classmethod
    def _validate_supabase_storage_region(cls, value: str) -> str:
        """Normalize Supabase Storage region and reject R2's 'auto' placeholder."""
        clean = value.strip()
        if clean.lower() == "auto":
            raise ValueError(
                "supabase_storage_region must be an explicit Supabase project region, not 'auto'."
            )
        return clean

    @field_validator("admin_bootstrap_email")
    @classmethod
    def _validate_admin_bootstrap_email(cls, value: str) -> str:
        """Normalize and validate optional bootstrap administrator email."""
        clean = value.strip().lower()
        if not clean:
            return ""
        if any(ch.isspace() for ch in clean) or clean.count("@") != 1:
            raise ValueError("admin_bootstrap_email must be a valid email address.")
        local, domain = clean.split("@", 1)
        if not local or "." not in domain:
            raise ValueError("admin_bootstrap_email must be a valid email address.")
        return clean

    @model_validator(mode="after")
    def _validate_production_configuration(self) -> "Settings":
        """Enforce secret strength and R2 requirements in non-development modes."""
        if self.environment.strip().lower() in _DEV_ENVIRONMENTS:
            return self
        stripped = self.session_secret.strip()
        if stripped:
            secret_bytes = stripped.encode("utf-8")
            if (
                len(secret_bytes) < MIN_SESSION_SECRET_BYTES
                or len(set(secret_bytes)) < MIN_SESSION_SECRET_UNIQUE_BYTES
            ):
                raise ValueError(
                    "AUDITPULSE_SESSION_SECRET must contain at least 32 bytes "
                    "of random material in production."
                )

        if self.scan_callback_secret.strip():
            cb_bytes = self.scan_callback_secret.strip().encode("utf-8")
            if (
                len(cb_bytes) < MIN_SESSION_SECRET_BYTES
                or len(set(cb_bytes)) < MIN_SESSION_SECRET_UNIQUE_BYTES
            ):
                raise ValueError(
                    "AUDITPULSE_SCAN_CALLBACK_SECRET must contain at least 32 bytes "
                    "of random material in production."
                )

        if self.scan_dispatch_enabled and (
            not self.github_actions_repo.strip()
            or not self.github_actions_token.strip()
            or not self.scan_callback_secret.strip()
        ):
            raise ValueError(
                "AUDITPULSE_GITHUB_ACTIONS_REPO, AUDITPULSE_GITHUB_ACTIONS_TOKEN, and "
                "AUDITPULSE_SCAN_CALLBACK_SECRET must be set when scan_dispatch_enabled=True in production."
            )

        if self.storage_backend == "r2":
            if self.r2_endpoint and not self.r2_endpoint.startswith("https://"):
                raise ValueError("r2_endpoint must use https:// in production.")
            if not self.is_r2_configured:
                raise ValueError(
                    "Cloudflare R2 credentials and bucket settings must all be "
                    "configured when storage_backend='r2' in production."
                )
        elif self.storage_backend == "supabase":
            if (
                self.supabase_storage_endpoint
                and not self.supabase_storage_endpoint.startswith("https://")
            ):
                raise ValueError("supabase_storage_endpoint must use https:// in production.")
            if not self.is_supabase_storage_configured:
                raise ValueError(
                    "Supabase Storage credentials, region, and bucket settings must all be "
                    "configured when storage_backend='supabase' in production."
                )
        return self

    @property
    def is_r2_configured(self) -> bool:
        """Return True when all required Cloudflare R2 settings are populated."""
        return bool(
            self.r2_endpoint.strip()
            and self.r2_bucket_name.strip()
            and self.r2_access_key_id.strip()
            and self.r2_secret_access_key.strip()
        )

    @property
    def is_supabase_storage_configured(self) -> bool:
        """Return True when all required Supabase Storage S3 settings are populated."""
        region = self.supabase_storage_region.strip()
        return bool(
            self.supabase_storage_endpoint.strip()
            and self.supabase_storage_bucket_name.strip()
            and region
            and region.lower() != "auto"
            and self.supabase_storage_access_key_id.strip()
            and self.supabase_storage_secret_access_key.strip()
        )

    model_config = SettingsConfigDict(
        env_prefix="AUDITPULSE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )


settings = Settings()

