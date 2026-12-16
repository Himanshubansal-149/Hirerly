"""Database-level guarantees that every future migration must keep."""

import psycopg

from tests.conftest import _plain


def _query(db, sql):
    with psycopg.connect(_plain(db)) as conn:
        return conn.execute(sql).fetchall()


def test_pgvector_is_installed(db):
    assert _query(db, "SELECT 1 FROM pg_extension WHERE extname = 'vector'") == [(1,)]


def test_every_table_has_row_level_security(db):
    rows = _query(
        db,
        "SELECT relname FROM pg_class "
        "WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND NOT relrowsecurity",
    )
    assert rows == [], f"tables without RLS: {rows}"


def test_every_table_with_updated_at_has_trigger(db):
    rows = _query(
        db,
        """
        SELECT c.table_name FROM information_schema.columns c
        WHERE c.table_schema = 'public' AND c.column_name = 'updated_at'
          AND NOT EXISTS (
            SELECT 1 FROM information_schema.triggers t
            WHERE t.event_object_table = c.table_name
              AND t.trigger_name = c.table_name || '_set_updated_at')
        """,
    )
    assert rows == [], f"tables missing updated_at trigger: {rows}"
