"""Deterministic, in-memory NL2Dashboard trial. No SQL or external data access."""

import re
from dataclasses import dataclass, field

from fastapi import HTTPException

REGIONS = ("Miền Bắc", "Miền Trung", "Miền Nam")
QUARTERS = ("Q1", "Q2", "Q3", "Q4")
# Revenue and discounts are in millions of VND; orders are counts.
ROWS = [
    ("Miền Bắc", "Q1", 920, 86, 310), ("Miền Bắc", "Q2", 1140, 112, 380),
    ("Miền Bắc", "Q3", 1270, 121, 420), ("Miền Bắc", "Q4", 1460, 147, 480),
    ("Miền Trung", "Q1", 480, 38, 170), ("Miền Trung", "Q2", 610, 52, 210),
    ("Miền Trung", "Q3", 690, 56, 240), ("Miền Trung", "Q4", 770, 69, 270),
    ("Miền Nam", "Q1", 1240, 123, 430), ("Miền Nam", "Q2", 1430, 136, 490),
    ("Miền Nam", "Q3", 1660, 162, 570), ("Miền Nam", "Q4", 1890, 182, 650),
]


def fail(code: str, message: str, status: int = 422) -> None:
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


def scope(role: str) -> str | None:
    if role == "builder" or role == "viewer_all":
        return None
    if role == "viewer_north":
        return "Miền Bắc"
    fail("access_denied", "Vai trò demo không hợp lệ.", 403)


@dataclass
class Draft:
    id: str
    title: str = "Tổng quan doanh số"
    region: str | None = None
    quarter: str | None = None
    chart: str = "bar"
    net: bool = False
    version: int = 0
    approved: bool = False
    history: list[str] = field(default_factory=list)


STORE: dict[str, Draft] = {}


def get_draft(dashboard_id: str) -> Draft:
    draft = STORE.get(dashboard_id)
    if draft is None:
        fail("not_found", "Không tìm thấy dashboard trong phiên chạy hiện tại.", 404)
    return draft


def apply_intent(draft: Draft, message: str) -> None:
    lower = message.casefold()
    if re.search(r"\b(drop|delete|update|insert|truncate|xóa|xoá|ghi|sửa dữ liệu)\b", lower):
        fail("policy_blocked", "MVP chỉ đọc dữ liệu mẫu; không cho phép ghi hoặc xóa dữ liệu.", 403)
    if len(message) > 1000:
        fail("policy_blocked", "Yêu cầu quá dài; hãy thu hẹp dưới 1.000 ký tự.")
    changed = False
    title = re.search(r"(?:đổi tiêu đề|đổi tên dashboard)\s+(?:thành|là)\s+(.+)$", message, re.I)
    if title:
        draft.title = title.group(1).strip(" ‘”\"'")[:90]
        changed = True
    for region in REGIONS:
        if region.casefold() in lower:
            draft.region = region
            changed = True
    if "tất cả khu vực" in lower or "toàn quốc" in lower:
        draft.region = None
        changed = True
    quarter = re.search(r"(?:quý\s*|\bq)([1-4])\b", lower)
    if quarter:
        draft.quarter = "Q" + quarter.group(1)
        changed = True
    if "cả năm" in lower:
        draft.quarter = None
        changed = True
    if "biểu đồ đường" in lower:
        draft.chart = "line"
        changed = True
    elif "biểu đồ cột" in lower:
        draft.chart = "bar"
        changed = True
    if "doanh thu thuần" in lower or "trừ chiết khấu" in lower:
        draft.net = True
        changed = True
    elif "doanh thu gộp" in lower or "trước chiết khấu" in lower:
        draft.net = False
        changed = True
    if any(token in lower for token in ("dashboard", "doanh số", "doanh thu", "kpi", "đơn hàng")):
        changed = True
    if not changed:
        fail("unsupported_request", "Thử hỏi doanh thu theo khu vực/quý, đổi biểu đồ đường/cột hoặc đổi tiêu đề.")
    draft.version += 1
    draft.approved = False
    draft.history.append(message)


def view(draft: Draft, role: str) -> dict:
    allowed_region = scope(role)
    if role != "builder" and not draft.approved:
        fail("access_denied", "Viewer chỉ xem được dashboard đã duyệt.", 403)
    # Filter before aggregation: viewers never receive rows outside their scope.
    rows = [r for r in ROWS if (draft.region is None or r[0] == draft.region)
            and (draft.quarter is None or r[1] == draft.quarter)
            and (allowed_region is None or r[0] == allowed_region)]
    if not rows:
        fail("empty_result", "Không có dữ liệu trong bộ lọc và phạm vi quyền hiện tại.", 404)
    def value(row):
        return row[2] - row[3] if draft.net else row[2]
    revenue = sum(value(r) for r in rows)
    orders = sum(r[4] for r in rows)
    by_quarter = [{"label": q, "value": sum(value(r) for r in rows if r[1] == q)} for q in QUARTERS]
    by_region = [{"label": region, "value": sum(value(r) for r in rows if r[0] == region)} for region in REGIONS
                 if allowed_region is None or region == allowed_region]
    top = max(by_region, key=lambda item: item["value"])
    return {
        "dashboard_id": draft.id, "version": draft.version,
        "status": "approved" if draft.approved else "draft", "title": draft.title,
        "filters": {"region": allowed_region or draft.region or "all", "quarter": draft.quarter or "all"},
        "kpis": {"revenue_million_vnd": revenue, "orders": orders,
                 "average_order_vnd": round(revenue * 1_000_000 / orders)},
        "charts": {"type": draft.chart, "by_quarter": by_quarter, "by_region": by_region},
        "insights": [{"text": f"{top['label']} đóng góp {top['value']} triệu đồng ({top['value']/revenue:.1%}) trong phạm vi hiện tại.",
                      "source": "fixture:rows; metric:revenue_million_vnd"}],
        "source": "Dữ liệu bán hàng mô phỏng năm 2026 · không phải truy vấn SQL",
        "warnings": ["MVP local: rule-based, bộ nhớ RAM; không có LLM, SQL hoặc phân quyền production."],
        "policy_decision": "allowed: fixture read only; region scope applied before aggregation",
        "available_actions": ["refine", "approve"] if role == "builder" and not draft.approved else [],
    }
