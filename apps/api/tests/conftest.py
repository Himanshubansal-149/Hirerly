import os

import pytest
from httpx import ASGITransport, AsyncClient

# Settings still load the repo .env (for DATABASE_URL); APP_ENV marks this as a test run.
os.environ.setdefault("APP_ENV", "test")

from app.core.config import get_settings
from app.core.loop import selector_event_loop
from app.db import session as db_session
from app.main import create_app


def pytest_asyncio_loop_factories(config, item):
    # psycopg async cannot use Windows' default ProactorEventLoop (see app/core/loop.py).
    return {"selector": selector_event_loop}


@pytest.fixture
async def client():
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def db_available() -> bool:
    if not get_settings().database_url:
        pytest.skip("DATABASE_URL not set")
    ok = await db_session.check_database()
    # Dispose so each test's event loop gets a fresh pool.
    await db_session.get_engine().dispose()
    if not ok:
        pytest.skip(
            "Postgres not reachable at DATABASE_URL (start it with: docker compose up -d db)"
        )
    return ok
