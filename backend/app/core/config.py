"""Application configuration loaded from environment variables or .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BACKEND_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Runtime settings for the AuditPulse backend service."""

    app_name: str = "AuditPulse"
    app_version: str = "0.1.0"
    environment: str = "development"
    database_url: str = f"sqlite+aiosqlite:///{(DATA_DIR / 'auditpulse.db').as_posix()}"
    github_token: str = ""
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

