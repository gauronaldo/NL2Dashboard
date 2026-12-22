"""Comparable free-text and guided turns for a confirmed two-KPI source."""

import pytest

from src.agents.semantic_dashboard import plan_semantic_turn
from src.services.semantic_model import SemanticModel


@pytest.fixture
def model():
    quarter = {"table": "sales", "column": "quarter"}
    metrics = [
        {"id": "sales", "label": "Tổng bán", "aggregation": "sum",
         "column": {"table": "sales", "column": "amount"}, "quarter_column": quarter},
        {"id": "orders", "label": "Số đơn", "aggregation": "count",
         "column": {"table": "sales", "column": "id"}, "quarter_column": quarter},
    ]
    return SemanticModel.model_validate({
        "metrics": metrics, "columns": [], "region_mapping": {
            "column": {"table": "sales", "column": "area"},
            "values": {"Miền Bắc": ["north"], "Miền Nam": ["south"]},
        },
    })


PREVIOUS = {"metric": "orders", "quarter": "Q1", "region": "Miền Nam", "chart": "bar", "title": "Báo cáo"}


def test_real_estate_v2_explicit_year_is_not_silently_discarded(model):
    model.metrics[0].id = "avg_ppsqm"
    result = plan_semantic_turn("Tổng bán quý 2 năm 2024", model)
    assert result["status"] == "error"
    assert "năm" in result["message"]
    assert "plan" not in result


def test_real_estate_v2_ambiguous_price_requests_clarification():
    re_model = SemanticModel.model_validate({
        "metrics": [
            {"id": "avg_ppsqm", "label": "Đơn giá/m² bình quân", "aggregation": "ratio",
             "column": {"table": "listings", "column": "price_million"},
             "denominator": {"table": "listings", "column": "area_sqm"},
             "dimensions": [{"table": "property_types", "column": "property_type_name"}]},
            {"id": "avg_listing_price", "label": "Giá rao trung bình", "aggregation": "avg",
             "column": {"table": "listings", "column": "price_billion"},
             "dimensions": [{"table": "property_types", "column": "property_type_name"}]},
            {"id": "total_listing_value", "label": "Tổng giá trị rao bán", "aggregation": "sum",
             "column": {"table": "listings", "column": "price_billion"},
             "dimensions": [{"table": "property_types", "column": "property_type_name"}]},
        ],
        "columns": [
            {"source": {"table": "property_types", "column": "property_type_name"},
             "label": "Loại hình", "semantic_type": "text"},
        ],
        "region_mapping": {
            "column": {"table": "regions", "column": "region_name"},
            "values": {"Miền Bắc": ["Miền Bắc"], "Miền Trung": ["Miền Trung"], "Miền Nam": ["Miền Nam"]},
        },
    })
    result = plan_semantic_turn("Giá bất động sản theo loại hình", re_model)
    assert result["status"] == "clarification"
    assert [c["id"] for c in result["choices"]] == ["avg_ppsqm", "avg_listing_price", "total_listing_value"]


@pytest.mark.parametrize(("text", "metric_id", "previous", "expected"), [
    ("Tổng bán miền Bắc quý 2", None, None, {"metric": "sales", "region": "Miền Bắc", "quarter": "Q2"}),
    ("orders Q3", None, None, {"metric": "orders", "quarter": "Q3"}),
    ("Miền Bắc quý 2", "sales", None, {"metric": "sales", "region": "Miền Bắc", "quarter": "Q2"}),
    ("biểu đồ đường", "sales", PREVIOUS, {"metric": "sales", "chart": "line", "quarter": "Q1"}),
    ("Tổng bán cả năm", None, PREVIOUS, {"metric": "sales", "quarter": None}),
    ("toàn quốc", None, PREVIOUS, {"metric": "orders", "region": None}),
    ("đổi sang biểu đồ đường", None, PREVIOUS, {"metric": "orders", "chart": "line", "region": "Miền Nam"}),
    ("đổi tiêu đề thành Tổng bán miền Bắc", None, PREVIOUS, {"metric": "orders", "title": "Tổng bán miền Bắc", "region": "Miền Nam"}),
    ("Tổng bán miền Bắc và miền Nam", None, None, "blocked"),
    ("Số đơn quý 1 và quý 3", None, None, "blocked"),
    ("Tổng bán quý 5", None, None, "blocked"),
    ("Tổng bán", "missing", None, "blocked"),
    ("Tổng bán", "orders", None, "blocked"),
    ("Miền Bắc quý 2", None, None, "choose"),
], ids=[
    "named-kpi", "id-in-text", "guided-filters", "guided-change-kpi", "all-year", "all-regions", "chart",
    "literal-title", "two-regions", "two-quarters", "invalid-quarter", "invalid-id", "conflicting-kpi", "choose-id",
])
def test_semantic_turn_matrix(model, text, metric_id, previous, expected):
    kwargs = {"metric_id": metric_id} if metric_id is not None else {}
    result = plan_semantic_turn(text, model, previous, **kwargs)
    if expected == "blocked":
        assert result["status"] in ("error", "clarification")
        assert "plan" not in result
    elif expected == "choose":
        assert result["status"] == "clarification"
        assert result["choices"] == [{"id": "sales", "label": "Tổng bán"}, {"id": "orders", "label": "Số đơn"}]
        followup = plan_semantic_turn("Tổng bán", model, pending=result["pending"], metric_id="sales")
        assert followup["plan"]["region"] == "Miền Bắc" and followup["plan"]["quarter"] == "Q2"
    else:
        assert result["status"] == "ready"
        assert {key: result["plan"][key] for key in expected} == expected


def test_duplicate_display_labels_select_exact_confirmed_id(model):
    for metric in model.metrics:
        metric.label = "Tổng bán miền Nam Q4"
    pending = plan_semantic_turn("Miền Bắc quý 2", model)
    assert len(pending["choices"]) == 2
    for choice in pending["choices"]:
        selected = plan_semantic_turn(choice["label"], model, pending=pending["pending"], metric_id=choice["id"])
        assert selected["status"] == "ready"
        plan = selected["plan"]
        assert (plan["metric"], plan["region"], plan["quarter"]) == (choice["id"], "Miền Bắc", "Q2")


def test_clarifying_two_conflicts_preserves_other_fields(model):
    first = plan_semantic_turn("Tổng bán miền Bắc và miền Nam Q1 Q3 biểu đồ đường", model)
    assert first["status"] == "clarification"
    assert set(first["options"]) == {"Miền Bắc", "Miền Nam"}
    second = plan_semantic_turn("Miền Nam", model, pending=first["pending"])
    assert second["status"] == "clarification" and set(second["options"]) == {"Q1", "Q3"}
    resolved = plan_semantic_turn("Q3", model, pending=second["pending"])
    assert resolved["status"] == "ready"
    plan = resolved["plan"]
    assert (plan["metric"], plan["region"], plan["quarter"], plan["chart"]) == ("sales", "Miền Nam", "Q3", "line")
