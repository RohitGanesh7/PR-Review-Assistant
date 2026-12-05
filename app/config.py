"""Application configuration loaded from environment variables and .env."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the PR Reviewer & CI Triage Agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"
    gemini_fallback_model: str = "gemini-flash-latest"

    github_token: str = ""
    github_webhook_secret: str = "dev-webhook-secret"
    github_client_id: str = ""
    github_client_secret: str = ""
    github_oauth_redirect_uri: str = "http://localhost:8000/auth/github/callback"
    frontend_url: str = "http://localhost:5173"

    sandbox_mode: str = "auto"  # auto | docker | local
    sandbox_timeout_seconds: int = 45
    sandbox_docker_image: str = "python:3.11-slim"

    database_path: str = "data/triage.db"
    max_agent_retries: int = 2
    max_diff_chars: int = 24000
    max_log_chars: int = 12000


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
