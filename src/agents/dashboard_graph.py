"""Plan one dashboard turn locally. The workspace owns persistence and SQL execution."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from src.services.dashboard_lab import LabError, QueryPlan, catalog, parse_edits


class DashboardTurn(TypedDict, total=False):
    text: str
    previous: dict | None
    pending: dict | None
    fields: dict
    outcome: dict


def _interpret(state: DashboardTurn) -> dict:
    try:
        edits = parse_edits(state["text"])
        if not edits and state.get("pending") is None:
            raise LabError(
                "unknown_metric", "Chọn KPI hoặc nhập thay đổi về vùng, quý, biểu đồ hay tiêu đề.", "semantic"
            )
    except LabError as exc:
        return {"outcome": {"status": "error", "error": {"code": exc.code, "stage": exc.stage, "message": exc.message}}}
    return {"fields": {**(state.get("previous") or {}), **(state.get("pending") or {}), **edits}}


def _next_stage(state: DashboardTurn) -> str:
    if "outcome" in state:
        return END
    if state["fields"].get("metric") is None and "metric" in state["fields"]:
        return "clarify"
    return "check_plan"


def _clarify(state: DashboardTurn) -> dict:
    metrics = catalog()["metrics"]
    return {
        "outcome": {
            "status": "clarification",
            "clarification": {
                "question": "Bạn muốn tính doanh thu theo giá trị đặt mua hay tiền đã thu?",
                "options": [metrics[key]["label"] for key in ("booking_value", "collected_cash")],
            },
            "pending": state["fields"],
        }
    }


def _check_plan(state: DashboardTurn) -> dict:
    fields = state["fields"]
    if not fields.get("metric"):
        return {
            "outcome": {
                "status": "error",
                "error": {
                    "code": "unknown_metric",
                    "stage": "semantic",
                    "message": "Chọn giá trị đặt mua, tiền đã thu hoặc số giao dịch.",
                },
            }
        }
    try:
        plan = QueryPlan.checked(**fields)
    except ValueError:
        return {
            "outcome": {
                "status": "error",
                "error": {
                    "code": "invalid_plan",
                    "stage": "query_plan",
                    "message": "Kế hoạch truy vấn nằm ngoài catalog.",
                },
            }
        }
    return {"outcome": {"status": "ready", "plan": plan.model_dump()}}


def _build_graph():
    graph = StateGraph(DashboardTurn)
    graph.add_node("interpret", _interpret)
    graph.add_node("clarify", _clarify)
    graph.add_node("check_plan", _check_plan)
    graph.add_edge(START, "interpret")
    graph.add_conditional_edges("interpret", _next_stage, ["clarify", "check_plan", END])
    graph.add_edge("clarify", END)
    graph.add_edge("check_plan", END)
    return graph.compile()


_dashboard_graph = _build_graph()


def plan_turn(text: str, previous: dict | None = None, pending: dict | None = None) -> dict:
    """Return ready, clarification or error. Only ready plans can reach the query executor."""
    return _dashboard_graph.invoke({"text": text, "previous": previous, "pending": pending})["outcome"]
