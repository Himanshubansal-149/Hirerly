from app.core.config import Settings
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


async def test_health_against_real_database(client, db):
    r = await client.get("/health")
    assert r.status_code == 200


def test_database_url_driver_is_normalised():
    s = Settings(database_url="postgres://u:p@h:5432/d", _env_file=None)
    assert s.database_url == "postgresql+psycopg://u:p@h:5432/d"


def test_cors_origins_parsed():
    s = Settings(cors_origins="http://a.com, http://b.com ,", _env_file=None)
    assert s.cors_origin_list == ["http://a.com", "http://b.com"]


def test_supabase_url_rest_suffix_is_removed():
    s = Settings(supabase_url="https://abc.supabase.co/rest/v1/", _env_file=None)
    assert s.supabase_url == "https://abc.supabase.co"
    assert s.supabase_jwks_url == "https://abc.supabase.co/auth/v1/.well-known/jwks.json"
