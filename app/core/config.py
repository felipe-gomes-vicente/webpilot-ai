"""Application settings loaded from environment variables."""

from typing import Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for WebPilot AI (Phase 0 & 1)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000, ge=1, le=65535)
    api_key: str = Field(default="")

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")
    llm_timeout_seconds: int = Field(default=30, ge=5, le=120)
    llm_max_correction_retries: int = Field(default=1, ge=0, le=2)

    database_url: str = Field(default="")
    redis_url: str = Field(default="")
    redis_queue_name: str = Field(default="webpilot:automations")

    browser_name: str = Field(default="chromium")
    browser_headless: bool = Field(default=True)
    browser_timeout_ms: int = Field(default=30_000, ge=1_000, le=120_000)
    max_concurrent_browsers: int = Field(default=3, ge=1, le=20)

    max_pages_per_execution: int = Field(default=5, ge=1, le=50)
    max_content_chars: int = Field(default=30_000, ge=500, le=500_000)
    max_execution_seconds: int = Field(default=120, ge=5, le=600)

    allowed_domains: str = Field(default="books.toscrape.com")
    export_dir: str = Field(default="exports")
    log_level: str = Field(default="INFO")

    @field_validator("browser_name")
    @classmethod
    def validate_browser_name(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized != "chromium":
            raise ValueError("Only 'chromium' is supported in the MVP.")
        return normalized

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}.")
        return normalized

    @model_validator(mode="after")
    def enforce_production_security(self) -> Self:
        if self.app_env.strip().lower() == "production" and not self.api_key.strip():
            raise ValueError("API_KEY must be configured when APP_ENV is 'production'.")
        return self

    @property
    def allowed_domains_list(self) -> list[str]:
        """Return normalized, deduplicated allowlist domains."""
        domains: list[str] = []
        for raw in self.allowed_domains.split(","):
            cleaned = raw.strip().lower().rstrip(".")
            if cleaned and cleaned not in domains:
                domains.append(cleaned)
        return domains


def get_settings() -> Settings:
    """Create a validated Settings instance."""
    return Settings()
