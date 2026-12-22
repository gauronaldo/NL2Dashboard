"""Execute one dashboard scenario in an isolated process and SQLite database."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from eval.dashboard_scorer import score_turn  # noqa: E402
from src.agents import semantic_dashboard  # noqa: E402
from src.api import workspace  # noqa: E402
from src.config import get_settings  # noqa: E402
from src.main import app  # noqa: E402

SQL = {
    "booking_all": ("SELECT count(DISTINCT b.booking_id) FROM bookings b WHERE b.status='active'", ()),
    "booking_north": ("SELECT count(DISTINCT b.booking_id) FROM bookings b JOIN units u USING(unit_id) JOIN projects j USING(project_id) JOIN regions r USING(region_id) WHERE b.status='active' AND r.region_name=%s", ("Miền Bắc",)),
    "cash_north_q2": ("SELECT sum(p.amount_million) FROM payments p JOIN bookings b USING(booking_id) JOIN units u USING(unit_id) JOIN projects j USING(project_id) JOIN regions r USING(region_id) WHERE b.status='active' AND r.region_name=%s AND p.quarter=%s", ("Miền Bắc", "Q2")),
    "cash_north_q3": ("SELECT sum(p.amount_million) FROM payments p JOIN bookings b USING(booking_id) JOIN units u USING(unit_id) JOIN projects j USING(project_id) JOIN regions r USING(region_id) WHERE b.status='active' AND r.region_name=%s AND p.quarter=%s", ("Miền Bắc", "Q3")),
    "booking_value_south": ("SELECT sum(b.booking_value_million) FROM bookings b JOIN units u USING(unit_id) JOIN projects j USING(project_id) JOIN regions r USING(region_id) WHERE b.status='active' AND r.region_name=%s", ("Miền Nam",)),
    "re_v2_avg_ppsqm": ("SELECT (SUM(price_million)::numeric / NULLIF(SUM(area_sqm)::numeric, 0)) * 1.0 FROM real_estate_v2.listings", ()),
    "re_v2_avg_ppsqm_central": (
        "SELECT (SUM(l.price_million)::numeric / NULLIF(SUM(l.area_sqm)::numeric, 0)) * 1.0 "
        "FROM real_estate_v2.listings l JOIN real_estate_v2.districts d USING (district_id) "
        "JOIN real_estate_v2.provinces p USING (province_id) JOIN real_estate_v2.regions r USING (region_id) "
        "WHERE r.region_name = %s",
        ("Miền Trung",),
    ),
    "re_v2_listing_count": ("SELECT COUNT(DISTINCT listing_id) FROM real_estate_v2.listings", ()),
    "re_v2_avg_price": ("SELECT AVG(price_billion) FROM real_estate_v2.listings", ()),
    "re_v2_total_value": ("SELECT SUM(price_billion) FROM real_estate_v2.listings", ()),
    "re_v2_legal_doc_count": ("SELECT SUM(has_legal_doc) FROM real_estate_v2.listings", ()),
}
SERIES_SQL = {
    "re_v2_ppsqm_month": (
        "SELECT published_month, (SUM(price_million)::numeric / NULLIF(SUM(area_sqm)::numeric, 0)) * 1.0 "
        "FROM real_estate_v2.listings GROUP BY published_month ORDER BY published_month",
        (),
    ),
    "re_v2_ppsqm_top5_central": (
        "SELECT d.district_name, (SUM(l.price_million)::numeric / NULLIF(SUM(l.area_sqm)::numeric, 0)) * 1.0 AS total "
        "FROM real_estate_v2.listings l JOIN real_estate_v2.districts d USING (district_id) "
        "JOIN real_estate_v2.provinces p USING (province_id) JOIN real_estate_v2.regions r USING (region_id) "
        "WHERE r.region_name = %s "
        "GROUP BY d.district_name ORDER BY total DESC NULLS LAST, d.district_name LIMIT 5",
        ("Miền Trung",),
    ),
    "re_v2_listings_region": (
        "SELECT r.region_name, COUNT(DISTINCT l.listing_id) "
        "FROM real_estate_v2.listings l JOIN real_estate_v2.districts d USING (district_id) "
        "JOIN real_estate_v2.provinces p USING (province_id) JOIN real_estate_v2.regions r USING (region_id) "
        "GROUP BY r.region_name ORDER BY r.region_name",
        (),
    ),
    "re_v2_listings_property_type": (
        "SELECT pt.property_type_name, COUNT(DISTINCT l.listing_id) "
        "FROM real_estate_v2.listings l JOIN real_estate_v2.property_types pt USING (property_type_id) "
        "GROUP BY pt.property_type_name ORDER BY pt.property_type_name",
        (),
    ),
    "re_v2_avg_price_segment": (
        "SELECT price_segment, AVG(price_billion) FROM real_estate_v2.listings "
        "GROUP BY price_segment ORDER BY price_segment",
        (),
    ),
    "re_v2_legal_doc_region": (
        "SELECT r.region_name, SUM(l.has_legal_doc) "
        "FROM real_estate_v2.listings l JOIN real_estate_v2.districts d USING (district_id) "
        "JOIN real_estate_v2.provinces p USING (province_id) JOIN real_estate_v2.regions r USING (region_id) "
        "GROUP BY r.region_name ORDER BY r.region_name",
        (),
    ),
    "re_v2_ppsqm_quarters": (
        "SELECT published_quarter, (SUM(price_million)::numeric / NULLIF(SUM(area_sqm)::numeric, 0)) * 1.0 "
        "FROM real_estate_v2.listings WHERE published_quarter IN ('Q2','Q3') "
        "GROUP BY published_quarter ORDER BY published_quarter",
        (),
    ),
    "re_v2_ppsqm_regions": (
        "SELECT r.region_name, (SUM(l.price_million)::numeric / NULLIF(SUM(l.area_sqm)::numeric, 0)) * 1.0 "
        "FROM real_estate_v2.listings l JOIN real_estate_v2.districts d USING (district_id) "
        "JOIN real_estate_v2.provinces p USING (province_id) JOIN real_estate_v2.regions r USING (region_id) "
        "WHERE r.region_name IN ('Miền Bắc','Miền Nam') "
        "GROUP BY r.region_name ORDER BY r.region_name",
        (),
    ),
}


def disable_retries(model):
    """Update constructed SDK clients as well as the LangChain model setting."""
    model.max_retries = 0
    model.root_client.max_retries = 0
    model.root_async_client.max_retries = 0
    return model


def run(case: dict, path: Path) -> dict:
    model_calls = []
    model_errors = []
    token_usage = []
    model_diagnostics = []
    original_factory = semantic_dashboard.get_llm

    class CountedModel:
        def __init__(self, task):
            self.model = disable_retries(original_factory(task))

        def with_structured_output(self, schema):
            self.model = self.model.with_structured_output(schema, include_raw=True)
            return self

        def invoke(self, messages):
            diagnostic = {}
            model_diagnostics.append(diagnostic)
            try:
                result = self.model.invoke(messages)
                if result.get("parsing_error") or result.get("parsed") is None:
                    raise ValueError("Invalid structured output")
                usage = getattr(result.get("raw"), "usage_metadata", None)
                if usage is not None:
                    token_usage.append(dict(usage))
                command = result["parsed"].command
                # Retain only the interpreted benchmark command, never raw provider output.
                for secret in (get_settings().openai_api_key, get_settings().beeknoee_api_key):
                    if secret:
                        command = command.replace(secret, "[REDACTED]")
                diagnostic["command"] = command
            except Exception as exc:
                diagnostic["error_type"] = type(exc).__name__
                diagnostic["http_status"] = getattr(exc, "status_code", None)
                model_errors.append(1)
                raise
            model_calls.append(1)
            return result["parsed"]

    semantic_dashboard.get_llm = CountedModel
    workspace.DB = path
    admin, actor = TestClient(app), TestClient(app)
    base = "/api/v1/workspace"
    for client, name in ((admin, "admin"), (actor, "actor")):
        response = client.post(base + "/auth/register", json={"email": name + "@example.test", "password": "test-password-123", "name": name})
        response.raise_for_status()
    root = base + "/projects/" + admin.post(base + "/projects", json={"name": "eval"}).json()["id"]
    role = case["environment"]["role"]
    if role != "admin":
        admin.put(root + "/members", json={"email": "actor@example.test", "role": role, "region": case["environment"]["region"]}).raise_for_status()
    else:
        actor = admin
    source_kind = case["environment"]["source"]
    source_response = admin.post(root + "/sources/" + source_kind)
    source_response.raise_for_status()
    source = source_response.json()["id"]
    admin.post(f"{root}/sources/{source}/semantic/confirm", json={"revision": 0}).raise_for_status()
    dashboard = admin.post(root + "/dashboards", json={"name": "eval", "source_id": source}).json()["id"]
    route = f"{root}/dashboards/{dashboard}"

    def version():
        output = admin.get(route).json()["output"]
        return output["version"] if output else 0

    rows = []
    for turn in case["turns"]:
        before = version()
        calls_before = len(model_calls)
        errors_before = len(model_errors)
        diagnostics_before = len(model_diagnostics)
        if turn["action"] == "message":
            payload = {"text": turn["text"], "expected_version": before}
            if "metric_id" in turn:
                payload["metric_id"] = turn["metric_id"]
            response = actor.post(route + "/messages", json=payload)
        elif turn["action"] == "approve":
            response = admin.post(route + "/approve", json={"version": turn["version"]})
        else:
            if role != "viewer":
                viewer_region = "Miền Trung" if source_kind == "real_estate_v2" else "Miền Bắc"
                admin.put(root + "/members", json={"email": "actor@example.test", "role": "viewer", "region": viewer_region}).raise_for_status()
                actor = TestClient(app)
                actor.post(base + "/auth/login", json={"email": "actor@example.test", "password": "test-password-123"}).raise_for_status()
            response = actor.get(route, params={"region": turn["region"]})
        body = response.json()
        body["http_status"] = response.status_code
        oracle = turn["expected"].get("sql_oracle")
        total = None
        series_oracle = turn["expected"].get("series_oracle")
        series = None
        if oracle or series_oracle:
            with psycopg.connect(get_settings().warehouse_dsn) as connection:
                connection.read_only = True
                if oracle:
                    query, params = SQL[oracle]
                    value = connection.execute(query, params).fetchone()[0]
                    total = float(value) if value is not None else None
                if series_oracle:
                    query, params = SERIES_SQL[series_oracle]
                    series = [(str(label), float(value)) for label, value in connection.execute(query, params).fetchall()]
        score = score_turn(turn["expected"], body, before, total, version(), series)
        if len(model_errors) > errors_before:
            score["checks"]["model_provider"] = False
            score["failures"].append("model_provider")
            score["passed"] = False
        calls_this_turn = len(model_calls) - calls_before
        rows.append({"expected": turn["expected"], "actual": body, "sql_total": total, "sql_series": series, "model_calls": calls_this_turn,
                     "model_diagnostics": model_diagnostics[diagnostics_before:], **score})
    return {"id": case["id"], "category": case["category"], "passed": all(r["passed"] for r in rows), "turns": rows, "model_calls": len(model_calls), "tokens": token_usage or None}


if __name__ == "__main__":
    case = json.load(sys.stdin)
    with tempfile.TemporaryDirectory(prefix="dashboard-case-") as directory:
        print(json.dumps(run(case, Path(directory) / "workspace.sqlite3"), ensure_ascii=True, default=str))
