"""Test setup.

- Uses a separate database named <your db>_test, created and migrated automatically. For safety
  it only ever runs against a Postgres on localhost (local docker-compose or the CI service).
- Tokens are signed with a throwaway EC key; Supabase Auth and Storage are replaced by fakes.
"""

import os
import time
import uuid
from pathlib import Path
from typing import Annotated

import jwt
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url

os.environ["APP_ENV"] = "test"
os.environ["ADMIN_EMAIL"] = "admin@hirerly.test"
os.environ["SUPABASE_URL"] = "https://testproject.supabase.co"
os.environ["SUPABASE_ANON_KEY"] = "test-publishable-key"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-secret-key"

from app.core.config import Settings, get_settings
from app.core.deps import CompanyContext, require_approved_company
from app.core.loop import selector_event_loop
from app.core.security import TokenVerifier, get_token_verifier
from app.db import session as db_session
from app.main import create_app
from app.providers.auth import get_auth_provider
from app.providers.storage import StorageError, get_storage

API_DIR = Path(__file__).resolve().parents[1]
ISSUER = "https://testproject.supabase.co/auth/v1"
ADMIN_EMAIL = "admin@hirerly.test"
TABLES = [
    "applications",
    "jobs",
    "audit_log",
    "consents",
    "company_members",
    "companies",
    "student_profiles",
    "users",
]


def pytest_asyncio_loop_factories(config, item):
    # psycopg async cannot use Windows' default ProactorEventLoop (see app/core/loop.py).
    return {"selector": selector_event_loop}


# ---- Test database --------------------------------------------------------------------------


def _test_db_url() -> str | None:
    base = Settings().database_url
    if not base:
        return None
    url = make_url(base)
    if url.host not in ("localhost", "127.0.0.1", "::1"):
        # Never create or wipe databases on a remote server (e.g. Supabase).
        return None
    if not (url.database or "").endswith("_test"):
        url = url.set(database=f"{url.database}_test")
    return url.render_as_string(hide_password=False)


TEST_DB_URL = _test_db_url()
if TEST_DB_URL:
    os.environ["DATABASE_URL"] = TEST_DB_URL
get_settings.cache_clear()
db_session.get_engine.cache_clear()
db_session.get_sessionmaker.cache_clear()


def _plain(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


@pytest.fixture(scope="session")
def database() -> str:
    if not TEST_DB_URL:
        pytest.skip("DATABASE_URL must point at a local Postgres to run database tests")
    url = make_url(TEST_DB_URL)
    admin_url = _plain(url.set(database="postgres").render_as_string(hide_password=False))
    try:
        with psycopg.connect(admin_url, autocommit=True, connect_timeout=5) as conn:
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (url.database,)
            ).fetchone()
            if not exists:
                conn.execute(f'CREATE DATABASE "{url.database}"')
    except psycopg.OperationalError:
        pytest.skip("Postgres not reachable (start it with: docker compose up -d db)")

    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "app" / "db" / "migrations"))
    command.upgrade(cfg, "head")
    return TEST_DB_URL


@pytest.fixture
def db(database):
    yield database
    with psycopg.connect(_plain(database), autocommit=True) as conn:
        conn.execute(f"TRUNCATE {', '.join(TABLES)} CASCADE")


# ---- Fake identity provider and storage -----------------------------------------------------

_PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
_OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


def user_id_for(email: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"test-user:{email.lower()}")


def make_token(
    email: str,
    *,
    sub: str | None = None,
    expires_in: int = 3600,
    issuer: str = ISSUER,
    audience: str = "authenticated",
    role: str = "authenticated",
    key=None,
    algorithm: str = "ES256",
    **extra,
) -> str:
    now = int(time.time())
    payload = {
        "sub": sub or str(user_id_for(email)),
        "email": email,
        "aud": audience,
        "iss": issuer,
        "role": role,
        "iat": now,
        "exp": now + expires_in,
        **extra,
    }
    return jwt.encode(payload, key or _PRIVATE_KEY, algorithm=algorithm)


def auth(email: str, **kwargs) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(email, **kwargs)}"}


class FakeAuthProvider:
    def __init__(self) -> None:
        self.unconfirmed: set[str] = set()

    async def is_email_confirmed(self, access_token: str) -> bool:
        email = jwt.decode(access_token, options={"verify_signature": False})["email"]
        return email.lower() not in self.unconfirmed


class FakeStorage:
    def __init__(self) -> None:
        self.files: dict[tuple[str, str], bytes] = {}
        self.fail = False

    async def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        if self.fail:
            raise StorageError("simulated failure")
        self.files[(bucket, path)] = data

    async def delete(self, bucket: str, path: str) -> None:
        self.files.pop((bucket, path), None)

    async def signed_url(self, bucket: str, path: str, expires_in: int) -> str:
        if (bucket, path) not in self.files:
            raise StorageError("not found")
        return f"https://storage.test/{bucket}/{path}?expires={expires_in}"


@pytest.fixture
def fake_auth() -> FakeAuthProvider:
    return FakeAuthProvider()


@pytest.fixture
def fake_storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def app(fake_auth, fake_storage):
    application = create_app()
    verifier = TokenVerifier(issuer=ISSUER, key_for_token=lambda _t: _PRIVATE_KEY.public_key())
    application.dependency_overrides[get_token_verifier] = lambda: verifier
    application.dependency_overrides[get_auth_provider] = lambda: fake_auth
    application.dependency_overrides[get_storage] = lambda: fake_storage

    # A route that only approved companies may call, to test the approval gate before
    # Phase 2 adds real company features.
    probe = APIRouter()

    @probe.get("/api/v1/_test/approved-company-only")
    async def _approved_only(
        ctx: Annotated[CompanyContext, Depends(require_approved_company)],
    ):
        return {"company_id": str(ctx.company.id)}

    application.include_router(probe)
    return application


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# ---- Helpers to put users in a given state --------------------------------------------------

CONSENTS = {"consents": [{"type": "terms", "version": "2026-12-16"},
                         {"type": "privacy", "version": "2026-12-16"}]}  # fmt: skip


async def accept_terms(client, email: str) -> None:
    r = await client.post("/api/v1/consents", json=CONSENTS, headers=auth(email))
    assert r.status_code == 204, r.text


async def make_student(client, email: str, **profile) -> dict:
    await accept_terms(client, email)
    body = {"full_name": "Asha Student", **profile}
    r = await client.put("/api/v1/students/me", json=body, headers=auth(email))
    assert r.status_code == 200, r.text
    return r.json()


async def make_company(client, email: str, name: str = "Acme Labs") -> dict:
    await accept_terms(client, email)
    body = {"name": name, "website": "https://acme.example.com"}
    r = await client.post("/api/v1/companies", json=body, headers=auth(email))
    assert r.status_code == 201, r.text
    return r.json()


async def approve(client, company_id: str) -> None:
    r = await client.post(
        f"/api/v1/admin/companies/{company_id}/approve", headers=auth(ADMIN_EMAIL)
    )
    assert r.status_code == 200, r.text


# ---- Phase 2 helpers ------------------------------------------------------------------------

PDF = b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\ntrailer << >>\n%%EOF\n"

JOB = {
    "title": "Machine Learning Intern",
    "description": "Work with our team on ranking models. You will write Python and SQL daily.",
    "required_skills": ["Python", "SQL", "PyTorch"],
    "experience_level": "fresher",
    "job_type": "internship",
    "work_mode": "hybrid",
    "location": "Bengaluru",
    "stipend_min": 20000,
    "stipend_max": 30000,
}


async def make_applicant(client, email: str, **profile) -> dict:
    """A student with a profile and a resume, ready to apply."""
    p = await make_student(client, email, **profile)
    files = {"file": ("cv.pdf", PDF, "application/pdf")}
    r = await client.post("/api/v1/students/me/resume", files=files, headers=auth(email))
    assert r.status_code == 200, r.text
    return p


async def make_approved_company(client, email: str, name: str = "Acme Labs") -> dict:
    company = await make_company(client, email, name=name)
    await approve(client, company["id"])
    return company


async def create_job(client, email: str, **overrides) -> dict:
    r = await client.post("/api/v1/jobs", json={**JOB, **overrides}, headers=auth(email))
    assert r.status_code == 201, r.text
    return r.json()


async def publish(client, email: str, job_id: str) -> dict:
    r = await client.post(f"/api/v1/jobs/{job_id}/publish", headers=auth(email))
    assert r.status_code == 200, r.text
    return r.json()


async def make_live_job(client, email: str, **overrides) -> dict:
    """An approved company (created if needed) with one published job."""
    me = (await client.get("/api/v1/me", headers=auth(email))).json()
    if not me.get("company"):
        await make_approved_company(client, email, name=f"Company of {email}")
    job = await create_job(client, email, **overrides)
    return await publish(client, email, job["id"])


async def apply(client, email: str, job_id: str):
    return await client.post(f"/api/v1/jobs/{job_id}/apply", headers=auth(email))
