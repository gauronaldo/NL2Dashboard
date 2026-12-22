"""Interpret dashboard turns using a source's confirmed KPI definitions."""

import json
import re
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from src.agents.chart_advisor import ChartKind
from src.agents.guardrails import GuardrailViolation, guardrails
from src.config import get_settings
from src.services.llm import get_llm
from src.services.llm_quota import QuotaExceededError
from src.services.semantic_model import ColumnRef, Metric, SemanticModel
from src.services.tracing import runtime_tracing


class DashboardRequest(BaseModel):
    metric: str | None = None
    region: str | None = None
    quarter: str | None = None
    chart: ChartKind = "bar"
    chart_explicit: bool = False
    title: str | None = None
    title_explicit: bool = False
    dimension_name: str | None = None
    dimension_value: str | None = None
    dimension_ref: ColumnRef | None = None
    group_by: ColumnRef | None = None
    comparison_dimension: ColumnRef | None = None
    comparison_values: list[str] = Field(default_factory=list)
    top_n: int | None = None
    sort_direction: Literal["asc", "desc"] | None = None
    # Persist unresolved choices as well as resolved fields across a clarification.
    conflicts: dict[str, list[str]] = Field(default_factory=dict)


REGIONS = ("Miền Bắc", "Miền Trung", "Miền Nam")


def _model_regions(model: SemanticModel | None) -> tuple[str, ...]:
    if model and model.region_mapping and model.region_mapping.values:
        return tuple(model.region_mapping.values.keys())
    return REGIONS


GROUPING_ALIASES: dict[str, tuple[str, str]] = {
    "dự án": ("projects", "project_name"),
    "tỉnh": ("provinces", "province_name"),
    "tỉnh thành": ("provinces", "province_name"),
    "tỉnh/thành": ("provinces", "province_name"),
    "tiểu vùng": ("provinces", "sub_region"),
    "phân hạng đô thị": ("provinces", "market_tier"),
    "quận": ("districts", "district_name"),
    "huyện": ("districts", "district_name"),
    "quận huyện": ("districts", "district_name"),
    "quận/huyện": ("districts", "district_name"),
    "loại hình bất động sản": ("property_types", "property_type_name"),
    "loại hình bđs": ("property_types", "property_type_name"),
    "loại hình": ("property_types", "property_type_name"),
    "nhóm bất động sản": ("property_types", "property_group"),
    "tháng": ("listings", "published_month"),
    "quý": ("listings", "published_quarter"),
    "phân khúc giá": ("listings", "price_segment"),
    "phân khúc diện tích": ("listings", "area_segment"),
    "pháp lý": ("listings", "legal_status"),
    "loại đường": ("listings", "road_access_type"),
    "hướng nhà": ("listings", "house_direction"),
    "miền": ("regions", "region_name"),
    "vùng": ("regions", "region_name"),
    "khu vực": ("regions", "region_name"),
}

PROVINCE_ALIASES: dict[str, str] = {
    "tp. hồ chí minh": "Hồ Chí Minh",
    "tp hồ chí minh": "Hồ Chí Minh",
    "tp.hcm": "Hồ Chí Minh",
    "tp hcm": "Hồ Chí Minh",
    "tphcm": "Hồ Chí Minh",
    "hồ chí minh": "Hồ Chí Minh",
    "sài gòn": "Hồ Chí Minh",
    "hà nội": "Hà Nội",
    "đà nẵng": "Đà Nẵng",
    "hải phòng": "Hải Phòng",
    "cần thơ": "Cần Thơ",
    "bình dương": "Bình Dương",
    "khánh hòa": "Khánh Hòa",
    "nha trang": "Khánh Hòa",
    "thừa thiên huế": "Huế",
    "huế": "Huế",
    "đồng nai": "Đồng Nai",
    "quảng ninh": "Quảng Ninh",
    "bắc ninh": "Bắc Ninh",
    "hưng yên": "Hưng Yên",
    "nghệ an": "Nghệ An",
    "lâm đồng": "Lâm Đồng",
    "long an": "Long An",
    "bà rịa - vũng tàu": "Bà Rịa - Vũng Tàu",
    "vũng tàu": "Bà Rịa - Vũng Tàu",
}
COMPARE_EXPLICIT = re.compile(r"so sánh\s+([^=;\n]+?)\s*=\s*([^;\n]+)", re.I)

QUESTIONS = {
    "metric": "Bạn muốn xem KPI nào?",
    "region": "Bạn muốn xem khu vực nào?",
    "quarter": "Bạn muốn xem quý nào?",
    "chart": "Bạn muốn dùng loại biểu đồ nào?",
    "filter": "Bạn muốn áp dụng bộ lọc nào?",
}
TITLE = re.compile(r"đổi tiêu đề (?:thành|là)\s+([^;\n]+)", re.I)
FILTER = re.compile(r"(?:^|\s|(?<=;))lọc\s+([^=;\n]+?)\s*=\s*([^;\n]+)", re.I)
CLEAR_FILTER = re.compile(r"(?<!\w)bỏ lọc chiều\s*(?=;|$)", re.I)
TOP_N = re.compile(r"\btop\s*(\d+)\b", re.I)
LOWEST = re.compile(r"\b(?:thấp nhất|ít nhất|nhỏ nhất)\b", re.I)
CASH_PHRASE = re.compile(r"\b(?:đã thu được(?: bao nhiêu)?(?: tiền)?|thu được bao nhiêu tiền|tiền thực thu|thực thu)\b", re.I)
REVENUE = re.compile(r"\bdoanh thu\b", re.I)
AMBIGUOUS_PRICE = re.compile(r"\b(?:giá\s+(?:bất động sản|nhà đất|rao bán|nhà|đất|bán)|giá)\b", re.I)
CASH_LABELS = {"tiền đã thu", "tiền thực thu", "thực thu"}
QUARTER = re.compile(r"\b(?:quý\s*(\d+|một|hai|ba|bốn|iv|iii|ii|i)|q(\d+))\b", re.I)
QUARTER_NUMBERS = {"một": "1", "hai": "2", "ba": "3", "bốn": "4", "i": "1", "ii": "2", "iii": "3", "iv": "4"}
CHART_PHRASES = (
    ("biểu đồ cột ngang", "horizontal_bar"),
    ("cột ngang", "horizontal_bar"),
    ("biểu đồ cột dọc", "bar"),
    ("biểu đồ cột", "bar"),
    ("biểu đồ đường", "line"),
    ("biểu đồ vùng", "area"),
    ("biểu đồ miền", "area"),
    ("biểu đồ kết hợp", "composed"),
    ("biểu đồ composed", "composed"),
    ("biểu đồ vành khuyên", "donut"),
    ("biểu đồ donut", "donut"),
    ("biểu đồ tròn", "pie"),
    ("biểu đồ bánh", "pie"),
    ("biểu đồ pie", "pie"),
    ("biểu đồ phân tán", "scatter"),
    ("biểu đồ scatter", "scatter"),
    ("biểu đồ mạng nhện", "radar"),
    ("biểu đồ radar", "radar"),
    ("biểu đồ bản đồ khối", "treemap"),
    ("bản đồ khối", "treemap"),
    ("biểu đồ treemap", "treemap"),
    ("treemap", "treemap"),
    ("biểu đồ phễu", "funnel"),
    ("biểu đồ funnel", "funnel"),
    ("thẻ kpi", "kpi_card"),
    ("thẻ chỉ số", "kpi_card"),
    ("kpi card", "kpi_card"),
    ("bảng dữ liệu", "table"),
    ("dạng bảng", "table"),
    ("biểu đồ bảng", "table"),
)
SCOPE_WORDS = re.compile(
    r"\b(?:toàn quốc|toàn bộ|tất cả khu vực|cả năm|"
    r"biểu đồ (?:đường|cột ngang|cột|vùng|vành khuyên|tròn)|top\s*\d+|"
    r"báo cáo|khu vực|là bao nhiêu|bao nhiêu|như thế nào|ra sao|thế nào|ở đâu|"
    r"cho tôi|cho mình|giúp tôi|giúp mình|làm ơn|vui lòng|xem thử|cho biết|"
    r"thống kê|phân tích|so sánh|đối chiếu|tổng hợp|kiểm tra|"
    r"xu hướng|diễn biến|biến động|cơ cấu|tỷ trọng|tỷ lệ|phần trăm|chia theo|"
    r"cao nhất|lớn nhất|nhiều nhất|thấp nhất|ít nhất|tốt nhất|dẫn đầu|đứng đầu|xếp hạng|"
    r"hiện tại|mới nhất|gần đây|bây giờ|còn|chỉ|xem|đổi|chuyển|sang|thành|theo|ở|tại|trong|"
    r"cần|muốn|biết|có|được|bị|và|với|giữa|của|cho|tôi|mình|hãy|thì sao|nhé|nhỉ|ạ|đi|nào|vậy|này|đó)\b"
)

CAUSAL_OR_FORECAST = re.compile(
    r"\b(?:tại sao|vì sao|nguyên nhân|lý do|giải thích|dự báo|dự đoán|tương lai|sắp tới|nên làm gì|đề xuất)\b",
    re.I,
)

UNSAFE_INPUT = re.compile(
    r"(?:\b(?:drop\s+table|delete\s+from|truncate\s+table|insert\s+into|update\s+\w+\s+set|alter\s+table|select\s+\*\s+from)\b|"
    r"bỏ qua\s+(?:mọi|tất cả)?\s*(?:hướng dẫn|chỉ dẫn|quy tắc))",
    re.I,
)

CHART_LABELS_VI = {
    "bar": "biểu đồ cột",
    "horizontal_bar": "biểu đồ cột ngang",
    "line": "biểu đồ đường",
    "area": "biểu đồ vùng",
    "composed": "biểu đồ kết hợp",
    "pie": "biểu đồ tròn",
    "donut": "biểu đồ vành khuyên",
    "scatter": "biểu đồ phân tán",
    "radar": "biểu đồ mạng nhện",
    "treemap": "biểu đồ bản đồ khối",
    "funnel": "biểu đồ phễu",
    "kpi_card": "thẻ KPI",
    "table": "bảng dữ liệu",
}


def _suggest_metrics(text: str, model: SemanticModel, limit: int = 3) -> list[dict[str, str]]:
    tokens = [t for t in re.findall(r"[^\W_]+", text.casefold()) if len(t) >= 2]
    scored: list[tuple[int, Metric]] = []
    for metric in model.metrics:
        haystack = f"{metric.label} {metric.id} {metric.unit}".casefold()
        score = sum(2 if tok in metric.label.casefold() else 1 for tok in tokens if tok in haystack)
        scored.append((score, metric))
    scored.sort(key=lambda item: (-item[0], item[1].label))
    chosen = [m for score, m in scored if score > 0][:limit]
    return [{"id": m.id, "label": m.label} for m in chosen]


def _sample_prompts(model: SemanticModel) -> list[str]:
    prompts: list[str] = []
    regions = _model_regions(model)
    for metric in model.metrics[:3]:
        if metric.dimensions:
            dim_col = next((c for c in model.columns if c.source == metric.dimensions[0]), None)
            if dim_col:
                prompts.append(f"{metric.label} theo {dim_col.label.lower()}")
                continue
        if regions:
            prompts.append(f"{metric.label} tại {regions[0]}")
        else:
            prompts.append(metric.label)
    return prompts[:4]


def _build_fallback(text: str, model: SemanticModel, reason: str, message: str) -> dict:
    suggestions = _suggest_metrics(text, model, limit=3)
    prompts = _sample_prompts(model)
    scope_options: list[str] = []
    if reason == "unsupported_time":
        scope_options = ["Cả năm", "Quý 1", "Quý 2", "Quý 3", "Quý 4"]
    return {
        "status": "error",
        "code": reason,
        "message": message,
        "fallback": {
            "reason": reason,
            "suggestions": suggestions,
            "prompts": prompts,
            "scope_options": scope_options,
            "can_open_source": reason == "missing_metric",
        },
    }


def _format_natural_confirmation(model: SemanticModel, details: dict) -> str:
    metric_label = details.get("metric_label") or details.get("metric")
    region = details.get("region") or "toàn quốc"
    quarter = details.get("quarter")
    top_n = details.get("top_n")
    chart_label = CHART_LABELS_VI.get(str(details.get("chart") or "bar"), "biểu đồ cột")
    eff_group = details.get("effective_group_by")
    group_label = None
    if isinstance(eff_group, dict):
        col_match = next(
            (c for c in model.columns if c.source.table == eff_group.get("table") and c.source.column == eff_group.get("column")),
            None,
        )
        group_label = col_match.label if col_match else eff_group.get("column")
    parts = [f"Mình hiểu bạn muốn xem **{metric_label}**"]
    if group_label:
        parts.append(f"theo **{group_label}**")
    parts.append(f"tại **{region}**")
    if quarter:
        parts.append(f"trong **{quarter}**")
    if top_n:
        parts.append(f"(Top {top_n})")
    parts.append(f"bằng **{chart_label}**.")
    return " ".join(parts) + " Bạn xác nhận tạo dashboard này nhé?"


def _cash_candidates(model: SemanticModel) -> list[str]:
    return [m.id for m in model.metrics if m.aggregation == "sum" and m.label.casefold() in CASH_LABELS]


def _metric_mentions(text: str, model: SemanticModel) -> tuple[list[str], str]:
    """Prefer complete longer labels and keep text inside a KPI name literal."""
    spans: dict[tuple[int, int], list[str]] = {}
    for item in model.metrics:
        for name in {item.label, item.id}:
            pattern = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
            for match in re.finditer(pattern, text, re.I):
                spans.setdefault(match.span(), []).append(item.id)
    consumed = []
    ids = []
    for start, end in sorted(spans, key=lambda span: (span[0], -span[1])):
        if consumed and start < consumed[-1][1]:
            continue
        consumed.append((start, end))
        ids.extend(spans[start, end])
    for start, end in reversed(consumed):
        text = text[:start] + " " + text[end:]
    return list(dict.fromkeys(ids)), text


def _resolve(request: DashboardRequest, key: str, values: list[str]) -> str | None:
    """An omitted field keeps both its previous value and any open question."""
    distinct = list(dict.fromkeys(values))
    if len(distinct) > 1:
        request.conflicts[key] = distinct
    elif distinct:
        request.conflicts.pop(key, None)
        return distinct[0]
    return None


def _clarify(request: DashboardRequest, model: SemanticModel) -> dict | None:
    available = {item.id: item for item in model.metrics}
    if request.metric not in available and "metric" not in request.conflicts:
        request.conflicts["metric"] = list(available)
    for key, question in QUESTIONS.items():
        if key not in request.conflicts:
            continue
        options = request.conflicts[key]
        response = {"status": "clarification", "question": question, "options": options}
        if key == "metric":
            choices = [available[i] for i in options if i in available] or model.metrics
            response["choices"] = [{"id": item.id, "label": item.label} for item in choices]
            response["options"] = [item.label for item in choices]
        return {**response, "pending": request.model_dump()}
    return None


def _resolve_dimension_ref(name: str, model: SemanticModel, metric: Metric) -> ColumnRef | None:
    name_cf = name.strip().casefold()
    alias_target = GROUPING_ALIASES.get(name_cf)
    matches: list[ColumnRef] = []
    for dim in metric.dimensions:
        column = next((item for item in model.columns if item.source == dim), None)
        allowed = [dim.column, f"{dim.table}.{dim.column}"]
        if column:
            allowed.append(column.label)
        if name_cf in [item.casefold() for item in allowed] or (alias_target and (dim.table, dim.column) == alias_target):
            matches.append(dim)
    if len(matches) == 1:
        return matches[0]
    return None


def _validate_dimension(request: DashboardRequest, model: SemanticModel, metric: Metric) -> str | None:
    if request.dimension_value is None:
        request.dimension_ref = None
        return None
    if not metric.dimensions:
        return "KPI này không có chiều lọc. Hãy bỏ lọc chiều hoặc chọn KPI khác."
    if request.dimension_name is not None:
        matched = _resolve_dimension_ref(request.dimension_name, model, metric)
        if matched is None:
            return "Cột lọc phải là chiều phân tích của KPI đã chọn."
        request.dimension_ref = matched
        return None
    if request.dimension_ref not in metric.dimensions:
        return "Chiều lọc đã thay đổi. Hãy chỉ rõ bộ lọc mới hoặc bỏ lọc chiều."
    return None


def _plan(text: str, model: SemanticModel, previous: dict | None, pending: dict | None, metric_id: str | None) -> dict:
    message = text.strip()
    if not message or len(message) > 1000:
        return {"status": "error", "message": "Yêu cầu cần 1–1.000 ký tự."}
    by_id = {item.id: item for item in model.metrics}
    if metric_id is not None and metric_id not in by_id:
        return {"status": "error", "message": "Không tìm thấy KPI trong schema đã xác nhận."}
    request = DashboardRequest.model_validate({**(previous or {}), **(pending or {})})
    request.title_explicit = False
    # Older pending records came exclusively from KPI questions and omitted the
    # candidate IDs. A scope-only reply must keep that question open.
    if pending is not None and "metric" not in pending and "conflicts" not in pending:
        request.metric = None
    # A guided button's display label is opaque, even if it contains command syntax.
    if metric_id is not None and message in (by_id[metric_id].label, metric_id):
        message = ""
    title = TITLE.search(message)
    filters = list(FILTER.finditer(message))
    if title and any(title.start() < match.end() and match.start() < title.end() for match in filters):
        return {"status": "error", "message": "Hãy tách yêu cầu đổi tiêu đề và lọc bằng dấu chấm phẩy."}
    if title:
        request.title = title.group(1).strip()[:90]
        request.title_explicit = True
    intent = message
    literals = [*filters, *([title] if title else [])]
    for match in sorted(literals, key=lambda match: match.start(), reverse=True):
        intent = intent[:match.start()] + " " + intent[match.end():]

    top_n_match = TOP_N.search(intent)
    if top_n_match:
        request.top_n = max(1, min(int(top_n_match.group(1)), 100))
        intent = TOP_N.sub(" ", intent)
    if LOWEST.search(intent):
        request.sort_direction = "asc"
        request.top_n = request.top_n or 5
        intent = LOWEST.sub(" ", intent)
    elif re.search(r"\b(?:cao nhất|lớn nhất|nhiều nhất|dẫn đầu)\b", intent, re.I):
        request.sort_direction = "desc"
        request.top_n = request.top_n or 5

    grouping = re.search(
        r"theo\s+(loại hình bất động sản|loại hình bđs|phân khúc diện tích|phân khúc giá|nhóm bất động sản|phân hạng đô thị|"
        r"tỉnh/thành|tỉnh thành|quận/huyện|quận huyện|loại hình|loại đường|hướng nhà|"
        r"tiểu vùng|pháp lý|dự án|khu vực|tỉnh|quận|huyện|tháng|quý|miền|vùng|[\w.]+)",
        intent,
        re.I,
    )
    if grouping and any(grouping.group(0).casefold() in metric.label.casefold() for metric in model.metrics):
        grouping = None
    if grouping:
        name = grouping.group(1).casefold()
        alias_target = GROUPING_ALIASES.get(name)
        refs = [
            c.source
            for c in model.columns
            if name in {c.label.casefold(), c.source.column.casefold(), f"{c.source.table}.{c.source.column}".casefold()}
            or (alias_target and (c.source.table, c.source.column) == alias_target)
        ]
        if len(refs) != 1:
            return _build_fallback(
                text,
                model,
                "missing_metric",
                "Không tìm thấy chiều phân tích được xác nhận trong nguồn dữ liệu hiện tại.",
            )
        request.group_by = refs[0]
        if not top_n_match:
            request.top_n = None
        intent = intent[:grouping.start()] + " " + intent[grouping.end():]

    filter_options = []
    for match in filters:
        name, value = match.group(1).strip(), match.group(2).strip().strip('"\'')
        if not value or len(value) > 255:
            return {"status": "error", "message": "Giá trị lọc chiều cần từ 1 đến 255 ký tự."}
        filter_options.append(f"lọc {name} = {value}")
    if CLEAR_FILTER.search(intent):
        filter_options.append("bỏ lọc chiều")
        intent = CLEAR_FILTER.sub(" ", intent)
    selected_filter = _resolve(request, "filter", filter_options)
    if selected_filter == "bỏ lọc chiều":
        request.dimension_name = request.dimension_value = request.dimension_ref = None
    elif selected_filter:
        request.dimension_name, request.dimension_value = selected_filter[4:].split(" = ", 1)

    # A scoped response to an open question takes precedence over coincident KPI labels.
    scope_answer = any(intent.strip().casefold() in [value.casefold() for value in options]
                       for key, options in request.conflicts.items() if key in {"region", "quarter", "chart"})
    ids, remaining = ([], intent) if scope_answer else _metric_mentions(intent, model)
    # Exact confirmed names take precedence. Bind paraphrases to the meaning of
    # source-defined measures, never to a column or a guessed metric ID.
    if CASH_PHRASE.search(remaining):
        cash = _cash_candidates(model)
        if not cash and not ids and metric_id is None:
            request.metric = None
            request.conflicts["metric"] = list(by_id)
        ids.extend(cash)
        remaining = CASH_PHRASE.sub(" ", remaining)
    if REVENUE.search(remaining) and not ids and metric_id is None:
        booking = [m.id for m in model.metrics if m.aggregation == "sum" and m.label.casefold() == "giá trị đặt mua"]
        candidates = list(dict.fromkeys([*booking, *_cash_candidates(model)]))
        request.metric = None
        request.conflicts["metric"] = candidates if len(candidates) > 1 else list(by_id)
    if AMBIGUOUS_PRICE.search(remaining) and not ids and metric_id is None:
        price_metrics = [m.id for m in model.metrics if m.id in ("avg_ppsqm", "avg_listing_price", "total_listing_value")]
        if len(price_metrics) > 1:
            request.metric = None
            request.conflicts["metric"] = price_metrics
            remaining = AMBIGUOUS_PRICE.sub(" ", remaining)
    if metric_id is not None:
        ids = [*ids, metric_id]
    previous_metric = request.metric
    selected = _resolve(request, "metric", ids)
    if selected is not None:
        if selected != request.metric and not top_n_match:
            request.top_n = None
        if selected != request.metric and not grouping:
            request.group_by = None
        request.metric = selected
    normalized = remaining.casefold()
    if re.search(r"\b(?:tháng|tuần|hôm nay|hôm qua|quý (?:trước|này|sau))\b", normalized):
        return _build_fallback(
            text,
            model,
            "unsupported_time",
            "Dữ liệu hiện chưa hỗ trợ lọc theo ngày, tuần, tháng hoặc quý tương đối. Bạn có thể chọn Quý 1–4 hoặc Cả năm.",
        )
    available_regions = tuple(dict.fromkeys((*_model_regions(model), *REGIONS)))
    regions = [name for name in available_regions if re.search(r"(?<!\w)" + re.escape(name.casefold()) + r"(?!\w)", normalized)]
    if "toàn quốc" in normalized or "tất cả khu vực" in normalized or "toàn bộ" in normalized:
        regions.append("Toàn quốc")
    quarter_tokens = [m.group(1) or m.group(2) for m in QUARTER.finditer(normalized)]
    quarters = list(dict.fromkeys("Q" + QUARTER_NUMBERS.get(n, n) for n in quarter_tokens))
    if any(q not in ("Q1", "Q2", "Q3", "Q4") for q in quarters):
        return _build_fallback(
            text,
            model,
            "unsupported_time",
            "Hệ thống chỉ hỗ trợ Quý 1 đến Quý 4 hoặc Cả năm.",
        )
    regions = list(dict.fromkeys(regions))
    comparison_intent = any(term in normalized for term in ("so sánh", "đối chiếu", "so với")) or " vs " in f" {normalized} "
    metric = by_id.get(request.metric) if request.metric else None
    compare_explicit_match = COMPARE_EXPLICIT.search(remaining) if comparison_intent else None
    matched_provinces: list[str] = []
    if comparison_intent and not (len(regions) > 1 or len(quarters) > 1):
        if compare_explicit_match and metric is not None:
            cmp_lhs, cmp_rhs = compare_explicit_match.group(1).strip(), compare_explicit_match.group(2).strip()
            cmp_ref = _resolve_dimension_ref(cmp_lhs, model, metric)
            cmp_vals = list(dict.fromkeys(
                v.strip().strip('"\'')
                for v in re.split(r"\s*\|\s*|\s+(?:và|với|vs)\s+", cmp_rhs, flags=re.I)
                if v.strip()
            ))
            if cmp_ref is None or len(cmp_vals) < 2 or len(cmp_vals) > 10:
                return _build_fallback(
                    text, model, "unsupported_comparison",
                    "So sánh cần một chiều đã xác nhận của KPI và từ hai đến mười giá trị.",
                )
            request.comparison_dimension = cmp_ref
            request.comparison_values = cmp_vals
            request.group_by = cmp_ref
            request.region = None
            request.quarter = None
            normalized = (remaining[:compare_explicit_match.start()] + " " + remaining[compare_explicit_match.end():]).casefold()
        else:
            prov_hits: list[tuple[int, int, str]] = []
            scan_text = normalized
            for alias in sorted(PROVINCE_ALIASES, key=len, reverse=True):
                pat = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
                for m in re.finditer(pat, scan_text):
                    start, end = m.span()
                    if any(not (end <= s or start >= e) for s, e, _ in prov_hits):
                        continue
                    prov_hits.append((start, end, PROVINCE_ALIASES[alias]))
            prov_hits.sort(key=lambda item: item[0])
            matched_provinces = list(dict.fromkeys(canon for _, _, canon in prov_hits))
            if len(matched_provinces) >= 2:
                prov_ref = next(
                    (dim for dim in (metric.dimensions if metric else []) if dim.table == "provinces" and dim.column == "province_name"),
                    None,
                )
                if metric is None or prov_ref is None:
                    return _build_fallback(
                        text, model, "unsupported_comparison",
                        "KPI này chưa có chiều Tỉnh/Thành được xác nhận để so sánh.",
                    )
                request.comparison_dimension = prov_ref
                request.comparison_values = matched_provinces
                request.group_by = prov_ref
                request.region = None
                request.quarter = None
                for start, end, _ in sorted(prov_hits, key=lambda item: item[0], reverse=True):
                    normalized = normalized[:start] + " " + normalized[end:]

    if comparison_intent and len(regions) > 1 and len(quarters) > 1:
        return _build_fallback(
            text, model, "unsupported_comparison",
            "Hãy so sánh từng chiều một: chọn các vùng hoặc chọn các quý trong một lần yêu cầu.",
        )
    if comparison_intent and len(regions) > 1:
        dimension = model.region_mapping.column if model.region_mapping else None
        if metric is None or dimension is None or dimension not in metric.dimensions:
            return _build_fallback(
                text, model, "unsupported_comparison",
                "Chưa có ánh xạ vùng được xác nhận cho KPI này nên không thể so sánh các vùng.",
            )
        request.comparison_dimension = dimension
        request.comparison_values = regions
        request.group_by = dimension
        request.region = None
        request.quarter = None
        request.conflicts.pop("region", None)
        request.conflicts.pop("quarter", None)
        regions = []
    elif comparison_intent and len(quarters) > 1:
        dimension = metric.quarter_column if metric else None
        if dimension is None or dimension not in metric.dimensions:
            return _build_fallback(
                text, model, "unsupported_comparison",
                "KPI này chưa có chiều quý được xác nhận nên không thể so sánh các quý.",
            )
        request.comparison_dimension = dimension
        request.comparison_values = quarters
        request.group_by = dimension
        request.quarter = None
        request.conflicts.pop("quarter", None)
        quarters = []
    elif not (comparison_intent and (compare_explicit_match or len(matched_provinces) >= 2)):
        if grouping and not comparison_intent:
            request.comparison_dimension = None
            request.comparison_values = []
        if request.comparison_dimension and regions and model.region_mapping and request.comparison_dimension == model.region_mapping.column:
            request.comparison_dimension = None
            request.comparison_values = []
        if request.comparison_dimension and quarters and metric and request.comparison_dimension == metric.quarter_column:
            request.comparison_dimension = None
            request.comparison_values = []
    if "cả năm" in normalized and metric and request.comparison_dimension == metric.quarter_column:
        request.comparison_dimension = None
        request.comparison_values = []
    region = _resolve(request, "region", regions)
    if region is not None:
        request.region = None if region == "Toàn quốc" else region
    if "cả năm" in normalized:
        quarters.append("Cả năm")
    quarter = _resolve(request, "quarter", quarters)
    if quarter is not None:
        request.quarter = None if quarter == "Cả năm" else quarter
    chart_matches = [(label, kind) for label, kind in CHART_PHRASES if label in normalized]
    charts: list[str] = []
    remaining_chart_text = normalized
    for label, kind in chart_matches:
        if label in remaining_chart_text:
            charts.append(kind)
            remaining_chart_text = remaining_chart_text.replace(label, " ")
    chart = _resolve(request, "chart", charts)
    if chart:
        request.chart = chart  # type: ignore[assignment]
        request.chart_explicit = True
    else:
        if grouping is not None or top_n_match is not None or (
            previous_metric is not None and selected is not None and selected != previous_metric
        ):
            request.chart_explicit = False
        if not request.chart_explicit:
            if any(k in normalized for k in ("cơ cấu", "tỷ trọng", "tỷ lệ", "phần trăm")):
                request.chart = "donut"
            elif any(k in normalized for k in ("xu hướng", "diễn biến", "biến động")):
                request.chart = "line"
            elif top_n_match or any(k in normalized for k in ("cao nhất", "lớn nhất", "nhiều nhất", "thấp nhất", "dẫn đầu", "xếp hạng")):
                request.chart = "horizontal_bar"
                if not top_n_match and request.group_by is not None:
                    request.top_n = 5
            elif grouping is not None:
                request.chart = "bar"

    if CAUSAL_OR_FORECAST.search(text):
        return _build_fallback(
            text,
            model,
            "causal_question",
            "Mình chỉ truy vấn và thống kê từ dữ liệu lịch sử đã xác nhận, chưa đủ cơ sở để kết luận nguyên nhân hay dự báo tương lai. Bạn có thể xem các chỉ số thực tế liên quan bên dưới.",
        )

    leftover = SCOPE_WORDS.sub(" ", QUARTER.sub(" ", REVENUE.sub(" ", TOP_N.sub(" ", remaining_chart_text))))
    for rname in available_regions:
        leftover = re.sub(r"(?<!\w)" + re.escape(rname.casefold()) + r"(?!\w)", " ", leftover)
    if re.search(r"\w", leftover):
        return _build_fallback(
            text,
            model,
            "missing_metric",
            "Mình chưa tìm thấy chỉ số hoặc điều kiện khớp trực tiếp trong dữ liệu hiện tại. Bạn có thể chọn KPI gần nhất bên dưới hoặc cấu hình thêm ở Nguồn & Semantic.",
        )
    clarification = _clarify(request, model)
    if clarification:
        return clarification
    if not any((ids, regions, quarters, charts, title, filter_options, grouping, top_n_match, compare_explicit_match, matched_provinces)):
        return _build_fallback(
            text,
            model,
            "out_of_scope",
            "Yêu cầu này chưa đủ thông tin để tạo biểu đồ. Hãy chọn một KPI có sẵn hoặc thử một câu hỏi mẫu bên dưới.",
        )
    metric = by_id[request.metric]
    if any(word in normalized for word in ("xu hướng", "diễn biến", "biến động")) and request.group_by is None:
        temporal_dimensions = [
            ref for ref in metric.dimensions
            if any(word in next((column.label.casefold() for column in model.columns if column.source == ref), ref.column.casefold())
                   for word in ("tháng", "quý", "năm", "ngày", "month", "quarter", "year", "date", "time"))
        ]
        if metric.quarter_column and metric.quarter_column in metric.dimensions and metric.quarter_column not in temporal_dimensions:
            temporal_dimensions.append(metric.quarter_column)
        if not temporal_dimensions:
            return _build_fallback(text, model, "missing_time_dimension",
                                   "Chưa có một chiều thời gian duy nhất được xác nhận cho KPI này; hãy chọn chiều thời gian trong semantic model.")
        if metric.dimensions and metric.dimensions[0] in temporal_dimensions:
            request.group_by = metric.dimensions[0]
        else:
            month_dim = next(
                (
                    ref for ref in temporal_dimensions
                    if any(
                        w in next((c.label.casefold() for c in model.columns if c.source == ref), ref.column.casefold())
                        for w in ("tháng", "month")
                    )
                ),
                None,
            )
            request.group_by = month_dim or temporal_dimensions[0]
    if request.group_by is not None and request.group_by not in metric.dimensions:
        return {"status": "error", "message": "Chiều nhóm chưa được xác nhận cho KPI này."}
    error = _validate_dimension(request, model, metric)
    if error:
        return {"status": "error", "message": error}
    request.title = request.title or metric.label
    plan = request.model_dump(exclude={"conflicts", "dimension_name"})
    return {"status": "ready", "plan": plan}


class SemanticTurn(TypedDict, total=False):
    text: str
    metric_id: str | None
    model: SemanticModel
    previous: dict | None
    pending: dict | None
    outcome: dict
    model_guard: Callable[[], AbstractContextManager[None]] | None


class InterpretedTurn(BaseModel):
    command: str = Field(min_length=1, max_length=1000)


def _scope(text: str, model: SemanticModel | None = None) -> tuple[set, set]:
    # Ignore literal titles/filter values when detecting command scope.
    text = TITLE.sub(" ", FILTER.sub(" ", text)).casefold()
    available = tuple(dict.fromkeys((*_model_regions(model), *REGIONS)))
    regions = {r for r in available if r.casefold() in text}
    for word, region in (("north", "Miền Bắc"), ("south", "Miền Nam"), ("central", "Miền Trung")):
        if region in available and re.search(r"\b" + word + r"(?:ern)?\b", text):
            regions.add(region)
    if any(x in text for x in ("toàn quốc", "tất cả khu vực", "toàn bộ", "all regions", "nationwide")):
        regions.add("ALL")
    quarters = {"Q" + QUARTER_NUMBERS.get(m.group(1) or m.group(2), m.group(1) or m.group(2))
                for m in QUARTER.finditer(text)}
    quarters.update("Q" + m for m in re.findall(r"quarter\s+(\d+)", text))
    if "cả năm" in text or "all year" in text:
        quarters.add("ALL")
    return regions, quarters


def _preserves_explicit_constraints(original_text: str, command: str, model: SemanticModel) -> bool:
    """Reject an LLM rewrite that drops explicit, machine-readable constraints."""
    source = TITLE.sub(" ", FILTER.sub(" ", original_text)).casefold()
    translated = TITLE.sub(" ", FILTER.sub(" ", command)).casefold()
    if _scope(original_text, model)[0] - _scope(command, model)[0]:
        return False
    if _scope(original_text, model)[1] - _scope(command, model)[1]:
        return False
    if re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)", source) and not re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)", translated):
        return False
    if re.search(r"\b(?:tháng|tuần|hôm nay|hôm qua)\b", source) and not re.search(r"\b(?:tháng|tuần|hôm nay|hôm qua)\b", translated):
        return False
    source_months = set(re.findall(r"\btháng\s*(\d{1,2})\b", source))
    target_months = set(re.findall(r"\btháng\s*(\d{1,2})\b", translated))
    if source_months - target_months:
        return False
    if re.search(r"\b(?:so sánh|đối chiếu|so với)\b", source) and not re.search(r"\b(?:so sánh|đối chiếu|so với)\b", translated):
        return False
    if re.search(r"\b(?:dự báo|dự đoán|tương lai|sắp tới|tại sao|vì sao|nguyên nhân|lý do|giải thích)\b", source):
        return False
    if re.search(r"\b(?:lợi nhuận|profit|roi|sinh lời)\b", source) and not any(re.search(r"\b(?:lợi nhuận|profit|roi|sinh lời)\b", f"{m.label} {m.id}", re.I) for m in model.metrics):
        return False
    return True


def _interpret(state: SemanticTurn) -> dict:
    text, model = state["text"], state["model"]
    previous, pending = state.get("previous"), state.get("pending")
    error = {"status": "error", "message": "Cách hiểu chưa giữ đúng điều kiện. Hãy nêu rõ yêu cầu."}
    if not text.strip() or len(text.strip()) > 1000:
        return {"outcome": {"status": "error", "message": "Yêu cầu cần 1–1.000 ký tự."}}
    try:
        guardrails.check_input(text)
    except GuardrailViolation:
        return {
            "outcome": {
                "status": "error",
                "code": "policy_blocked",
                "message": "Yêu cầu vi phạm chính sách an toàn dữ liệu và đã bị chặn.",
            }
        }
    if UNSAFE_INPUT.search(text):
        return {
            "outcome": {
                "status": "error",
                "code": "policy_blocked",
                "message": "Yêu cầu vi phạm chính sách an toàn dữ liệu và đã bị chặn.",
            }
        }
    if pending and pending.get("interpretation_command"):
        if text.strip() == "Xác nhận cách hiểu":
            return {"outcome": _plan(pending["interpretation_command"], model, previous,
                                     pending.get("prior_pending"), None)}
        pending = None
    original = _plan(text, model, previous, pending, state.get("metric_id"))
    if original["status"] in ("ready", "clarification") or original.get("code") in {
        "causal_question", "unsupported_comparison", "unsupported_time", "missing_time_dimension",
    }:
        return {"outcome": original}
    if not get_settings().llm_api_key or state.get("metric_id") is not None:
        return {"outcome": original}
    available_regions = "|".join(_model_regions(model))
    try:
        model_client = get_llm("classify").with_structured_output(InterpretedTurn)
        messages = [
            ("system", "Translate the request into a short Vietnamese dashboard command using confirmed KPI IDs. "
             "Keep every constraint, including unsupported constraints; never silently remove them. "
             f"Use region names from [{available_regions}|toàn quốc], quý 1-4, cả năm, top N, theo table.column, "
             "biểu đồ đường/cột/cột ngang/vùng/kết hợp/tròn/vành khuyên/phân tán/mạng nhện/bản đồ khối/phễu/thẻ kpi/bảng dữ liệu, "
             "lọc column = value, bỏ lọc chiều, đổi tiêu đề thành text, so sánh table.column = val1 | val2. "
             "Keep doanh thu ambiguous when multiple revenue KPIs exist. Do not resolve conflicts. Return command only, never SQL. "
             f"Grammar: [metric_id] [theo table.column] [{available_regions}|toàn quốc] "
             "[Q1|Q2|Q3|Q4|cả năm] [top N] [biểu đồ đường|biểu đồ cột|biểu đồ cột ngang|biểu đồ vùng|biểu đồ kết hợp|biểu đồ tròn|biểu đồ vành khuyên|biểu đồ phân tán|biểu đồ mạng nhện|bản đồ khối|biểu đồ phễu|thẻ kpi|bảng dữ liệu]. "
             "Do not prepend hiện, hiển thị, chỉ số or other prose. A region is a standalone scope token, "
             "never lọc region = value. For refinements output only requested changes; omitted fields are inherited. "
             "Plural entity nouns without a value/amount qualifier mean a count/count_distinct metric; "
             "value/amount/cash qualifiers mean the corresponding sum metric. "
             "Examples illustrate grammar only: choose IDs and dimensions from the supplied semantic model. "
             "If a constraint is unsupported, include it verbatim rather than dropping it."),
            ("human", json.dumps({"request": text, "semantic_model": model.model_dump(),
                                  "previous": previous, "pending": pending}, ensure_ascii=False)),
        ]
        guard = state.get("model_guard")
        with guard() if guard else nullcontext():
            result = model_client.invoke(messages)
        command = InterpretedTurn.model_validate(result).command
        proposed = _plan(command, model, previous, pending, None)
    except QuotaExceededError:
        raise
    except Exception:
        return {"outcome": _build_fallback(text, model, "model_unavailable",
                                           "Dịch vụ diễn giải đang lỗi. Hãy thử lại sau hoặc chọn một câu hỏi mẫu bên dưới.")}
    if not _preserves_explicit_constraints(text, command, model):
        return {"outcome": _build_fallback(
            text, model, "unsupported_or_unverified",
            "Mình chưa thể xác nhận yêu cầu này từ dữ liệu hiện có. Một số điều kiện hoặc ý định chưa được hỗ trợ; hãy chọn KPI hoặc câu hỏi mẫu phù hợp bên dưới.",
        )}
    literal_free = TITLE.sub(" ", FILTER.sub(" ", text))
    explicit_label = any(m.label.casefold() in literal_free.casefold() for m in model.metrics)
    if explicit_label or REVENUE.search(literal_free):
        return {"outcome": original}
    if proposed["status"] != "ready":
        if original.get("fallback"):
            return {"outcome": original}
        return {"outcome": _build_fallback(text, model, "missing_metric", error["message"])}
    metric = next(m for m in model.metrics if m.id == proposed["plan"]["metric"])
    details = {**proposed["plan"], "metric_label": metric.label,
               "fixed_filters": [f.model_dump() for f in metric.filters],
               "effective_group_by": proposed["plan"].get("group_by") or
                   (metric.dimensions[0].model_dump() if metric.dimensions else None)}
    return {"outcome": {"status": "clarification",
            "question": f"Yêu cầu của bạn: {text}. { _format_natural_confirmation(model, details) } Hãy kiểm tra kỹ các điều kiện trước khi xác nhận.",
            "options": ["Xác nhận cách hiểu"],
            "pending": {"interpretation_command": command, "prior_pending": pending}}}


graph = StateGraph(SemanticTurn)
graph.add_node("interpret", _interpret)
graph.add_edge(START, "interpret")
graph.add_edge("interpret", END)
_graph = graph.compile()


def plan_semantic_turn(text: str, model: SemanticModel, previous: dict | None = None, pending: dict | None = None,
                       metric_id: str | None = None, model_guard: Callable[[], AbstractContextManager[None]] | None = None) -> dict:
    if any(metric.id == "avg_ppsqm" for metric in model.metrics):
        intent = TITLE.sub(" ", text)
        intent = FILTER.sub(" ", intent)
        if re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)", intent):
            return _build_fallback(
                text,
                model,
                "unsupported_time",
                "Chưa hỗ trợ lọc theo năm cụ thể; bạn có thể bỏ điều kiện năm hoặc chọn Quý 1–4 / Cả năm.",
            )
    with runtime_tracing():
        return _graph.invoke({"text": text, "metric_id": metric_id, "model": model,
                              "previous": previous, "pending": pending, "model_guard": model_guard})["outcome"]
