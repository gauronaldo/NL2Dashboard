"""Apply supported Vietnamese schema edits to a copy of a semantic model."""

import re

from src.services.semantic_model import ColumnRef, Relationship, SemanticColumn, SemanticModel


def edit_semantic_model(model: SemanticModel, text: str, metadata: dict | None = None) -> tuple[SemanticModel, list[str]]:
    draft = model.model_copy(deep=True)
    changes = []
    instructions = [item.strip() for item in re.split(r"[;\n]+", text) if item.strip()]
    if not instructions:
        raise ValueError("Nhập yêu cầu chỉnh sửa schema.")
    for instruction in instructions:
        relation = re.fullmatch(r"(thêm|bỏ) quan hệ\s+([^\s.]+)\.([^\s]+)\s+(?:đến|tới)\s+([^\s.]+)\.([^\s]+)", instruction, re.IGNORECASE)
        if relation:
            action, source_table, source_column, target_table, target_column = relation.groups()
            relationship = Relationship(source=ColumnRef(table=source_table, column=source_column),
                                        target=ColumnRef(table=target_table, column=target_column))
            if action.casefold() == "thêm":
                found = any(row["table_name"] == source_table and row["column_name"] == source_column
                            and row["referenced_table"] == target_table and row["referenced_column"] == target_column
                            for row in (metadata or {}).get("relationships", []))
                if not found or relationship in draft.relationships:
                    raise ValueError("Quan hệ phải là khóa ngoại từ nguồn và chưa có trong mô hình.")
                draft.relationships.append(relationship)
            else:
                if relationship not in draft.relationships:
                    raise ValueError("Quan hệ không có trong mô hình.")
                draft.relationships.remove(relationship)
            changes.append(f"{action.capitalize()} quan hệ {source_table}.{source_column} đến {target_table}.{target_column}")
            continue
        add = re.fullmatch(r"thêm (?:cột|trường)\s+([^\s.]+)\.([^\s]+)(?:\s+(?:tên|là)\s+(.+))?", instruction, re.IGNORECASE)
        if add:
            table, name, label = add.groups()
            source = next((item for item in (metadata or {}).get("tables", {}).get(table, []) if item["column_name"] == name), None)
            if not source or any(col.source.table == table and col.source.column == name for col in draft.columns):
                raise ValueError("Cột phải có trong nguồn và chưa có trong mô hình.")
            kind = source["data_type"]
            semantic_type = "number" if kind in {"smallint", "integer", "bigint", "numeric", "real", "double precision", "decimal"} else "boolean" if kind == "boolean" else "date" if kind in {"date", "timestamp without time zone", "timestamp with time zone"} else "text"
            draft.columns.append(SemanticColumn(source=ColumnRef(table=table, column=name), label=label or name, semantic_type=semantic_type))
            changes.append(f"Thêm {table}.{name}")
            continue
        ratio_change = re.fullmatch(
            r"đổi phép tính (?:KPI|chỉ số)\s+([^\s]+)\s+thành\s+ratio\s+([^\s.]+)\.([^\s]+)\s*/\s*([^\s.]+)\.([^\s]+)(?:\s*\*\s*([0-9.]+))?",
            instruction,
            re.IGNORECASE,
        )
        if ratio_change:
            metric_id, num_table, num_col, den_table, den_col, scale_raw = ratio_change.groups()
            metric = next((item for item in draft.metrics if item.id.casefold() == metric_id.casefold()), None)
            if not metric:
                raise ValueError("Không tìm thấy chỉ số.")
            metric.aggregation = "ratio"
            metric.column = ColumnRef(table=num_table, column=num_col)
            metric.denominator = ColumnRef(table=den_table, column=den_col)
            metric.scale = float(scale_raw) if scale_raw else 1.0
            changes.append(f"Đổi phép tính chỉ số {metric_id} thành RATIO({num_table}.{num_col} / {den_table}.{den_col})")
            continue
        delete_metric = re.fullmatch(r"xóa (?:KPI|chỉ số)\s+([^\s]+)", instruction, re.IGNORECASE)
        if delete_metric:
            metric_id = delete_metric.group(1)
            before = len(draft.metrics)
            draft.metrics = [item for item in draft.metrics if item.id.casefold() != metric_id.casefold()]
            if len(draft.metrics) == before:
                raise ValueError("Không tìm thấy chỉ số.")
            changes.append(f"Đã xóa chỉ số {metric_id}")
            continue
        metric_change = re.fullmatch(r"đổi phép tính (?:KPI|chỉ số)\s+([^\s]+)\s+thành\s+(sum|count|count_distinct|avg)\s+([^\s.]+)\.([^\s]+)", instruction, re.IGNORECASE)
        if metric_change:
            metric_id, aggregation, table, column = metric_change.groups()
            metric = next((item for item in draft.metrics if item.id.casefold() == metric_id.casefold()), None)
            if not metric:
                raise ValueError("Không tìm thấy chỉ số.")
            metric.aggregation = aggregation.casefold()
            metric.column = ColumnRef(table=table, column=column)
            metric.denominator = None
            changes.append(f"Đổi phép tính chỉ số {metric_id}")
            continue
        match = re.fullmatch(r"(?:đổi tên|ẩn|hiện|đổi kiểu|ghi chú)\s+(?:cột\s+|trường\s+)?([^\s.]+)\.([^\s]+)(?:\s+(?:thành|sang|là)\s+(.+))?", instruction, re.IGNORECASE)
        if not match:
            sample_ref = (
                f"{draft.columns[0].source.table}.{draft.columns[0].source.column}"
                if draft.columns
                else "table.column"
            )
            raise ValueError(
                f"Chưa hiểu yêu cầu. Thử 'đổi tên {sample_ref} thành Nhãn mới', "
                f"'ẩn {sample_ref}', hoặc 'đổi phép tính chỉ số <id> thành avg {sample_ref}'."
            )
        action = instruction.split()[0].casefold()
        table, name, value = match.groups()
        found = [column for column in draft.columns if column.source.table.casefold() == table.casefold()
                 and (column.source.column.casefold() == name.casefold() or column.label.casefold() == name.casefold())]
        if len(found) != 1:
            raise ValueError(f"Không tìm thấy cột duy nhất {table}.{name}.")
        column = found[0]
        if instruction.casefold().startswith("đổi tên"):
            if not value or len(value.strip()) > 120:
                raise ValueError("Tên hiển thị cần từ 1 đến 120 ký tự.")
            if any(other is not column and other.source.table == column.source.table
                   and other.label.casefold() == value.strip().casefold() for other in draft.columns):
                raise ValueError("Tên hiển thị đã tồn tại trong bảng.")
            column.label = value.strip()
            changes.append(f"Đổi tên {table}.{name} thành {column.label}")
        elif instruction.casefold().startswith("đổi kiểu"):
            choices = {"văn bản": "text", "số": "number", "ngày": "date", "đúng sai": "boolean"}
            if not value or value.casefold() not in choices:
                raise ValueError("Kiểu hỗ trợ gồm văn bản, số, ngày và đúng sai.")
            column.semantic_type = choices[value.casefold()]
            changes.append(f"Đổi kiểu {table}.{name} thành {value}")
        elif instruction.casefold().startswith("ghi chú"):
            if not value or len(value.strip()) > 1000:
                raise ValueError("Ghi chú cần từ 1 đến 1.000 ký tự.")
            column.note = value.strip()
            changes.append(f"Đã cập nhật ghi chú {table}.{name}")
        elif action in ("ẩn", "hiện") and not value:
            column.hidden = action == "ẩn"
            changes.append(f"{action.capitalize()} {table}.{name}")
        else:
            raise ValueError("Yêu cầu chỉnh sửa chưa hợp lệ.")
    return SemanticModel.model_validate(draft.model_dump()), changes
