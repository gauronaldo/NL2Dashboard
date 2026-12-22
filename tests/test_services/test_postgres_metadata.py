"""Check metadata discovery with the warehouse's restricted reader."""

import psycopg
import pytest

from src.config import get_settings
from src.services.postgres_metadata import inspect_schema
from src.services.semantic_model import SemanticModel
from src.services.semantic_query import preview_metric


def test_reader_discovers_keys_and_relationships():
    info = psycopg.conninfo.conninfo_to_dict(get_settings().warehouse_dsn)
    metadata = inspect_schema(info, "public")
    assert set(metadata["tables"]) == {"regions", "projects", "units", "bookings", "payments"}
    assert {key["table_name"] for key in metadata["primary_keys"]} == set(metadata["tables"])
    assert any(
        rel["table_name"] == "payments" and rel["referenced_table"] == "bookings"
        and rel["column_name"] == "booking_id" and rel["referenced_column"] == "booking_id"
        for rel in metadata["relationships"]
    )


def test_unknown_schema_is_reported():
    info = psycopg.conninfo.conninfo_to_dict(get_settings().warehouse_dsn)
    with pytest.raises(ValueError, match="Schema không có bảng"):
        inspect_schema(info, "missing_schema")


def test_region_join_uses_foreign_keys_without_fanout():
    info = psycopg.conninfo.conninfo_to_dict(get_settings().warehouse_dsn)
    metadata = inspect_schema(info, "public")
    relationships = [{"source": {"table": row["table_name"], "column": row["column_name"]},
                      "target": {"table": row["referenced_table"], "column": row["referenced_column"]}}
                     for row in metadata["relationships"]]
    model = SemanticModel.model_validate({
        "columns": [{"source": {"table": table, "column": column["column_name"]},
                     "label": column["column_name"], "semantic_type": "text"}
                    for table, columns in metadata["tables"].items() for column in columns],
        "relationships": relationships,
        "metrics": [{"id": "cash", "label": "Cash", "aggregation": "sum",
                     "column": {"table": "payments", "column": "amount_million"},
                     "dimensions": [{"table": "payments", "column": "quarter"}]}],
        "region_mapping": {"column": {"table": "regions", "column": "region_name"},
                           "values": {"Miền Bắc": ["Miền Bắc"]}},
    })
    result = preview_metric(info, "public", model, model.metrics[0], "Miền Bắc", metadata)
    with psycopg.connect(**info) as connection:
        expected = connection.execute("""
            SELECT SUM(p.amount_million) FROM payments p JOIN bookings b USING (booking_id)
            JOIN units u USING (unit_id) JOIN projects j USING (project_id)
            JOIN regions r USING (region_id) WHERE r.region_name = %s
        """, ("Miền Bắc",)).fetchone()[0]
    assert result["value"] == float(expected)
    assert result["tables"] == ["payments", "bookings", "units", "projects", "regions"]
    filtered = preview_metric(info, "public", model, model.metrics[0], "Miền Bắc", metadata, "Q2")
    with psycopg.connect(**info) as connection:
        expected_q2 = connection.execute("""
            SELECT SUM(p.amount_million) FROM payments p JOIN bookings b USING (booking_id)
            JOIN units u USING (unit_id) JOIN projects j USING (project_id)
            JOIN regions r USING (region_id) WHERE r.region_name = %s AND p.quarter = %s
        """, ("Miền Bắc", "Q2")).fetchone()[0]
    assert filtered["value"] == float(expected_q2)
    assert [item["filter_value"] for item in filtered["series"]] == ["Q2"]


def test_average_total_is_not_sum_of_group_averages():
    info = psycopg.conninfo.conninfo_to_dict(get_settings().warehouse_dsn)
    metadata = inspect_schema(info, "public")
    model = SemanticModel.model_validate({"columns": [
        {"source": {"table": "bookings", "column": "booking_value_million"}, "label": "Giá trị", "semantic_type": "number"},
        {"source": {"table": "bookings", "column": "quarter"}, "label": "Quý", "semantic_type": "text"},
    ], "metrics": [{"id": "average", "label": "Trung bình", "aggregation": "avg",
                    "column": {"table": "bookings", "column": "booking_value_million"},
                    "dimensions": [{"table": "bookings", "column": "quarter"}]}]})
    result = preview_metric(info, "public", model, model.metrics[0], None, metadata)
    with psycopg.connect(**info) as connection:
        expected = connection.execute("SELECT AVG(booking_value_million) FROM bookings").fetchone()[0]
    assert result["value"] == pytest.approx(float(expected))
    assert len(result["series"]) > 1 and result["dimension_label"] == "Quý"
    assert [item["label"] for item in result["series"]] == sorted(item["label"] for item in result["series"])
