"""Application configuration and environment validation for AirScope Lab."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_PREFIXES = ("your_", "changeme", "replace_", "example_", "<")
_OPENAQ_KEY_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class Settings(BaseSettings):
    """Server-side application settings loaded from environment variables or `.env`."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    airscope_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # OpenAQ API v3 — STRICTLY SERVER-SIDE ONLY
    openaq_api_key: SecretStr | None = Field(default=None)
    openaq_timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)
    openaq_max_requests_per_minute: int = Field(default=50, ge=1, le=60)
    openaq_max_pages_per_query: int = Field(default=5, ge=1, le=20)
    openaq_max_retries: int = Field(default=2, ge=0, le=5)

    # Persistence & TTL Cache
    database_url: str = Field(default="sqlite:///./data/airscope.db")
    cache_dir: Path = Field(default=Path("./data/cache"))
    cache_ttl_seconds: int = Field(default=900, ge=0, le=86400)

    # FastAPI Server & Inbound Rate Limiting
    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = Field(default="http://localhost:5173")
    backend_rate_limit_per_minute: int = Field(default=120, ge=10, le=2000)

    # Reporting & Export Limits
    max_export_rows: int = Field(default=50000, ge=100, le=500000)

    # AI-Ready Extension Configuration (DISABLED BY DEFAULT — SERVER-SIDE ONLY)
    ai_enabled: bool = Field(default=False)
    ai_provider: Literal["none", "local", "external"] = Field(default="none")
    ai_model_id: str | None = Field(default=None)
    ai_api_key: SecretStr | None = Field(default=None)

    @field_validator("openaq_api_key", "ai_api_key", mode="before")
    @classmethod
    def _normalize_api_key(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, SecretStr):
            raw = value.get_secret_value().strip()
        elif isinstance(value, str):
            raw = value.strip()
        else:
            raise ValueError("API key must be a string.")
        if not raw:
            return None
        lowered = raw.lower()
        if any(lowered.startswith(prefix) for prefix in _PLACEHOLDER_PREFIXES):
            return None
        return raw

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def has_openaq_api_key(self) -> bool:
        """Return True if a non-empty server-side OpenAQ API key is configured."""
        return self.openaq_api_key is not None and bool(self.openaq_api_key.get_secret_value())

    @property
    def has_valid_openaq_key_format(self) -> bool:
        """Return True if the configured key matches OpenAQ's 64-char hex format."""
        if not self.has_openaq_api_key or self.openaq_api_key is None:
            return False
        return bool(_OPENAQ_KEY_PATTERN.match(self.openaq_api_key.get_secret_value()))

    def get_openaq_api_key_secret(self) -> str:
        """Return the raw OpenAQ API key for server-side SDK initialization only."""
        if not self.has_openaq_api_key or self.openaq_api_key is None:
            raise ValueError("OPENAQ_API_KEY is not configured on the server.")
        return self.openaq_api_key.get_secret_value()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
