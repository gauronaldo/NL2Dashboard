"""Chart Advisor Agent: selects optimal visualization type from data shape and semantics."""

from __future__ import annotations

import re
from typing import Any, Literal

ChartKind = Literal[
    "bar",
    "horizontal_bar",
    "line",
    "area",
    "composed",
    "pie",
    "donut",
    "scatter",
    "radar",
    "treemap",
    "funnel",
    "kpi_card",
    "table",
]

ALL_CHARTS: tuple[str, ...] = (
    "bar",
    "horizontal_bar",
    "line",
    "area",
    "composed",
    "pie",
    "donut",
    "scatter",
    "radar",
    "treemap",
    "funnel",
    "kpi_card",
    "table",
)

_TIME_LABEL = re.compile(r"^(?:Q[1-4]|quý\s*[1-4]|\d{4}(?:-\d{2})?)$", re.I)
_TIME_DIM_WORDS = ("quarter", "quý", "month", "tháng", "year", "năm", "date", "ngày", "time")


def advise_chart(
    series: list[dict[str, Any]],
    dimension_label: str | None = None,
    explicit_chart: str | None = None,
    has_anomalies: bool = False,
    additive: bool = True,
) -> dict[str, str]:
    """Recommend the best chart type and rationale based on data cardinality, time semantics, and anomalies."""
    points = [p for p in series if p.get("value") is not None]
    if explicit_chart in ALL_CHARTS:
        return {
            "chart": explicit_chart,
            "reason": "Áp dụng loại biểu đồ theo yêu cầu trực tiếp của người dùng.",
        }

    if len(points) <= 1:
        return {
            "chart": "kpi_card",
            "reason": "Dữ liệu chỉ có 1 giá trị tổng hợp — hiển thị thẻ KPI nổi bật.",
        }

    dim_lower = (dimension_label or "").casefold()
    is_time = any(w in dim_lower for w in _TIME_DIM_WORDS) or all(
        _TIME_LABEL.match(str(p.get("label", "")).strip()) for p in points
    )
    if is_time:
        if has_anomalies:
            return {
                "chart": "area",
                "reason": "Chuỗi thời gian có biến động bất thường — biểu đồ vùng giúp làm nổi bật biên độ thay đổi.",
            }
        return {
            "chart": "line",
            "reason": "Dữ liệu chuỗi thời gian — biểu đồ đường thể hiện rõ xu hướng qua các kỳ.",
        }

    max_label_len = max((len(str(p.get("label", ""))) for p in points), default=0)
    if len(points) > 6 or max_label_len > 14:
        return {
            "chart": "horizontal_bar",
            "reason": "Nhiều hạng mục hoặc nhãn dài — biểu đồ cột ngang giúp so sánh và đọc tên rõ ràng.",
        }

    values = [float(p["value"]) for p in points]
    if additive and 2 <= len(points) <= 5 and all(v >= 0 for v in values):
        return {
            "chart": "donut",
            "reason": f"Phân bổ qua {len(points)} nhóm không âm — biểu đồ vành khuyên thể hiện rõ tỷ trọng đóng góp.",
        }

    return {
        "chart": "bar",
        "reason": "So sánh giá trị giữa các nhóm rời rạc — biểu đồ cột dọc tối ưu nhất.",
    }
