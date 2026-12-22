"""Sprint A Exit Gate tests: Query Guard (AST, RLS, Cost) & Statistical Anomaly/Variance Insights."""

import pytest

from src.services.analytics_insights import analyze_series, verify_insight_numbers
from src.services.query_guard import (
    QueryGuardError,
    check_cost_budget,
    enforce_rls_scope,
    validate_select_ast,
)


def test_query_guard_allows_safe_select_and_blocks_writes_and_unknown_tables():
    ok = validate_select_ast(
        "SELECT payments.quarter, SUM(payments.amount_million) AS metric_value FROM public.payments JOIN public.bookings ON payments.booking_id = bookings.booking_id GROUP BY payments.quarter",
        allowed_tables={"payments", "bookings"},
    )
    assert ok["statement"] == "SELECT"
    assert ok["tables"] == ["bookings", "payments"]

    for bad_sql in (
        "DELETE FROM payments",
        "SELECT * FROM payments; DROP TABLE payments;",
        "SELECT * FROM secret_users",
    ):
        with pytest.raises(QueryGuardError):
            validate_select_ast(bad_sql, allowed_tables={"payments", "bookings"})


def test_query_guard_enforces_rls_and_cost_budget():
    assert enforce_rls_scope(None, "Miền Bắc") == "Miền Bắc"
    assert enforce_rls_scope("Miền Bắc", "Miền Bắc") == "Miền Bắc"
    with pytest.raises(QueryGuardError) as exc:
        enforce_rls_scope("Miền Nam", "Miền Bắc")
    assert exc.value.code == "access_denied"

    assert check_cost_budget(420.5, 1000.0)["estimated_cost"] == 420.5
    with pytest.raises(QueryGuardError) as cost_exc:
        check_cost_budget(1500.0, 1000.0)
    assert cost_exc.value.code == "cost_limit"


def test_analytics_insights_computes_delta_top_anomaly_and_verifies_numbers():
    series = [
        {"label": "Q1", "value": 1000.0},
        {"label": "Q2", "value": 1050.0},
        {"label": "Q3", "value": 980.0},
        {"label": "Q4", "value": 2800.0},
    ]
    res = analyze_series(series, "Tiền đã thu", "triệu VND", "Toàn quốc · Cả năm")
    assert res["total"] == 5830.0
    assert res["top"]["label"] == "Q4"
    assert res["delta"]["from_label"] == "Q3"
    assert res["delta"]["to_label"] == "Q4"
    assert res["delta"]["direction"] == "tăng"
    assert len(res["anomalies"]) == 1
    assert res["anomalies"][0]["label"] == "Q4"
    assert res["anomalies"][0]["kind"] == "high_spike"
    assert verify_insight_numbers(res["narrative"], res["allowed_numbers"]) is True
    assert verify_insight_numbers("Tiền thu đạt 99999 triệu VND", res["allowed_numbers"]) is False
    assert "5.830" in res["narrative"]

    non_additive = analyze_series(
        [{"label": "Sơn Trà", "value": 153.05}, {"label": "Hải Châu", "value": 98.4}],
        "Đơn giá/m² bình quân",
        "triệu/m²",
        "Miền Trung",
        total=44.719,
        additive=False,
    )
    assert "44,72" in non_additive["narrative"]
    assert "153,05" in non_additive["narrative"]
    assert "chiếm" not in non_additive["narrative"]
    assert verify_insight_numbers(non_additive["narrative"], non_additive["allowed_numbers"]) is True
