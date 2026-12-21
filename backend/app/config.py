"""Application configuration, loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Curiosity"
    environment: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'curiosity.db').as_posix()}"
    secret_key: str = "curiosity-dev-secret-change-me-in-production"
    access_token_ttl_days: int = 90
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
