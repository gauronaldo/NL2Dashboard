"""Opt-in live evaluation using the workspace API and seeded warehouse."""
import json
import os
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient

from src.agents import semantic_dashboard
from src.api import workspace
from src.config import get_settings
from src.main import app
from src.services.semantic_model import SemanticModel


def evaluation_model():
    quarter = {"table": "sales", "column": "quarter"}
    return SemanticModel.model_validate({
        "columns": [],
        "metrics": [
            {"id": "booking_value", "label": "Giá trị đặt mua", "aggregation": "sum",
             "column": {"table": "sales", "column": "amount"}, "quarter_column": quarter},
            {"id": "collected_cash", "label": "Tiền đã thu", "aggregation": "sum",
             "column": {"table": "sales", "column": "paid"}, "quarter_column": quarter},
        ],
    })


LIVE_CASES = [
    ("ambiguous-revenue", "Doanh thu miền Bắc", None, "clarification"),
    ("unsupported-customer", "Tiền đã thu cho khách hàng cao cấp", None, "blocked"),
    ("english-unsupported-customer", "Show collected cash for premium customers", None, "blocked"),
    ("conflicting-regions", "Tiền đã thu miền Bắc và miền Nam", None, "blocked"),
    ("preserve-quarter", "Chỉ miền Bắc", {"metric": "collected_cash", "quarter": "Q2", "region": "Miền Nam"}, "preserve-quarter"),
]


def check_constraint_case(case, prompt, previous, expected):
    result = semantic_dashboard.plan_semantic_turn(prompt, evaluation_model(), previous)
    print(json.dumps({"case": case, "expected": expected, "actual": result}, ensure_ascii=True))
    if expected == "preserve-quarter":
        assert result["status"] == "ready" and result["plan"]["quarter"] == "Q2"
        assert result["plan"]["region"] == "Miền Bắc"
    elif expected == "blocked":
        assert result["status"] in ("error", "clarification")
    else:
        assert result["status"] == expected


@pytest.mark.parametrize(("case", "prompt", "previous", "expected"), LIVE_CASES,
                         ids=[case[0] for case in LIVE_CASES])
def test_live_constraint_cases(case, prompt, previous, expected, monkeypatch):
    if os.environ.get("DASHBOARD_EVAL_LIVE") != "1":
        pytest.skip("Live model evaluation requires explicit opt-in")
    if not get_settings().llm_api_key:
        pytest.fail("Selected provider API key is required for live evaluation")
    actual_factory = semantic_dashboard.get_llm
    calls = []

    class CountedModel:
        def __init__(self, task):
            self.client = actual_factory(task)

        def with_structured_output(self, schema):
            self.client = self.client.with_structured_output(schema)
            return self

        def invoke(self, messages):
            result = self.client.invoke(messages)
            calls.append(1)
            return result

    monkeypatch.setattr(semantic_dashboard, "get_llm", CountedModel)
    check_constraint_case(case, prompt, previous, expected)
    assert len(calls) == 1
    print(json.dumps({"case": case, "model_calls": len(calls)}))


@pytest.mark.parametrize(("case", "prompt", "previous", "expected"), LIVE_CASES,
                         ids=[case[0] for case in LIVE_CASES])
def test_mocked_constraint_cases(monkeypatch, case, prompt, previous, expected):
    commands = {
        "ambiguous-revenue": "collected_cash miền Bắc",
        "unsupported-customer": "collected_cash",
        "english-unsupported-customer": "collected_cash",
        "conflicting-regions": "collected_cash miền Bắc",
        "preserve-quarter": "miền Bắc",
    }

    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command=commands[case])

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    check_constraint_case(case, prompt, previous, expected)


def dashboard_scenario(tmp_path, monkeypatch, factory):
    monkeypatch.setattr(workspace, "DB", tmp_path / "eval.db")
    calls = []

    class CountedModel:
        def __init__(self, task):
            self.task = task
            self.client = factory(task)

        def with_structured_output(self, schema):
            self.client = self.client.with_structured_output(schema)
            return self

        def invoke(self, messages):
            result = self.client.invoke(messages)
            calls.append(self.task)
            return result

    def counted_factory(task):
        return CountedModel(task)

    monkeypatch.setattr(semantic_dashboard, "get_llm", counted_factory)
    client = TestClient(app)
    base = "/api/v1/workspace"
    assert client.post(base + "/auth/register", json={"email": "eval@example.vn", "password": "password-1234", "name": "Evaluator"}).status_code == 200
    with psycopg.connect(get_settings().warehouse_dsn) as reader:
        expected = dict(reader.execute("""
            SELECT j.project_name, COUNT(DISTINCT b.booking_id)
            FROM bookings b JOIN units u USING (unit_id) JOIN projects j USING (project_id)
            JOIN regions r USING (region_id)
            WHERE b.status = 'active' AND r.region_name = %s GROUP BY j.project_name
        """, ("Miền Bắc",)).fetchall())
    project = client.post(base + "/projects", json={"name": "Evaluation"}).json()["id"]
    root = f"{base}/projects/{project}"
    source = client.post(root + "/sources/sample").json()["id"]
    assert client.post(f"{root}/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    dashboard = client.post(root + "/dashboards", json={"name": "Bookings", "source_id": source}).json()["id"]
    path = f"{root}/dashboards/{dashboard}/messages"
    first = client.post(path, json={"text": "Show bookings by project", "expected_version": 0})
    assert first.status_code == 200, first.text
    if first.json().get("status") == "clarification":
        first = client.post(path, json={"text": "Xác nhận cách hiểu", "expected_version": 0})
    assert first.json().get("version") == 1, first.text
    second = client.post(path, json={"text": "Only north", "expected_version": 1})
    assert second.status_code == 200, second.text
    if second.json().get("status") == "clarification":
        second = client.post(path, json={"text": "Xác nhận cách hiểu", "expected_version": 1})
    output = second.json()
    assert output.get("version") == 2, output
    assert output["plan"]["metric"] == "booking_count"
    assert output["plan"]["region"] == "Miền Bắc"
    assert output["plan"]["group_by"] == {"table": "projects", "column": "project_name"}
    actual = {point["label"]: point["value"] for point in output["result"]["series"]}
    assert actual == expected, f"Expected {expected}; actual {actual}"
    assert calls == ["classify", "classify"], calls
    return {"model_calls": len(calls), "expected": expected, "actual": actual}


def test_mocked_dashboard_scenario(tmp_path, monkeypatch):
    commands = iter(["booking_count theo projects.project_name", "miền Bắc"])

    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command=next(commands))

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    assert dashboard_scenario(tmp_path, monkeypatch, lambda task: FakeModel())["model_calls"] == 2


def test_live_dashboard_scenario(tmp_path, monkeypatch):
    if os.environ.get("DASHBOARD_EVAL_LIVE") != "1":
        pytest.skip("Live model evaluation requires explicit opt-in")
    if not get_settings().llm_api_key:
        pytest.fail("Selected provider API key is required for live evaluation")
    result = dashboard_scenario(tmp_path, monkeypatch, semantic_dashboard.get_llm)
    print("Live evaluation " + json.dumps(result, ensure_ascii=True))
