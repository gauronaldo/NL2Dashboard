"""Sprint C Exit Gate tests: Schema RAG (abbreviated enterprise columns), Derived Ratio Metrics, and Scheduled Refresh."""

from fastapi.testclient import TestClient

from src.api import workspace
from src.main import app
from src.services.schema_rag import retrieve_schema_context
from src.services.semantic_model import SemanticModel
from src.services.semantic_query import aggregate_query


def test_schema_rag_retrieves_abbreviated_bird_sql_columns():
    model = SemanticModel.model_validate({
        "columns": [
            {"source": {"table": "pmt_tx", "column": "amt_vnd"}, "label": "pmt_amt", "semantic_type": "number", "note": "collected cash"},
            {"source": {"table": "bk_hdr", "column": "bk_sts"}, "label": "bk_sts", "semantic_type": "text"},
            {"source": {"table": "prj_mst", "column": "prj_nm"}, "label": "prj_nm", "semantic_type": "text"},
            {"source": {"table": "rgn_dim", "column": "rgn_cd"}, "label": "rgn_cd", "semantic_type": "text"},
            {"source": {"table": "sys_log", "column": "trace_uuid"}, "label": "trace_uuid", "semantic_type": "text"},
        ],
        "metrics": [
            {"id": "cash_total", "label": "Tổng tiền thu", "unit": "VND", "aggregation": "sum",
             "column": {"table": "pmt_tx", "column": "amt_vnd"}},
        ],
    })
    ctx = retrieve_schema_context("Tổng tiền thanh toán theo dự án và khu vực", model, top_k=4)
    col_names = {(c["source"]["table"], c["source"]["column"]) for c in ctx["columns"]}
    assert ("pmt_tx", "amt_vnd") in col_names
    assert ("prj_mst", "prj_nm") in col_names
    assert ("sys_log", "trace_uuid") not in col_names


def test_derived_ratio_metric_uses_nullif_safe_division():
    model = SemanticModel.model_validate({
        "columns": [
            {"source": {"table": "payments", "column": "amount_million"}, "label": "Tiền thu", "semantic_type": "number"},
            {"source": {"table": "bookings", "column": "booking_value_million"}, "label": "Giá trị đặt", "semantic_type": "number"},
            {"source": {"table": "bookings", "column": "booking_id"}, "label": "ID", "semantic_type": "text"},
            {"source": {"table": "payments", "column": "booking_id"}, "label": "Booking FK", "semantic_type": "text"},
            {"source": {"table": "bookings", "column": "quarter"}, "label": "Quý", "semantic_type": "text"},
        ],
        "relationships": [
            {"source": {"table": "payments", "column": "booking_id"}, "target": {"table": "bookings", "column": "booking_id"}},
        ],
        "metrics": [
            {"id": "collection_rate", "label": "Tỷ lệ thu tiền", "unit": "%", "aggregation": "ratio",
             "column": {"table": "payments", "column": "amount_million"},
             "denominator": {"table": "bookings", "column": "booking_value_million"},
             "scale": 100.0,
             "dimensions": [{"table": "bookings", "column": "quarter"}]},
        ],
    })
    metadata = {
        "tables": {
            "payments": [{"column_name": "amount_million", "data_type": "numeric"}, {"column_name": "booking_id", "data_type": "text"}],
            "bookings": [{"column_name": "booking_id", "data_type": "text"}, {"column_name": "booking_value_million", "data_type": "numeric"}, {"column_name": "quarter", "data_type": "text"}],
        },
        "primary_keys": [{"table_name": "bookings", "column_name": "booking_id"}],
        "relationships": [{"constraint_name": "fk_pmt_bk", "table_name": "payments", "column_name": "booking_id", "referenced_table": "bookings", "referenced_column": "booking_id"}],
    }
    query, _ = aggregate_query("public", model, model.metrics[0], region=None, metadata=metadata)
    rendered = query.as_string(None)
    assert "NULLIF(SUM" in rendered
    assert "* 100.0" in rendered


def test_scheduled_refresh_and_anomaly_alert(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "sched.sqlite3")
    monkeypatch.setattr(
        workspace,
        "execute_plan",
        lambda plan, region=None: {
            "ok": True,
            "status": "preview",
            "plan": {**plan, "region": region or plan.get("region")},
            "result": {
                "total": 4000.0,
                "unit": "triệu VND",
                "by_region": [],
                "by_quarter": [],
                "insight": "Alert",
                "source": "mock",
                "analytics": {"anomalies": [{"label": "Q4", "value": 4000.0, "kind": "high_spike", "z_score": 1.7}]},
            },
            "trace": [],
            "warnings": [],
            "elapsed_ms": 1,
        },
    )
    client = TestClient(app)
    base = "/api/v1/workspace"
    assert client.post(f"{base}/auth/register", json={"email": "s@test.vn", "password": "password-1234", "name": "Owner"}).status_code == 200
    pid = client.post(f"{base}/projects", json={"name": "Sched"}).json()["id"]
    did = client.post(f"{base}/projects/{pid}/dashboards", json={"name": "D1"}).json()["id"]
    dash = f"{base}/projects/{pid}/dashboards/{did}"
    assert client.post(f"{dash}/messages", json={"text": "Tiền đã thu", "expected_version": 0}).status_code == 200
    assert client.post(f"{dash}/approve", json={"version": 1}).status_code == 200

    sched = client.post(f"{dash}/schedules", json={"cron_label": "weekly_monday", "scope_region": "Miền Bắc"})
    assert sched.status_code == 200
    sid = sched.json()["id"]

    run_res = client.post(f"{dash}/schedules/{sid}/run")
    assert run_res.status_code == 200
    assert run_res.json()["status"] == "anomaly_alert"
    assert run_res.json()["anomalies"] == 1

    listed = client.get(f"{dash}/schedules").json()
    assert len(listed) == 1 and listed[0]["last_status"] == "anomaly_alert"
    assert client.delete(f"{dash}/schedules/{sid}").status_code == 200
    assert client.get(f"{dash}/schedules").json() == []
