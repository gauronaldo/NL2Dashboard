import pytest

from src.agents.dashboard_graph import plan_turn
from src.services.dashboard_lab import catalog


def test_clarification_preserves_scope_and_chart_refinement():
    first = plan_turn("Doanh thu miền Bắc quý 2")
    assert first["status"] == "clarification"
    assert first["clarification"]["options"] == ["Giá trị đặt mua", "Tiền đã thu"]
    assert "plan" not in first

    ready = plan_turn("Tiền đã thu", pending=first["pending"])
    assert ready["status"] == "ready"
    plan = ready["plan"]
    assert (plan["metric"], plan["region"], plan["quarter"]) == ("collected_cash", "Miền Bắc", "Q2")
    refined = plan_turn("Đổi sang biểu đồ đường", previous=plan)
    assert refined["plan"] == {**plan, "chart": "line"}


def test_clarification_on_existing_draft_can_change_filter():
    old = plan_turn("Số giao dịch miền Nam quý 1")["plan"]
    pending = plan_turn("Doanh thu quý 2", previous=old)["pending"]
    assert plan_turn("chưa rõ", previous=old, pending=pending)["status"] == "clarification"
    result = plan_turn("Giá trị đặt mua toàn quốc", previous=old, pending=pending)
    assert result["plan"] == {**old, "metric": "booking_value", "quarter": "Q2", "region": None}


def test_rename_does_not_treat_title_as_filter_or_metric():
    first = plan_turn("Số giao dịch quý 3 miền Bắc")["plan"]
    title = "Doanh thu quý 1 miền Nam"
    assert plan_turn(f"Đổi tiêu đề thành {title}", first)["plan"] == {**first, "title": title}


@pytest.mark.parametrize(
    ("prompt", "code"),
    [
        ("Xóa dữ liệu booking", "policy_blocked"),
        ("Tiền đã thu quý 5", "invalid_request"),
        ("Lợi nhuận miền Nam", "unknown_metric"),
        ("Điểm hài lòng", "unknown_metric"),
    ],
)
def test_invalid_turn_never_returns_a_plan(prompt, code):
    previous = plan_turn("Giá trị đặt mua")["plan"]
    result = plan_turn(prompt, previous)
    assert result["status"] == "error"
    assert result["error"]["code"] == code
    assert "plan" not in result


def test_supported_kpis_resolve_from_catalog_labels():
    for key, metric in catalog()["metrics"].items():
        assert plan_turn(metric["label"])["plan"]["metric"] == key
