import pytest

from src.agents.semantic_edit import edit_semantic_model
from src.services.semantic_model import SemanticModel, validate_model


def test_edit_relationship_and_metric_atomically():
    metadata = {"tables": {"orders": [{"column_name": "amount", "data_type": "numeric"},
                                      {"column_name": "customer_id", "data_type": "integer"}],
                           "customers": [{"column_name": "id", "data_type": "integer"}]},
                "relationships": [{"table_name": "orders", "column_name": "customer_id",
                                   "referenced_table": "customers", "referenced_column": "id"}]}
    model = SemanticModel.model_validate({"columns": [
        {"source": {"table": table, "column": col["column_name"]}, "label": col["column_name"], "semantic_type": "number"}
        for table, columns in metadata["tables"].items() for col in columns],
        "metrics": [{"id": "sales", "label": "Sales", "aggregation": "sum",
                     "column": {"table": "orders", "column": "amount"}}]})
    updated, changes = edit_semantic_model(model, "thêm quan hệ orders.customer_id đến customers.id; đổi phép tính KPI sales thành avg orders.amount", metadata)
    validate_model(updated, metadata)
    assert len(changes) == 2 and updated.metrics[0].aggregation == "avg"
    assert not model.relationships and model.metrics[0].aggregation == "sum"
    with pytest.raises(ValueError):
        edit_semantic_model(model, "thêm quan hệ orders.customer_id đến customers.id; ẩn orders.missing", metadata)
    assert not model.relationships


def test_add_column_requires_real_source():
    metadata = {"tables": {"sales": [{"column_name": "amount", "data_type": "numeric"}]}}
    model = SemanticModel(columns=[])
    updated, _ = edit_semantic_model(model, "thêm cột sales.amount tên Giá trị", metadata)
    assert updated.columns[0].label == "Giá trị"
    validate_model(updated, metadata)
    with pytest.raises(ValueError):
        edit_semantic_model(model, "thêm cột sales.missing", metadata)
