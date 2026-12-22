"""Hybrid Schema RAG retriever for large enterprise schemas and abbreviated columns."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from src.services.semantic_model import SemanticModel

_ABBREVIATIONS: dict[str, tuple[str, ...]] = {
    "amt": ("amount", "tiền", "số tiền", "giá trị"),
    "val": ("value", "giá trị"),
    "rev": ("revenue", "doanh thu"),
    "bk": ("booking", "đặt mua", "giao dịch"),
    "pmt": ("payment", "thanh toán", "tiền thu"),
    "prj": ("project", "dự án"),
    "rgn": ("region", "khu vực", "vùng", "miền"),
    "prov": ("province", "tỉnh", "thành phố"),
    "dist": ("district", "quận", "huyện"),
    "ward": ("ward", "phường", "xã"),
    "pt": ("property type", "loại hình", "nhà", "đất", "chung cư"),
    "ppsqm": ("price per square meter", "đơn giá", "triệu/m2"),
    "sqm": ("square meter", "diện tích", "m2"),
    "flr": ("floor", "tầng"),
    "bed": ("bedroom", "phòng ngủ"),
    "bath": ("bathroom", "phòng tắm"),
    "lgl": ("legal", "pháp lý", "sổ đỏ", "sổ hồng"),
    "qtr": ("quarter", "quý"),
    "sts": ("status", "trạng thái"),
    "cnt": ("count", "số lượng"),
    "qty": ("quantity", "số lượng"),
    "prc": ("price", "giá"),
    "dt": ("date", "ngày", "thời gian"),
    "nm": ("name", "tên"),
    "cd": ("code", "mã"),
    "avg": ("average", "trung bình", "bình quân"),
    "vnd": ("triệu", "tỷ", "đồng", "tiền"),
}


def _tokenize(text: str) -> list[str]:
    raw_tokens = re.findall(r"[a-zA-ZÀ-ỹ0-9]+", text.casefold())
    expanded: list[str] = []
    for tok in raw_tokens:
        expanded.append(tok)
        if tok in _ABBREVIATIONS:
            for alias in _ABBREVIATIONS[tok]:
                expanded.extend(alias.split())
    return expanded


def retrieve_schema_context(query: str, model: SemanticModel, top_k: int = 8) -> dict[str, Any]:
    """Retrieve the top-K relevant columns, tables, and metrics for a natural language query."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return {"tables": [], "columns": [], "metrics": []}

    docs: list[tuple[str, Any, list[str]]] = []
    for col in model.columns:
        if col.hidden:
            continue
        text = f"{col.source.table} {col.source.column} {col.label} {col.note} {col.semantic_type}"
        docs.append(("column", col, _tokenize(text)))
    for metric in model.metrics:
        text = f"{metric.id} {metric.label} {metric.unit} {metric.column.table} {metric.column.column}"
        docs.append(("metric", metric, _tokenize(text)))

    if not docs:
        return {"tables": [], "columns": [], "metrics": []}

    df: Counter[str] = Counter()
    for _, _, toks in docs:
        for t in set(toks):
            df[t] += 1

    total_docs = len(docs)
    q_set = set(q_tokens)

    scored_cols = []
    scored_metrics = []
    for kind, obj, toks in docs:
        tf = Counter(toks)
        score = 0.0
        for qt in q_set:
            if tf[qt] > 0:
                idf = math.log(1.0 + (total_docs - df[qt] + 0.5) / (df[qt] + 0.5))
                score += (1.0 + math.log(tf[qt])) * idf
        if score > 0:
            if kind == "column":
                scored_cols.append((score, obj))
            else:
                scored_metrics.append((score, obj))

    scored_cols.sort(key=lambda item: item[0], reverse=True)
    scored_metrics.sort(key=lambda item: item[0], reverse=True)

    top_cols = [c for _, c in scored_cols[:top_k]]
    top_metrics = [m for _, m in scored_metrics[: max(3, top_k // 2)]]
    tables = list(dict.fromkeys([c.source.table for c in top_cols] + [m.column.table for m in top_metrics]))

    return {
        "tables": tables,
        "columns": [c.model_dump() for c in top_cols],
        "metrics": [m.model_dump() for m in top_metrics],
    }
