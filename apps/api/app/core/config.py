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

    # Supabase project. Logins are verified with the project's public signing keys (JWKS),
    # so no JWT secret is needed.
    supabase_url: str = ""
    # Publishable key (sb_publishable_...) or legacy anon key. Safe for browsers.
    supabase_anon_key: str = ""
    # Secret key (sb_secret_...) or legacy service_role key. Server only.
    supabase_service_role_key: str = ""

    # The account with this email (once verified) becomes an admin.
    admin_email: str = ""

    # Billing (Phase 5). While false, publishing a job does not consume credits.
    billing_enabled: bool = False
    # Jobs expire this many days after publishing unless the company sets a date.
    job_default_duration_days: int = 30

    # Resumes: private Supabase Storage bucket, PDF only.
    resume_bucket: str = "resumes"
    max_resume_bytes: int = 5 * 1024 * 1024

    @field_validator("supabase_url")
    @classmethod
    def _strip_supabase_url(cls, v: str) -> str:
        # The dashboard also shows the Data API URL (.../rest/v1/); we need the bare project URL.
        v = v.strip().rstrip("/")
        return v.removesuffix("/rest/v1")

    @property
    def supabase_issuer(self) -> str:
        return f"{self.supabase_url}/auth/v1"

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"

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
