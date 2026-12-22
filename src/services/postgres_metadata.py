"""Inspect the tables and relationships available to a PostgreSQL reader."""

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from src.config import get_settings


def inspect_schema(connection_info: dict, schema: str) -> dict:
    """Read catalog metadata using the same credentials used for dashboard queries."""
    settings = get_settings()
    with psycopg.connect(**connection_info, connect_timeout=settings.warehouse_connect_timeout, row_factory=dict_row) as connection:
        connection.read_only = True
        connection.execute("SELECT set_config('statement_timeout', %s, true)", (str(settings.warehouse_timeout_ms),))
        return inspect_connection(connection, schema)


def inspect_connection(connection, schema: str) -> dict:
    """Inspect metadata within the caller's transaction."""
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """SELECT rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = current_user"""
        )
        role = cursor.fetchone()
        if not role or any(role.values()):
            raise ValueError("Tài khoản nguồn phải chỉ có quyền đọc.")
        cursor.execute(
            """SELECT EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = %s AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
                  AND (has_table_privilege(c.oid, 'INSERT') OR has_table_privilege(c.oid, 'UPDATE')
                       OR has_table_privilege(c.oid, 'DELETE') OR has_table_privilege(c.oid, 'TRUNCATE'))
            ) AS can_write""",
            (schema,),
        )
        if cursor.fetchone()["can_write"]:
            raise ValueError("Tài khoản nguồn có quyền ghi trong schema được chọn.")
        cursor.execute(
            """
            SELECT c.table_name, c.column_name, c.data_type, c.ordinal_position,
                   c.is_nullable
            FROM information_schema.columns c
            JOIN information_schema.tables t
              ON t.table_schema = c.table_schema AND t.table_name = c.table_name
            WHERE c.table_schema = %s AND t.table_type IN ('BASE TABLE', 'VIEW')
              AND has_table_privilege(format('%%I.%%I', c.table_schema, c.table_name), 'SELECT')
            ORDER BY c.table_name, c.ordinal_position
            """,
            (schema,),
        )
        columns = cursor.fetchall()
        cursor.execute(
            """
            SELECT con.conname AS constraint_name, tbl.relname AS table_name,
                   col.attname AS column_name, target.relname AS referenced_table,
                   target_col.attname AS referenced_column
            FROM pg_constraint con
            JOIN pg_class tbl ON tbl.oid = con.conrelid
            JOIN pg_namespace ns ON ns.oid = tbl.relnamespace
            JOIN pg_class target ON target.oid = con.confrelid
            JOIN pg_namespace target_ns ON target_ns.oid = target.relnamespace
            JOIN LATERAL unnest(con.conkey, con.confkey) WITH ORDINALITY
              AS keys(source_key, target_key, position) ON true
            JOIN pg_attribute col ON col.attrelid = tbl.oid AND col.attnum = keys.source_key
            JOIN pg_attribute target_col ON target_col.attrelid = target.oid AND target_col.attnum = keys.target_key
            WHERE ns.nspname = %s AND target_ns.oid = ns.oid AND con.contype = 'f'
              AND has_table_privilege(tbl.oid, 'SELECT') AND has_table_privilege(target.oid, 'SELECT')
            ORDER BY tbl.relname, con.conname, keys.position
            """,
            (schema,),
        )
        relationships = cursor.fetchall()
        cursor.execute(
            """
            SELECT tbl.relname AS table_name, col.attname AS column_name
            FROM pg_constraint con
            JOIN pg_class tbl ON tbl.oid = con.conrelid
            JOIN pg_namespace ns ON ns.oid = tbl.relnamespace
            JOIN LATERAL unnest(con.conkey) WITH ORDINALITY AS keys(key, position) ON true
            JOIN pg_attribute col ON col.attrelid = tbl.oid AND col.attnum = keys.key
            WHERE ns.nspname = %s AND con.contype = 'p' AND has_table_privilege(tbl.oid, 'SELECT')
            ORDER BY tbl.relname, keys.position
            """,
            (schema,),
        )
        primary_keys = cursor.fetchall()
        if not columns:
            raise ValueError("Schema không có bảng hoặc view được cấp quyền đọc.")
        tables = {}
        for column in columns:
            tables.setdefault(column["table_name"], []).append(column)
        for table in tables:
            cursor.execute(sql.SQL("SELECT 1 FROM {}.{} LIMIT 0").format(
                sql.Identifier(schema), sql.Identifier(table)
            ))
        return {"schema": schema, "tables": tables, "primary_keys": primary_keys, "relationships": relationships}
