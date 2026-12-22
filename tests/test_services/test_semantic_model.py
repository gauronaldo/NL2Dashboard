import pytest
from pydantic import ValidationError

from src.services.semantic_model import SemanticModel, validate_model
from src.services.semantic_query import aggregate_query


def model_data():
    return {
        "columns": [
            {"source": {"table": "orders", "column": "amount"}, "label": "Giá trị", "semantic_type": "number"},
            {"source": {"table": "orders", "column": "region"}, "label": "Vùng", "semantic_type": "text"},
        ],
        "metrics": [{"id": "amount", "label": "Giá trị", "aggregation": "sum",
                     "column": {"table": "orders", "column": "amount"}}],
    }


def metadata():
    return {"tables": {"orders": [
        {"column_name": "amount", "data_type": "numeric"},
        {"column_name": "region", "data_type": "text"},
    ]}}


def test_model_checks_metric_type_and_column_references():
    data = model_data()
    validate_model(SemanticModel.model_validate(data), metadata())
    data["metrics"][0]["column"]["column"] = "region"
    with pytest.raises(ValueError, match="cột số"):
        validate_model(SemanticModel.model_validate(data), metadata())
    data["metrics"][0]["column"]["column"] = "unknown"
    with pytest.raises(ValueError, match="chưa được khai báo"):
        validate_model(SemanticModel.model_validate(data), metadata())


def test_region_value_cannot_map_to_multiple_regions():
    data = model_data()
    data["region_mapping"] = {"column": {"table": "orders", "column": "region"},
                              "values": {"Miền Bắc": ["north"], "Miền Nam": ["north"]}}
    with pytest.raises(ValidationError, match="chỉ thuộc một miền"):
        SemanticModel.model_validate(data)


def test_query_binds_region_and_requires_a_mapping():
    data = model_data()
    data["region_mapping"] = {"column": {"table": "orders", "column": "region"},
                              "values": {"Miền Bắc": ["north"]}}
    model = SemanticModel.model_validate(data)
    query, params = aggregate_query("sales", model, model.metrics[0], "Miền Bắc")
    assert '"sales"."orders"' in query.as_string(None)
    assert "north" not in query.as_string(None)
    assert params == [["north"]]
    with pytest.raises(ValueError, match="ánh xạ"):
        aggregate_query("sales", model, model.metrics[0], "Miền Nam")


def test_top_n_query_uses_requested_rank_direction():
    data = model_data()
    data["metrics"][0]["dimensions"] = [{"table": "orders", "column": "region"}]
    model = SemanticModel.model_validate(data)
    metric = model.metrics[0]
    lowest, _ = aggregate_query("sales", model, metric, None, order_by_metric_desc=True, sort_direction="asc")
    highest, _ = aggregate_query("sales", model, metric, None, order_by_metric_desc=True, sort_direction="desc")
    assert "ORDER BY metric_value ASC NULLS LAST" in lowest.as_string(None)
    assert "ORDER BY metric_value DESC NULLS LAST" in highest.as_string(None)


def test_comparison_filter_binds_all_values_to_confirmed_dimension():
    data = model_data()
    data["metrics"][0]["dimensions"] = [{"table": "orders", "column": "region"}]
    model = SemanticModel.model_validate(data)
    dimension = model.metrics[0].dimensions[0]
    query, params = aggregate_query(
        "sales", model, model.metrics[0], None,
        comparison_filter=(dimension, ["north", "south"]),
    )
    assert '= ANY(%s)' in query.as_string(None)
    assert params == [["north", "south"]]


def test_metric_filter_is_validated_and_parameterized():
    data = model_data()
    data["metrics"][0]["filters"] = [{"column": {"table": "orders", "column": "region"}, "value": "north' OR true --"}]
    model = SemanticModel.model_validate(data)
    validate_model(model, metadata())
    query, params = aggregate_query("sales", model, model.metrics[0], None)
    assert "north' OR true --" not in query.as_string(None)
    assert params == ["north' OR true --"]
    data["metrics"][0]["filters"][0]["column"]["column"] = "amount"
    with pytest.raises(ValueError, match="cột văn bản"):
        validate_model(SemanticModel.model_validate(data), metadata())


def test_branching_join_lineage_lists_each_required_table_after_its_parent():
    def ref(table, column):
        return {"table": table, "column": column}
    relationships = [("orders", "customer_id", "customers", "id"),
                     ("orders", "product_id", "products", "id"),
                     ("customers", "region_id", "regions", "id")]
    model = SemanticModel.model_validate({"columns": [], "relationships": [
        {"source": ref(a, b), "target": ref(c, d)} for a, b, c, d in relationships],
        "metrics": [{"id": "sales", "label": "Sales", "aggregation": "sum", "column": ref("orders", "amount"),
                     "dimensions": [ref("products", "name")], "filters": [{"column": ref("regions", "name"), "value": "north"}]}]})
    metadata = {"relationships": [{"table_name": a, "column_name": b, "referenced_table": c,
                                   "referenced_column": d, "constraint_name": a + "_" + b}
                                  for a, b, c, d in relationships],
                "primary_keys": [{"table_name": table, "column_name": "id"} for table in ("customers", "products", "regions")]}
    query, params, tables = aggregate_query("public", model, model.metrics[0], None, metadata, include_tables=True)
    assert set(tables) == {"orders", "customers", "products", "regions"} and len(tables) == 4
    assert tables.index("customers") < tables.index("regions")
    assert query.as_string(None).index('JOIN "public"."customers"') < query.as_string(None).index('JOIN "public"."regions"')
    assert params == ["north"]
