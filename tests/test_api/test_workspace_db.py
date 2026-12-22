"""Unit tests for the dual SQLite / NeonDB PostgreSQL workspace adapter."""

from src.services import workspace_db


def test_translate_sql_to_pg_preserves_quoted_question_marks():
    sql = "SELECT * FROM users WHERE email=? AND note='why?' AND id=?"
    assert workspace_db.translate_sql_to_pg(sql) == "SELECT * FROM users WHERE email=%s AND note='why?' AND id=%s"
    assert workspace_db.translate_sql_to_pg("BEGIN IMMEDIATE") == "BEGIN"


def test_dual_row_supports_name_and_positional_lookup():
    row = workspace_db.DualRow(["id", "email"], ("u1", "a@b.vn"))
    assert row["id"] == "u1"
    assert row["email"] == "a@b.vn"
    assert row[0] == "u1"
    assert row[1] == "a@b.vn"


def test_is_postgres_dsn():
    assert workspace_db.is_postgres_dsn("postgresql://user:pass@host/db?sslmode=require") is True
    assert workspace_db.is_postgres_dsn("postgres://user:pass@host/db") is True
    assert workspace_db.is_postgres_dsn("sqlite:///./data/app.db") is False
    assert workspace_db.is_postgres_dsn("") is False


def test_open_pg_workspace_initializes_workspace_schema_once(monkeypatch):
    executed = []
    commits = []

    class FakeConn:
        def execute(self, sql, params=None):
            executed.append((sql, params))
            return self

        def commit(self):
            commits.append(True)

        def rollback(self):
            pass

        def close(self):
            pass

    workspace_db._PG_INITIALIZED_DSNS.clear()
    monkeypatch.setattr(workspace_db.psycopg, "connect", lambda *a, **kw: FakeConn())

    dsn = "postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require"
    db1 = workspace_db.open_pg_workspace(dsn, connect_timeout=10)
    assert any("CREATE SCHEMA IF NOT EXISTS workspace" in sql for sql, _ in executed)
    assert len(commits) == 1
    db1.execute("SELECT 1 FROM users WHERE id=?", ("u1",))
    assert executed[-1] == ("SELECT 1 FROM users WHERE id=%s", ("u1",))

    executed.clear()
    workspace_db.open_pg_workspace(dsn, connect_timeout=10)
    assert executed == [("SET search_path TO workspace, public", None)]
