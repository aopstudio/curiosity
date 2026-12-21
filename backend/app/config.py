"""Application configuration, loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, model_validator

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore", hide_input_in_errors=True,
    )

    app_name: str = "Curiosity"
    environment: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'curiosity.db').as_posix()}"
    secret_key: str = "curiosity-dev-secret-change-me-in-production"
    access_token_ttl_days: int = Field(default=90, ge=1, le=365)
    auth_per_minute: int = Field(default=15, ge=1, le=1000)
    api_per_minute: int = Field(default=240, ge=1, le=10000)
    model_daily_limit: int = Field(default=60, ge=0, le=100000)
    model_user_per_minute: int = Field(default=4, ge=1, le=500)
    model_per_minute: int = Field(default=20, ge=1, le=1000)
    frontend_build_dir: str = str(PROJECT_ROOT / "frontend" / "build")
    seed_dir: str = str(PROJECT_ROOT / "database" / "seed")
    app_timezone: str = "Asia/Shanghai"
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )
    wikipedia_enabled: bool = True
    wikipedia_timeout: float = 5.0
    wikipedia_lang: str = "zh"
    wikipedia_user_agent: str = "CuriosityKnowledgeApp/1.0 (local knowledge-wandering demo)"
    llm_enabled: bool = False
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""

    @property
    def production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    @model_validator(mode="after")
    def validate_deployment(self):
        try:
            ZoneInfo(self.app_timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("APP_TIMEZONE is not a known time zone")
        if not self.production:
            return self
        if (len(self.secret_key.strip()) < 32 or "change-me" in self.secret_key.lower()
                or self.secret_key == "please-change-this-secret-in-production"):
            raise ValueError("Configure an independent random SECRET_KEY for production")
        for origin in self.cors_origin_list:
            url = urlsplit(origin)
            if (url.scheme != "https" or not url.hostname or "*" in origin or url.username is not None
                    or url.path or url.query or url.fragment):
                raise ValueError("Production CORS origins must be explicit HTTPS origins")
        return self

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_enabled and self.llm_model and self.llm_base_url)

    seed_on_startup: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
