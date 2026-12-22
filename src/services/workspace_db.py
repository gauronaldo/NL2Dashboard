"""Dual database adapter for Workspace metadata: NeonDB PostgreSQL (production) or SQLite (local/tests)."""

from __future__ import annotations

import sqlite3
from typing import Any

import psycopg

_PG_INITIALIZED_DSNS: set[str] = set()


class DualRow(dict):
    """Row supporting both column-name lookup (`row['id']`) and positional indexing (`row[0]`)."""

    def __init__(self, columns: list[str], values: tuple[Any, ...]):
        super().__init__(zip(columns, values, strict=True))
        self._values = values

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def dual_row_factory(cursor: psycopg.Cursor[Any]):
    """psycopg row_factory returning DualRow objects."""
    if cursor.description is None:
        return lambda values: values
    columns = [col.name for col in cursor.description]
    return lambda values: DualRow(columns, values)


def is_postgres_dsn(dsn: str | None) -> bool:
    """True when the configured DATABASE_URL targets PostgreSQL / NeonDB."""
    return bool(dsn and dsn.strip().lower().startswith(("postgresql://", "postgres://")))


def translate_sql_to_pg(sql: str) -> str:
    """Translate SQLite-style `?` placeholders and `BEGIN IMMEDIATE` to PostgreSQL syntax."""
    stripped = sql.strip().upper()
    if stripped == "BEGIN IMMEDIATE":
        return "BEGIN"
    out: list[str] = []
    in_single_quote = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            if in_single_quote and i + 1 < len(sql) and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_single_quote = not in_single_quote
            out.append(ch)
        elif ch == "?" and not in_single_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class PgDatabase:
    """Thin psycopg connection wrapper matching the sqlite3.Connection subset used by workspace.py."""

    def __init__(self, conn: psycopg.Connection[Any]):
        self._conn = conn

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> psycopg.Cursor[Any]:
        pg_sql = translate_sql_to_pg(sql)
        return self._conn.execute(pg_sql, params or None)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


PG_SCHEMA_STATEMENTS = (
    "CREATE SCHEMA IF NOT EXISTS workspace",
    "SET search_path TO workspace, public",
    "CREATE TABLE IF NOT EXISTS workspace.users(id TEXT PRIMARY KEY,email TEXT UNIQUE,name TEXT,password TEXT)",
    "CREATE TABLE IF NOT EXISTS workspace.tokens(token TEXT PRIMARY KEY,user_id TEXT,expires DOUBLE PRECISION)",
    "CREATE TABLE IF NOT EXISTS workspace.account_action_tokens(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,purpose TEXT NOT NULL,expires_at DOUBLE PRECISION NOT NULL,UNIQUE(user_id,purpose))",
    "CREATE TABLE IF NOT EXISTS workspace.account_verifications(user_id TEXT PRIMARY KEY,verified_at DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workspace.account_rate_events(bucket TEXT NOT NULL,occurred_at DOUBLE PRECISION NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_account_rate_bucket_time ON workspace.account_rate_events(bucket,occurred_at)",
    "CREATE INDEX IF NOT EXISTS idx_account_rate_time ON workspace.account_rate_events(occurred_at)",
    "CREATE TABLE IF NOT EXISTS workspace.llm_usage(user_id TEXT NOT NULL,called_at DOUBLE PRECISION NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_llm_usage_user_time ON workspace.llm_usage(user_id,called_at)",
    "CREATE INDEX IF NOT EXISTS idx_llm_usage_time ON workspace.llm_usage(called_at)",
    "CREATE TABLE IF NOT EXISTS workspace.llm_active(user_id TEXT PRIMARY KEY,reservation TEXT NOT NULL,expires_at DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workspace.projects(id TEXT PRIMARY KEY,name TEXT,owner_id TEXT,created_at DOUBLE PRECISION)",
    "CREATE TABLE IF NOT EXISTS workspace.members(project_id TEXT,user_id TEXT,role TEXT,approve INTEGER,region TEXT,PRIMARY KEY(project_id,user_id))",
    "CREATE TABLE IF NOT EXISTS workspace.dashboards(id TEXT PRIMARY KEY,project_id TEXT,title TEXT,draft TEXT,published TEXT,version INTEGER DEFAULT 0,widgets TEXT,created_by TEXT,updated_at DOUBLE PRECISION,draft_dirty INTEGER DEFAULT 0,draft_revision INTEGER DEFAULT 0)",
    "ALTER TABLE workspace.dashboards ADD COLUMN IF NOT EXISTS draft_dirty INTEGER DEFAULT 0",
    "ALTER TABLE workspace.dashboards ADD COLUMN IF NOT EXISTS draft_revision INTEGER DEFAULT 0",
    "CREATE TABLE IF NOT EXISTS workspace.versions(dashboard_id TEXT,version INTEGER,output TEXT,author TEXT,approved_by TEXT,approved_at DOUBLE PRECISION,PRIMARY KEY(dashboard_id,version))",
    "CREATE TABLE IF NOT EXISTS workspace.clarifications(dashboard_id TEXT,user_id TEXT,version INTEGER,state TEXT,question TEXT,PRIMARY KEY(dashboard_id,user_id))",
    "CREATE TABLE IF NOT EXISTS workspace.sources(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,credentials TEXT,metadata TEXT NOT NULL,schema_name TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workspace.semantic_drafts(source_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, model TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workspace.semantic_versions(source_id TEXT NOT NULL, version INTEGER NOT NULL, model TEXT NOT NULL, author TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, PRIMARY KEY(source_id,version))",
    "CREATE TABLE IF NOT EXISTS workspace.source_revalidation(source_id TEXT PRIMARY KEY)",
    "CREATE TABLE IF NOT EXISTS workspace.dashboard_sources(dashboard_id TEXT PRIMARY KEY,source_id TEXT NOT NULL,semantic_version INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workspace.dashboard_messages(id BIGSERIAL PRIMARY KEY,dashboard_id TEXT NOT NULL,author TEXT NOT NULL,role TEXT NOT NULL,text TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workspace.dashboard_artifacts(id TEXT PRIMARY KEY,dashboard_id TEXT NOT NULL,project_id TEXT NOT NULL,version INTEGER NOT NULL,title TEXT NOT NULL,payload TEXT NOT NULL,published_by TEXT NOT NULL,published_at DOUBLE PRECISION NOT NULL,UNIQUE(dashboard_id,version))",
    "CREATE TABLE IF NOT EXISTS workspace.dashboard_shares(id TEXT PRIMARY KEY,dashboard_id TEXT NOT NULL,project_id TEXT NOT NULL,artifact_version INTEGER NOT NULL,share_type TEXT NOT NULL,target_user_id TEXT,token_hash TEXT UNIQUE,scope_region TEXT,snapshot_payload TEXT NOT NULL,created_by TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL,expires_at DOUBLE PRECISION,revoked_at DOUBLE PRECISION)",
    "CREATE TABLE IF NOT EXISTS workspace.dashboard_schedules(id TEXT PRIMARY KEY,dashboard_id TEXT NOT NULL,project_id TEXT NOT NULL,cron_label TEXT NOT NULL,scope_region TEXT,last_run_at DOUBLE PRECISION,last_status TEXT,last_anomalies INTEGER DEFAULT 0,created_by TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL,enabled INTEGER DEFAULT 1)",
    "CREATE TABLE IF NOT EXISTS workspace.project_audit_logs(id BIGSERIAL PRIMARY KEY,project_id TEXT NOT NULL,actor_email TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS workspace.workspace_migrations(name TEXT PRIMARY KEY, applied_at DOUBLE PRECISION NOT NULL)",
)


def open_pg_workspace(dsn: str, connect_timeout: int = 10) -> PgDatabase:
    """Open a NeonDB / PostgreSQL connection scoped to the `workspace` schema."""
    conn = psycopg.connect(dsn, connect_timeout=connect_timeout, row_factory=dual_row_factory)
    if dsn not in _PG_INITIALIZED_DSNS:
        for stmt in PG_SCHEMA_STATEMENTS:
            conn.execute(stmt)
        conn.commit()
        _PG_INITIALIZED_DSNS.add(dsn)
    else:
        conn.execute("SET search_path TO workspace, public")
    return PgDatabase(conn)


def sqlite_integrity_error_types() -> tuple[type[BaseException], ...]:
    """Return IntegrityError classes across both sqlite3 and psycopg."""
    return (sqlite3.IntegrityError, psycopg.errors.UniqueViolation, psycopg.errors.IntegrityError)
