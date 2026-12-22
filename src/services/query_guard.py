"""Unified deterministic SQL AST, RLS scope, and query cost guard."""

from __future__ import annotations

from sqlglot import exp, parse


class QueryGuardError(ValueError):
    """Deterministic guardrail failure before warehouse execution."""

    def __init__(self, code: str, message: str, stage: str = "policy"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.stage = stage


_FORBIDDEN_NODES = (
    exp.Delete,
    exp.Insert,
    exp.Update,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
)


def validate_select_ast(
    sql_text: str,
    allowed_tables: set[str],
    allowed_columns: set[str] | None = None,
) -> dict:
    """Parse PostgreSQL SQL with sqlglot and enforce single-SELECT + allowlisted tables/columns."""
    try:
        statements = parse(sql_text, read="postgres")
    except Exception as exc:
        raise QueryGuardError("invalid_sql", f"SQL không phân tích được: {exc}", "ast") from exc
    if len(statements) != 1 or statements[0] is None:
        raise QueryGuardError("unsafe_sql", "Chỉ chấp nhận một câu lệnh SELECT.", "ast")
    tree = statements[0]
    if not isinstance(tree, exp.Select) or any(isinstance(node, _FORBIDDEN_NODES) for node in tree.walk()):
        raise QueryGuardError("unsafe_sql", "Chỉ chấp nhận truy vấn đọc SELECT.", "ast")
    found_tables = {table.name for table in tree.find_all(exp.Table) if table.name}
    if not found_tables or not found_tables <= allowed_tables:
        raise QueryGuardError("unsafe_sql", "Truy vấn sử dụng bảng ngoài phạm vi cho phép.", "ast")
    found_columns = {col.name for col in tree.find_all(exp.Column) if col.name}
    if allowed_columns is not None and not found_columns <= allowed_columns:
        raise QueryGuardError("unsafe_sql", "Truy vấn sử dụng cột ngoài phạm vi cho phép.", "ast")
    return {
        "statement": "SELECT",
        "tables": sorted(found_tables),
        "columns": sorted(found_columns),
    }


def enforce_rls_scope(plan_region: str | None, member_region: str | None) -> str | None:
    """Enforce server-side row-level region scope."""
    if member_region and plan_region not in (None, member_region):
        raise QueryGuardError("access_denied", "Yêu cầu vượt phạm vi dữ liệu.", "policy")
    return member_region or plan_region


def check_cost_budget(estimated_cost: float, max_cost: float) -> dict:
    """Reject queries exceeding the configured EXPLAIN cost budget."""
    if estimated_cost > max_cost:
        raise QueryGuardError("cost_limit", "Chi phí truy vấn vượt ngưỡng cho phép.", "policy")
    return {"estimated_cost": round(estimated_cost, 2), "cost_limit": max_cost}
