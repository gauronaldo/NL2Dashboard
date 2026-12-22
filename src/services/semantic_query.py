"""Build parameterized queries from a confirmed semantic model."""

import json
from time import perf_counter

import psycopg
from psycopg import sql

from src.config import get_settings
from src.services.analytics_insights import analyze_series
from src.services.postgres_metadata import inspect_connection
from src.services.query_guard import check_cost_budget, enforce_rls_scope, validate_select_ast
from src.services.semantic_model import ColumnRef, Metric, SemanticModel


def aggregate_query(schema: str, model: SemanticModel, metric: Metric, region: str | None, metadata: dict | None = None, dimension_filter: tuple | None = None, quarter: str | None = None, include_tables: bool = False, order_by_metric_desc: bool = False, sort_direction: str = "desc", comparison_filter: tuple[ColumnRef, list[str]] | None = None):
    """Build an aggregate using only unambiguous many-to-one relationships."""
    if metric not in model.metrics:
        raise ValueError("KPI không thuộc mô hình đã xác nhận.")
    table = metric.column.table
    fields = list(metric.dimensions)
    mapping = model.region_mapping
    if region and (not mapping or region not in mapping.values or not mapping.values[region]):
        raise ValueError(f"Chưa có ánh xạ dữ liệu cho vùng {region}. Hãy chọn cột vùng và bổ sung giá trị tương ứng.")
    required = {ref.table for ref in fields}
    if metric.denominator:
        required.add(metric.denominator.table)
    required.update(item.column.table for item in metric.filters)
    if quarter:
        if not metric.quarter_column or quarter not in ("Q1", "Q2", "Q3", "Q4"):
            raise ValueError("KPI chưa hỗ trợ bộ lọc quý này.")
        required.add(metric.quarter_column.table)
    if dimension_filter:
        required.add(dimension_filter[0].table)
    if comparison_filter:
        compare_column, compare_values = comparison_filter
        confirmed_columns = [column.source for column in model.columns]
        if compare_column not in metric.dimensions and compare_column not in confirmed_columns:
            raise ValueError("Chiều so sánh chưa được xác nhận.")
        if len(compare_values) < 2:
            raise ValueError("Chiều so sánh chưa được xác nhận hoặc cần ít nhất hai giá trị.")
        required.add(compare_column.table)
    if region and mapping:
        required.add(mapping.column.table)
    paths = {table: []}
    pending = [table]
    relationships = (metadata or {}).get("relationships", [])
    primary_keys = (metadata or {}).get("primary_keys", [])
    while pending:
        current = pending.pop(0)
        for relation in model.relationships:
            if relation.source.table != current:
                continue
            match = [item for item in relationships if item["table_name"] == current
                     and item["column_name"] == relation.source.column
                     and item["referenced_table"] == relation.target.table
                     and item["referenced_column"] == relation.target.column]
            target_keys = [item["column_name"] for item in primary_keys if item["table_name"] == relation.target.table]
            if len(match) != 1 or target_keys != [relation.target.column]:
                continue
            if sum(item["constraint_name"] == match[0]["constraint_name"] and item["table_name"] == current
                   for item in relationships) != 1:
                continue
            target = relation.target.table
            path = paths[current] + [relation]
            if target in paths:
                if paths[target] != path:
                    raise ValueError("Có nhiều đường nối bảng. Hãy chọn quan hệ rõ ràng.")
                continue
            paths[target] = path
            pending.append(target)
    if not required <= paths.keys():
        missing = ", ".join(sorted(required - paths.keys()))
        raise ValueError(f"Thiếu đường nối nhiều-một từ bảng {table} đến: {missing}. Hãy chọn quan hệ hợp lệ trong schema.")
    joins = []
    for target in sorted(required, key=lambda name: (len(paths[name]), name)):
        for relationship in paths[target]:
            if relationship not in joins:
                joins.append(relationship)
    expression = sql.Identifier(metric.column.table, metric.column.column)
    if metric.aggregation == "ratio" and metric.denominator:
        den_expr = sql.Identifier(metric.denominator.table, metric.denominator.column)
        aggregate = sql.SQL("(SUM({})::numeric / NULLIF(SUM({})::numeric, 0)) * {}").format(
            expression, den_expr, sql.Literal(metric.scale)
        )
    elif metric.aggregation == "count_distinct":
        aggregate = sql.SQL("COUNT(DISTINCT {})").format(expression)
    else:
        aggregate = sql.SQL("{}({})").format(sql.SQL(metric.aggregation.upper()), expression)
    dimensions = [sql.Identifier(ref.table, ref.column) for ref in fields]
    selection = sql.SQL(", ").join([*dimensions, sql.SQL("{} AS metric_value").format(aggregate)])
    query = sql.SQL("SELECT {} FROM {}.{}").format(selection, sql.Identifier(schema), sql.Identifier(table))
    for relationship in joins:
        query += sql.SQL(" LEFT JOIN {}.{} ON {} = {}").format(
            sql.Identifier(schema), sql.Identifier(relationship.target.table),
            sql.Identifier(relationship.source.table, relationship.source.column),
            sql.Identifier(relationship.target.table, relationship.target.column),
        )
    params = []
    filters = []
    for item in metric.filters:
        filters.append(sql.SQL("{} = %s").format(sql.Identifier(item.column.table, item.column.column)))
        params.append(item.value)
    if quarter and metric.quarter_column:
        filters.append(sql.SQL("{} = %s").format(sql.Identifier(metric.quarter_column.table, metric.quarter_column.column)))
        params.append(quarter)
    if region and mapping:
        filters.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier(mapping.column.table, mapping.column.column)))
        params.append(mapping.values[region])
    if dimension_filter:
        ref, value = dimension_filter
        filters.append(sql.SQL("{} = %s").format(sql.Identifier(ref.table, ref.column)))
        params.append(value)
    if comparison_filter:
        ref, values = comparison_filter
        filters.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier(ref.table, ref.column)))
        params.append(values)
    if filters:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(filters)
    if dimensions:
        query += sql.SQL(" GROUP BY ") + sql.SQL(", ").join(dimensions)
        if order_by_metric_desc:
            direction = sql.SQL("ASC" if sort_direction == "asc" else "DESC")
            query += sql.SQL(" ORDER BY metric_value ") + direction + sql.SQL(" NULLS LAST, ") + sql.SQL(", ").join(
                sql.SQL("{} ASC NULLS LAST").format(dimension) for dimension in dimensions
            )
        else:
            query += sql.SQL(" ORDER BY ") + sql.SQL(", ").join(
                sql.SQL("{} ASC NULLS LAST").format(dimension) for dimension in dimensions
            )
    if include_tables:
        return query, params, [table, *(relationship.target.table for relationship in joins)]
    return query, params


def available_quarters(connection_info: dict, schema: str, model: SemanticModel, metric: Metric, region: str | None,
                       metadata: dict | None = None, dimension_value: str | None = None,
                       dimension_ref: dict | ColumnRef | None = None) -> list[str]:
    """List quarters holding data for a metric inside a fixed scope (region/dimension kept, no quarter filter)."""
    if not metric.quarter_column:
        return []
    filter_dim = (
        ColumnRef.model_validate(dimension_ref)
        if dimension_ref
        else (metric.dimensions[0] if metric.dimensions else None)
    )
    dimension_filter = (filter_dim, dimension_value) if dimension_value is not None and filter_dim else None
    region = enforce_rls_scope(region, region)
    grouped_metric = metric.model_copy(update={"dimensions": [metric.quarter_column]})
    grouped_model = model.model_copy(update={"metrics": [grouped_metric]})
    query, params, tables = aggregate_query(schema, grouped_model, grouped_metric, region, metadata, dimension_filter, None,
                                            include_tables=True)
    settings = get_settings()
    allowed_tables = set(metadata["tables"]) if metadata else set(tables)
    with psycopg.connect(**connection_info, connect_timeout=settings.warehouse_connect_timeout) as connection:
        connection.read_only = True
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("SET LOCAL statement_timeout = {} ").format(sql.Literal(settings.warehouse_timeout_ms)))
            validate_select_ast(query.as_string(connection), allowed_tables)
            cursor.execute(sql.SQL("EXPLAIN (FORMAT JSON) ") + query, params)
            check_cost_budget(float(cursor.fetchone()[0][0]["Plan"]["Total Cost"]), settings.warehouse_max_cost)
            cursor.execute(query + sql.SQL(" LIMIT 8"), params)
            rows = cursor.fetchall()
    return sorted({str(label) for label, amount in rows if str(label) in ("Q1", "Q2", "Q3", "Q4") and amount is not None})


def preview_metric(connection_info: dict, schema: str, model: SemanticModel, metric: Metric, region: str | None, metadata: dict | None = None, dimension_value: str | None = None, quarter: str | None = None, group_by: dict | None = None, top_n: int | None = None, sort_direction: str = "desc", question: str | None = None, comparison_filter: tuple[ColumnRef, list[str]] | None = None, dimension_ref: dict | ColumnRef | None = None):
    """Execute a bounded read-only aggregate for schema review."""
    selected_dimension = ColumnRef.model_validate(group_by) if group_by else None
    if selected_dimension and selected_dimension not in metric.dimensions:
        raise ValueError("Chiều nhóm chưa được xác nhận cho KPI.")
    if comparison_filter and (
        comparison_filter[0] not in metric.dimensions
        or len(comparison_filter[1]) < 2
    ):
        raise ValueError("Chiều so sánh chưa được xác nhận hoặc cần ít nhất hai giá trị.")
    total_metric = metric.model_copy(update={"dimensions": []})
    total_model = model.model_copy(update={"metrics": [total_metric]})
    dimension_filter = None
    filter_dimension_label = None
    if dimension_value is not None:
        if not metric.dimensions:
            raise ValueError("KPI chưa có chiều để lọc.")
        filter_dim = (
            ColumnRef.model_validate(dimension_ref)
            if dimension_ref
            else (selected_dimension or metric.dimensions[0])
        )
        if filter_dim not in metric.dimensions:
            raise ValueError("Chiều lọc chưa được xác nhận cho KPI.")
        source_type = next((column["data_type"] for column in (metadata or {}).get("tables", {}).get(filter_dim.table, []) if column["column_name"] == filter_dim.column), None)
        if source_type not in {"text", "character varying", "character"}:
            raise ValueError("Bộ lọc chiều chỉ hỗ trợ cột văn bản.")
        dimension_filter = (filter_dim, dimension_value)
        filter_dimension_label = next((column.label for column in model.columns if column.source == filter_dim), filter_dim.column)
    started = perf_counter()
    trace: list[dict] = []

    def record(stage: str, detail: dict, decision: str = "pass"):
        trace.append({
            "stage": stage,
            "decision": decision,
            "detail": detail,
            "elapsed_ms": round((perf_counter() - started) * 1000, 2),
        })

    region = enforce_rls_scope(region, region)
    record("semantic", {"metric": metric.id, "label": metric.label, "aggregation": metric.aggregation})

    query, params, total_tables = aggregate_query(schema, total_model, total_metric, region, metadata, dimension_filter, quarter, include_tables=True, comparison_filter=comparison_filter)
    settings = get_settings()
    allowed_tables = set(metadata["tables"]) if metadata else set(total_tables)

    with psycopg.connect(**connection_info, connect_timeout=settings.warehouse_connect_timeout) as connection:
        connection.read_only = True
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            cursor.execute(sql.SQL("SET LOCAL statement_timeout = {} ").format(sql.Literal(settings.warehouse_timeout_ms)))
            if metadata:
                for table in sorted(metadata["tables"]):
                    cursor.execute(sql.SQL("LOCK TABLE {}.{} IN ACCESS SHARE MODE").format(
                        sql.Identifier(schema), sql.Identifier(table)))
                if inspect_connection(connection, schema) != metadata:
                    raise ValueError("Schema nguồn đã thay đổi. Hãy kiểm tra và xác nhận lại trước khi truy vấn.")
            raw_sql = query.as_string(connection)
            display_sql = raw_sql
            display_params = list(params)
            warnings: list[str] = []
            record("ast", validate_select_ast(raw_sql, allowed_tables))
            cursor.execute(sql.SQL("EXPLAIN (FORMAT JSON) ") + query, params)
            cost = float(cursor.fetchone()[0][0]["Plan"]["Total Cost"])
            record("policy", {**check_cost_budget(cost, settings.warehouse_max_cost), "region": region})
            cursor.execute(query, params)
            value = cursor.fetchone()[0]
            series = []
            dimension = None
            dimension_label = None
            filterable = False
            grouped_tables = []
            if metric.dimensions:
                dimension = selected_dimension or metric.dimensions[0]
                source_type = next((column["data_type"] for column in (metadata or {}).get("tables", {}).get(dimension.table, []) if column["column_name"] == dimension.column), None)
                filterable = dimension in metric.dimensions and source_type in {"text", "character varying", "character"}
                grouped_metric = metric.model_copy(update={"dimensions": [dimension]})
                grouped_model = model.model_copy(update={"metrics": [grouped_metric]})
                grouped_query, grouped_params, grouped_tables = aggregate_query(
                    schema, grouped_model, grouped_metric, region, metadata, dimension_filter, quarter,
                    include_tables=True, order_by_metric_desc=bool(top_n), sort_direction=sort_direction,
                    comparison_filter=comparison_filter,
                )
                validate_select_ast(grouped_query.as_string(connection), allowed_tables)
                cursor.execute(sql.SQL("EXPLAIN (FORMAT JSON) ") + grouped_query, grouped_params)
                grouped_cost = float(cursor.fetchone()[0][0]["Plan"]["Total Cost"])
                check_cost_budget(grouped_cost, settings.warehouse_max_cost)
                limit = max(1, min(int(top_n), 100)) if top_n else 101
                executed_query = grouped_query + sql.SQL(" LIMIT {}").format(sql.Literal(limit))
                display_sql = executed_query.as_string(connection)
                display_params = list(grouped_params)
                cursor.execute(executed_query, grouped_params)
                rows = cursor.fetchall()
                if not top_n and len(rows) > 100:
                    # Gracefully fall back to Top-20 for high-cardinality dimensions (e.g., districts/provinces).
                    top_query, top_params, grouped_tables = aggregate_query(
                        schema, grouped_model, grouped_metric, region, metadata, dimension_filter, quarter,
                        include_tables=True, order_by_metric_desc=True, sort_direction=sort_direction,
                        comparison_filter=comparison_filter,
                    )
                    validate_select_ast(top_query.as_string(connection), allowed_tables)
                    executed_top_query = top_query + sql.SQL(" LIMIT 20")
                    display_sql = executed_top_query.as_string(connection)
                    display_params = list(top_params)
                    cursor.execute(executed_top_query, top_params)
                    rows = cursor.fetchall()
                    warnings.append(
                        "Chiều phân tích có hơn 100 nhóm — biểu đồ đang hiển thị Top 20 theo giá trị. "
                        "Giá trị tổng hợp vẫn tính trên toàn bộ phạm vi dữ liệu."
                    )
                series = [{"label": str(label) if label is not None else "Không có giá trị", "value": float(amount),
                           "filter_value": str(label) if filterable and label is not None else None}
                          for label, amount in rows if amount is not None]
                if comparison_filter:
                    value_order = {value: index for index, value in enumerate(comparison_filter[1])}
                    series.sort(key=lambda point: value_order.get(point["label"], len(value_order)))
                dimension_label = next((column.label for column in model.columns if column.source == dimension), dimension.column)
            record("sql", {"executed": True, "tables": list(dict.fromkeys([*total_tables, *grouped_tables])), "groups": len(series)})
            if schema == "real_estate_v2":
                time_scope = f"{quarter}/2025" if quarter else "06/2025 – 12/2025"
            else:
                time_scope = quarter or "Cả năm"
            if comparison_filter and metric.quarter_column == comparison_filter[0]:
                compared_periods = ", ".join(comparison_filter[1])
                time_scope = f"{compared_periods}/2025" if schema == "real_estate_v2" else compared_periods
            scope_str = " · ".join((region or "Toàn quốc", time_scope))
            additive = metric.aggregation in ("sum", "count", "count_distinct")
            temporal = bool(dimension and metric.quarter_column and dimension == metric.quarter_column) or bool(dimension_label and any(word in dimension_label.casefold() for word in ("tháng", "quý", "năm", "ngày", "time", "month", "quarter", "year", "date")))
            analytics = analyze_series(series, metric.label, metric.unit, scope_str, total=float(value) if value is not None else None, additive=additive, question=question, temporal=temporal)
            record("stats", {"anomalies": len(analytics["anomalies"]), "delta": analytics["delta"]})
            if display_params:
                display_sql += f"\n-- Tham số truy vấn: {json.dumps(display_params, ensure_ascii=False)}"
            return {"value": float(value) if value is not None else None, "unit": metric.unit,
                    "sql": display_sql, "estimated_cost": cost,
                    "tables": list(dict.fromkeys([*total_tables, *grouped_tables])),
                    "series": series, "dimension_label": dimension_label,
                    "filter_dimension_label": filter_dimension_label, "filterable": filterable,
                    "trace": trace, "analytics": analytics, "temporal": temporal,
                    "warnings": warnings,
                    "elapsed_ms": round((perf_counter() - started) * 1000, 2)}
