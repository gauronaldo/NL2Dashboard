from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from src.agents import semantic_dashboard
from src.services.llm_quota import QuotaExceededError
from src.services.semantic_model import SemanticModel


def test_llm_turn_and_refinement_use_validated_planner(monkeypatch):
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count",
         "column": {"table": "sales", "column": "id"}},
    ]})
    commands = iter(["orders", "miền Bắc"])

    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command=next(commands))

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    first = semantic_dashboard.plan_semantic_turn("Show orders", model)
    assert first["status"] == "clarification"
    first = semantic_dashboard.plan_semantic_turn("Xác nhận cách hiểu", model, pending=first["pending"])
    second = semantic_dashboard.plan_semantic_turn("Only north", model, first["plan"])
    assert second["status"] == "clarification"
    second = semantic_dashboard.plan_semantic_turn("Xác nhận cách hiểu", model, first["plan"], second["pending"])
    assert second["plan"]["metric"] == "orders"
    assert second["plan"]["region"] == "Miền Bắc"


def test_llm_failure_returns_error(monkeypatch):
    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    def fail(task):
        raise RuntimeError("provider unavailable")
    monkeypatch.setattr(semantic_dashboard, "get_llm", fail)
    assert semantic_dashboard.plan_semantic_turn("orders", SemanticModel(columns=[]))["status"] == "error"


def test_model_guard_blocks_calls_but_not_guided_metric_selection(monkeypatch):
    model = SemanticModel.model_validate({"columns": [], "metrics": [{"id": "orders", "label": "Số đơn",
        "aggregation": "count", "column": {"table": "sales", "column": "id"}}]})

    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            pytest.fail("Model call should not execute when quota is exhausted")

    @contextmanager
    def exhausted():
        raise QuotaExceededError(1_800_000_000)
        yield

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    with pytest.raises(QuotaExceededError):
        semantic_dashboard.plan_semantic_turn("đơn hàng", model, model_guard=exhausted)
    guided = semantic_dashboard.plan_semantic_turn("Số đơn", model, metric_id="orders", model_guard=exhausted)
    assert guided["status"] == "ready"


def test_project_grouping_survives_region_refinement(monkeypatch):
    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key=""))
    project = {"table": "projects", "column": "project_name"}
    model = SemanticModel.model_validate({
        "columns": [{"source": project, "label": "project_name", "semantic_type": "text"}],
        "metrics": [{"id": "orders", "label": "Số giao dịch", "aggregation": "count",
                     "column": {"table": "bookings", "column": "booking_id"}, "dimensions": [project]}],
    })
    first = semantic_dashboard.plan_semantic_turn("Số giao dịch theo dự án", model)
    second = semantic_dashboard.plan_semantic_turn("chỉ miền Bắc", model, first["plan"])
    assert second["plan"]["group_by"] == project
    assert second["plan"]["region"] == "Miền Bắc"


def test_unsupported_constraint_in_initial_model_output_is_rejected(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command="orders khách hàng cao cấp")

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count",
         "column": {"table": "sales", "column": "id"}},
    ]})
    assert semantic_dashboard.plan_semantic_turn("Orders for premium customers", model)["status"] == "error"
    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key=""))
    assert semantic_dashboard.plan_semantic_turn("Số đơn khách hàng cao cấp", model)["status"] == "error"


def test_rejects_omitted_original_constraints(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command="orders")

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count",
         "column": {"table": "sales", "column": "id"}},
    ]})
    for request in ("Số đơn miền Bắc", "Số đơn quý 2", "Số đơn khách hàng cao cấp",
                    "Orders in the northern region", "Orders for quarter 2"):
        original = semantic_dashboard._plan(request, model, None, None, None)
        result = semantic_dashboard.plan_semantic_turn(request, model)
        if original["status"] == "ready":
            assert result == original
        else:
            assert result["status"] != "ready"
    previous = {"metric": "orders", "region": "Miền Bắc", "quarter": "Q2"}
    for request in ("all year", "all regions", "cả năm", "toàn quốc"):
        original = semantic_dashboard._plan(request, model, previous, None, None)
        result = semantic_dashboard.plan_semantic_turn(request, model, previous)
        if original["status"] == "ready":
            assert result == original
        else:
            assert result["status"] == "error"


def test_rejects_model_changing_explicit_kpi(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command="revenue")

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}},
        {"id": "revenue", "label": "Tổng bán", "aggregation": "sum", "column": {"table": "sales", "column": "amount"}},
    ]})
    result = semantic_dashboard.plan_semantic_turn("Số đơn", model)
    assert result["status"] == "ready"
    assert result["plan"]["metric"] == "orders"


def test_uncertain_translation_requires_confirmation_before_preview(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command="orders")

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}},
    ]})
    result = semantic_dashboard.plan_semantic_turn("Orders for premium customers", model)
    assert result["status"] == "clarification"
    assert "premium customers" in result["question"]
    assert "Số đơn" in result["question"]
    confirmed = semantic_dashboard.plan_semantic_turn("Xác nhận cách hiểu", model, pending=result["pending"])
    assert confirmed["status"] == "ready" and confirmed["plan"]["metric"] == "orders"


def test_translation_cannot_add_conflicting_scope(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command=command)

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}},
    ]})
    command = "orders miền Bắc và miền Nam"
    result = semantic_dashboard.plan_semantic_turn("Số đơn miền Bắc", model)
    assert result["status"] == "ready"
    assert result["plan"]["region"] == "Miền Bắc"
    command = "orders Q2 và Q3"
    result = semantic_dashboard.plan_semantic_turn("Số đơn quý 2", model)
    assert result["status"] == "ready"
    assert result["plan"]["quarter"] == "Q2"


def test_unverified_translation_cannot_store_incomplete_clarification(monkeypatch):
    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command="orders miền Bắc và miền Nam")

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}},
    ]})
    result = semantic_dashboard.plan_semantic_turn("Orders for premium customers", model)
    assert result["status"] == "error"
    assert "pending" not in result


def test_invalid_input_is_rejected_before_model_call(monkeypatch):
    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    def unexpected_call(task):
        raise AssertionError("invalid input reached model")
    monkeypatch.setattr(semantic_dashboard, "get_llm", unexpected_call)
    model = SemanticModel(columns=[])
    assert semantic_dashboard.plan_semantic_turn("x" * 1001, model)["status"] == "error"
    assert semantic_dashboard.plan_semantic_turn(" ", model)["status"] == "error"


def test_malformed_model_output_fails_without_preview(monkeypatch):
    class BadModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return {"sql": "SELECT 1"}

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: BadModel())
    assert semantic_dashboard.plan_semantic_turn("Show orders", SemanticModel(columns=[]))["status"] == "error"


def test_new_request_replaces_pending_interpretation(monkeypatch):
    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key=""))
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "orders", "label": "Số đơn", "aggregation": "count",
         "column": {"table": "sales", "column": "id"}},
    ]})
    result = semantic_dashboard.plan_semantic_turn("Số đơn miền Nam", model,
        pending={"interpretation_command": "orders miền Bắc"})
    assert result["plan"]["region"] == "Miền Nam"


def test_unknown_condition_before_ambiguity_is_rejected(monkeypatch):
    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key=""))
    assert semantic_dashboard.plan_semantic_turn("Doanh thu khách hàng cao cấp", SemanticModel(columns=[]))["status"] == "error"
