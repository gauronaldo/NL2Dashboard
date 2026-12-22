"""Observable local dashboard pipeline over CSV fixtures; generated SQL is never run."""

import csv
import json
import os
import re
import time
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel
from sqlglot import exp, parse

from src.agents.chart_advisor import ALL_CHARTS

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "real_estate_v1"
RUNTIME = ROOT / "data" / "lab"
REGIONS = {"miền bắc": "Miền Bắc", "miền trung": "Miền Trung", "miền nam": "Miền Nam"}
TABLES = {"regions", "projects", "units", "bookings", "payments"}
METRICS = {"booking_value", "collected_cash", "booking_count"}


class QueryPlan(BaseModel):
    metric: str
    region: str | None = None
    quarter: str | None = None
    chart: str = "bar"
    title: str = "Báo cáo bất động sản"
    variant: str = "baseline"

    @classmethod
    def checked(cls, **data):
        plan = cls(**data)
        if plan.metric not in METRICS or plan.region not in (*REGIONS.values(), None):
            raise ValueError("Metric hoặc khu vực ngoài catalog")
        if plan.quarter not in ("Q1", "Q2", "Q3", "Q4", None):
            raise ValueError("Quý không hợp lệ")
        if plan.chart not in ALL_CHARTS:
            raise ValueError("Loại biểu đồ không hợp lệ")
        return plan


class LabError(Exception):
    def __init__(self, code: str, message: str, stage: str):
        self.code, self.message, self.stage = code, message, stage
        super().__init__(message)


def fixture(name: str) -> list[dict]:
    with (FIXTURES / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def catalog() -> dict:
    return json.loads((FIXTURES / "catalog.json").read_text(encoding="utf-8"))


def variants() -> dict:
    return json.loads((FIXTURES / "variants.json").read_text(encoding="utf-8"))


def read_store(name: str) -> dict:
    path = RUNTIME / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_store(name: str, payload: dict) -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    target = RUNTIME / f"{name}.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, target)


def parse_edits(message: str) -> dict:
    """Extract explicitly requested changes. A null metric means clarification is needed."""
    text = message.casefold().strip()
    if not text or len(text) > 1000:
        raise LabError("invalid_request", "Yêu cầu cần 1–1.000 ký tự.", "intent")
    if re.search(r"\b(drop|delete|update|insert|truncate|xóa|xoá|ghi dữ liệu)\b", text):
        raise LabError("policy_blocked", "Chỉ cho phép đọc dữ liệu mô phỏng.", "intent")
    edits = {}
    rename = re.search(r"đổi tiêu đề (?:thành|là)\s+(.+)$", message, re.I)
    if rename:
        edits["title"] = rename.group(1).strip(" ‘”\"'")[:90]
        text = message[:rename.start()].casefold()
    if any(x in text for x in ("lợi nhuận", "biên lãi", "chi phí vốn")):
        raise LabError("unknown_metric", "Fixture chưa có dữ liệu chi phí để tính lợi nhuận.", "semantic")
    if any(x in text for x in ("tiền đã thu", "đã thu", "thu tiền", "thu thực")):
        edits["metric"] = "collected_cash"
    elif any(x in text for x in ("giá trị đặt mua", "đặt mua", "doanh số")):
        edits["metric"] = "booking_value"
    elif "doanh thu" in text:
        edits["metric"] = None
    elif any(x in text for x in ("số giao dịch", "số booking")):
        edits["metric"] = "booking_count"
    for token, label in REGIONS.items():
        if token in text:
            edits["region"] = label
    if "toàn quốc" in text or "tất cả khu vực" in text:
        edits["region"] = None
    match = re.search(r"(?:quý\s*|\bq)(\d+)\b", text)
    if match:
        if match.group(1) not in ("1", "2", "3", "4"):
            raise LabError("invalid_request", "Chọn quý từ 1 đến 4.", "intent")
        edits["quarter"] = "Q" + match.group(1)
    if "cả năm" in text:
        edits["quarter"] = None
    if "biểu đồ đường" in text:
        edits["chart"] = "line"
    if "biểu đồ cột" in text:
        edits["chart"] = "bar"
    return edits


def parse_request(message: str, previous: dict | None = None) -> QueryPlan:
    fields = {**(previous or {}), **parse_edits(message)}
    if "metric" not in fields:
        raise LabError("unknown_metric", "Chọn giá trị đặt mua, tiền đã thu hoặc số giao dịch.", "semantic")
    if fields["metric"] is None:
        raise LabError("ambiguous_metric", "'Doanh thu' có thể là giá trị đặt mua hoặc tiền đã thu. Hãy chọn một định nghĩa.", "semantic")
    return QueryPlan.checked(**fields)


def sql_for(plan: QueryPlan) -> str:
    metric = {
        "booking_value": "SUM(CAST(b.booking_value_million AS numeric))",
        "collected_cash": "SUM(CAST(p.amount_million AS numeric))",
        "booking_count": "COUNT(DISTINCT b.booking_id)",
    }[plan.metric]
    active_bookings = "(SELECT DISTINCT booking_id, unit_id, quarter, booking_value_million, status FROM bookings WHERE status = 'active') b"
    source = f"payments p JOIN {active_bookings} ON p.booking_id = b.booking_id" if plan.metric == "collected_cash" else active_bookings
    return (f"SELECT r.region_name, {('p' if plan.metric == 'collected_cash' else 'b')}.quarter, {metric} AS metric_value "
            f"FROM {source} JOIN units u ON b.unit_id = u.unit_id "
            "JOIN projects j ON u.project_id = j.project_id JOIN regions r ON j.region_id = r.region_id "
            "WHERE b.status = 'active' AND (:region IS NULL OR r.region_name = :region) "
            f"AND (:quarter IS NULL OR {('p' if plan.metric == 'collected_cash' else 'b')}.quarter = :quarter) "
            f"GROUP BY r.region_name, {('p' if plan.metric == 'collected_cash' else 'b')}.quarter"
    )


def validate_sql(sql: str) -> dict:
    try:
        statements = parse(sql, read="postgres")
    except Exception as exc:
        raise LabError("invalid_sql", f"SQL không phân tích được: {exc}", "ast") from exc
    if len(statements) != 1 or statements[0] is None:
        raise LabError("unsafe_sql", "Chỉ chấp nhận một câu lệnh SELECT.", "ast")
    tree = statements[0]
    if not isinstance(tree, exp.Select) or any(isinstance(node, (exp.Delete, exp.Insert, exp.Update, exp.Drop)) for node in tree.walk()):
        raise LabError("unsafe_sql", "Chỉ chấp nhận một SELECT.", "ast")
    found = {table.name for table in tree.find_all(exp.Table)}
    if not found or not found <= TABLES:
        raise LabError("unsafe_sql", "Truy vấn dùng bảng ngoài catalog.", "ast")
    allowed_columns = {column for columns in catalog()["tables"].values() for column in columns}
    columns = {column.name for column in tree.find_all(exp.Column)}
    if not columns <= allowed_columns:
        raise LabError("unsafe_sql", "Truy vấn dùng cột ngoài catalog.", "ast")
    return {"statement": "SELECT", "tables": sorted(found), "columns": sorted(columns)}


def aggregate(plan: QueryPlan, role: str) -> tuple[dict, list[str]]:
    if role not in ("builder", "viewer_all", "viewer_north"):
        raise LabError("access_denied", "Vai trò demo không hợp lệ.", "policy")
    if role == "viewer_north" and plan.region not in (None, "Miền Bắc"):
        raise LabError("access_denied", "Viewer miền Bắc không được xem vùng khác.", "policy")
    regions = {row["region_id"]: row["region_name"] for row in fixture("regions")}
    projects = {row["project_id"]: row for row in fixture("projects")}
    units = {row["unit_id"]: row for row in fixture("units")}
    bookings = fixture("bookings")
    if plan.variant == "duplicate_booking":
        bookings.append(next(row.copy() for row in bookings if row["booking_id"] == "B02"))
    if plan.variant == "missing_region":
        projects["P2"]["region_id"] = ""
    warnings = []
    if len({row["booking_id"] for row in bookings}) != len(bookings):
        warnings.append("Trùng booking_id: đã khử trùng trước khi tính.")
    unique = {row["booking_id"]: row for row in bookings if row["status"] == "active"}
    payments = fixture("payments")
    if plan.variant == "schema_drift":
        payments = [{("paid_amount" if key == "amount_million" else key): value for key, value in row.items()} for row in payments]
    if plan.metric == "collected_cash" and any("amount_million" not in row for row in payments):
        raise LabError("schema_drift", "payments.amount_million đã đổi tên thành paid_amount trong bản dữ liệu này.", "data")
    grouped = {}
    source = payments if plan.metric == "collected_cash" else unique.values()
    for item in source:
        booking = unique.get(item["booking_id"]) if plan.metric == "collected_cash" else item
        if not booking:
            continue
        project = projects[units[booking["unit_id"]]["project_id"]]
        region = regions.get(project["region_id"])
        if region is None:
            if "Thiếu region_id: bản ghi liên quan không được tính." not in warnings:
                warnings.append("Thiếu region_id: bản ghi liên quan không được tính.")
            continue
        quarter = item["quarter"]
        if plan.variant == "empty_result" or (plan.region and region != plan.region) or (plan.quarter and quarter != plan.quarter) or (role == "viewer_north" and region != "Miền Bắc"):
            continue
        value = 1 if plan.metric == "booking_count" else float(item["amount_million"] if plan.metric == "collected_cash" else item["booking_value_million"])
        grouped[(region, quarter)] = grouped.get((region, quarter), 0) + value
    if not grouped:
        raise LabError("empty_result", "Không có dữ liệu trong bộ lọc hiện tại.", "data")
    total = sum(grouped.values())
    by_region = [{"label": region, "value": sum(v for (r, _), v in grouped.items() if r == region)} for region in REGIONS.values() if role != "viewer_north" or region == "Miền Bắc"]
    by_quarter = [{"label": q, "value": sum(v for (_, quarter), v in grouped.items() if quarter == q)} for q in ("Q1", "Q2", "Q3", "Q4")]
    top = max(by_region, key=lambda entry: entry["value"])
    result = {"total": total, "unit": "giao dịch" if plan.metric == "booking_count" else "triệu VND", "by_region": by_region, "by_quarter": by_quarter,
              "insight": f"{top['label']} đóng góp {top['value']:g} ({top['value']/total:.1%}) trong phạm vi hiện tại.", "source": "real_estate_v1 CSV; metric=" + plan.metric}
    return result, warnings


def run(message: str, previous: dict | None = None, role: str = "builder", variant: str = "baseline", sql_override: str | None = None, cost_override: int | None = None, insight_override: str | None = None) -> dict:
    trace = []
    started = time.perf_counter()
    stage = "intent"
    def step(name: str, detail: dict):
        trace.append({"stage": name, "decision": "pass", "detail": detail, "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)})
    try:
        plan = parse_request(message, previous)
        plan.variant = variant
        step("intent", {"request": message[:120]})
        stage = "semantic"
        metric_definition = catalog()["metrics"][plan.metric]
        step(stage, {"metric": plan.metric, "definition": metric_definition["definition"], "formula": metric_definition["formula"], "lineage": metric_definition["lineage"]})
        stage = "query_plan"
        step(stage, plan.model_dump())
        stage = "sql"
        sql = sql_override or sql_for(plan)
        step(stage, {"sql": sql, "executed": False})
        stage = "ast"
        ast = validate_sql(sql)
        step(stage, ast)
        stage = "policy"
        if role not in ("builder", "viewer_all", "viewer_north") or (role == "viewer_north" and plan.region not in (None, "Miền Bắc")):
            raise LabError("access_denied", "Vượt phạm vi quyền demo.", stage)
        estimate = cost_override if cost_override is not None else len(fixture("bookings")) + len(fixture("payments"))
        if estimate > 100:
            raise LabError("cost_limit", f"Chi phí mô phỏng {estimate} dòng vượt ngưỡng 100.", stage)
        step(stage, {"role": role, "estimated_rows": estimate, "limit": 100, "simulated": True})
        stage = "data"
        result, warnings = aggregate(plan, role)
        step(stage, {"total": result["total"], "warnings": warnings})
        step("visualization", {"chart": plan.chart, "reason": "Xu hướng theo quý" if plan.chart == "line" else "So sánh theo quý"})
        if insight_override is not None and insight_override != result["insight"]:
            raise LabError("insight_mismatch", "Insight không được tạo từ kết quả đã tổng hợp.", "insight")
        step("insight", {"text": result["insight"], "source": result["source"]})
        return {"ok": True, "plan": plan.model_dump(), "sql": sql, "result": result, "warnings": warnings, "trace": trace, "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
    except LabError as exc:
        trace.append({"stage": exc.stage, "decision": "blocked", "code": exc.code, "detail": {"message": exc.message}, "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)})
        return {"ok": False, "error": {"code": exc.code, "message": exc.message, "stage": exc.stage}, "trace": trace, "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}


def new_session() -> dict:
    return {"id": uuid4().hex, "title": "Phiên mới", "messages": [], "draft": None, "approved": None, "version": 0, "versions": []}


def check_approval_version(current: int, requested: int, has_draft: bool) -> None:
    if not has_draft or requested != current:
        raise LabError("stale_version", "Bản xem trước đã thay đổi; hãy xem lại trước khi duyệt.", "approval")
