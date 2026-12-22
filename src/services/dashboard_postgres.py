"""Execute validated workspace plans on the local read-only PostgreSQL warehouse."""

from time import perf_counter

import psycopg

from src.config import get_settings
from src.services.dashboard_lab import REGIONS, LabError, QueryPlan, catalog, sql_for, validate_sql


def read_groups(plan: QueryPlan, sql: str) -> tuple[list, float]:
    settings = get_settings()
    # psycopg binds native parameters. Explicit types also cover unfiltered (NULL) values.
    statement = sql.replace(":region", "CAST(%(region)s AS text)").replace(":quarter", "CAST(%(quarter)s AS text)")
    params = {"region": plan.region, "quarter": plan.quarter}
    try:
        with psycopg.connect(settings.warehouse_dsn, connect_timeout=settings.warehouse_connect_timeout) as connection:
            connection.read_only = True
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('statement_timeout', %s, true)", (str(settings.warehouse_timeout_ms),))
                cursor.execute("EXPLAIN (FORMAT JSON) " + statement, params)
                estimate = float(cursor.fetchone()[0][0]["Plan"]["Total Cost"])
                if estimate > settings.warehouse_max_cost:
                    raise LabError("cost_limit", "Chi phí truy vấn vượt ngưỡng. Hãy thu hẹp phạm vi.", "policy")
                cursor.execute(statement, params)
                return cursor.fetchall(), estimate
    except psycopg.errors.QueryCanceled as exc:
        raise LabError("query_timeout", "Truy vấn hết thời gian. Hãy thu hẹp phạm vi hoặc thử lại.", "data") from exc
    except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn) as exc:
        raise LabError("schema_drift", "Schema PostgreSQL khác với catalog đã xác nhận.", "data") from exc
    except psycopg.Error as exc:
        raise LabError("warehouse_unavailable", "PostgreSQL chưa sẵn sàng. Vui lòng thử lại.", "data") from exc


def execute_plan(data: dict, member_region: str | None) -> dict:
    started = perf_counter()
    plan = QueryPlan.checked(**data)
    if member_region and plan.region not in (None, member_region):
        raise LabError("access_denied", "Yêu cầu vượt phạm vi dữ liệu.", "policy")
    plan.region = member_region or plan.region
    sql = sql_for(plan)
    metric = catalog()["metrics"][plan.metric]
    trace = []

    def record(stage: str, detail: dict):
        trace.append({"stage": stage, "decision": "pass", "detail": detail, "elapsed_ms": round((perf_counter() - started) * 1000, 2)})

    record("semantic", metric)
    record("query_plan", plan.model_dump())
    record("ast", validate_sql(sql))
    rows, cost = read_groups(plan, sql)
    if not rows:
        raise LabError("empty_result", "Không có dữ liệu trong bộ lọc hiện tại.", "data")

    regions = {region: 0 for region in REGIONS.values() if not plan.region or region == plan.region}
    quarters = {quarter: 0 for quarter in ("Q1", "Q2", "Q3", "Q4")}
    for region, quarter, amount in rows:
        regions[region] += amount
        quarters[quarter] += amount
    total = sum(regions.values())
    leading = max(regions, key=regions.get)
    record("policy", {"region": plan.region, "estimated_cost": cost, "cost_limit": get_settings().warehouse_max_cost})
    record("sql", {"executed": True, "parameters": {"region": plan.region, "quarter": plan.quarter}})
    elapsed = round((perf_counter() - started) * 1000, 2)
    return {
        "ok": True, "status": "preview", "plan": plan.model_dump(), "sql": sql,
        "result": {
            "total": float(total), "unit": metric["unit"],
            "by_region": [{"label": label, "value": float(value)} for label, value in regions.items()],
            "by_quarter": [{"label": label, "value": float(value)} for label, value in quarters.items()],
            "insight": f"{leading} đóng góp {regions[leading]:g} {metric['unit']} trong phạm vi hiện tại.",
            "source": f"PostgreSQL · real_estate_v1 · {plan.metric}",
        },
        "trace": trace,
        "warnings": [], "elapsed_ms": elapsed,
    }
