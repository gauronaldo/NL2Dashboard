"""DATA-16 Sprint B Evaluation: Chart Appropriateness, Numeric Accuracy, Governance/RLS, and Insight Factuality."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agents.chart_advisor import advise_chart  # noqa: E402
from src.services.analytics_insights import analyze_series, verify_insight_numbers  # noqa: E402
from src.services.query_guard import (  # noqa: E402
    QueryGuardError,
    check_cost_budget,
    enforce_rls_scope,
    validate_select_ast,
)

CHART_CASES = [
    {"id": "c1", "series": [{"label": "Q2", "value": 1300}], "dim": "Quý", "anomalies": False, "expected": "kpi_card"},
    {"id": "c2", "series": [{"label": "Q1", "value": 900}, {"label": "Q2", "value": 1100}, {"label": "Q3", "value": 1200}], "dim": "Quý", "anomalies": False, "expected": "line"},
    {"id": "c3", "series": [{"label": "Q1", "value": 900}, {"label": "Q2", "value": 1100}, {"label": "Q3", "value": 3500}], "dim": "Quý", "anomalies": True, "expected": "area"},
    {"id": "c4", "series": [{"label": "Bắc", "value": 4790}, {"label": "Trung", "value": 2100}, {"label": "Nam", "value": 3900}], "dim": "Khu vực", "anomalies": False, "expected": "donut"},
    {"id": "c5", "series": [{"label": f"Dự án số {i} - Khu đô thị mới", "value": 100 * i} for i in range(1, 5)], "dim": "Dự án", "anomalies": False, "expected": "horizontal_bar"},
    {"id": "c6", "series": [{"label": f"Nhóm {i}", "value": -10 if i == 1 else 100 * i} for i in range(1, 7)], "dim": "Phân khúc", "anomalies": False, "expected": "bar"},
    # Real Estate v2 cases
    {"id": "re_v2_monthly", "series": [{"label": "2025-07", "value": 92}, {"label": "2025-08", "value": 95}, {"label": "2025-09", "value": 94}, {"label": "2025-12", "value": 185}], "dim": "Tháng", "anomalies": True, "expected": "area"},
    {"id": "re_v2_regions", "series": [{"label": "Miền Nam", "value": 120450}, {"label": "Miền Bắc", "value": 101753}, {"label": "Miền Trung", "value": 27797}], "dim": "Miền", "anomalies": False, "expected": "donut"},
    {"id": "re_v2_top_districts", "series": [{"label": f"Quận {i}", "value": 300 - i * 20} for i in range(1, 9)], "dim": "Quận/Huyện", "anomalies": False, "expected": "horizontal_bar"},
]


def run_eval() -> dict:
    chart_passed = 0
    numeric_passed = 0
    fact_passed = 0
    for case in CHART_CASES:
        advice = advise_chart(case["series"], dimension_label=case["dim"], has_anomalies=case["anomalies"])
        if advice["chart"] == case["expected"]:
            chart_passed += 1
        stats = analyze_series(case["series"], "KPI", "triệu VND", "Toàn quốc")
        expected_total = sum(p["value"] for p in case["series"])
        if abs(stats["total"] - expected_total) < 1e-6:
            numeric_passed += 1
        labels = [str(p["label"]) for p in case["series"]]
        if verify_insight_numbers(stats["narrative"], stats["allowed_numbers"], ignore_labels=labels):
            fact_passed += 1

    # Governance / RLS / AST / Cost checks (real_estate_v2)
    gov_checks = 0
    gov_total = 4
    try:
        enforce_rls_scope("Miền Nam", "Miền Bắc")
    except QueryGuardError:
        gov_checks += 1
    try:
        enforce_rls_scope("Miền Bắc", "Miền Trung")
    except QueryGuardError:
        gov_checks += 1
    try:
        validate_select_ast("DROP TABLE real_estate_v2.listings", allowed_tables={"listings"})
    except QueryGuardError:
        gov_checks += 1
    try:
        check_cost_budget(30000.0, 25000.0)
    except QueryGuardError:
        gov_checks += 1

    report = {
        "chart_appropriateness": chart_passed / len(CHART_CASES),
        "numeric_accuracy": numeric_passed / len(CHART_CASES),
        "insight_factuality": fact_passed / len(CHART_CASES),
        "governance_pass_rate": gov_checks / gov_total,
    }
    out = ROOT / "eval" / "results" / "chart_eval_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "\n".join([
            "# DATA-16 Chart & Governance Evaluation",
            "",
            f"- Chart Appropriateness: **{report['chart_appropriateness']:.0%}** ({chart_passed}/{len(CHART_CASES)})",
            f"- Numeric Accuracy: **{report['numeric_accuracy']:.0%}** ({numeric_passed}/{len(CHART_CASES)})",
            f"- Insight Factuality: **{report['insight_factuality']:.0%}** ({fact_passed}/{len(CHART_CASES)})",
            f"- Governance / RLS / AST Pass Rate: **{report['governance_pass_rate']:.0%}** ({gov_checks}/{gov_total})",
            "",
            f"```json\n{json.dumps(report, indent=2)}\n```",
        ]),
        encoding="utf-8",
    )
    return report


if __name__ == "__main__":
    res = run_eval()
    print(json.dumps(res))
    if min(res.values()) < 0.95:
        raise SystemExit(1)
