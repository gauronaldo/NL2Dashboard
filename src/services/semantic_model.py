"""Validated semantic definitions for a PostgreSQL data source."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ColumnRef(BaseModel):
    table: str = Field(min_length=1, max_length=255)
    column: str = Field(min_length=1, max_length=255)


class SemanticColumn(BaseModel):
    source: ColumnRef
    label: str = Field(min_length=1, max_length=120)
    semantic_type: Literal["text", "number", "date", "boolean"]
    hidden: bool = False
    note: str = Field(default="", max_length=1000)


class Relationship(BaseModel):
    source: ColumnRef
    target: ColumnRef


class MetricFilter(BaseModel):
    column: ColumnRef
    value: str = Field(max_length=255)


class Metric(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=120)
    unit: str = Field(default="", max_length=80)
    aggregation: Literal["sum", "count", "count_distinct", "avg", "ratio"]
    column: ColumnRef
    denominator: ColumnRef | None = None
    scale: float = Field(default=1.0, gt=0)
    dimensions: list[ColumnRef] = Field(default_factory=list)
    filters: list[MetricFilter] = Field(default_factory=list, max_length=10)
    quarter_column: ColumnRef | None = None

    @model_validator(mode="after")
    def check_ratio_fields(self):
        if self.aggregation == "ratio" and self.denominator is None:
            raise ValueError("KPI dạng tỷ lệ (ratio) cần chỉ định cột mẫu số (denominator).")
        return self


class RegionMapping(BaseModel):
    column: ColumnRef
    values: dict[str, list[str]]


class SemanticModel(BaseModel):
    columns: list[SemanticColumn]
    relationships: list[Relationship] = Field(default_factory=list)
    metrics: list[Metric] = Field(default_factory=list)
    region_mapping: RegionMapping | None = None

    @model_validator(mode="after")
    def check_unique_definitions(self):
        refs = [(column.source.table, column.source.column) for column in self.columns]
        if len(set(refs)) != len(refs):
            raise ValueError("Mỗi cột nguồn chỉ được định nghĩa một lần.")
        ids = [metric.id for metric in self.metrics]
        if len(set(ids)) != len(ids):
            raise ValueError("Mã KPI phải duy nhất.")
        if self.region_mapping:
            if any(not key or not key.strip() for key in self.region_mapping.values):
                raise ValueError("Tên vùng phải khác rỗng.")
            values = [value for region in self.region_mapping.values.values() for value in region]
            if len(values) != len(set(values)) or any(not value for value in values):
                raise ValueError("Giá trị vùng phải khác rỗng và chỉ thuộc một miền.")
        return self


def validate_model(model: SemanticModel, metadata: dict) -> None:
    """Reject references outside the inspected schema before saving a model."""
    available = {
        (table, column["column_name"]): column
        for table, columns in metadata["tables"].items()
        for column in columns
    }
    defined = {(column.source.table, column.source.column) for column in model.columns}
    if not defined <= available.keys():
        raise ValueError("Mô hình chứa cột không tồn tại trong nguồn.")
    for relationship in model.relationships:
        for ref in (relationship.source, relationship.target):
            if (ref.table, ref.column) not in defined:
                raise ValueError("Quan hệ tham chiếu cột chưa được khai báo.")
        if not any(row["table_name"] == relationship.source.table and row["column_name"] == relationship.source.column
                   and row["referenced_table"] == relationship.target.table and row["referenced_column"] == relationship.target.column
                   for row in metadata.get("relationships", [])):
            raise ValueError("Quan hệ không tồn tại trong khóa ngoại của nguồn.")
    for metric in model.metrics:
        for ref in (metric.column, *([metric.denominator] if metric.denominator else []),
                    *metric.dimensions, *(item.column for item in metric.filters),
                    *([metric.quarter_column] if metric.quarter_column else [])):
            if (ref.table, ref.column) not in defined:
                raise ValueError("KPI tham chiếu cột chưa được khai báo.")
        source_type = available[(metric.column.table, metric.column.column)]["data_type"]
        numeric_types = {"smallint", "integer", "bigint", "numeric", "real", "double precision", "decimal"}
        if metric.aggregation in ("sum", "avg", "ratio") and source_type not in numeric_types:
            raise ValueError("SUM, AVG và RATIO cần cột số.")
        if metric.aggregation == "ratio" and metric.denominator:
            den_type = available[(metric.denominator.table, metric.denominator.column)]["data_type"]
            if den_type not in numeric_types:
                raise ValueError("Mẫu số của KPI tỷ lệ (ratio) cần cột số.")
        for item in metric.filters:
            if available[(item.column.table, item.column.column)]["data_type"] not in {"text", "character varying", "character"}:
                raise ValueError("Bộ lọc KPI chỉ hỗ trợ cột văn bản.")
        if metric.quarter_column:
            ref = metric.quarter_column
            if available[(ref.table, ref.column)]["data_type"] not in {"text", "character varying", "character"}:
                raise ValueError("Cột quý cần có kiểu văn bản.")
    if model.region_mapping:
        ref = model.region_mapping.column
        if (ref.table, ref.column) not in defined:
            raise ValueError("Ánh xạ vùng tham chiếu cột chưa được khai báo.")
        if available[(ref.table, ref.column)]["data_type"] not in {"text", "character varying", "character"}:
            raise ValueError("Cột ánh xạ vùng cần có kiểu văn bản.")
