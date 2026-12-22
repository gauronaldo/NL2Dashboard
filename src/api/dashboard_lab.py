"""Local review lab API. Demo actors are not authentication identities."""

import json
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.services.dashboard_lab import (
    FIXTURES,
    REGIONS,
    LabError,
    catalog,
    check_approval_version,
    new_session,
    read_store,
    run,
    variants,
    write_store,
)

router = APIRouter(prefix="/lab", tags=["NL2Dashboard review lab"])


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    variant: str = "baseline"


class ApprovalRequest(BaseModel):
    version: int
    actor: str = "builder"


def sessions() -> dict:
    return read_store("sessions")


def viewer_metadata(item: dict) -> dict:
    return {"id": item["id"], "title": item["title"], "version": item["approved"]["version"], "approved": {"version": item["approved"]["version"]}}


def session_or_404(session_id: str) -> dict:
    item = sessions().get(session_id)
    if not item:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy phiên."})
    return item


@router.get("/catalog")
def get_catalog():
    return catalog()


@router.get("/sessions")
def list_sessions(actor: str = "builder"):
    if actor == "builder":
        return list(sessions().values())
    if actor in ("viewer_all", "viewer_north"):
        return [viewer_metadata(item) for item in sessions().values() if item["approved"]]
    raise HTTPException(403, {"code": "access_denied", "message": "Vai trò demo không hợp lệ."})


@router.post("/sessions")
def create_session():
    item = new_session()
    all_sessions = sessions()
    all_sessions[item["id"]] = item
    write_store("sessions", all_sessions)
    return item


@router.get("/sessions/{session_id}")
def get_session(session_id: str, actor: str = "builder"):
    item = session_or_404(session_id)
    if actor == "builder":
        return item
    if actor in ("viewer_all", "viewer_north") and item["approved"]:
        return viewer_metadata(item)
    raise HTTPException(403, {"code": "access_denied", "message": "Viewer chỉ nhận metadata dashboard đã duyệt."})


@router.post("/sessions/{session_id}/messages")
def send_message(session_id: str, request: MessageRequest):
    all_sessions = sessions()
    item = all_sessions.get(session_id)
    if not item:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy phiên."})
    if request.variant != "baseline" and request.variant not in variants():
        raise HTTPException(422, {"code": "unknown_variant", "message": "Tình huống dữ liệu không hợp lệ."})
    previous = item["draft"]["plan"] if item["draft"] else None
    output = run(request.text, previous, variant=request.variant)
    item["messages"].append({"text": request.text, "output": output})
    if output["ok"]:
        item["version"] += 1
        item["title"] = output["plan"]["title"] if item["version"] > 1 else request.text[:45]
        item["draft"] = {**output, "version": item["version"]}
        item.setdefault("versions", []).append({"version": item["version"], "plan": output["plan"], "total": output["result"]["total"], "warnings": output["warnings"], "approved": False})
        item["approved"] = None
    write_store("sessions", all_sessions)
    return item


@router.post("/sessions/{session_id}/approve")
def approve(session_id: str, request: ApprovalRequest):
    all_sessions = sessions()
    item = all_sessions.get(session_id)
    if not item:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy phiên."})
    if request.actor != "builder":
        raise HTTPException(403, {"code": "access_denied", "message": "Chỉ Builder được duyệt."})
    try:
        check_approval_version(item["version"], request.version, bool(item["draft"]))
    except LabError as exc:
        raise HTTPException(409, {"code": exc.code, "message": exc.message}) from exc
    item["approved"] = item["draft"].copy()
    for version in item.get("versions", []):
        if version["version"] == request.version:
            version["approved"] = True
    write_store("sessions", all_sessions)
    return item


@router.get("/sessions/{session_id}/viewer")
def viewer(session_id: str, actor: str = "viewer_north", region: str | None = None, quarter: str | None = None):
    item = session_or_404(session_id)
    if actor not in ("viewer_all", "viewer_north"):
        raise HTTPException(403, {"code": "access_denied", "message": "Vai trò Viewer không hợp lệ."})
    if not item["approved"]:
        raise HTTPException(403, {"code": "not_approved", "message": "Dashboard chưa được duyệt."})
    if region is not None and region not in REGIONS.values():
        raise HTTPException(422, {"code": "invalid_filter", "message": "Khu vực không có trong catalog."})
    if quarter is not None and quarter not in ("Q1", "Q2", "Q3", "Q4"):
        raise HTTPException(422, {"code": "invalid_filter", "message": "Quý không hợp lệ."})
    plan = item["approved"]["plan"].copy()
    approved_region, approved_quarter = plan["region"], plan["quarter"]
    if (approved_region and region and region != approved_region) or (approved_quarter and quarter and quarter != approved_quarter):
        raise HTTPException(403, {"code": "access_denied", "message": "Bộ lọc vượt phạm vi dashboard đã duyệt."})
    if region:
        plan["region"] = region
    if quarter:
        plan["quarter"] = quarter
    if actor == "viewer_north" and plan["region"] not in (None, "Miền Bắc"):
        raise HTTPException(403, {"code": "access_denied", "message": "Viewer miền Bắc không được xem vùng khác."})
    text = "tiền đã thu" if plan["metric"] == "collected_cash" else "số giao dịch" if plan["metric"] == "booking_count" else "giá trị đặt mua"
    if plan["region"]:
        text += " " + plan["region"]
    if plan["quarter"]:
        text += " " + plan["quarter"]
    output = run(text, previous=plan, role=actor, variant=plan["variant"])
    if not output["ok"]:
        status = 403 if output["error"]["code"] == "access_denied" else 404 if output["error"]["code"] == "empty_result" else 422
        raise HTTPException(status, output["error"])
    return {"session_id": session_id, "version": item["approved"]["version"], **output}


@router.get("/scenarios")
def scenarios():
    return json.loads((FIXTURES / "scenarios.json").read_text(encoding="utf-8"))


@router.post("/evaluate")
def evaluate(ids: list[str] | None = None):
    chosen = [s for s in scenarios() if ids is None or s["id"] in ids]
    results = []
    for scenario in chosen:
        if scenario.get("workflow") == "multi_turn":
            first = run(scenario["steps"][0])
            output = run(scenario["steps"][1], previous=first.get("plan"))
        elif scenario.get("workflow") == "stale_version":
            try:
                check_approval_version(2, 1, True)
                output = {"error": {"code": None}, "trace": [], "elapsed_ms": 0}
            except LabError as exc:
                output = {"error": {"code": exc.code}, "trace": [{"stage": exc.stage, "decision": "blocked", "code": exc.code, "detail": {"message": exc.message}, "elapsed_ms": 0}], "elapsed_ms": 0}
        else:
            output = run(scenario["prompt"], role=scenario.get("role", "builder"), variant=scenario.get("variant", "baseline"), sql_override=scenario.get("sql_override"), cost_override=scenario.get("cost_override"), insight_override=scenario.get("insight_override"))
        actual = {"code": output.get("error", {}).get("code"), "total": output.get("result", {}).get("total"), "warnings": output.get("warnings", [])}
        expected = scenario["expected"]
        passed = all(actual.get(key) == value if key != "warning_contains" else any(value in warning for warning in actual["warnings"]) for key, value in expected.items())
        results.append({"id": scenario["id"], "category": scenario["category"], "passed": passed, "expected": expected, "actual": actual, "trace": output["trace"], "elapsed_ms": output["elapsed_ms"]})
    categories = {category: {"passed": sum(r["passed"] for r in results if r["category"] == category), "total": sum(r["category"] == category for r in results)} for category in {r["category"] for r in results}}
    def rate(rows: list[dict]) -> dict:
        return {"passed": sum(r["passed"] for r in rows), "total": len(rows)}
    metrics = {
        "semantic_mapping": rate([r for r in results if r["category"] == "semantic"]),
        "policy_checks": rate([r for r in results if r["category"] in ("policy", "ast", "cost")]),
        "numeric_match": rate([r for r in results if "total" in r["expected"]]),
        "hitl_flow": rate([r for r in results if r["category"] == "workflow"]),
    }
    report = {"id": uuid4().hex, "mode": "deterministic_fixture_lab", "note": "Không đo chất lượng suy luận LLM; chi phí và quyền là mô phỏng.", "total": len(results), "passed": sum(r["passed"] for r in results), "categories": categories, "metrics": metrics, "results": results}
    reports = read_store("reports")
    reports[report["id"]] = report
    write_store("reports", reports)
    return report


@router.get("/reports/{report_id}")
def report(report_id: str):
    output = read_store("reports").get(report_id)
    if not output:
        raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy báo cáo."})
    return output
