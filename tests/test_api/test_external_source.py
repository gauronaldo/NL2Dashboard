"""Opt-in end-to-end test against a separately provisioned PostgreSQL source."""

import os
import secrets

import psycopg
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from psycopg import sql

from src.api import workspace
from src.config import get_settings
from src.main import app
from src.services.postgres_metadata import inspect_schema
from src.services.semantic_model import SemanticModel
from src.services.semantic_query import preview_metric

QA_PORT = int(os.getenv("QA_POSTGRES_PORT", "55433"))


@pytest.mark.skipif(not os.getenv("TEST_SECOND_POSTGRES"), reason="Set TEST_SECOND_POSTGRES for second-source integration")
def test_second_postgres_builder_viewer(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "second-source.sqlite")
    monkeypatch.setattr(get_settings(), "source_encryption_key", Fernet.generate_key().decode())
    builder, viewer = TestClient(app), TestClient(app)
    for client, email in ((builder, "builder@example.test"), (viewer, "viewer@example.test")):
        assert client.post("/api/v1/workspace/auth/register", json={"email": email, "password": "test-password-123"}).status_code == 200
    base = "/api/v1/workspace/projects"
    project = builder.post(base, json={"name": "Sales"}).json()["id"]
    path = f"{base}/{project}"
    assert builder.put(path + "/members", json={"email": "viewer@example.test", "role": "viewer", "region": "Miền Bắc"}).status_code == 200
    source = builder.post(path + "/sources", json={"name": "Sales QA", "host": "127.0.0.1", "port": QA_PORT,
        "database": "qa_sales", "username": "qa_reader", "password": "qa_reader_only", "sslmode": "disable"})
    assert source.status_code == 200
    semantic = path + "/sources/" + source.json()["id"] + "/semantic"
    state = builder.get(semantic).json()
    model = state["model"]
    model["metrics"] = [{"id": "sales", "label": "Tổng bán", "unit": "đồng", "aggregation": "sum",
        "column": {"table": "sales", "column": "amount"}, "dimensions": [{"table": "sales", "column": "category"}]},
        {"id": "sales_a", "label": "Bán nhóm A", "unit": "đồng", "aggregation": "sum",
         "column": {"table": "sales", "column": "amount"},
         "filters": [{"column": {"table": "sales", "column": "category"}, "value": "A"}]}]
    model["region_mapping"] = {"column": {"table": "sales", "column": "area"},
                               "values": {"Miền Bắc": ["north"], "Miền Nam": ["south"]}}
    assert builder.put(semantic, json={"revision": 0, "model": model}).status_code == 200
    assert builder.post(semantic + "/confirm", json={"revision": 1}).status_code == 200
    preview = builder.post(semantic + "/preview", json={"revision": 1, "metric_id": "sales_a"})
    assert preview.status_code == 200 and preview.json()["value"] == 820
    dash = builder.post(path + "/dashboards", json={"name": "Tổng bán", "source_id": source.json()["id"]}).json()["id"]
    dashboard = path + "/dashboards/" + dash
    with psycopg.connect(host="127.0.0.1", port=QA_PORT, dbname="qa_sales", user="qa_reader", password="qa_reader_only") as connection:
        connection.read_only = True
        all_sales, north, north_a = connection.execute("""
            SELECT SUM(amount), SUM(amount) FILTER (WHERE area = 'north'),
                   SUM(amount) FILTER (WHERE area = 'north' AND category = 'A')
            FROM public.sales
        """).fetchone()
    assert (all_sales, north, north_a) == (900, 200, 120)
    with monkeypatch.context() as checks:
        checks.setattr(psycopg, "connect", lambda *a, **kw: pytest.fail("Invalid scope reached PostgreSQL"))
        for text in ("Miền Trung", "quý 2"):
            failure = builder.post(dashboard + "/messages", json={"text": text, "metric_id": "sales", "expected_version": 0})
            assert failure.status_code == 422 or (failure.status_code == 200 and failure.json()["status"] == "error")
        assert builder.get(dashboard).json()["history"] == []
    output = builder.post(dashboard + "/messages", json={"text": "Tổng bán", "metric_id": "sales", "expected_version": 0}).json()
    assert output["result"]["total"] == all_sales
    assert [item["label"] for item in output["result"]["series"]] == ["A", "B"]
    assert output["metric_definition"]["formula"] == "SUM(sales.amount)"
    assert builder.post(dashboard + "/approve", json={"version": 1}).status_code == 200
    scoped = viewer.get(dashboard).json()["output"]
    assert scoped["result"]["total"] == north
    assert viewer.get(dashboard, params={"region": "Miền Nam"}).status_code == 403
    filtered = viewer.get(dashboard, params={"dimension_value": "A"}).json()["output"]
    assert filtered["result"]["total"] == north_a
    unmapped = builder.post(dashboard + "/messages", json={"text": "Tổng bán quý 2", "expected_version": 1})
    assert unmapped.status_code == 422 and "quý" in unmapped.json()["detail"]["message"]
    assert builder.get(dashboard).json()["output"]["version"] == 1
    draft = builder.post(dashboard + "/messages", json={"text": "đổi thành biểu đồ đường", "expected_version": 1})
    assert draft.status_code == 200 and draft.json()["version"] == 1
    published = viewer.get(dashboard).json()["output"]
    assert published["version"] == 1 and published["result"]["total"] == 200
    assert builder.post(dashboard + "/approve", json={"version": 1}).status_code == 409
    assert builder.post(dashboard + "/messages", json={"text": "Tổng bán", "expected_version": 0}).status_code == 409
    filtered_draft = builder.post(dashboard + "/messages", json={"text": "lọc category = A", "expected_version": 1}).json()
    assert filtered_draft["version"] == 1 and filtered_draft["result"]["total"] == 820
    assert builder.post(dashboard + "/approve", json={"version": 2}).status_code == 200
    scoped = viewer.get(dashboard).json()["output"]
    assert scoped["result"]["total"] == 120 and scoped["plan"]["dimension_value"] == "A"
    assert viewer.get(dashboard, params={"dimension_value": "B"}).status_code == 403
    assert viewer.get(dashboard, params={"dimension_value": "A"}).json()["output"]["result"]["total"] == 120
    rejected = builder.post(dashboard + "/messages", json={"text": "Bán nhóm A", "expected_version": 2}).json()
    assert rejected["status"] == "error" and "chiều lọc" in rejected["error"]["message"]
    assert builder.get(dashboard).json()["output"]["version"] == 2
    changed = builder.post(dashboard + "/messages", json={"text": "Bán nhóm A bỏ lọc chiều", "expected_version": 2}).json()
    assert changed["version"] == 2 and changed["result"]["total"] == 820
    assert viewer.get(dashboard).json()["output"]["result"]["total"] == 120


@pytest.mark.skipif(not os.getenv("TEST_SECOND_POSTGRES"), reason="Set TEST_SECOND_POSTGRES for second-source integration")
def test_connection_reports_bad_credentials_and_missing_read_access(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "connection-check.sqlite")
    monkeypatch.setattr(get_settings(), "source_encryption_key", Fernet.generate_key().decode())
    client = TestClient(app)
    assert client.post("/api/v1/workspace/auth/register", json={"email": "owner@example.test", "password": "test-password-123"}).status_code == 200
    project = client.post("/api/v1/workspace/projects", json={"name": "Connections"}).json()["id"]
    endpoint = f"/api/v1/workspace/projects/{project}/sources"
    source = {"name": "No access", "host": "127.0.0.1", "port": QA_PORT, "database": "qa_sales",
              "username": "qa_reader", "password": "incorrect-password", "sslmode": "disable"}
    failure = client.post(endpoint, json=source)
    assert failure.status_code == 422 and "kết nối" in failure.json()["detail"]["message"]
    role = "qa_no_read_" + secrets.token_hex(6)
    admin = {"host": "127.0.0.1", "port": QA_PORT, "dbname": "qa_sales", "user": "postgres", "password": "qa_admin_only"}
    with psycopg.connect(**admin) as connection:
        connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD 'qa_no_read_password'").format(sql.Identifier(role)))
    try:
        source.update(username=role, password="qa_no_read_password")
        failure = client.post(endpoint, json=source)
        assert failure.status_code == 422 and "quyền đọc" in failure.json()["detail"]["message"]
        assert client.get(endpoint).json() == []
    finally:
        with psycopg.connect(**admin) as connection:
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


@pytest.mark.skipif(not os.getenv("TEST_SECOND_POSTGRES"), reason="Set TEST_SECOND_POSTGRES for second-source integration")
def test_nullable_foreign_key_preserves_totals_in_dimension_chart():
    admin = {"host": "127.0.0.1", "port": QA_PORT, "dbname": "qa_sales", "user": "postgres", "password": "qa_admin_only"}
    reader = {"host": "127.0.0.1", "port": QA_PORT, "dbname": "qa_sales", "user": "qa_reader", "password": "qa_reader_only"}
    schema = "qa_join_" + secrets.token_hex(6)
    with psycopg.connect(**admin) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        with psycopg.connect(**admin) as connection:
            connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            connection.execute("CREATE TABLE departments(id integer PRIMARY KEY, name text)")
            connection.execute("CREATE TABLE invoices(id integer PRIMARY KEY, department_id integer REFERENCES departments(id), amount numeric)")
            connection.execute("INSERT INTO departments VALUES (1, 'Sales')")
            connection.execute("INSERT INTO invoices VALUES (1, 1, 100), (2, NULL, 50)")
            connection.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO qa_reader").format(sql.Identifier(schema)))
            connection.execute("GRANT SELECT ON departments, invoices TO qa_reader")
            connection.execute("ANALYZE")
        metadata = inspect_schema(reader, schema)
        model = SemanticModel.model_validate({"columns": [
            {"source": {"table": table, "column": col["column_name"]}, "label": col["column_name"], "semantic_type": "text"}
            for table, columns in metadata["tables"].items() for col in columns],
            "relationships": [{"source": {"table": "invoices", "column": "department_id"},
                               "target": {"table": "departments", "column": "id"}}],
            "metrics": [{"id": "amount", "label": "Amount", "aggregation": "sum",
                         "column": {"table": "invoices", "column": "amount"},
                         "dimensions": [{"table": "departments", "column": "name"}]}]})
        result = preview_metric(reader, schema, model, model.metrics[0], None, metadata)
        assert result["value"] == 150
        assert {item["label"]: item["value"] for item in result["series"]} == {"Sales": 100, "Không có giá trị": 50}
    finally:
        with psycopg.connect(**admin) as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
