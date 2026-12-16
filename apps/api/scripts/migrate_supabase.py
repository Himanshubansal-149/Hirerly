"""Apply database migrations to the Supabase (production) database.

Reads SUPABASE_DATABASE_URL from the repo-root .env, so the URL never has to be typed or
printed. Usage (from the repo root):  pnpm db:migrate:supabase
"""

import os
import sys
from pathlib import Path

from dotenv import dotenv_values

API_DIR = Path(__file__).resolve().parents[1]
url = (dotenv_values(API_DIR.parent.parent / ".env").get("SUPABASE_DATABASE_URL") or "").strip()
if not url:
    sys.exit("SUPABASE_DATABASE_URL is not set in .env")
os.environ["DATABASE_URL"] = url

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

cfg = Config(str(API_DIR / "alembic.ini"))
cfg.set_main_option("script_location", str(API_DIR / "app" / "db" / "migrations"))
command.upgrade(cfg, "head")
print("Supabase database is up to date.")
