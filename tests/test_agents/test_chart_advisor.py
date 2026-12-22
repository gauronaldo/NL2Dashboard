"""Sprint B Exit Gate tests for the Chart Advisor multi-agent step."""

from src.agents.chart_advisor import advise_chart


def test_chart_advisor_selects_optimal_chart_for_data_shapes():
    # Single point -> kpi_card (even if user or default suggests line)
    single = advise_chart([{"label": "Q2", "value": 1300.0}], dimension_label="Quý")
    assert single["chart"] == "kpi_card"

    # Time series without anomalies -> line
    ts = advise_chart(
        [{"label": "Q1", "value": 900.0}, {"label": "Q2", "value": 1100.0}, {"label": "Q3", "value": 1250.0}],
        dimension_label="Quý thanh toán",
        has_anomalies=False,
    )
    assert ts["chart"] == "line"

    # Time series with anomalies -> area
    ts_anom = advise_chart(
        [{"label": "Q1", "value": 900.0}, {"label": "Q2", "value": 1100.0}, {"label": "Q3", "value": 3200.0}],
        dimension_label="Quý thanh toán",
        has_anomalies=True,
    )
    assert ts_anom["chart"] == "area"

    # Small categorical (2-5 non-negative) -> donut
    donut = advise_chart(
        [{"label": "Miền Bắc", "value": 4790.0}, {"label": "Miền Trung", "value": 2100.0}, {"label": "Miền Nam", "value": 3900.0}],
        dimension_label="Khu vực",
    )
    assert donut["chart"] == "donut"

    # Long labels or >6 categories -> horizontal_bar
    long_labels = advise_chart(
        [{"label": "Dự án Khu đô thị Sinh thái Hà Nội Riverside", "value": 100.0},
         {"label": "Dự án Chung cư Cao cấp Sài Gòn", "value": 200.0}],
        dimension_label="Dự án",
    )
    assert long_labels["chart"] == "horizontal_bar"
