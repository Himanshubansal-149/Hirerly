"""Application settings. Every value comes from environment variables (or a .env file).

Nothing secret has a default here. See the repo-root .env.example for the full list.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root .env is shared by both apps; apps/api/.env (if present) overrides it.
_API_DIR = Path(__file__).resolve().parents[2]
_ENV_FILES = (_API_DIR.parent.parent / ".env", _API_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILES, extra="ignore")

    app_env: Literal["local", "test", "staging", "production"] = "local"
    log_level: str = "INFO"

    # SQLAlchemy URL using the psycopg (v3) driver,
    # e.g. postgresql+psycopg://user:pass@localhost:5433/hirerly
    database_url: str = Field(default="")

    # Comma-separated list of allowed browser origins.
    cors_origins: str = "http://localhost:3000"

    @field_validator("database_url")
    @classmethod
    def _normalise_driver(cls, v: str) -> str:
        # Accept plain postgres:// URLs (as Supabase shows them) and pin the psycopg driver.
        for prefix in ("postgresql://", "postgres://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix) :]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
