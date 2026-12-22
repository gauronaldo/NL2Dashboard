"""Tests for natural language NLU, grounded fallback routing, and question-aware insights."""

from src.agents.semantic_dashboard import plan_semantic_turn
from src.services.analytics_insights import analyze_series, verify_insight_numbers
from src.services.semantic_model import ColumnRef, Metric, SemanticColumn, SemanticModel


def _sample_model() -> SemanticModel:
    return SemanticModel(
        source_id="src-1",
        source_name="Real Estate",
        metrics=[
            Metric(
                id="avg_ppsqm",
                label="Đơn giá/m²",
                description="Đơn giá trung bình trên mét vuông",
                aggregation="avg",
                unit="triệu đ/m²",
                column=ColumnRef(table="listings", column="price_per_sqm"),
                dimensions=[
                    ColumnRef(table="districts", column="district_name"),
                    ColumnRef(table="regions", column="region_name"),
                    ColumnRef(table="listings", column="published_month"),
                ],
            ),
            Metric(
                id="listing_count",
                label="Số lượng tin rao",
                description="Tổng số tin đăng bất động sản",
                aggregation="count",
                unit="tin",
                column=ColumnRef(table="listings", column="listing_id"),
                dimensions=[
                    ColumnRef(table="regions", column="region_name"),
                    ColumnRef(table="districts", column="district_name"),
                ],
            ),
        ],
        columns=[
            SemanticColumn(
                source=ColumnRef(table="districts", column="district_name"),
                label="Quận/Huyện",
                semantic_type="text",
            ),
            SemanticColumn(
                source=ColumnRef(table="regions", column="region_name"),
                label="Khu vực",
                semantic_type="text",
            ),
            SemanticColumn(
                source=ColumnRef(table="listings", column="published_month"),
                label="Tháng",
                semantic_type="text",
            ),
        ],
    )


def test_natural_conversational_phrases_and_chart_inference():
    model = _sample_model()

    trend = plan_semantic_turn("Cho mình xem xu hướng đơn giá/m² toàn quốc nhé", model)
    assert trend["status"] == "ready"
    assert trend["plan"]["metric"] == "avg_ppsqm"
    assert trend["plan"]["chart"] == "line"
    assert trend["plan"]["group_by"] == {"table": "listings", "column": "published_month"}

    share = plan_semantic_turn("So sánh cơ cấu số lượng tin rao theo khu vực giúp tôi", model)
    assert share["status"] == "ready"
    assert share["plan"]["metric"] == "listing_count"
    assert share["plan"]["chart"] == "donut"

    ranking = plan_semantic_turn("Xem top 5 đơn giá/m² theo quận/huyện cao nhất", model)
    assert ranking["status"] == "ready"
    assert ranking["plan"]["metric"] == "avg_ppsqm"
    assert ranking["plan"]["chart"] == "horizontal_bar"
    assert ranking["plan"]["top_n"] == 5
    lowest = plan_semantic_turn("Xem top 5 đơn giá/m² theo quận thấp nhất", model)
    assert lowest["status"] == "ready"
    assert lowest["plan"]["sort_direction"] == "asc"
    assert lowest["plan"]["top_n"] == 5


def test_two_value_comparisons_bind_to_confirmed_quarter_or_region_dimensions():
    data = _sample_model().model_dump()
    quarter = ColumnRef(table="listings", column="published_quarter")
    data["metrics"][0]["quarter_column"] = quarter.model_dump()
    data["metrics"][0]["dimensions"].append(quarter.model_dump())
    data["columns"].append(SemanticColumn(source=quarter, label="Quý", semantic_type="text").model_dump())
    data["region_mapping"] = {
        "column": {"table": "regions", "column": "region_name"},
        "values": {"Miền Bắc": ["Miền Bắc"], "Miền Nam": ["Miền Nam"]},
    }
    model = SemanticModel.model_validate(data)

    quarters = plan_semantic_turn("So sánh Đơn giá/m² Q2 và Q3", model)
    assert quarters["status"] == "ready"
    assert quarters["plan"]["comparison_dimension"] == quarter.model_dump()
    assert quarters["plan"]["comparison_values"] == ["Q2", "Q3"]
    assert quarters["plan"]["group_by"] == quarter.model_dump()

    regions = plan_semantic_turn("So sánh Đơn giá/m² Miền Bắc với Miền Nam", model)
    assert regions["status"] == "ready"
    assert regions["plan"]["comparison_dimension"] == {"table": "regions", "column": "region_name"}
    assert regions["plan"]["comparison_values"] == ["Miền Bắc", "Miền Nam"]

    both = plan_semantic_turn("So sánh Đơn giá/m² Miền Bắc Q2 và Miền Nam Q3", model)
    assert both["status"] == "error"
    assert both["code"] == "unsupported_comparison"


def test_causal_question_returns_guided_fallback():
    model = _sample_model()
    res = plan_semantic_turn("Tại sao giá bất động sản lại giảm?", model)
    assert res["status"] == "error"
    assert res["code"] == "causal_question"
    assert res["fallback"]["suggestions"]
    assert res["fallback"]["prompts"]

    explicit_metric = plan_semantic_turn("Dự báo Đơn giá/m² bình quân năm tới", model)
    assert explicit_metric["status"] == "error"
    assert explicit_metric["code"] == "causal_question"


def test_missing_metric_returns_suggestions_and_source_navigation():
    model = _sample_model()
    res = plan_semantic_turn("Cho xem lợi nhuận ròng theo quý", model)
    assert res["status"] == "error"
    assert res["code"] == "missing_metric"
    assert res["fallback"]["can_open_source"] is True
    assert res["fallback"]["suggestions"] == []


def test_unsupported_time_returns_scope_options():
    model = _sample_model()
    res = plan_semantic_turn("Đơn giá/m² năm 2024", model)
    assert res["status"] == "error"
    assert res["code"] == "unsupported_time"
    assert "Cả năm" in res["fallback"]["scope_options"]


def test_question_aware_insight_stays_fact_checked():
    series = [
        {"label": "Q1", "value": 45.0},
        {"label": "Q2", "value": 50.0},
        {"label": "Q3", "value": 60.0},
    ]
    trend_insight = analyze_series(series, "Đơn giá/m²", "triệu đ/m²", "Toàn quốc", total=51.67, additive=False, question="Xu hướng tăng giảm thế nào?")
    assert trend_insight["narrative"].startswith("Từ Q2 sang Q3")
    assert verify_insight_numbers(trend_insight["narrative"], trend_insight["allowed_numbers"], ignore_labels=["Q1", "Q2", "Q3"])

    low_insight = analyze_series(series, "Đơn giá/m²", "triệu đ/m²", "Toàn quốc", total=51.67, additive=False, question="Quý nào thấp nhất?")
    assert low_insight["narrative"].startswith("Thấp nhất là Q1")
    assert verify_insight_numbers(low_insight["narrative"], low_insight["allowed_numbers"], ignore_labels=["Q1", "Q2", "Q3"])

    two_points = analyze_series(
        series[1:], "Đơn giá/m²", "triệu đ/m²", "Miền Bắc",
        total=110.0, additive=False, question="So sánh Q2 với Q3", temporal=True,
    )
    assert "Cao nhất là Q3" in two_points["narrative"]
    assert "Thấp nhất là Q2" in two_points["narrative"]
    assert verify_insight_numbers(two_points["narrative"], two_points["allowed_numbers"], ignore_labels=["Q2", "Q3"])


def test_live_canonical_grouping_and_unsupported_comparison(monkeypatch):
    from types import SimpleNamespace

    from src.agents import semantic_dashboard

    commands = iter([
        "avg_ppsqm theo listings.published_month",
        "avg_ppsqm Miền Bắc Q2",
    ])

    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            return semantic_dashboard.InterpretedTurn(command=next(commands))

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    model = _sample_model()
    result = plan_semantic_turn("Đơn giá/m² theo tháng", model)
    assert result["status"] == "ready"
    assert result["plan"]["group_by"] == {"table": "listings", "column": "published_month"}
    result = plan_semantic_turn("So sánh Đơn giá/m² Miền Bắc Q2 với Miền Nam Q3", model)
    assert result["code"] == "unsupported_comparison"
    assert result["fallback"]["reason"] == "unsupported_comparison"


def test_known_clarification_and_causal_fallback_survive_online_provider(monkeypatch):
    from types import SimpleNamespace

    from src.agents import semantic_dashboard

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))

    def unexpected_call(task):
        raise AssertionError("A resolved clarification or unsupported intent must not call the provider")

    monkeypatch.setattr(semantic_dashboard, "get_llm", unexpected_call)
    model = _sample_model()
    first = plan_semantic_turn("Số lượng tin rao Miền Bắc và Miền Nam", model)
    assert first["status"] == "clarification"
    second = plan_semantic_turn("Miền Bắc", model, pending=first["pending"], metric_id="listing_count")
    assert second["status"] == "ready"
    assert second["plan"]["region"] == "Miền Bắc"
    causal = plan_semantic_turn("Tại sao Đơn giá/m² giảm?", model)
    assert causal["code"] == "causal_question"
