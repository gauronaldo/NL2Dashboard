"""Authenticated workspace with versioned dashboards and a local PostgreSQL source."""

import hashlib
import json
import logging
import math
import os
import secrets
import smtplib
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.conninfo import conninfo_to_dict
from pydantic import BaseModel, Field

from src.agents.chart_advisor import ChartKind, advise_chart
from src.agents.dashboard_graph import plan_turn
from src.agents.semantic_dashboard import plan_semantic_turn
from src.agents.semantic_edit import edit_semantic_model
from src.config import get_settings
from src.services.account_mail import is_account_mail_configured, send_account_link
from src.services.account_rate_limit import AccountRateLimitError, check_account_rate
from src.services.account_tokens import issue_account_token, reset_password, verify_email
from src.services.analytics_insights import analyze_series, format_vi_number
from src.services.dashboard_lab import LabError, catalog
from src.services.dashboard_postgres import execute_plan
from src.services.llm_quota import QuotaExceededError, finish_llm_call, reserve_llm_call
from src.services.postgres_metadata import inspect_schema
from src.services.query_guard import QueryGuardError, enforce_rls_scope
from src.services.semantic_model import ColumnRef, SemanticModel, validate_model
from src.services.semantic_query import available_quarters, preview_metric
from src.services.source_credentials import decrypt_connection, encrypt_connection
from src.services.workspace_db import is_postgres_dsn, open_pg_workspace, sqlite_integrity_error_types
from src.services.workspace_governance import (
    generate_share_token,
    hash_share_token,
    record_audit,
    sanitize_artifact_payload,
    sanitize_output,
    sanitize_widget,
)

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "workspace.sqlite3"
DB = DEFAULT_DB
_DEFAULT_SEND_ACCOUNT_LINK = send_account_link
router = APIRouter(prefix="/workspace", tags=["Workspace"])
logger = logging.getLogger(__name__)


@contextmanager
def database():
    settings = get_settings()
    if DB == DEFAULT_DB and is_postgres_dsn(settings.database_url):
        conn = open_pg_workspace(settings.database_url, connect_timeout=settings.warehouse_connect_timeout)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
        return

    db_path = Path(settings.workspace_db_path) if DB == DEFAULT_DB else DB
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    existing = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('dashboards','sources')").fetchall()
    tables = {row["name"] for row in existing}
    if "dashboards" in tables and "sources" not in tables:
        conn.execute("BEGIN IMMEDIATE")
        source_table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sources'").fetchone()
        backup = db_path.with_name(db_path.stem + ".before_sources.sqlite3")
        if not source_table and not backup.exists():
            temporary = backup.with_suffix(backup.suffix + ".tmp")
            try:
                with closing(sqlite3.connect(db_path)) as reader, closing(sqlite3.connect(temporary)) as destination:
                    reader.backup(destination)
                os.replace(temporary, backup)
            except BaseException:
                temporary.unlink(missing_ok=True)
                conn.rollback()
                conn.close()
                raise
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,name TEXT,password TEXT);
    CREATE TABLE IF NOT EXISTS tokens(token TEXT PRIMARY KEY,user_id TEXT,expires REAL);
    CREATE TABLE IF NOT EXISTS account_action_tokens(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,purpose TEXT NOT NULL,expires_at REAL NOT NULL,UNIQUE(user_id,purpose));
    CREATE TABLE IF NOT EXISTS account_verifications(user_id TEXT PRIMARY KEY,verified_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS account_rate_events(bucket TEXT NOT NULL,occurred_at REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_account_rate_bucket_time ON account_rate_events(bucket,occurred_at);
    CREATE INDEX IF NOT EXISTS idx_account_rate_time ON account_rate_events(occurred_at);
    CREATE TABLE IF NOT EXISTS llm_usage(user_id TEXT NOT NULL,called_at REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_llm_usage_user_time ON llm_usage(user_id,called_at);
    CREATE INDEX IF NOT EXISTS idx_llm_usage_time ON llm_usage(called_at);
    CREATE TABLE IF NOT EXISTS llm_active(user_id TEXT PRIMARY KEY,reservation TEXT NOT NULL,expires_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT,owner_id TEXT,created_at REAL);
    CREATE TABLE IF NOT EXISTS members(project_id TEXT,user_id TEXT,role TEXT,approve INTEGER,region TEXT,PRIMARY KEY(project_id,user_id));
    CREATE TABLE IF NOT EXISTS dashboards(id TEXT PRIMARY KEY,project_id TEXT,title TEXT,draft TEXT,published TEXT,version INTEGER DEFAULT 0,widgets TEXT,created_by TEXT,updated_at REAL);
    CREATE TABLE IF NOT EXISTS versions(dashboard_id TEXT,version INTEGER,output TEXT,author TEXT,approved_by TEXT,approved_at REAL,PRIMARY KEY(dashboard_id,version));
    CREATE TABLE IF NOT EXISTS clarifications(dashboard_id TEXT,user_id TEXT,version INTEGER,state TEXT,question TEXT,PRIMARY KEY(dashboard_id,user_id));
    CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,credentials TEXT,metadata TEXT NOT NULL,schema_name TEXT NOT NULL,created_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS semantic_drafts(source_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, model TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS semantic_versions(source_id TEXT NOT NULL, version INTEGER NOT NULL, model TEXT NOT NULL, author TEXT NOT NULL, created_at REAL NOT NULL, PRIMARY KEY(source_id,version));
    CREATE TABLE IF NOT EXISTS source_revalidation(source_id TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS dashboard_sources(dashboard_id TEXT PRIMARY KEY,source_id TEXT NOT NULL,semantic_version INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS dashboard_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,dashboard_id TEXT NOT NULL,author TEXT NOT NULL,role TEXT NOT NULL,text TEXT NOT NULL,created_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS dashboard_artifacts(id TEXT PRIMARY KEY,dashboard_id TEXT NOT NULL,project_id TEXT NOT NULL,version INTEGER NOT NULL,title TEXT NOT NULL,payload TEXT NOT NULL,published_by TEXT NOT NULL,published_at REAL NOT NULL,UNIQUE(dashboard_id,version));
    CREATE TABLE IF NOT EXISTS dashboard_shares(id TEXT PRIMARY KEY,dashboard_id TEXT NOT NULL,project_id TEXT NOT NULL,artifact_version INTEGER NOT NULL,share_type TEXT NOT NULL,target_user_id TEXT,token_hash TEXT UNIQUE,scope_region TEXT,snapshot_payload TEXT NOT NULL,created_by TEXT NOT NULL,created_at REAL NOT NULL,expires_at REAL,revoked_at REAL);
    CREATE TABLE IF NOT EXISTS dashboard_schedules(id TEXT PRIMARY KEY,dashboard_id TEXT NOT NULL,project_id TEXT NOT NULL,cron_label TEXT NOT NULL,scope_region TEXT,last_run_at REAL,last_status TEXT,last_anomalies INTEGER DEFAULT 0,created_by TEXT NOT NULL,created_at REAL NOT NULL,enabled INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS project_audit_logs(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id TEXT NOT NULL,actor_email TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,created_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS workspace_migrations(name TEXT PRIMARY KEY, applied_at REAL NOT NULL);
    """)
    for table, columns in (
        ("projects", (("owner_id", "TEXT"), ("created_at", "REAL"))),
        (
            "dashboards",
            (
                ("widgets", "TEXT"),
                ("created_by", "TEXT"),
                ("updated_at", "REAL"),
                ("draft_dirty", "INTEGER DEFAULT 0"),
                ("draft_revision", "INTEGER DEFAULT 0"),
            ),
        ),
    ):
        existing_cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for col_name, col_type in columns:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")
    try:
        migrate_legacy_dashboard_sources(conn)
        migrate_omni_workspace_v2(conn)
    except BaseException:
        conn.close()
        raise
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def migrate_legacy_dashboard_sources(conn):
    """Link pre-source dashboards to their immutable, original warehouse catalog."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT 1 FROM workspace_migrations WHERE name='legacy_source_v1'").fetchone():
            conn.commit()
            return
        projects = conn.execute("""SELECT DISTINCT d.project_id FROM dashboards d
                                   LEFT JOIN dashboard_sources s ON s.dashboard_id=d.id
                                   WHERE s.dashboard_id IS NULL""").fetchall()
        if projects:
            backup = DB.with_name(DB.stem + ".before_legacy_links.sqlite3")
            if backup.exists():
                backup = DB.with_name(DB.stem + ".before_legacy_links." + secrets.token_hex(6) + ".sqlite3")
            temporary = backup.with_suffix(backup.suffix + ".tmp")
            try:
                with closing(sqlite3.connect(DB)) as reader, closing(sqlite3.connect(temporary)) as destination:
                    reader.backup(destination)
                os.replace(temporary, backup)
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
            legacy_catalog = json.dumps({"catalog_version": 1, "catalog": catalog()}, ensure_ascii=False)
            for project in projects:
                source_id = secrets.token_hex(16)
                conn.execute("INSERT INTO sources VALUES(?,?,?,?,?,?,?,?)",
                             (source_id, project["project_id"], "Bất động sản mẫu · catalog v1", "legacy_sample",
                              None, legacy_catalog, "public", time.time()))
                conn.execute("INSERT INTO semantic_versions VALUES(?,?,?,?,?)",
                             (source_id, 1, legacy_catalog, "migration", time.time()))
                conn.execute("""INSERT INTO dashboard_sources(dashboard_id,source_id,semantic_version)
                                SELECT d.id,?,1 FROM dashboards d LEFT JOIN dashboard_sources s ON s.dashboard_id=d.id
                                WHERE d.project_id=? AND s.dashboard_id IS NULL""", (source_id, project["project_id"]))
        conn.execute("INSERT INTO workspace_migrations VALUES(?,?)", ("legacy_source_v1", time.time()))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def migrate_omni_workspace_v2(conn):
    """Backfill immutable project owners and published dashboard artifacts safely."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT 1 FROM workspace_migrations WHERE name='omni_workspace_v2'").fetchone():
            conn.commit()
            return
        projects_missing_owner = conn.execute("SELECT id FROM projects WHERE owner_id IS NULL").fetchall()
        for project in projects_missing_owner:
            owner_row = conn.execute(
                "SELECT user_id FROM members WHERE project_id=? ORDER BY CASE role WHEN 'owner' THEN 0 WHEN 'admin' THEN 1 WHEN 'editor' THEN 2 ELSE 3 END LIMIT 1",
                (project["id"],),
            ).fetchone()
            if owner_row:
                conn.execute("UPDATE projects SET owner_id=?, created_at=COALESCE(created_at, ?) WHERE id=?",
                             (owner_row["user_id"], time.time(), project["id"]))
                conn.execute("UPDATE members SET role='owner', approve=1, region=NULL WHERE project_id=? AND user_id=?",
                             (project["id"], owner_row["user_id"]))
        published_rows = conn.execute(
            "SELECT id, project_id, title, published, widgets FROM dashboards WHERE published IS NOT NULL"
        ).fetchall()
        for row in published_rows:
            try:
                pub = json.loads(row["published"])
                version = int(pub.get("version") or 1)
                if conn.execute(
                    "SELECT 1 FROM dashboard_artifacts WHERE dashboard_id=? AND version=?",
                    (row["id"], version),
                ).fetchone():
                    continue
                ver_row = conn.execute(
                    "SELECT approved_by, approved_at FROM versions WHERE dashboard_id=? AND version=?",
                    (row["id"], version),
                ).fetchone()
                widgets = json.loads(row["widgets"]) if row["widgets"] else pub.get("widgets")
                artifact = sanitize_artifact_payload(
                    pub,
                    dashboard_id=row["id"],
                    title=row["title"],
                    version=version,
                    published_by=(ver_row["approved_by"] if ver_row and ver_row["approved_by"] else "migration"),
                    published_at=(ver_row["approved_at"] if ver_row and ver_row["approved_at"] else time.time()),
                    widgets=widgets,
                )
                conn.execute(
                    "INSERT INTO dashboard_artifacts VALUES(?,?,?,?,?,?,?,?)",
                    (secrets.token_hex(16), row["id"], row["project_id"], version, row["title"],
                     json.dumps(artifact, ensure_ascii=False), artifact["published_by"], artifact["published_at"]),
                )
            except (ValueError, TypeError, KeyError):
                continue
        conn.execute("INSERT INTO workspace_migrations VALUES(?,?)", ("omni_workspace_v2", time.time()))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def deny(message="Bạn không có quyền thực hiện thao tác này.", status=403):
    raise HTTPException(status, detail={"message": message})


def _dashboard_fallback(reason: str) -> dict:
    return {
        "reason": reason,
        "suggestions": [],
        "prompts": [],
        "scope_options": ["Cả năm"] if reason == "no_data" else [],
        "can_open_source": False,
    }


@contextmanager
def model_quota(user_id: str):
    settings = get_settings()
    if not is_postgres_dsn(settings.database_url):
        raise RuntimeError("Public LLM quota requires PostgreSQL")
    with psycopg.connect(settings.database_url, connect_timeout=settings.warehouse_connect_timeout) as lock_connection:
        acquired = lock_connection.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 149))", (user_id,)).fetchone()[0]
        if not acquired:
            raise QuotaExceededError(time.time() + 120)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            reservation = reserve_llm_call(db, user_id)
        try:
            yield
        finally:
            with database() as db:
                db.execute("BEGIN IMMEDIATE")
                finish_llm_call(db, user_id, reservation)


def limit_account_request(request: Request, action: str, email: str) -> None:
    if get_settings().app_env != "production":
        return
    if not is_postgres_dsn(get_settings().database_url):
        raise RuntimeError("Public account rate limits require PostgreSQL")
    ip = request.client.host if request.client else "unknown"
    try:
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            check_account_rate(db, action, ip, email)
    except AccountRateLimitError as exc:
        raise HTTPException(429, detail={"message": "Quá nhiều yêu cầu. Hãy thử lại sau.", "retry_at": exc.retry_at},
                            headers={"Retry-After": str(max(1, math.ceil(exc.retry_at - time.time())))}) from exc


def identity(request: Request):
    token = hashlib.sha256(request.cookies.get("workspace_session", "").encode()).hexdigest()
    with database() as db:
        row = db.execute(
            "SELECT u.id,u.email,u.name, EXISTS(SELECT 1 FROM account_verifications v WHERE v.user_id=u.id) AS email_verified FROM users u JOIN tokens t ON u.id=t.user_id WHERE t.token=? AND t.expires>?",
            (token, time.time()),
        ).fetchone()
    if not row:
        deny("Vui lòng đăng nhập.", 401)
    if get_settings().app_env == "production" and not row["email_verified"]:
        deny("Vui lòng xác minh email.", 403)
    user = dict(row)
    user["email_verified"] = bool(user["email_verified"])
    return user


def membership(db, project_id, user, edit=False, approve=False, admin=False, owner=False):
    row = db.execute("SELECT * FROM members WHERE project_id=? AND user_id=?", (project_id, user["id"])).fetchone()
    if not row:
        deny()
    role = row["role"]
    if owner:
        project = db.execute("SELECT owner_id FROM projects WHERE id=?", (project_id,)).fetchone()
        if role != "owner" or not project or project["owner_id"] != user["id"]:
            deny("Chỉ Chủ project mới có quyền thực hiện thao tác này.")
    if (
        (edit and role == "viewer")
        or (admin and role not in ("owner", "admin"))
        or (approve and not (role in ("owner", "admin") or (role == "editor" and row["approve"])))
    ):
        deny()
    return dict(row)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=10, max_length=200)
    name: str = Field(default="", max_length=100)


class AccountToken(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class PasswordReset(AccountToken):
    password: str = Field(min_length=10, max_length=200)


class AccountEmail(BaseModel):
    email: str = Field(min_length=3, max_length=200)


@router.get("/account/capabilities")
def account_capabilities():
    return {"email_delivery_enabled": is_account_mail_configured()}


@router.post("/account/request-verification")
def request_verification(payload: AccountEmail, request: Request):
    email = payload.email.strip().lower()
    limit_account_request(request, "request_verification", email)
    if send_account_link is _DEFAULT_SEND_ACCOUNT_LINK and not is_account_mail_configured():
        deny("Hệ thống chưa cấu hình máy chủ gửi email (SMTP). Vui lòng liên hệ quản trị viên.", 503)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        user = db.execute("SELECT id FROM users WHERE email=? AND NOT EXISTS (SELECT 1 FROM account_verifications WHERE user_id=users.id)", (email,)).fetchone()
        token = issue_account_token(db, user["id"], "verify_email") if user else None
    if token:
        try:
            send_account_link(email, "verify_email", token)
        except (OSError, smtplib.SMTPException, ValueError):
            logger.warning("Verification email could not be sent")
    return {"ok": True}


@router.post("/account/request-password-reset")
def request_password_reset(payload: AccountEmail, request: Request):
    email = payload.email.strip().lower()
    limit_account_request(request, "request_password_reset", email)
    if send_account_link is _DEFAULT_SEND_ACCOUNT_LINK and not is_account_mail_configured():
        deny("Hệ thống chưa cấu hình máy chủ gửi email (SMTP). Vui lòng liên hệ quản trị viên.", 503)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        user = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        token = issue_account_token(db, user["id"], "reset_password") if user else None
    if token:
        try:
            send_account_link(email, "reset_password", token)
        except (OSError, smtplib.SMTPException, ValueError):
            logger.warning("Password reset email could not be sent")
    return {"ok": True}


@router.post("/account/verify")
def confirm_email(payload: AccountToken):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if not verify_email(db, payload.token):
            deny("Liên kết không hợp lệ hoặc đã hết hạn.", 400)
    return {"ok": True}


@router.post("/account/reset-password")
def confirm_password_reset(payload: PasswordReset):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if not reset_password(db, payload.token, payload.password):
            deny("Liên kết không hợp lệ hoặc đã hết hạn.", 400)
    return {"ok": True}


@router.post("/auth/{action}")
def auth(action: str, payload: Credentials, response: Response, request: Request):
    email = payload.email.strip().lower()
    if action in {"register", "login"}:
        limit_account_request(request, action, email)
    if action == "register" and get_settings().app_env == "production":
        user_id = secrets.token_hex(16)
        salt = secrets.token_hex(16)
        hashed = hashlib.scrypt(payload.password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("INSERT INTO users VALUES(?,?,?,?)", (user_id, email, payload.name.strip() or email, salt + ":" + hashed))
            except sqlite_integrity_error_types():
                deny("Email đã được đăng ký.", 409)
            verification = issue_account_token(db, user_id, "verify_email")
        try:
            send_account_link(email, "verify_email", verification)
        except (OSError, smtplib.SMTPException, ValueError):
            logger.warning("Verification email could not be sent")
        return {"email_verification_required": True}
    with database() as db:
        if action == "register":
            salt = secrets.token_hex(16)
            hashed = hashlib.scrypt(payload.password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
            try:
                db.execute(
                    "INSERT INTO users VALUES(?,?,?,?)",
                    (secrets.token_hex(16), email, payload.name.strip() or email, salt + ":" + hashed),
                )
            except sqlite_integrity_error_types():
                deny("Email đã được đăng ký.", 409)
        elif action != "login":
            deny("Không tìm thấy thao tác.", 404)
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not user:
            deny("Email hoặc mật khẩu không đúng.", 401)
        salt, expected = user["password"].split(":")
        actual = hashlib.scrypt(payload.password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
        if not secrets.compare_digest(expected, actual):
            deny("Email hoặc mật khẩu không đúng.", 401)
        if get_settings().app_env == "production" and not db.execute("SELECT 1 FROM account_verifications WHERE user_id=?", (user["id"],)).fetchone():
            deny("Vui lòng xác minh email.", 403)
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO tokens VALUES(?,?,?)",
            (hashlib.sha256(token.encode()).hexdigest(), user["id"], time.time() + 28800),
        )
        response.set_cookie(
            "workspace_session",
            token,
            httponly=True,
            samesite=get_settings().cookie_samesite,
            secure=request.url.scheme == "https",
            max_age=28800,
        )
        return {k: user[k] for k in ("id", "email", "name")}


@router.post("/logout")
def logout(request: Request, response: Response):
    with database() as db:
        db.execute(
            "DELETE FROM tokens WHERE token=?",
            (hashlib.sha256(request.cookies.get("workspace_session", "").encode()).hexdigest(),),
        )
    response.delete_cookie("workspace_session")
    return {"ok": True}


@router.get("/me")
def me(user=Depends(identity)):
    return user


class Named(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_id: str | None = None


class SourceConnection(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, max_length=255)
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(default="", max_length=1000)
    schema_name: str = Field(default="public", min_length=1, max_length=255)
    sslmode: Literal["disable", "require", "verify-ca", "verify-full"] = "require"


class SemanticDraft(BaseModel):
    revision: int = Field(ge=0)
    model: SemanticModel


class SemanticApproval(BaseModel):
    revision: int = Field(ge=0)


class MetricPreview(BaseModel):
    revision: int = Field(ge=0)
    metric_id: str


class SemanticMessage(BaseModel):
    revision: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=1000)


def source_record(db, project_id: str, source_id: str):
    row = db.execute("SELECT * FROM sources WHERE project_id=? AND id=?", (project_id, source_id)).fetchone()
    if not row:
        deny("Không tìm thấy nguồn dữ liệu.", 404)
    if get_settings().app_env == "production" and row["kind"] != "real_estate_v2_sample":
        deny("Bản công khai chỉ hỗ trợ nguồn real_estate_v2 mẫu.", 403)
    return row


def editable_source_record(db, project_id: str, source_id: str):
    source = source_record(db, project_id, source_id)
    if source["kind"] == "legacy_sample":
        deny("Catalog v1 của dashboard cũ chỉ được dùng để giữ tương thích.", 422)
    return source


def initial_model(metadata: dict) -> dict:
    numeric = {"smallint", "integer", "bigint", "numeric", "real", "double precision", "decimal"}
    columns = []
    for table, fields in metadata["tables"].items():
        for field in fields:
            kind = field["data_type"]
            semantic_type = "number" if kind in numeric else "boolean" if kind == "boolean" else "date" if kind in ("date", "timestamp without time zone", "timestamp with time zone") else "text"
            columns.append({"source": {"table": table, "column": field["column_name"]},
                            "label": field["column_name"], "semantic_type": semantic_type})
    relationships = [{"source": {"table": item["table_name"], "column": item["column_name"]},
                      "target": {"table": item["referenced_table"], "column": item["referenced_column"]}}
                     for item in metadata["relationships"]]
    return SemanticModel(columns=columns, relationships=relationships).model_dump()


def sample_model(metadata: dict) -> dict:
    model = initial_model(metadata)
    def ref(table, column):
        return {"table": table, "column": column}
    active = [{"column": ref("bookings", "status"), "value": "active"}]
    model["metrics"] = [
        {"id": "booking_value", "label": "Giá trị đặt mua", "unit": "triệu VND", "aggregation": "sum",
         "column": ref("bookings", "booking_value_million"), "dimensions": [ref("bookings", "quarter"), ref("projects", "project_name")],
         "quarter_column": ref("bookings", "quarter"), "filters": active},
        {"id": "collected_cash", "label": "Tiền đã thu", "unit": "triệu VND", "aggregation": "sum",
         "column": ref("payments", "amount_million"), "dimensions": [ref("payments", "quarter"), ref("projects", "project_name")],
         "quarter_column": ref("payments", "quarter"), "filters": active},
        {"id": "booking_count", "label": "Số giao dịch", "unit": "giao dịch", "aggregation": "count_distinct",
         "column": ref("bookings", "booking_id"), "dimensions": [ref("bookings", "quarter"), ref("projects", "project_name")],
         "quarter_column": ref("bookings", "quarter"), "filters": active},
    ]
    model["region_mapping"] = {"column": ref("regions", "region_name"),
                               "values": {name: [name] for name in ("Miền Bắc", "Miền Trung", "Miền Nam")}}
    validated = SemanticModel.model_validate(model)
    validate_model(validated, metadata)
    return validated.model_dump()


def real_estate_v2_sample_model(metadata: dict) -> dict:
    model = initial_model(metadata)
    label_overrides = {
        ("listings", "published_month"): "Tháng",
        ("listings", "published_quarter"): "Quý",
        ("listings", "price_segment"): "Phân khúc giá",
        ("listings", "area_segment"): "Phân khúc diện tích",
        ("listings", "legal_status"): "Pháp lý",
        ("listings", "road_access_type"): "Loại đường",
        ("listings", "house_direction"): "Hướng nhà",
        ("listings", "price_billion"): "Giá rao (tỷ VND)",
        ("listings", "price_million"): "Giá rao (triệu VND)",
        ("listings", "area_sqm"): "Diện tích (m²)",
        ("listings", "price_per_sqm_million"): "Đơn giá (triệu/m²)",
        ("property_types", "property_type_name"): "Loại hình",
        ("property_types", "property_group"): "Nhóm bất động sản",
        ("districts", "district_name"): "Quận/Huyện",
        ("provinces", "province_name"): "Tỉnh/Thành",
        ("provinces", "sub_region"): "Tiểu vùng",
        ("provinces", "market_tier"): "Phân hạng đô thị",
        ("regions", "region_name"): "Miền",
        ("projects", "project_name"): "Dự án",
    }
    for col in model["columns"]:
        key = (col["source"]["table"], col["source"]["column"])
        if key in label_overrides:
            col["label"] = label_overrides[key]

    def ref(table, column):
        return {"table": table, "column": column}

    common_dims = [
        ref("listings", "published_month"),
        ref("provinces", "province_name"),
        ref("districts", "district_name"),
        ref("property_types", "property_type_name"),
        ref("regions", "region_name"),
        ref("listings", "price_segment"),
        ref("listings", "area_segment"),
        ref("listings", "legal_status"),
        ref("listings", "road_access_type"),
        ref("listings", "published_quarter"),
    ]
    model["metrics"] = [
        {"id": "avg_ppsqm", "label": "Đơn giá/m² bình quân", "unit": "triệu/m²", "aggregation": "ratio",
         "column": ref("listings", "price_million"), "denominator": ref("listings", "area_sqm"), "scale": 1.0,
         "dimensions": common_dims, "quarter_column": ref("listings", "published_quarter")},
        {"id": "avg_listing_price", "label": "Giá rao trung bình", "unit": "tỷ VND", "aggregation": "avg",
         "column": ref("listings", "price_billion"),
         "dimensions": common_dims, "quarter_column": ref("listings", "published_quarter")},
        {"id": "total_listing_value", "label": "Tổng giá trị rao bán", "unit": "tỷ VND", "aggregation": "sum",
         "column": ref("listings", "price_billion"),
         "dimensions": common_dims, "quarter_column": ref("listings", "published_quarter")},
        {"id": "listing_count", "label": "Số lượng tin rao", "unit": "tin", "aggregation": "count_distinct",
         "column": ref("listings", "listing_id"),
         "dimensions": [*common_dims, ref("projects", "project_name")],
         "quarter_column": ref("listings", "published_quarter")},
        {"id": "avg_area", "label": "Diện tích trung bình", "unit": "m²", "aggregation": "avg",
         "column": ref("listings", "area_sqm"),
         "dimensions": common_dims, "quarter_column": ref("listings", "published_quarter")},
        {"id": "legal_doc_count", "label": "Số tin có pháp lý rõ", "unit": "tin", "aggregation": "sum",
         "column": ref("listings", "has_legal_doc"),
         "dimensions": common_dims, "quarter_column": ref("listings", "published_quarter")},
        {"id": "car_access_count", "label": "Số tin ô tô / mặt tiền", "unit": "tin", "aggregation": "sum",
         "column": ref("listings", "has_car_access"),
         "dimensions": common_dims, "quarter_column": ref("listings", "published_quarter")},
    ]
    model["region_mapping"] = {
        "column": ref("regions", "region_name"),
        "values": {name: [name] for name in ("Miền Bắc", "Miền Trung", "Miền Nam")},
    }
    validated = SemanticModel.model_validate(model)
    validate_model(validated, metadata)
    return validated.model_dump()


def source_connection(source) -> dict:
    return conninfo_to_dict(get_settings().warehouse_dsn) if source["kind"] in ("sample", "real_estate_v2_sample") else decrypt_connection(source["credentials"])


def _connect_builtin_sample(project_id: str, user: dict, *, schema_name: str, kind: str, display_name: str, model_builder):
    with database() as db:
        membership(db, project_id, user, edit=True)
        existing = db.execute("SELECT id,name FROM sources WHERE project_id=? AND kind=?", (project_id, kind)).fetchone()
        if existing:
            return dict(existing)
    try:
        metadata = inspect_schema(conninfo_to_dict(get_settings().warehouse_dsn), schema_name)
        model = model_builder(metadata)
    except (ValueError, psycopg.Error):
        deny("Không thể kiểm tra PostgreSQL mẫu. Hãy kiểm tra kết nối và schema.", 503)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        existing = db.execute("SELECT id,name FROM sources WHERE project_id=? AND kind=?", (project_id, kind)).fetchone()
        if existing:
            return dict(existing)
        source_id = secrets.token_hex(16)
        db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?,?,?)", (source_id, project_id, display_name, kind, None,
                   json.dumps(metadata, ensure_ascii=False), schema_name, time.time()))
        db.execute("INSERT INTO semantic_drafts VALUES(?,?,?)", (source_id, 0, json.dumps(model, ensure_ascii=False)))
    return {"id": source_id, "name": display_name}


@router.post("/projects/{project_id}/sources/sample")
def connect_sample(project_id: str, preset: Literal["real_estate_v1", "real_estate_v2"] = "real_estate_v1", user=Depends(identity)):
    if preset == "real_estate_v2":
        return _connect_builtin_sample(
            project_id, user, schema_name="real_estate_v2", kind="real_estate_v2_sample",
            display_name="Bất động sản Việt Nam (real_estate_v2)", model_builder=real_estate_v2_sample_model,
        )
    if get_settings().app_env == "production":
        deny("Bản công khai chỉ hỗ trợ nguồn real_estate_v2 mẫu.", 403)
    return _connect_builtin_sample(
        project_id, user, schema_name="public", kind="sample",
        display_name="Bất động sản mẫu", model_builder=sample_model,
    )


@router.post("/projects/{project_id}/sources/real_estate_v2")
def connect_real_estate_v2_sample(project_id: str, user=Depends(identity)):
    return _connect_builtin_sample(
        project_id, user, schema_name="real_estate_v2", kind="real_estate_v2_sample",
        display_name="Bất động sản Việt Nam (real_estate_v2)", model_builder=real_estate_v2_sample_model,
    )


@router.get("/projects/{project_id}/sources")
def list_sources(project_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, edit=True)
        result = []
        for row in db.execute("SELECT id,name,kind,schema_name,created_at FROM sources WHERE project_id=? ORDER BY created_at", (project_id,)):
            item = dict(row)
            version = db.execute("SELECT version,model FROM semantic_versions WHERE source_id=? ORDER BY version DESC LIMIT 1", (row["id"],)).fetchone()
            draft = db.execute("SELECT model FROM semantic_drafts WHERE source_id=?", (row["id"],)).fetchone()
            item["confirmed_version"] = version["version"] if version else None
            item["can_create"] = row["kind"] != "legacy_sample"
            model_raw = version["model"] if version else (draft["model"] if draft else None)
            parsed = json.loads(model_raw) if model_raw else {}
            item["regions"] = list((parsed.get("region_mapping") or {}).get("values", {}).keys())
            if version and item["can_create"]:
                item["metrics"] = [
                    {"id": metric["id"], "label": metric["label"], "unit": metric.get("unit", "")}
                    for metric in parsed.get("metrics", [])
                ]
            else:
                item["metrics"] = []
            result.append(item)
        return result


@router.post("/projects/{project_id}/sources")
def connect_source(project_id: str, payload: SourceConnection, user=Depends(identity)):
    if get_settings().app_env == "production":
        deny("Bản công khai chỉ hỗ trợ nguồn real_estate_v2 mẫu.", 403)
    with database() as db:
        membership(db, project_id, user, edit=True)
    connection = {
        "host": payload.host, "port": payload.port, "dbname": payload.database,
        "user": payload.username, "password": payload.password, "sslmode": payload.sslmode,
    }
    try:
        encrypted = encrypt_connection(connection)
        metadata = inspect_schema(connection, payload.schema_name)
    except ValueError as exc:
        deny(str(exc), 422)
    except psycopg.Error:
        deny("Không thể kết nối hoặc đọc schema PostgreSQL. Kiểm tra thông tin kết nối và TLS.", 422)
    source_id = secrets.token_hex(16)
    with database() as db:
        membership(db, project_id, user, edit=True)
        db.execute(
            "INSERT INTO sources VALUES(?,?,?,?,?,?,?,?)",
            (source_id, project_id, payload.name.strip(), "postgresql", encrypted,
             json.dumps(metadata, ensure_ascii=False), payload.schema_name, time.time()),
        )
        db.execute("INSERT INTO semantic_drafts VALUES(?,?,?)", (source_id, 0, json.dumps(initial_model(metadata), ensure_ascii=False)))
    return {"id": source_id, "name": payload.name.strip(), "metadata": metadata}


@router.post("/projects/{project_id}/sources/{source_id}/reconnect")
def reconnect_source(project_id: str, source_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, edit=True)
        source = editable_source_record(db, project_id, source_id)
    try:
        metadata = inspect_schema(source_connection(source), source["schema_name"])
    except ValueError as exc:
        deny(str(exc), 422)
    except psycopg.Error:
        deny("Không thể kết nối lại PostgreSQL. Kiểm tra kết nối và TLS.", 503)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        current = editable_source_record(db, project_id, source_id)
        if current["metadata"] != source["metadata"] or current["credentials"] != source["credentials"]:
            deny("Nguồn đã thay đổi. Hãy kết nối lại.", 409)
        previous = json.loads(current["metadata"])
        changed = metadata != previous
        if changed:
            old_columns = {(table, column["column_name"]): column for table, columns in previous["tables"].items() for column in columns}
            new_columns = {(table, column["column_name"]): column for table, columns in metadata["tables"].items() for column in columns}
            if (any(new_columns.get(key) != value for key, value in old_columns.items())
                    or any(item not in metadata.get("primary_keys", []) for item in previous["primary_keys"])
                    or any(item not in metadata.get("relationships", []) for item in previous["relationships"])):
                deny("Schema nguồn thay đổi các cột hoặc quan hệ hiện có. Hãy cấu hình lại nguồn trước khi tiếp tục.", 409)
            draft = db.execute("SELECT * FROM semantic_drafts WHERE source_id=?", (source_id,)).fetchone()
            model = SemanticModel.model_validate_json(draft["model"])
            try:
                validate_model(model, metadata)
            except ValueError as exc:
                deny(str(exc), 422)
            db.execute("UPDATE sources SET metadata=? WHERE id=?", (json.dumps(metadata, ensure_ascii=False), source_id))
            db.execute("UPDATE semantic_drafts SET revision=revision+1 WHERE source_id=?", (source_id,))
            db.execute("INSERT INTO source_revalidation VALUES(?) ON CONFLICT DO NOTHING", (source_id,))
    return {"id": source_id, "name": source["name"], "metadata": metadata, "changed": changed}


@router.delete("/projects/{project_id}/sources/{source_id}")
def delete_source(project_id: str, source_id: str, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        editable_source_record(db, project_id, source_id)
        if db.execute("SELECT 1 FROM dashboard_sources WHERE source_id=? LIMIT 1", (source_id,)).fetchone():
            deny("Nguồn này đang được sử dụng bởi một hoặc nhiều dashboard. Hãy xóa các dashboard liên quan trước khi xóa nguồn.", 409)
        for table in ("semantic_drafts", "semantic_versions", "source_revalidation"):
            db.execute(f"DELETE FROM {table} WHERE source_id=?", (source_id,))
        db.execute("DELETE FROM sources WHERE project_id=? AND id=?", (project_id, source_id))
        record_audit(db, project_id, user["email"], "source_deleted", {"source_id": source_id}, time.time())
    return {"ok": True}


@router.get("/projects/{project_id}/sources/{source_id}/semantic")
def get_semantic(project_id: str, source_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, edit=True)
        source = editable_source_record(db, project_id, source_id)
        draft = db.execute("SELECT * FROM semantic_drafts WHERE source_id=?", (source_id,)).fetchone()
        if not draft:
            db.execute(
                "INSERT INTO semantic_drafts VALUES(?,?,?) ON CONFLICT DO NOTHING",
                (source_id, 0, json.dumps(initial_model(json.loads(source["metadata"])), ensure_ascii=False)),
            )
            draft = db.execute("SELECT * FROM semantic_drafts WHERE source_id=?", (source_id,)).fetchone()
        latest = db.execute("SELECT version FROM semantic_versions WHERE source_id=? ORDER BY version DESC LIMIT 1", (source_id,)).fetchone()
        return {"metadata": json.loads(source["metadata"]), "model": json.loads(draft["model"]),
                "revision": draft["revision"], "confirmed_version": latest["version"] if latest else None,
                "requires_revalidation": bool(db.execute("SELECT 1 FROM source_revalidation WHERE source_id=?", (source_id,)).fetchone())}


@router.put("/projects/{project_id}/sources/{source_id}/semantic")
def update_semantic(project_id: str, source_id: str, payload: SemanticDraft, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        source = editable_source_record(db, project_id, source_id)
        current = db.execute("SELECT revision FROM semantic_drafts WHERE source_id=?", (source_id,)).fetchone()
        if current["revision"] != payload.revision:
            deny("Schema đã thay đổi. Hãy tải lại trước khi chỉnh sửa.", 409)
        try:
            validate_model(payload.model, json.loads(source["metadata"]))
        except ValueError as exc:
            deny(str(exc), 422)
        revision = payload.revision + 1
        db.execute("UPDATE semantic_drafts SET revision=?,model=? WHERE source_id=?",
                   (revision, payload.model.model_dump_json(), source_id))
        return {"revision": revision}


@router.post("/projects/{project_id}/sources/{source_id}/semantic/confirm")
def confirm_semantic(project_id: str, source_id: str, payload: SemanticApproval, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        editable_source_record(db, project_id, source_id)
        draft = db.execute("SELECT * FROM semantic_drafts WHERE source_id=?", (source_id,)).fetchone()
        if draft["revision"] != payload.revision:
            deny("Schema đã thay đổi. Hãy xem lại trước khi xác nhận.", 409)
        if not json.loads(draft["model"])["metrics"]:
            deny("Cần định nghĩa ít nhất một KPI trước khi xác nhận.", 422)
        version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM semantic_versions WHERE source_id=?", (source_id,)).fetchone()[0]
        db.execute("INSERT INTO semantic_versions VALUES(?,?,?,?,?)", (source_id, version, draft["model"], user["email"], time.time()))
        db.execute("DELETE FROM source_revalidation WHERE source_id=?", (source_id,))
        return {"version": version, "revision": draft["revision"]}


@router.post("/projects/{project_id}/sources/{source_id}/semantic/messages")
def edit_semantic(project_id: str, source_id: str, payload: SemanticMessage, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        source = editable_source_record(db, project_id, source_id)
        draft = db.execute("SELECT * FROM semantic_drafts WHERE source_id=?", (source_id,)).fetchone()
        if not draft or draft["revision"] != payload.revision:
            deny("Schema đã thay đổi. Hãy tải lại trước khi chỉnh sửa.", 409)
        try:
            updated, changes = edit_semantic_model(SemanticModel.model_validate_json(draft["model"]), payload.text, json.loads(source["metadata"]))
            validate_model(updated, json.loads(source["metadata"]))
        except ValueError as exc:
            deny(str(exc), 422)
        revision = payload.revision + 1
        db.execute("UPDATE semantic_drafts SET revision=?,model=? WHERE source_id=?",
                   (revision, updated.model_dump_json(), source_id))
        return {"revision": revision, "model": updated.model_dump(), "changes": changes}


@router.post("/projects/{project_id}/sources/{source_id}/semantic/preview")
def preview_semantic_metric(project_id: str, source_id: str, payload: MetricPreview, user=Depends(identity)):
    with database() as db:
        member = membership(db, project_id, user, edit=True)
        source = editable_source_record(db, project_id, source_id)
        draft = db.execute("SELECT * FROM semantic_drafts WHERE source_id=?", (source_id,)).fetchone()
        if not draft or draft["revision"] != payload.revision:
            deny("Schema đã thay đổi. Hãy tải lại trước khi xem thử.", 409)
        model = SemanticModel.model_validate_json(draft["model"])
        metric = next((item for item in model.metrics if item.id == payload.metric_id), None)
        if not metric:
            deny("Không tìm thấy KPI.", 404)
        try:
            validate_model(model, json.loads(source["metadata"]))
            connection = source_connection(source)
            return preview_metric(connection, source["schema_name"], model, metric, member["region"], json.loads(source["metadata"]))
        except ValueError as exc:
            deny(str(exc), 422)
        except psycopg.Error:
            deny("Không thể xem thử KPI. Kiểm tra kết nối và schema nguồn.", 422)


@router.get("/projects")
def projects(user=Depends(identity)):
    with database() as db:
        rows = db.execute(
            """SELECT p.id, p.name, p.owner_id, p.created_at,
                      m.role, m.approve, m.region,
                      u.email AS owner_email, u.name AS owner_name,
                      (SELECT COUNT(*) FROM dashboards d WHERE d.project_id=p.id) AS dashboard_count,
                      (SELECT COUNT(*) FROM dashboards d WHERE d.project_id=p.id AND d.published IS NOT NULL) AS published_count
               FROM projects p
               JOIN members m ON p.id=m.project_id
               LEFT JOIN users u ON u.id=p.owner_id
               WHERE m.user_id=?""",
            (user["id"],),
        ).fetchall()
        return [{**dict(r), "is_owner": r["owner_id"] == user["id"] or r["role"] == "owner"} for r in rows]


@router.post("/projects")
def create_project(payload: Named, user=Depends(identity)):
    if not payload.name.strip():
        deny("Nhập tên project.", 422)
    project_id = secrets.token_hex(16)
    now = time.time()
    with database() as db:
        db.execute("INSERT INTO projects(id,name,owner_id,created_at) VALUES(?,?,?,?)",
                   (project_id, payload.name.strip(), user["id"], now))
        db.execute("INSERT INTO members VALUES(?,?,?,?,?)", (project_id, user["id"], "owner", 1, None))
        record_audit(db, project_id, user["email"], "project_created", {"name": payload.name.strip()}, now)
    return {"id": project_id}


class ProjectRename(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ProjectDeletion(BaseModel):
    confirm_name: str = Field(min_length=1, max_length=120)


@router.patch("/projects/{project_id}")
def rename_project(project_id: str, payload: ProjectRename, user=Depends(identity)):
    name = payload.name.strip()
    if not name:
        deny("Nhập tên project.", 422)
    with database() as db:
        membership(db, project_id, user, admin=True)
        db.execute("UPDATE projects SET name=? WHERE id=?", (name, project_id))
        record_audit(db, project_id, user["email"], "project_renamed", {"name": name}, time.time())
    return {"ok": True, "name": name}


@router.post("/projects/{project_id}/delete")
def delete_project(project_id: str, payload: ProjectDeletion, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, owner=True)
        project = db.execute("SELECT id,name FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            deny("Không tìm thấy project.", 404)
        if payload.confirm_name.strip() != project["name"]:
            deny("Tên xác nhận không khớp với tên project.", 422)
        dash_ids = [r["id"] for r in db.execute("SELECT id FROM dashboards WHERE project_id=?", (project_id,)).fetchall()]
        for did in dash_ids:
            for table in ("clarifications", "dashboard_messages", "dashboard_sources", "versions", "dashboard_artifacts", "dashboard_shares", "dashboard_schedules"):
                db.execute(f"DELETE FROM {table} WHERE dashboard_id=?", (did,))
        src_ids = [r["id"] for r in db.execute("SELECT id FROM sources WHERE project_id=?", (project_id,)).fetchall()]
        for sid in src_ids:
            for table in ("semantic_drafts", "semantic_versions", "source_revalidation"):
                db.execute(f"DELETE FROM {table} WHERE source_id=?", (sid,))
        for table in ("dashboards", "sources", "members", "project_audit_logs"):
            db.execute(f"DELETE FROM {table} WHERE project_id=?", (project_id,))
        db.execute("DELETE FROM projects WHERE id=?", (project_id,))
    return {"ok": True}


class Member(BaseModel):
    email: str
    role: str
    approve: bool = False
    region: str | None = None


class OwnershipTransfer(BaseModel):
    target_email: str = Field(min_length=3, max_length=200)
    confirm_project_name: str = Field(min_length=1, max_length=120)
    previous_owner_role: Literal["admin", "editor", "viewer"] = "admin"


@router.put("/projects/{project_id}/members")
def save_member(project_id: str, payload: Member, user=Depends(identity)):
    if payload.role == "owner":
        deny("Dùng chức năng nhượng quyền để chuyển quyền Chủ project.", 422)
    region_val = payload.region.strip() if payload.region else None
    if payload.role not in ("admin", "editor", "viewer") or (payload.region is not None and not region_val) or (region_val and len(region_val) > 120):
        deny("Vai trò hoặc vùng không hợp lệ.", 422)
    with database() as db:
        actor_member = membership(db, project_id, user, admin=True)
        project = db.execute("SELECT owner_id FROM projects WHERE id=?", (project_id,)).fetchone()
        target = db.execute("SELECT id, email FROM users WHERE email=?", (payload.email.strip().lower(),)).fetchone()
        if not target:
            deny("Người dùng cần đăng ký tài khoản trước khi được thêm vào project.", 404)
        is_target_owner = bool(project and project["owner_id"] == target["id"])
        previous = db.execute(
            "SELECT role FROM members WHERE project_id=? AND user_id=?", (project_id, target["id"])
        ).fetchone()
        if is_target_owner or (previous and previous["role"] == "owner"):
            if target["id"] == user["id"]:
                deny("Chủ project không thể tự hạ quyền. Phải nhượng quyền cho thành viên khác trước.", 409)
            deny("Không thể chỉnh sửa hoặc hạ quyền Chủ project. Chủ project phải nhượng quyền trước.", 403)
        if actor_member["role"] != "owner" and ((previous and previous["role"] == "admin") or payload.role == "admin") and target["id"] != user["id"]:
            deny("Chỉ Chủ project mới được cấp hoặc thay đổi quyền Project Admin.", 403)
        db.execute(
            """INSERT INTO members VALUES(?,?,?,?,?)
               ON CONFLICT(project_id,user_id) DO UPDATE SET role=excluded.role,approve=excluded.approve,region=excluded.region""",
            (
                project_id,
                target["id"],
                payload.role,
                int(payload.role == "admin" or (payload.role == "editor" and payload.approve)),
                region_val,
            ),
        )
        record_audit(
            db, project_id, user["email"], "member_updated",
            {"target_email": target["email"], "role": payload.role, "region": region_val, "approve": payload.approve},
            time.time(),
        )
    return {"ok": True}


@router.delete("/projects/{project_id}/members/{email}")
def remove_member(project_id: str, email: str, user=Depends(identity)):
    with database() as db:
        actor_member = membership(db, project_id, user, admin=True)
        project = db.execute("SELECT owner_id FROM projects WHERE id=?", (project_id,)).fetchone()
        target = db.execute("SELECT id, email FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
        if not target:
            deny("Không tìm thấy thành viên.", 404)
        existing = db.execute("SELECT role FROM members WHERE project_id=? AND user_id=?", (project_id, target["id"])).fetchone()
        if not existing:
            deny("Thành viên không thuộc project này.", 404)
        if (project and project["owner_id"] == target["id"]) or existing["role"] == "owner":
            deny("Không thể xóa Chủ project. Phải nhượng quyền trước khi rời project.", 403)
        if actor_member["role"] != "owner" and existing["role"] == "admin" and target["id"] != user["id"]:
            deny("Chỉ Chủ project mới được xóa Project Admin.", 403)
        db.execute("DELETE FROM members WHERE project_id=? AND user_id=?", (project_id, target["id"]))
        record_audit(db, project_id, user["email"], "member_removed", {"target_email": target["email"]}, time.time())
    return {"ok": True}


@router.post("/projects/{project_id}/transfer-ownership")
def transfer_ownership(project_id: str, payload: OwnershipTransfer, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, owner=True)
        project = db.execute("SELECT id, name, owner_id FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            deny("Không tìm thấy project.", 404)
        if payload.confirm_project_name.strip() != project["name"]:
            deny("Tên xác nhận không khớp với tên project.", 422)
        target = db.execute("SELECT id, email, name FROM users WHERE email=?", (payload.target_email.strip().lower(),)).fetchone()
        if not target:
            deny("Người nhận cần đăng ký tài khoản trước khi nhận nhượng quyền.", 404)
        if target["id"] == user["id"]:
            deny("Bạn đã là Chủ project hiện tại.", 422)
        prev_role = payload.previous_owner_role
        prev_approve = int(prev_role == "admin")
        db.execute("UPDATE projects SET owner_id=? WHERE id=?", (target["id"], project_id))
        db.execute(
            "INSERT INTO members VALUES(?,?,?,?,?) ON CONFLICT(project_id,user_id) DO UPDATE SET role=excluded.role,approve=excluded.approve,region=excluded.region",
            (project_id, target["id"], "owner", 1, None),
        )
        db.execute(
            "INSERT INTO members VALUES(?,?,?,?,?) ON CONFLICT(project_id,user_id) DO UPDATE SET role=excluded.role,approve=excluded.approve,region=excluded.region",
            (project_id, user["id"], prev_role, prev_approve, None),
        )
        record_audit(
            db, project_id, user["email"], "transfer_ownership",
            {"from_email": user["email"], "to_email": target["email"], "previous_owner_role": prev_role},
            time.time(),
        )
    return {"ok": True, "new_owner_email": target["email"], "previous_owner_role": prev_role}


@router.get("/projects/{project_id}/audit")
def project_audit(project_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, admin=True)
        rows = db.execute(
            "SELECT id, actor_email, action, detail, created_at FROM project_audit_logs WHERE project_id=? ORDER BY id DESC LIMIT 50",
            (project_id,),
        ).fetchall()
        return [{**dict(r), "detail": json.loads(r["detail"])} for r in rows]


def _project_available_regions(db, project_id: str) -> list[str]:
    regions: list[str] = []
    rows = db.execute("SELECT id, kind FROM sources WHERE project_id=? ORDER BY created_at", (project_id,)).fetchall()
    for src in rows:
        if src["kind"] == "legacy_sample":
            for r in ("Miền Bắc", "Miền Trung", "Miền Nam"):
                if r not in regions:
                    regions.append(r)
            continue
        ver = db.execute("SELECT model FROM semantic_versions WHERE source_id=? ORDER BY version DESC LIMIT 1", (src["id"],)).fetchone()
        draft = db.execute("SELECT model FROM semantic_drafts WHERE source_id=?", (src["id"],)).fetchone()
        raw = ver["model"] if ver else (draft["model"] if draft else None)
        if not raw:
            continue
        mapping = json.loads(raw).get("region_mapping") or {}
        for r in mapping.get("values", {}).keys():
            if r not in regions:
                regions.append(r)
    return regions


@router.get("/projects/{project_id}")
def detail(project_id: str, user=Depends(identity)):
    with database() as db:
        member = membership(db, project_id, user)
        project_row = db.execute(
            """SELECT p.id, p.name, p.owner_id, u.email AS owner_email, u.name AS owner_name
               FROM projects p LEFT JOIN users u ON u.id=p.owner_id WHERE p.id=?""",
            (project_id,),
        ).fetchone()
        dashboards = []
        for row in db.execute("""SELECT d.*, ds.source_id, s.name AS source_name FROM dashboards d
                                 LEFT JOIN dashboard_sources ds ON ds.dashboard_id=d.id
                                 LEFT JOIN sources s ON s.id=ds.source_id WHERE d.project_id=?""", (project_id,)):
            if member["role"] == "viewer" and not row["published"]:
                continue
            if member["role"] == "viewer" and member["region"]:
                published = json.loads(row["published"])
                scoped_region = published["plan"].get("region")
                if scoped_region and scoped_region != member["region"]:
                    continue
                if row["source_id"] and db.execute("SELECT kind FROM sources WHERE id=?", (row["source_id"],)).fetchone()["kind"] != "legacy_sample":
                    version = db.execute("SELECT model FROM semantic_versions WHERE source_id=? AND version=?",
                                         (row["source_id"], published.get("semantic_version"))).fetchone()
                    model = SemanticModel.model_validate_json(version["model"]) if version else None
                    mapping = model.region_mapping if model else None
                    if not mapping or not mapping.values.get(member["region"]):
                        continue
            widget_count = len(json.loads(row["widgets"])) if row["widgets"] else (1 if row["draft"] or row["published"] else 0)
            published_ver = json.loads(row["published"])["version"] if row["published"] else 0
            dashboards.append(
                {
                    "id": row["id"],
                    "title": row["title"],
                    "version": published_ver,
                    "published": bool(row["published"]),
                    "has_unpublished_changes": bool(row["draft"]) and (not row["published"] or bool(row["draft_dirty"])),
                    "widget_count": widget_count,
                    "source_id": row["source_id"],
                    "source_name": row["source_name"] or "Bất động sản mẫu",
                    "updated_at": row["updated_at"],
                }
            )
        members = (
            [
                dict(r)
                for r in db.execute(
                    """SELECT u.id,u.email,u.name,m.role,m.approve,m.region
                       FROM members m JOIN users u ON u.id=m.user_id WHERE project_id=?
                       ORDER BY CASE m.role WHEN 'owner' THEN 0 WHEN 'admin' THEN 1 WHEN 'editor' THEN 2 ELSE 3 END, u.email""",
                    (project_id,),
                )
            ]
            if member["role"] in ("owner", "admin")
            else []
        )
        return {
            "project": dict(project_row) if project_row else {"id": project_id, "name": ""},
            "membership": member,
            "dashboards": dashboards,
            "members": members,
            "available_regions": _project_available_regions(db, project_id),
            "catalog": catalog(),
            "source": {"name": "Bất động sản Việt Nam (real_estate_v2)", "kind": "PostgreSQL", "semantic_version": 1},
        }


@router.post("/projects/{project_id}/dashboards")
def create_dashboard(project_id: str, payload: Named, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, edit=True)
        if payload.source_id:
            editable_source_record(db, project_id, payload.source_id)
            if db.execute("SELECT 1 FROM source_revalidation WHERE source_id=?", (payload.source_id,)).fetchone():
                deny("Schema nguồn đã cập nhật. Hãy xác nhận lại trước khi tạo dashboard.", 409)
            version = db.execute("SELECT MAX(version) FROM semantic_versions WHERE source_id=?", (payload.source_id,)).fetchone()[0]
            if version is None:
                deny("Hãy xác nhận schema nguồn trước khi tạo dashboard.", 422)
        dashboard_id = secrets.token_hex(16)
        now = time.time()
        db.execute(
            "INSERT INTO dashboards(id,project_id,title,created_by,updated_at) VALUES(?,?,?,?,?)",
            (dashboard_id, project_id, payload.name, user["email"], now),
        )
        if payload.source_id:
            db.execute("INSERT INTO dashboard_sources VALUES(?,?,?)", (dashboard_id, payload.source_id, version))
    return {"id": dashboard_id}


class WidgetCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    col_span: Literal[1, 2] = 1


class WidgetUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    col_span: Literal[1, 2] | None = None
    chart: ChartKind | None = None
    axis: Literal["series", "by_quarter", "by_region"] | None = None


class DisplayUpdate(BaseModel):
    chart: ChartKind


class WidgetReorder(BaseModel):
    widget_ids: list[str] = Field(min_length=1, max_length=50)


class ShareCreate(BaseModel):
    share_type: Literal["link", "user"] = "link"
    target_email: str | None = Field(default=None, max_length=200)
    scope_region: str | None = Field(default=None, max_length=120)
    expires_in_hours: int | None = Field(default=None, ge=1, le=8760)


class ScheduleCreate(BaseModel):
    cron_label: Literal["hourly", "daily", "weekly_monday"] = "daily"
    scope_region: str | None = Field(default=None, max_length=120)


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    metric_id: str | None = Field(default=None, min_length=1, max_length=120)
    expected_version: int | None = Field(default=None, ge=0)


class Approval(BaseModel):
    version: int | None = Field(default=None, ge=1)


class RollbackRequest(BaseModel):
    version: int = Field(ge=1)


class HistoryDeletion(BaseModel):
    source_id: str | None = None
    dashboard_ids: list[str]


def get_dashboard(db, project_id, dashboard_id):
    row = db.execute("SELECT * FROM dashboards WHERE project_id=? AND id=?", (project_id, dashboard_id)).fetchone()
    if not row:
        deny("Không tìm thấy dashboard.", 404)
    return row


def source_context(db, project_id, dashboard_id, semantic_version=None):
    link = db.execute("SELECT * FROM dashboard_sources WHERE dashboard_id=?", (dashboard_id,)).fetchone()
    if not link:
        return None
    source = source_record(db, project_id, link["source_id"])
    if source["kind"] == "legacy_sample":
        return None
    selected_version = semantic_version if semantic_version is not None else link["semantic_version"]
    version = db.execute("SELECT model FROM semantic_versions WHERE source_id=? AND version=?",
                         (link["source_id"], selected_version)).fetchone()
    if not version:
        deny("Không tìm thấy phiên bản schema của dashboard.", 409)
    return source, selected_version, SemanticModel.model_validate_json(version["model"])


def _format_metric_formula(metric) -> str:
    num = f"{metric.column.table}.{metric.column.column}"
    if metric.aggregation == "ratio" and metric.denominator:
        den = f"{metric.denominator.table}.{metric.denominator.column}"
        base = f"SUM({num}) / SUM({den})"
        return f"({base}) * {metric.scale:g}" if metric.scale != 1.0 else base
    if metric.aggregation == "count_distinct":
        return f"COUNT(DISTINCT {num})"
    return f"{metric.aggregation.upper()}({num})"


def execute_source_dashboard(context, plan, member_region, dimension_value=None, original_question=None, dimension_ref=None):
    source, semantic_version, model = context
    try:
        region = enforce_rls_scope(plan.get("region"), member_region)
    except QueryGuardError as exc:
        deny(exc.message)
    metric = next((item for item in model.metrics if item.id == plan["metric"]), None)
    if not metric:
        deny("Không tìm thấy KPI trong schema đã xác nhận.", 422)
    fixed_value = plan.get("dimension_value")
    if fixed_value is not None and dimension_value is not None and dimension_value != fixed_value:
        deny("Bộ lọc vượt phạm vi dashboard đã duyệt.")
    dimension_value = fixed_value if fixed_value is not None else dimension_value
    active_dim_ref = None
    if dimension_value is not None:
        if fixed_value is not None:
            active_dim_ref = plan.get("dimension_ref")
        else:
            active_dim_ref = (
                dimension_ref
                or plan.get("dimension_ref")
                or plan.get("group_by")
                or (metric.dimensions[0].model_dump() if metric.dimensions else None)
            )
    comparison_filter = None
    comparison_ref = None
    comparison_dimension = plan.get("comparison_dimension")
    comparison_values = list(dict.fromkeys(plan.get("comparison_values") or []))
    metadata = json.loads(source["metadata"])
    if comparison_dimension is not None or comparison_values:
        if not comparison_dimension or len(comparison_values) < 2 or len(comparison_values) > 10:
            deny("So sánh cần một chiều đã xác nhận và từ hai đến mười giá trị.", 422)
        compare_ref = ColumnRef.model_validate(comparison_dimension)
        comparison_ref = compare_ref
        if compare_ref not in metric.dimensions or plan.get("group_by") != comparison_dimension:
            deny("Chiều so sánh chưa được xác nhận cho KPI này.", 422)
        if compare_ref == metric.quarter_column:
            if any(value not in ("Q1", "Q2", "Q3", "Q4") for value in comparison_values):
                deny("Giá trị quý so sánh không hợp lệ.", 422)
            comparison_filter = (compare_ref, comparison_values)
        elif model.region_mapping and compare_ref == model.region_mapping.column:
            mapping = model.region_mapping.values
            if member_region and any(value != member_region for value in comparison_values):
                deny("Không thể so sánh vùng ngoài phạm vi được cấp.", 403)
            if any(value not in mapping or len(mapping[value]) != 1 for value in comparison_values):
                deny("Ánh xạ vùng chưa đủ rõ để so sánh chính xác.", 422)
            comparison_filter = (
                compare_ref,
                [mapping[value][0] for value in comparison_values],
            )
        else:
            col_type = next(
                (col["data_type"] for col in metadata.get("tables", {}).get(compare_ref.table, []) if col["column_name"] == compare_ref.column),
                None,
            )
            if col_type not in {"text", "character varying", "character"} or any(not v.strip() or len(v) > 120 for v in comparison_values):
                deny("Chiều so sánh chỉ hỗ trợ cột văn bản đã xác nhận.", 422)
            comparison_filter = (compare_ref, [v.strip() for v in comparison_values])
    try:
        connection = source_connection(source)
        result = preview_metric(
            connection,
            source["schema_name"],
            model,
            metric,
            region,
            metadata,
            dimension_value,
            plan.get("quarter"),
            plan.get("group_by"),
            top_n=plan.get("top_n"),
            sort_direction=plan.get("sort_direction") or "desc",
            question=original_question,
            comparison_filter=comparison_filter,
            dimension_ref=active_dim_ref,
        )
    except ValueError as exc:
        deny(str(exc), 422)
    except psycopg.Error:
        deny("Không thể truy vấn PostgreSQL. Hãy kiểm tra kết nối và schema.", 503)
    if result["value"] is None:
        raise LabError("no_data", "Không có dữ liệu trong phạm vi được chọn. Hãy thử nới phạm vi hoặc bỏ bộ lọc.", "query")
    plan = {**plan, "region": region, "quarter": plan.get("quarter"), "variant": "baseline"}
    quarter = plan.get("quarter")
    if source["kind"] == "real_estate_v2_sample":
        time_scope = f"{quarter}/2025" if quarter else "06/2025 – 12/2025"
    else:
        time_scope = quarter or "Cả năm"
    if comparison_ref == metric.quarter_column and comparison_values:
        time_scope = ", ".join(comparison_values)
        if source["kind"] == "real_estate_v2_sample":
            time_scope += "/2025"
    scope = " · ".join((region or "Toàn quốc", time_scope))
    if dimension_value is not None:
        filter_label = result.get("filter_dimension_label") or result["dimension_label"]
        scope += f" · {filter_label}: {dimension_value}"
    additive = metric.aggregation in ("sum", "count", "count_distinct")
    analytics = result.get("analytics") or analyze_series(
        result.get("series", []), metric.label, metric.unit, scope, total=result["value"], additive=additive, question=original_question, temporal=bool(result.get("temporal"))
    )
    advice = advise_chart(
        result.get("series", []),
        dimension_label=result.get("dimension_label"),
        explicit_chart=plan.get("chart") if plan.get("chart_explicit") else None,
        has_anomalies=bool(analytics.get("anomalies")),
        additive=additive,
    )
    plan["chart"] = advice["chart"]
    plan["chart_reason"] = advice["reason"]
    insight = analytics.get("narrative") or f"{metric.label} tại {scope}: {format_vi_number(result['value'])} {metric.unit}."
    return {"ok": True, "status": "preview", "plan": plan, "sql": result["sql"],
            "metric_definition": {"label": metric.label, "unit": metric.unit,
                                  "aggregation": metric.aggregation,
                                  "additive": additive,
                                  "formula": _format_metric_formula(metric),
                                  "filters": [f"{item.column.table}.{item.column.column} = {item.value}" for item in metric.filters]},
            "result": {"total": result["value"], "unit": result["unit"], "time_scope": time_scope, "by_region": [], "by_quarter": [],
                       "series": result["series"], "dimension_label": result["dimension_label"],
                       "dimension_filterable": result["filterable"], "dimension_value": dimension_value,
                       "temporal": bool(result.get("temporal")),
                       "insight": insight, "source": source["name"],
                       "analytics": {"delta": analytics.get("delta"), "anomalies": analytics.get("anomalies", []), "top": analytics.get("top")}},
            "warnings": list(result.get("warnings") or []), "trace": result.get("trace", []), "elapsed_ms": result.get("elapsed_ms", 0), "semantic_version": semantic_version,
            "source_kind": "custom", "supports_quarter": metric.quarter_column is not None}


@router.get("/projects/{project_id}/dashboards/{dashboard_id}/filter-options")
def dashboard_filter_options(project_id: str, dashboard_id: str, user=Depends(identity)):
    """Quarters that hold data inside the dashboard's own scope; `None` means unknown (keep Q1–Q4)."""
    with database() as db:
        member = membership(db, project_id, user)
        row = get_dashboard(db, project_id, dashboard_id)
        raw = row["published"] if member["role"] == "viewer" else row["draft"]
        output = json.loads(raw) if raw else None
        if not output or not output.get("plan"):
            return {"quarters": None}
        context = source_context(db, project_id, dashboard_id, output.get("semantic_version"))
        if not context:
            return {"quarters": None}
        source, _semantic_version, model = context
        plan = output["plan"]
        metric = next((item for item in model.metrics if item.id == plan.get("metric")), None)
        if not metric or not metric.quarter_column:
            return {"quarters": []}
        try:
            scope_region = enforce_rls_scope(plan.get("region"), member["region"])
        except QueryGuardError as exc:
            deny(exc.message)
        try:
            quarters = available_quarters(source_connection(source), source["schema_name"], model, metric, scope_region,
                                          json.loads(source["metadata"]), plan.get("dimension_value"),
                                          plan.get("dimension_ref"))
        except (ValueError, QueryGuardError, psycopg.Error):
            return {"quarters": None}
        return {"quarters": quarters}


@router.post("/projects/{project_id}/dashboards/{dashboard_id}/messages")
def message(project_id: str, dashboard_id: str, payload: Message, user=Depends(identity)):
    with database() as db:
        member = membership(db, project_id, user, edit=True)
        row = get_dashboard(db, project_id, dashboard_id)
        base_version = row["version"]
        if payload.expected_version is not None and payload.expected_version != base_version:
            deny("Bản nháp đã thay đổi. Hãy tải lại trước khi chỉnh sửa.", 409)
        pending = db.execute(
            "SELECT state FROM clarifications WHERE dashboard_id=? AND user_id=? AND version=?",
            (dashboard_id, user["id"], base_version),
        ).fetchone()
        previous = json.loads(row["draft"])["plan"] if row["draft"] else None
        context = source_context(db, project_id, dashboard_id)
        if context:
            if previous and previous.get("dimension_value") is not None and not previous.get("dimension_ref"):
                old_metric = next((item for item in context[2].metrics if item.id == previous.get("metric")), None)
                if old_metric and old_metric.dimensions:
                    previous["dimension_ref"] = old_metric.dimensions[0].model_dump()
            if db.execute("SELECT 1 FROM source_revalidation WHERE source_id=?", (context[0]["id"],)).fetchone():
                deny("Schema nguồn đã cập nhật. Hãy xác nhận lại trước khi chỉnh dashboard.", 409)
            latest = db.execute("SELECT MAX(version) FROM semantic_versions WHERE source_id=?", (context[0]["id"],)).fetchone()[0]
            context = source_context(db, project_id, dashboard_id, latest)
    pending_state = json.loads(pending["state"]) if pending else None
    if context:
        guard = (lambda: model_quota(user["id"])) if get_settings().app_env == "production" else None
        try:
            turn = plan_semantic_turn(payload.text, context[2], previous, pending_state, metric_id=payload.metric_id, model_guard=guard)
        except QuotaExceededError as exc:
            raise HTTPException(429, detail={"message": "Đã hết hạn mức LLM. Hãy thử lại sau.", "retry_at": exc.retry_at},
                                headers={"Retry-After": str(max(1, math.ceil(exc.retry_at - time.time())))}) from exc
        if turn["status"] == "error":
            err_payload = {"message": turn["message"], "code": turn.get("code", "unknown_request"), "stage": "intent"}
            if "fallback" in turn:
                err_payload["fallback"] = turn["fallback"]
            return {"ok": False, "status": "error", "error": err_payload}
        if turn["status"] == "clarification":
            clarification = {"question": turn["question"], "options": turn["options"]}
            if "choices" in turn:
                clarification["choices"] = turn["choices"]
            turn = {"status": "clarification", "clarification": clarification, "pending": turn["pending"]}
    else:
        if payload.metric_id is not None:
            deny("Dashboard cũ chỉ hỗ trợ chọn KPI qua nội dung tin nhắn.", 422)
        turn = plan_turn(payload.text, previous, pending_state)
    if turn["status"] == "error":
        return {"ok": False, **turn}
    if turn["status"] == "ready":
        try:
            output = execute_source_dashboard(context, turn["plan"], member["region"], original_question=payload.text) if context else execute_plan(turn["plan"], member["region"])
        except LabError as exc:
            if exc.code == "access_denied":
                deny(exc.message)
            error = {"code": exc.code, "message": exc.message, "stage": exc.stage}
            if exc.code == "no_data":
                error["fallback"] = _dashboard_fallback("no_data")
            return {"ok": False, "status": "error", "error": error}
        except HTTPException as exc:
            if exc.status_code < 500:
                raise
            return {"ok": False, "status": "error", "error": {
                "code": "service_unavailable",
                "message": "Dịch vụ dữ liệu đang tạm thời không sẵn sàng. Hãy thử lại sau.",
                "stage": "query",
                "fallback": {"reason": "service_unavailable", "suggestions": [], "prompts": [],
                             "scope_options": [], "can_open_source": False},
            }}

    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        current = membership(db, project_id, user, edit=True)
        if current["region"] != member["region"] or get_dashboard(db, project_id, dashboard_id)["version"] != base_version:
            deny("Bản nháp hoặc quyền truy cập đã thay đổi. Hãy tải lại.", 409)
        if context and db.execute("SELECT 1 FROM source_revalidation WHERE source_id=?", (context[0]["id"],)).fetchone():
            deny("Schema nguồn đã cập nhật. Hãy xác nhận lại trước khi chỉnh dashboard.", 409)
        if context and db.execute("SELECT MAX(version) FROM semantic_versions WHERE source_id=?", (context[0]["id"],)).fetchone()[0] != context[1]:
            deny("Schema đã thay đổi. Hãy thử lại.", 409)
        if turn["status"] == "clarification":
            db.execute(
                """INSERT INTO clarifications VALUES(?,?,?,?,?)
                   ON CONFLICT(dashboard_id,user_id) DO UPDATE SET version=excluded.version,state=excluded.state,question=excluded.question""",
                (dashboard_id, user["id"], base_version, json.dumps(turn["pending"]), json.dumps(turn["clarification"])),
            )
            db.execute("INSERT INTO dashboard_messages(dashboard_id,author,role,text,created_at) VALUES(?,?,?,?,?)",
                       (dashboard_id, user["email"], "user", payload.text, time.time()))
            db.execute("INSERT INTO dashboard_messages(dashboard_id,author,role,text,created_at) VALUES(?,?,?,?,?)",
                       (dashboard_id, user["email"], "agent", turn["clarification"]["question"], time.time()))
            return {"ok": False, "status": "clarification", "clarification": turn["clarification"]}
        version = base_version
        if context:
            db.execute("UPDATE dashboard_sources SET semantic_version=? WHERE dashboard_id=?", (context[1], dashboard_id))
        output.update(version=version, semantic_version=context[1] if context else 1)
        serialized = json.dumps(output, ensure_ascii=False)
        plan_obj = output.get("plan") or {}
        explicit_title = (
            plan_obj.get("title")
            if plan_obj.get("title_explicit") or (not context and "đổi tiêu đề" in payload.text.casefold())
            else None
        )
        if explicit_title:
            db.execute(
                "UPDATE dashboards SET title=?,draft=?,draft_dirty=1,draft_revision=COALESCE(draft_revision,0)+1,updated_at=? WHERE id=?",
                (str(explicit_title)[:120], serialized, time.time(), dashboard_id),
            )
        else:
            db.execute(
                "UPDATE dashboards SET draft=?,draft_dirty=1,draft_revision=COALESCE(draft_revision,0)+1,updated_at=? WHERE id=?",
                (serialized, time.time(), dashboard_id),
            )
        db.execute("INSERT INTO dashboard_messages(dashboard_id,author,role,text,created_at) VALUES(?,?,?,?,?)",
                   (dashboard_id, user["email"], "user", payload.text, time.time()))
        db.execute("INSERT INTO dashboard_messages(dashboard_id,author,role,text,created_at) VALUES(?,?,?,?,?)",
                   (dashboard_id, user["email"], "agent", output.get("result", {}).get("insight") or "Đã cập nhật bản xem trước.", time.time()))
        db.execute("DELETE FROM clarifications WHERE dashboard_id=?", (dashboard_id,))
        return output


@router.post("/projects/{project_id}/dashboards/{dashboard_id}/approve")
def approve_dashboard(project_id: str, dashboard_id: str, payload: Approval, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        member = membership(db, project_id, user, approve=True)
        row = get_dashboard(db, project_id, dashboard_id)
        if not row["draft"]:
            deny("Bản nháp đã thay đổi. Hãy xem lại trước khi duyệt.", 409)
        context = source_context(db, project_id, dashboard_id)
        if context:
            if db.execute("SELECT 1 FROM source_revalidation WHERE source_id=?", (context[0]["id"],)).fetchone():
                deny("Schema nguồn đã cập nhật. Hãy xác nhận lại trước khi duyệt.", 409)
            latest = db.execute("SELECT MAX(version) FROM semantic_versions WHERE source_id=?", (context[0]["id"],)).fetchone()[0]
            if latest != context[1]:
                deny("Schema đã thay đổi. Cần tạo bản xem trước theo schema mới trước khi duyệt.", 409)
        draft_obj = json.loads(row["draft"])
        if member["region"] and draft_obj["plan"]["region"] != member["region"]:
            deny("Không thể duyệt dashboard vượt phạm vi dữ liệu.")
        if row["published"] and not row["draft_dirty"]:
            published_ver = json.loads(row["published"])["version"]
            if payload.version is not None and payload.version != published_ver:
                deny("Bản nháp đã thay đổi. Hãy xem lại trước khi duyệt.", 409)
            return {"ok": True, "version": published_ver}
        max_published = db.execute(
            "SELECT COALESCE(MAX(version), 0) FROM versions WHERE dashboard_id=? AND approved_at IS NOT NULL",
            (dashboard_id,),
        ).fetchone()[0]
        next_version = max(row["version"] or 0, max_published) + 1
        if payload.version is not None and payload.version != next_version:
            deny("Bản nháp đã thay đổi. Hãy xem lại trước khi duyệt.", 409)
        now = time.time()
        widgets = json.loads(row["widgets"]) if row["widgets"] else draft_obj.get("widgets")
        published_obj = {**draft_obj, "version": next_version, **({"widgets": widgets} if widgets else {})}
        published_json = json.dumps(published_obj, ensure_ascii=False)
        artifact = sanitize_artifact_payload(
            published_obj,
            dashboard_id=dashboard_id,
            title=row["title"],
            version=next_version,
            published_by=user["email"],
            published_at=now,
            widgets=widgets,
        )
        db.execute(
            "UPDATE dashboards SET draft=?, published=?, version=?, draft_dirty=0, updated_at=? WHERE id=?",
            (published_json, published_json, next_version, now, dashboard_id),
        )
        db.execute(
            """INSERT INTO versions(dashboard_id,version,output,author,approved_by,approved_at)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(dashboard_id,version) DO UPDATE SET output=excluded.output,author=excluded.author,approved_by=excluded.approved_by,approved_at=excluded.approved_at""",
            (dashboard_id, next_version, published_json, user["email"], user["email"], now),
        )
        db.execute(
            """INSERT INTO dashboard_artifacts VALUES(?,?,?,?,?,?,?,?)
               ON CONFLICT(dashboard_id,version) DO UPDATE SET id=excluded.id,title=excluded.title,payload=excluded.payload,published_by=excluded.published_by,published_at=excluded.published_at""",
            (secrets.token_hex(16), dashboard_id, project_id, next_version, row["title"],
             json.dumps(artifact, ensure_ascii=False), user["email"], now),
        )
        record_audit(db, project_id, user["email"], "artifact_published",
                     {"dashboard_id": dashboard_id, "version": next_version}, now)
    return {"ok": True, "version": next_version}


@router.post("/projects/{project_id}/dashboards/{dashboard_id}/rollback")
def rollback_dashboard(project_id: str, dashboard_id: str, payload: RollbackRequest, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        member = membership(db, project_id, user, edit=True)
        get_dashboard(db, project_id, dashboard_id)
        ver_row = db.execute(
            "SELECT version, output, author, approved_by, approved_at FROM versions WHERE dashboard_id=? AND version=? AND approved_at IS NOT NULL",
            (dashboard_id, payload.version),
        ).fetchone()
        if not ver_row:
            deny("Không tìm thấy phiên bản đã phát hành này để khôi phục.", 404)
        restored = json.loads(ver_row["output"])
        if member["region"] and restored.get("plan", {}).get("region") != member["region"]:
            deny("Không thể khôi phục phiên bản vượt phạm vi dữ liệu.")
        restored["version"] = payload.version
        restored_widgets = restored.get("widgets") or []
        serialized = json.dumps(restored, ensure_ascii=False)
        widgets_json = json.dumps(restored_widgets, ensure_ascii=False) if restored_widgets else None
        now = time.time()
        can_approve_role = member["role"] in ("owner", "admin") or bool(member["approve"])
        if can_approve_role:
            db.execute(
                "UPDATE dashboards SET draft=?, widgets=?, published=?, draft_dirty=0, draft_revision=COALESCE(draft_revision,0)+1, updated_at=? WHERE id=?",
                (serialized, widgets_json, serialized, now, dashboard_id),
            )
            record_audit(
                db,
                project_id,
                user["email"],
                "artifact_rolled_back",
                {"dashboard_id": dashboard_id, "target_version": payload.version},
                now,
            )
        else:
            db.execute(
                "UPDATE dashboards SET draft=?, widgets=?, draft_dirty=1, draft_revision=COALESCE(draft_revision,0)+1, updated_at=? WHERE id=?",
                (serialized, widgets_json, now, dashboard_id),
            )
        db.execute("DELETE FROM clarifications WHERE dashboard_id=?", (dashboard_id,))
    return {"ok": True, "version": payload.version, "published": can_approve_role}


@router.post("/projects/{project_id}/dashboards/{dashboard_id}/widgets")
def pin_widget(project_id: str, dashboard_id: str, payload: WidgetCreate, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        row = get_dashboard(db, project_id, dashboard_id)
        if not row["draft"]:
            deny("Cần tạo ít nhất một bản xem trước trước khi ghim widget.", 422)
        draft_obj = json.loads(row["draft"])
        widgets = json.loads(row["widgets"]) if row["widgets"] else []
        widget_title = (payload.title or "").strip() or draft_obj.get("plan", {}).get("title") or row["title"]
        new_widget = {
            "id": secrets.token_hex(8),
            "title": widget_title,
            "col_span": payload.col_span,
            "output": {k: v for k, v in draft_obj.items() if k != "widgets"},
        }
        widgets.append(new_widget)
        version = row["version"]
        draft_obj["widgets"] = widgets
        draft_obj["version"] = version
        serialized = json.dumps(draft_obj, ensure_ascii=False)
        widgets_json = json.dumps(widgets, ensure_ascii=False)
        db.execute(
            "UPDATE dashboards SET draft=?, widgets=?, draft_dirty=1, draft_revision=COALESCE(draft_revision,0)+1, updated_at=? WHERE id=?",
            (serialized, widgets_json, time.time(), dashboard_id),
        )
    return {"ok": True, "version": version, "widget": new_widget, "widgets": widgets}


@router.patch("/projects/{project_id}/dashboards/{dashboard_id}/widgets/{widget_id}")
def update_widget(project_id: str, dashboard_id: str, widget_id: str, payload: WidgetUpdate, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        row = get_dashboard(db, project_id, dashboard_id)
        widgets = json.loads(row["widgets"]) if row["widgets"] else []
        target = next((w for w in widgets if w["id"] == widget_id), None)
        if not target:
            deny("Không tìm thấy widget.", 404)
        if payload.title is not None:
            target["title"] = payload.title.strip()
        if payload.col_span is not None:
            target["col_span"] = payload.col_span
        if payload.chart is not None and isinstance(target.get("output"), dict):
            target_plan = dict(target["output"].get("plan") or {})
            target_plan["chart"] = payload.chart
            target_plan["chart_explicit"] = True
            target_plan["chart_reason"] = "Áp dụng loại biểu đồ do người dùng chọn."
            target["output"] = {**target["output"], "plan": target_plan}
        if payload.axis is not None:
            target["axis"] = payload.axis
        version = row["version"]
        draft_obj = json.loads(row["draft"]) if row["draft"] else {}
        draft_obj["widgets"] = widgets
        draft_obj["version"] = version
        serialized = json.dumps(draft_obj, ensure_ascii=False)
        db.execute(
            "UPDATE dashboards SET draft=?, widgets=?, draft_dirty=1, draft_revision=COALESCE(draft_revision,0)+1, updated_at=? WHERE id=?",
            (serialized, json.dumps(widgets, ensure_ascii=False), time.time(), dashboard_id),
        )
    return {"ok": True, "version": version, "widgets": widgets}


@router.patch("/projects/{project_id}/dashboards/{dashboard_id}/display")
def update_display(project_id: str, dashboard_id: str, payload: DisplayUpdate, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        row = get_dashboard(db, project_id, dashboard_id)
        if not row["draft"]:
            deny("Cần tạo ít nhất một bản xem trước trước khi đổi kiểu biểu đồ.", 422)
        draft_obj = json.loads(row["draft"])
        plan = dict(draft_obj.get("plan") or {})
        plan["chart"] = payload.chart
        plan["chart_explicit"] = True
        plan["chart_reason"] = "Áp dụng loại biểu đồ do người dùng chọn."
        version = row["version"]
        draft_obj["plan"] = plan
        draft_obj["version"] = version
        serialized = json.dumps(draft_obj, ensure_ascii=False)
        db.execute(
            "UPDATE dashboards SET draft=?, draft_dirty=1, draft_revision=COALESCE(draft_revision,0)+1, updated_at=? WHERE id=?",
            (serialized, time.time(), dashboard_id),
        )
    return {"ok": True, "version": version, "chart": payload.chart}


@router.delete("/projects/{project_id}/dashboards/{dashboard_id}/widgets/{widget_id}")
def delete_widget(project_id: str, dashboard_id: str, widget_id: str, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        row = get_dashboard(db, project_id, dashboard_id)
        widgets = json.loads(row["widgets"]) if row["widgets"] else []
        next_widgets = [w for w in widgets if w["id"] != widget_id]
        if len(next_widgets) == len(widgets):
            deny("Không tìm thấy widget.", 404)
        version = row["version"]
        draft_obj = json.loads(row["draft"]) if row["draft"] else {}
        draft_obj["widgets"] = next_widgets
        draft_obj["version"] = version
        serialized = json.dumps(draft_obj, ensure_ascii=False)
        db.execute(
            "UPDATE dashboards SET draft=?, widgets=?, draft_dirty=1, draft_revision=COALESCE(draft_revision,0)+1, updated_at=? WHERE id=?",
            (serialized, json.dumps(next_widgets, ensure_ascii=False), time.time(), dashboard_id),
        )
    return {"ok": True, "version": version, "widgets": next_widgets}


@router.put("/projects/{project_id}/dashboards/{dashboard_id}/widgets/reorder")
def reorder_widgets(project_id: str, dashboard_id: str, payload: WidgetReorder, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        row = get_dashboard(db, project_id, dashboard_id)
        widgets = json.loads(row["widgets"]) if row["widgets"] else []
        by_id = {w["id"]: w for w in widgets}
        requested = set(payload.widget_ids)
        reordered = [by_id[wid] for wid in payload.widget_ids if wid in by_id] + [
            w for w in widgets if w["id"] not in requested
        ]
        version = row["version"]
        draft_obj = json.loads(row["draft"]) if row["draft"] else {}
        draft_obj["widgets"] = reordered
        draft_obj["version"] = version
        serialized = json.dumps(draft_obj, ensure_ascii=False)
        db.execute(
            "UPDATE dashboards SET draft=?, widgets=?, draft_dirty=1, draft_revision=COALESCE(draft_revision,0)+1, updated_at=? WHERE id=?",
            (serialized, json.dumps(reordered, ensure_ascii=False), time.time(), dashboard_id),
        )
    return {"ok": True, "version": version, "widgets": reordered}


@router.post("/projects/{project_id}/dashboards/delete-history")
def delete_history(project_id: str, payload: HistoryDeletion, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        if payload.source_id:
            source_record(db, project_id, payload.source_id)
        if payload.source_id is None:
            rows = db.execute("""SELECT d.id FROM dashboards d LEFT JOIN dashboard_sources ds ON ds.dashboard_id=d.id
                               WHERE d.project_id=? AND ds.source_id IS NULL""", (project_id,)).fetchall()
        else:
            rows = db.execute("""SELECT d.id FROM dashboards d LEFT JOIN dashboard_sources ds ON ds.dashboard_id=d.id
                               WHERE d.project_id=? AND ds.source_id = ?""", (project_id, payload.source_id)).fetchall()
        ids = {row["id"] for row in rows}
        if ids != set(payload.dashboard_ids) or len(ids) != len(payload.dashboard_ids):
            deny("Danh sách phiên đã thay đổi. Hãy xem lại trước khi xóa.", 409)
        for dashboard_id in ids:
            for table in ("clarifications", "dashboard_messages", "dashboard_sources", "versions", "dashboard_artifacts", "dashboard_shares", "dashboard_schedules"):
                db.execute(f"DELETE FROM {table} WHERE dashboard_id=?", (dashboard_id,))
            db.execute("DELETE FROM dashboards WHERE project_id=? AND id=?", (project_id, dashboard_id))
    return {"deleted": len(ids)}


@router.delete("/projects/{project_id}/dashboards/{dashboard_id}")
def delete_dashboard(project_id: str, dashboard_id: str, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, edit=True)
        get_dashboard(db, project_id, dashboard_id)
        for table in ("clarifications", "dashboard_messages", "dashboard_sources", "versions", "dashboard_artifacts", "dashboard_shares", "dashboard_schedules"):
            db.execute(f"DELETE FROM {table} WHERE dashboard_id=?", (dashboard_id,))
        db.execute("DELETE FROM dashboards WHERE project_id=? AND id=?", (project_id, dashboard_id))
    return {"ok": True}


@router.get("/projects/{project_id}/dashboards/{dashboard_id}/shares")
def list_shares(project_id: str, dashboard_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, edit=True)
        get_dashboard(db, project_id, dashboard_id)
        rows = db.execute(
            """SELECT s.id, s.artifact_version, s.share_type, u.email AS target_email,
                      s.scope_region, s.created_by, s.created_at, s.expires_at, s.revoked_at
               FROM dashboard_shares s
               LEFT JOIN users u ON u.id=s.target_user_id
               WHERE s.project_id=? AND s.dashboard_id=?
               ORDER BY s.created_at DESC""",
            (project_id, dashboard_id),
        ).fetchall()
        return [dict(r) for r in rows]


@router.post("/projects/{project_id}/dashboards/{dashboard_id}/shares")
def create_share(project_id: str, dashboard_id: str, payload: ShareCreate, user=Depends(identity)):
    with database() as db:
        member = membership(db, project_id, user, approve=True)
        row = get_dashboard(db, project_id, dashboard_id)
        if not row["published"]:
            deny("Dashboard cần được duyệt phát hành trước khi chia sẻ artifact.", 422)
        published = json.loads(row["published"])
        version = int(published.get("version") or 1)
        scope_region = member["region"] or payload.scope_region
        if member["region"] and payload.scope_region and payload.scope_region != member["region"]:
            deny("Không thể tạo chia sẻ vượt phạm vi vùng dữ liệu của bạn.")
        target_user_id = None
        if payload.share_type == "user":
            if not payload.target_email:
                deny("Nhập email người nhận chia sẻ.", 422)
            target = db.execute("SELECT id FROM users WHERE email=?", (payload.target_email.strip().lower(),)).fetchone()
            if not target:
                deny("Người nhận cần đăng ký tài khoản trước khi được chia sẻ.", 404)
            target_user_id = target["id"]
        context = source_context(db, project_id, dashboard_id, published.get("semantic_version"))
        artifact_row = db.execute(
            "SELECT * FROM dashboard_artifacts WHERE dashboard_id=? AND version=?",
            (dashboard_id, version),
        ).fetchone()
        raw_widgets = (
            json.loads(artifact_row["payload"])["widgets"]
            if artifact_row
            else (published.get("widgets") or [{"id": "primary", "title": row["title"], "col_span": 2, "output": published}])
        )
        frozen_widgets = []
        for w in raw_widgets:
            w_out = w["output"] if "output" in w else w
            w_plan = dict(w_out.get("plan") or {})
            w_region = w_plan.get("region")
            if w_region and (scope_region is None or w_region != scope_region):
                deny("Không thể chia sẻ vượt phạm vi vùng dữ liệu của bản phát hành.")
            if scope_region and not w_region:
                scoped_plan = {**w_plan, "region": scope_region}
                try:
                    w_out = (
                        {**execute_source_dashboard(context, scoped_plan, scope_region), "version": version}
                        if context
                        else {**execute_plan(scoped_plan, scope_region), "version": version, "semantic_version": 1}
                    )
                except LabError as exc:
                    deny(exc.message, 422)
            frozen_widgets.append(sanitize_widget({**w, "output": w_out}, default_title=row["title"]))
        ver_meta = db.execute(
            "SELECT approved_by, approved_at FROM versions WHERE dashboard_id=? AND version=?",
            (dashboard_id, version),
        ).fetchone()
        frozen_payload = sanitize_artifact_payload(
            frozen_widgets[0]["output"] if frozen_widgets else published,
            dashboard_id=dashboard_id,
            title=row["title"],
            version=version,
            published_by=(ver_meta["approved_by"] if ver_meta and ver_meta["approved_by"] else user["email"]),
            published_at=(ver_meta["approved_at"] if ver_meta and ver_meta["approved_at"] else time.time()),
            widgets=frozen_widgets,
            scope_region=scope_region,
        )
        share_id = secrets.token_hex(16)
        raw_token = generate_share_token() if payload.share_type == "link" else None
        token_digest = hash_share_token(raw_token) if raw_token else None
        now = time.time()
        expires_at = now + payload.expires_in_hours * 3600 if payload.expires_in_hours else None
        db.execute(
            "INSERT INTO dashboard_shares VALUES(?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
            (share_id, dashboard_id, project_id, version, payload.share_type, target_user_id,
             token_digest, scope_region, json.dumps(frozen_payload, ensure_ascii=False), user["email"], now, expires_at),
        )
        record_audit(db, project_id, user["email"], "share_created",
                     {"dashboard_id": dashboard_id, "share_type": payload.share_type, "scope_region": scope_region}, now)
    return {
        "id": share_id,
        "share_type": payload.share_type,
        "artifact_version": version,
        "scope_region": scope_region,
        "share_token": raw_token,
        "share_url": f"/share/{raw_token}" if raw_token else None,
        "expires_at": expires_at,
    }


@router.delete("/projects/{project_id}/dashboards/{dashboard_id}/shares/{share_id}")
def revoke_share(project_id: str, dashboard_id: str, share_id: str, user=Depends(identity)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        membership(db, project_id, user, approve=True)
        get_dashboard(db, project_id, dashboard_id)
        row = db.execute(
            "SELECT id FROM dashboard_shares WHERE id=? AND project_id=? AND dashboard_id=?",
            (share_id, project_id, dashboard_id),
        ).fetchone()
        if not row:
            deny("Không tìm thấy liên kết chia sẻ.", 404)
        now = time.time()
        db.execute("UPDATE dashboard_shares SET revoked_at=? WHERE id=?", (now, share_id))
        record_audit(db, project_id, user["email"], "share_revoked", {"share_id": share_id}, now)
    return {"ok": True}


@router.get("/projects/{project_id}/dashboards/{dashboard_id}/schedules")
def list_schedules(project_id: str, dashboard_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, edit=True)
        get_dashboard(db, project_id, dashboard_id)
        return [
            dict(r)
            for r in db.execute(
                "SELECT * FROM dashboard_schedules WHERE project_id=? AND dashboard_id=? AND enabled=1 ORDER BY created_at DESC",
                (project_id, dashboard_id),
            )
        ]


@router.post("/projects/{project_id}/dashboards/{dashboard_id}/schedules")
def create_schedule(project_id: str, dashboard_id: str, payload: ScheduleCreate, user=Depends(identity)):
    with database() as db:
        member = membership(db, project_id, user, approve=True)
        row = get_dashboard(db, project_id, dashboard_id)
        if not row["published"]:
            deny("Dashboard cần được phát hành trước khi lập lịch làm mới.", 422)
        scope_region = member["region"] or payload.scope_region
        if member["region"] and payload.scope_region and payload.scope_region != member["region"]:
            deny("Không thể lập lịch vượt phạm vi vùng dữ liệu.")
        schedule_id = secrets.token_hex(16)
        now = time.time()
        db.execute(
            "INSERT INTO dashboard_schedules VALUES(?,?,?,?,?,NULL,NULL,0,?,?,1)",
            (schedule_id, dashboard_id, project_id, payload.cron_label, scope_region, user["email"], now),
        )
        record_audit(db, project_id, user["email"], "schedule_created",
                     {"dashboard_id": dashboard_id, "cron_label": payload.cron_label, "scope_region": scope_region}, now)
    return {"id": schedule_id, "cron_label": payload.cron_label, "scope_region": scope_region}


@router.post("/projects/{project_id}/dashboards/{dashboard_id}/schedules/{schedule_id}/run")
def run_schedule(project_id: str, dashboard_id: str, schedule_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, approve=True)
        row = get_dashboard(db, project_id, dashboard_id)
        sched = db.execute(
            "SELECT * FROM dashboard_schedules WHERE id=? AND project_id=? AND dashboard_id=? AND enabled=1",
            (schedule_id, project_id, dashboard_id),
        ).fetchone()
        if not sched:
            deny("Không tìm thấy lịch làm mới.", 404)
        if not row["published"]:
            deny("Dashboard chưa có bản phát hành.", 422)
        published = json.loads(row["published"])
        context = source_context(db, project_id, dashboard_id, published.get("semantic_version"))
        plan = {**published["plan"], "region": sched["scope_region"] or published["plan"].get("region")}
    try:
        refreshed = execute_source_dashboard(context, plan, sched["scope_region"]) if context else execute_plan(plan, sched["scope_region"])
        anomalies = refreshed.get("result", {}).get("analytics", {}).get("anomalies", [])
        status_label = "anomaly_alert" if anomalies else "ok"
        anomaly_count = len(anomalies)
    except LabError as exc:
        status_label = f"error:{exc.code}"
        anomaly_count = 0
    now = time.time()
    with database() as db:
        db.execute(
            "UPDATE dashboard_schedules SET last_run_at=?, last_status=?, last_anomalies=? WHERE id=?",
            (now, status_label, anomaly_count, schedule_id),
        )
        record_audit(db, project_id, user["email"], "schedule_executed",
                     {"schedule_id": schedule_id, "status": status_label, "anomalies": anomaly_count}, now)
    return {"ok": status_label in ("ok", "anomaly_alert"), "status": status_label, "anomalies": anomaly_count, "ran_at": now}


@router.delete("/projects/{project_id}/dashboards/{dashboard_id}/schedules/{schedule_id}")
def delete_schedule(project_id: str, dashboard_id: str, schedule_id: str, user=Depends(identity)):
    with database() as db:
        membership(db, project_id, user, approve=True)
        res = db.execute(
            "UPDATE dashboard_schedules SET enabled=0 WHERE id=? AND project_id=? AND dashboard_id=?",
            (schedule_id, project_id, dashboard_id),
        )
        if res.rowcount == 0:
            deny("Không tìm thấy lịch làm mới.", 404)
    return {"ok": True}


@router.get("/shared/{token}")
def read_shared_artifact(token: str):
    digest = hash_share_token(token)
    with database() as db:
        row = db.execute(
            """SELECT s.*, p.name AS project_name
               FROM dashboard_shares s
               LEFT JOIN projects p ON p.id=s.project_id
               WHERE s.token_hash=? AND s.share_type='link'""",
            (digest,),
        ).fetchone()
        if not row:
            deny("Liên kết chia sẻ không tồn tại.", 404)
        if row["revoked_at"] is not None:
            deny("Liên kết chia sẻ đã bị thu hồi.", 410)
        if row["expires_at"] is not None and row["expires_at"] < time.time():
            deny("Liên kết chia sẻ đã hết hạn.", 410)
        artifact = json.loads(row["snapshot_payload"])
        return {
            "share_id": row["id"],
            "project_name": row["project_name"] or "Workspace",
            "scope_region": row["scope_region"],
            "frozen": True,
            "shared_by": row["created_by"],
            "shared_at": row["created_at"],
            "expires_at": row["expires_at"],
            "artifact": artifact,
        }


@router.get("/shared-with-me")
def list_shared_with_me(user=Depends(identity)):
    with database() as db:
        now = time.time()
        rows = db.execute(
            """SELECT s.id, s.dashboard_id, s.project_id, s.artifact_version, s.scope_region,
                      s.created_by, s.created_at, s.expires_at,
                      p.name AS project_name, d.title AS dashboard_title
               FROM dashboard_shares s
               LEFT JOIN projects p ON p.id=s.project_id
               LEFT JOIN dashboards d ON d.id=s.dashboard_id
               WHERE s.share_type='user' AND s.target_user_id=? AND s.revoked_at IS NULL
                 AND (s.expires_at IS NULL OR s.expires_at > ?)
               ORDER BY s.created_at DESC""",
            (user["id"], now),
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/shared-with-me/{share_id}")
def read_shared_with_me_artifact(share_id: str, user=Depends(identity)):
    with database() as db:
        row = db.execute(
            """SELECT s.*, p.name AS project_name
               FROM dashboard_shares s
               LEFT JOIN projects p ON p.id=s.project_id
               WHERE s.id=? AND s.share_type='user' AND s.target_user_id=?""",
            (share_id, user["id"]),
        ).fetchone()
        if not row or row["revoked_at"] is not None:
            deny("Không tìm thấy artifact được chia sẻ.", 404)
        if row["expires_at"] is not None and row["expires_at"] < time.time():
            deny("Chia sẻ đã hết hạn.", 410)
        return {
            "share_id": row["id"],
            "project_name": row["project_name"] or "Workspace",
            "scope_region": row["scope_region"],
            "frozen": True,
            "shared_by": row["created_by"],
            "shared_at": row["created_at"],
            "artifact": json.loads(row["snapshot_payload"]),
        }


@router.get("/projects/{project_id}/dashboards/{dashboard_id}")
def dashboard(
    project_id: str, dashboard_id: str, region: str | None = None, quarter: str | None = None,
    dimension_value: str | None = None, user=Depends(identity)
):
    with database() as db:
        member = membership(db, project_id, user)
        row = get_dashboard(db, project_id, dashboard_id)
        raw = row["published"] if member["role"] == "viewer" else row["draft"]
        output = json.loads(raw) if raw else None
        raw_widgets = (
            (output.get("widgets") if output else None)
            if member["role"] == "viewer"
            else (json.loads(row["widgets"]) if row["widgets"] else (output.get("widgets") if output else None))
        )
        context = source_context(db, project_id, dashboard_id, output.get("semantic_version") if output else None)
        if output:
            plan = output["plan"].copy()
            valid_regions = (
                list(context[2].region_mapping.values)
                if context and context[2].region_mapping
                else ("Miền Bắc", "Miền Trung", "Miền Nam")
            )
            if region and region not in valid_regions:
                deny("Vùng không hợp lệ.", 422)
            if quarter and quarter not in ("Q1", "Q2", "Q3", "Q4"):
                deny("Quý không hợp lệ.", 422)
            if (
                (member["region"] and region and region != member["region"])
                or (plan["region"] and region and region != plan["region"])
                or (plan["quarter"] and quarter and quarter != plan["quarter"])
            ):
                deny("Bộ lọc vượt phạm vi được cấp.")
            if member["region"] and plan["region"] and plan["region"] != member["region"]:
                deny("Dashboard ngoài phạm vi dữ liệu.")
            if dimension_value is not None and (not context or len(dimension_value) > 255):
                deny("Bộ lọc chiều không hợp lệ.", 422)
            if region or quarter or member["region"] or dimension_value is not None:
                plan["region"] = region or plan["region"]
                plan["quarter"] = quarter or plan["quarter"]
                try:
                    if context:
                        output = {**execute_source_dashboard(context, plan, member["region"], dimension_value), "version": output["version"]}
                    else:
                        output = {**execute_plan(plan, member["region"]), "version": output["version"], "semantic_version": 1}
                except LabError as exc:
                    status = 503 if exc.code in ("warehouse_unavailable", "query_timeout") else 422
                    detail = {"code": exc.code, "message": exc.message, "stage": exc.stage}
                    if exc.code == "no_data":
                        detail["fallback"] = _dashboard_fallback("no_data")
                    raise HTTPException(status, detail=detail) from exc
        widgets = []
        # Page filters (region/quarter/dimension_value) also re-run pinned widgets that do not fix that scope themselves.
        filter_region = region if output else None
        filter_quarter = quarter if output else None
        primary_dim = None
        if dimension_value is not None and output and context:
            primary_metric = next((m for m in context[2].metrics if m.id == output["plan"].get("metric")), None)
            if output["plan"].get("group_by"):
                primary_dim = ColumnRef.model_validate(output["plan"]["group_by"])
            elif primary_metric and primary_metric.dimensions:
                primary_dim = primary_metric.dimensions[0]
        if raw_widgets:
            for item in raw_widgets:
                w_out = item["output"] if "output" in item else item
                w_plan = w_out.get("plan") or {}
                if member["role"] == "viewer" and member["region"] and w_plan.get("region") and w_plan["region"] != member["region"]:
                    continue
                needs_scope = bool(member["role"] == "viewer" and member["region"] and not w_plan.get("region") and context)
                apply_region = filter_region if filter_region and not w_plan.get("region") else None
                apply_quarter = filter_quarter if filter_quarter and not w_plan.get("quarter") else None
                apply_dimension = None
                if dimension_value is not None and primary_dim is not None and context and w_plan.get("dimension_value") is None:
                    w_metric = next((m for m in context[2].metrics if m.id == w_plan.get("metric")), None)
                    if w_metric and w_metric.dimensions and primary_dim in w_metric.dimensions:
                        apply_dimension = dimension_value
                filter_note = None
                if context and (apply_region or apply_quarter or apply_dimension is not None):
                    scoped_plan = {**w_plan, "region": apply_region or (member["region"] if needs_scope else w_plan.get("region"))}
                    if apply_quarter:
                        scoped_plan["quarter"] = apply_quarter
                    if apply_dimension is not None and primary_dim is not None:
                        scoped_plan["dimension_ref"] = primary_dim.model_dump()
                    try:
                        scoped_out = {
                            **execute_source_dashboard(
                                context,
                                scoped_plan,
                                member["region"],
                                apply_dimension,
                            ),
                            "version": w_out.get("version"),
                        }
                        item = {**item, "output": scoped_out}
                    except (LabError, HTTPException) as exc:
                        detail = getattr(exc, "detail", None)
                        filter_note = (detail.get("message") if isinstance(detail, dict) else None) or getattr(exc, "message", None) \
                            or "Không có dữ liệu cho bộ lọc này."
                        # Never fall back to the unfiltered numbers: keep only the plan so the note can render.
                        item = {**item, "output": {"ok": False, "version": w_out.get("version"), "plan": w_plan,
                                                   "result": None, "warnings": [], "trace": [], "elapsed_ms": 0}}
                elif needs_scope:
                    try:
                        scoped_out = {**execute_source_dashboard(context, {**w_plan, "region": member["region"]}, member["region"]), "version": w_out.get("version")}
                        item = {**item, "output": scoped_out}
                    except LabError:
                        continue
                clean = sanitize_widget(item) if member["role"] == "viewer" else item
                widgets.append({**clean, "filter_note": filter_note} if filter_note else clean)
        history = (
            [
                dict(r)
                for r in db.execute(
                    "SELECT version,author,approved_by,approved_at FROM versions WHERE dashboard_id=? AND approved_at IS NOT NULL ORDER BY version DESC",
                    (dashboard_id,),
                )
            ]
            if member["role"] != "viewer"
            else []
        )
        pending = db.execute(
            "SELECT question FROM clarifications WHERE dashboard_id=? AND user_id=? AND version=?",
            (dashboard_id, user["id"], row["version"]),
        ).fetchone() if member["role"] != "viewer" else None
        messages = [dict(item) for item in db.execute(
            "SELECT id,author,role,text,created_at FROM dashboard_messages WHERE dashboard_id=? ORDER BY id", (dashboard_id,)
        )] if member["role"] != "viewer" else []
        safe_output = sanitize_output(output) if (member["role"] == "viewer" and output) else output
        published_version = json.loads(row["published"])["version"] if row["published"] else None
        has_unpublished_changes = bool(row["draft"]) and (not row["published"] or bool(row["draft_dirty"]))
        next_publish_version = max(row["version"] or 0, history[0]["version"] if history else 0) + 1
        return {
            "output": safe_output,
            "widgets": widgets,
            "clarification": json.loads(pending["question"]) if pending else None,
            "history": history,
            "messages": messages,
            "published_version": published_version,
            "has_unpublished_changes": has_unpublished_changes,
            "next_publish_version": next_publish_version,
        }
