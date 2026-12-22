from src.agents.semantic_dashboard import plan_semantic_turn
from src.services.semantic_model import SemanticModel


def test_select_and_refine_custom_metric():
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "sales", "label": "Tổng bán hàng", "aggregation": "sum", "column": {"table": "sales", "column": "amount"}},
        {"id": "orders", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}},
    ]})
    turn = plan_semantic_turn("Tổng bán hàng miền Bắc", model)
    assert turn["plan"]["metric"] == "sales" and turn["plan"]["region"] == "Miền Bắc"
    refined = plan_semantic_turn("Đổi sang biểu đồ đường", model, turn["plan"])
    assert refined["plan"]["chart"] == "line" and refined["plan"]["region"] == "Miền Bắc"
    assert plan_semantic_turn("Phân tích lợi nhuận", model, turn["plan"])["status"] == "error"
    assert plan_semantic_turn("Cho tôi xem báo cáo", model)["status"] == "clarification"
    pending = plan_semantic_turn("Cho tôi xem miền Bắc", model)
    resolved = plan_semantic_turn("Tổng bán hàng", model, pending=pending["pending"])
    assert resolved["plan"]["region"] == "Miền Bắc"


def test_metric_ids_match_complete_tokens():
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "id", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}},
        {"id": "revenue", "label": "Doanh thu", "aggregation": "sum", "column": {"table": "sales", "column": "amount"}},
    ]})
    assert plan_semantic_turn("Doanh thu khu vực", model)["plan"]["metric"] == "revenue"
    # An unsupported token must not be interpreted as the KPI id "id".
    assert plan_semantic_turn("video", model)["status"] == "error"


def test_dimension_filter_survives_clarification_and_refinement():
    model = SemanticModel.model_validate({"columns": [{"source": {"table": "sales", "column": "category"}, "label": "Nhóm", "semantic_type": "text"}],
        "metrics": [{"id": "sales", "label": "Tổng bán", "aggregation": "sum",
                     "column": {"table": "sales", "column": "amount"},
                     "dimensions": [{"table": "sales", "column": "category"}]}]})
    pending = plan_semantic_turn("Miền Bắc lọc category = A", model)
    assert pending["status"] == "clarification"
    plan = plan_semantic_turn("Tổng bán", model, pending=pending["pending"])["plan"]
    assert plan["dimension_value"] == "A" and plan["region"] == "Miền Bắc"
    assert plan_semantic_turn("biểu đồ đường", model, plan)["plan"]["dimension_value"] == "A"
    assert plan_semantic_turn("lọc Nhóm = B", model, plan)["plan"]["dimension_value"] == "B"
    assert plan_semantic_turn("bỏ lọc chiều", model, plan)["plan"]["dimension_value"] is None
    assert plan_semantic_turn("lọc area = north", model, plan)["status"] == "error"


def test_clarification_preserves_chart_title_region_and_quarter():
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "sales", "label": "Tổng bán", "aggregation": "sum", "column": {"table": "sales", "column": "amount"}},
    ]})
    pending = plan_semantic_turn("Miền Bắc quý 2 biểu đồ đường đổi tiêu đề thành Báo cáo", model)
    assert pending["status"] == "clarification"
    plan = plan_semantic_turn("Tổng bán", model, pending=pending["pending"])["plan"]
    assert (plan["region"], plan["quarter"], plan["chart"], plan["title"]) == ("Miền Bắc", "Q2", "line", "Báo cáo")


def test_changed_metric_cannot_silently_retarget_or_remove_dimension_filter():
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "sales", "label": "Tổng bán", "aggregation": "sum", "column": {"table": "sales", "column": "amount"}, "dimensions": [{"table": "sales", "column": "category"}]},
        {"id": "sales_count", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}, "dimensions": [{"table": "sales", "column": "category"}]},
        {"id": "sales_area", "label": "Theo vùng", "aggregation": "sum", "column": {"table": "sales", "column": "amount"}, "dimensions": [{"table": "sales", "column": "area"}]},
    ]})
    original = plan_semantic_turn("Tổng bán lọc category = A", model)["plan"]
    same = plan_semantic_turn("Số đơn", model, original)
    assert same["plan"]["dimension_value"] == "A"
    assert plan_semantic_turn("Theo vùng", model, original)["status"] == "error"
    changed = plan_semantic_turn("Theo vùng lọc area = north", model, original)
    assert changed["plan"]["dimension_ref"] == {"table": "sales", "column": "area"}
    assert plan_semantic_turn("Theo vùng bỏ lọc chiều", model, original)["plan"]["dimension_value"] is None


def test_title_and_filter_values_do_not_change_metric_or_scope():
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "sales", "label": "Tổng bán", "aggregation": "sum", "column": {"table": "sales", "column": "amount"}, "dimensions": [{"table": "sales", "column": "category"}]},
        {"id": "orders", "label": "Số đơn", "aggregation": "count", "column": {"table": "sales", "column": "id"}},
    ]})
    original = plan_semantic_turn("Tổng bán miền Bắc quý 2", model)["plan"]
    titled = plan_semantic_turn("đổi tiêu đề thành Số đơn miền Nam quý 4 biểu đồ đường", model, original)["plan"]
    assert (titled["metric"], titled["region"], titled["quarter"], titled["chart"]) == ("sales", "Miền Bắc", "Q2", "bar")
    assert titled["title"] == "Số đơn miền Nam quý 4 biểu đồ đường"
    filtered = plan_semantic_turn("lọc category = Số đơn miền Nam Q4", model, original)["plan"]
    assert (filtered["metric"], filtered["region"], filtered["quarter"]) == ("sales", "Miền Bắc", "Q2")
    assert filtered["dimension_value"] == "Số đơn miền Nam Q4"
    combined = plan_semantic_turn("đổi tiêu đề thành Số đơn; lọc category = Miền Nam", model, original)["plan"]
    assert combined["title"] == "Số đơn" and combined["dimension_value"] == "Miền Nam"
    assert plan_semantic_turn("đổi tiêu đề thành Báo cáo lọc category = A", model, original)["status"] == "error"


def test_free_text_cash_question_and_revenue_clarification_use_confirmed_ids():
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "cash_local", "label": "Tiền đã thu", "aggregation": "sum", "column": {"table": "p", "column": "v"}},
        {"id": "booked_local", "label": "Giá trị đặt mua", "aggregation": "sum", "column": {"table": "b", "column": "v"}},
        {"id": "count_local", "label": "Số giao dịch", "aggregation": "count", "column": {"table": "b", "column": "id"}},
    ]})
    booked = plan_semantic_turn("Giá trị đặt mua miền Nam quý 1", model)["plan"]
    for previous in (None, booked):
        direct = plan_semantic_turn("Miền Bắc đã thu được bao nhiêu tiền trong quý 2?", model, previous)["plan"]
        assert (direct["metric"], direct["region"], direct["quarter"]) == ("cash_local", "Miền Bắc", "Q2")
        question = plan_semantic_turn("Doanh thu miền Bắc quý 2 là bao nhiêu?", model, previous)
        assert [choice["id"] for choice in question["choices"]] == ["booked_local", "cash_local"]
        typed = plan_semantic_turn("Tiền đã thu", model, previous, question["pending"])["plan"]
        assert typed == direct
        q3 = plan_semantic_turn("Còn quý 3?", model, typed)["plan"]
        assert q3 == {**typed, "quarter": "Q3"}
        assert plan_semantic_turn("Tiền đã thu miền Bắc quý II", model)["plan"]["quarter"] == "Q2"
    assert plan_semantic_turn("Lợi nhuận quý 2", model, booked)["status"] == "error"
    assert plan_semantic_turn("Tiền đã thu tháng trước", model, booked)["status"] == "error"


def test_cash_words_do_not_select_an_unrelated_or_non_additive_kpi():
    model = SemanticModel.model_validate({"columns": [], "metrics": [
        {"id": "collected_cash", "label": "Số hợp đồng", "aggregation": "count", "column": {"table": "b", "column": "id"}},
        {"id": "avg", "label": "Tiền đã thu", "aggregation": "avg", "column": {"table": "p", "column": "v"}},
    ]})
    prior = plan_semantic_turn("Số hợp đồng", model)["plan"]
    for previous in (None, prior):
        turn = plan_semantic_turn("Miền Bắc đã thu được bao nhiêu tiền trong quý 2?", model, previous)
        assert turn["status"] == "clarification"
        assert turn["pending"]["quarter"] == "Q2"
