import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db import session as db_session
from app.routers import health


async def test_health_ok_when_database_up(client, monkeypatch):
    async def _up() -> bool:
        return True

    monkeypatch.setattr(health, "check_database", _up)
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


async def test_health_503_when_database_down(client, monkeypatch):
    async def _down() -> bool:
        return False

    monkeypatch.setattr(health, "check_database", _down)
    r = await client.get("/health")
    assert r.status_code == 503
    assert r.json()["database"] == "unreachable"


def test_database_url_driver_is_normalised():
    s = Settings(database_url="postgres://u:p@h:5432/d", _env_file=None)
    assert s.database_url == "postgresql+psycopg://u:p@h:5432/d"


def test_cors_origins_parsed():
    s = Settings(cors_origins="http://a.com, http://b.com ,", _env_file=None)
    assert s.cors_origin_list == ["http://a.com", "http://b.com"]


@pytest.mark.db
async def test_health_against_real_database(client, db_available):
    r = await client.get("/health")
    assert r.status_code == 200
    await db_session.get_engine().dispose()


@pytest.mark.db
async def test_pgvector_extension_installed(db_available):
    """Requires `alembic upgrade head` to have run (CI does this before pytest)."""
    async with db_session.get_engine().connect() as conn:
        found = await conn.scalar(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'"))
    await db_session.get_engine().dispose()
    assert found == 1
