"""Deterministic statistical variance, anomaly detection, and fact-checked insight builder."""

from __future__ import annotations

import math
import re
from typing import Any


def format_vi_number(value: float, signed: bool = False, decimals: int = 2) -> str:
    """Format numbers using Vietnamese locale separators (dot thousands, comma decimals)."""
    num = float(value)
    if abs(num) < 1e-9:
        num = 0.0
    precision = 4 if (0 < abs(num) < 0.01) else decimals
    rounded = round(num, precision)
    sign = "+" if signed and rounded > 0 else "-" if rounded < 0 else ""
    abs_val = abs(rounded)
    if precision == 0:
        formatted = f"{int(round(abs_val)):,}"
    else:
        formatted = f"{abs_val:,.{precision}f}"
        if "." in formatted:
            formatted = formatted.rstrip("0").rstrip(".")
    # Swap US (, thousands / . decimal) -> Vietnamese (. thousands / , decimal)
    formatted = formatted.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return f"{sign}{formatted}"


def analyze_series(
    series: list[dict[str, Any]],
    metric_label: str,
    unit: str,
    scope: str,
    total: float | None = None,
    additive: bool = True,
    question: str | None = None,
    temporal: bool = True,
) -> dict[str, Any]:
    """Compute deterministic summary, period-over-period delta, top contributor, and Z-score anomalies."""
    points = [
        {"label": str(item["label"]), "value": float(item["value"])}
        for item in series
        if item.get("value") is not None
    ]
    computed_total = float(total) if total is not None else sum(p["value"] for p in points)
    if not points:
        narrative = f"{metric_label} tại {scope}: {format_vi_number(computed_total)} {unit}."
        return {
            "total": computed_total,
            "count": 0,
            "top": None,
            "delta": None,
            "anomalies": [],
            "narrative": narrative,
            "allowed_numbers": {round(computed_total, 4)},
        }

    values = [p["value"] for p in points]
    mean = sum(values) / len(values)
    top = max(points, key=lambda p: p["value"])
    bottom = min(points, key=lambda p: p["value"])
    top_share = (round((top["value"] / computed_total) * 100, 1) if computed_total else 0.0) if additive else None

    # Period-over-period / sequential change (last vs previous)
    delta_info = None
    if temporal and len(points) >= 2:
        prev, curr = points[-2], points[-1]
        diff = curr["value"] - prev["value"]
        pct = round((diff / abs(prev["value"])) * 100, 1) if prev["value"] != 0 else None
        direction = "tăng" if diff > 0 else "giảm" if diff < 0 else "đi ngang"
        delta_info = {
            "from_label": prev["label"],
            "to_label": curr["label"],
            "diff": round(diff, 2),
            "pct": pct,
            "direction": direction,
        }

    # Z-score anomaly detection (requires >= 3 points with non-zero variance)
    anomalies: list[dict[str, Any]] = []
    if len(values) >= 3:
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        std = math.sqrt(variance)
        if std > 0:
            for p in points:
                z = (p["value"] - mean) / std
                if p["value"] < 0:
                    anomalies.append({
                        "label": p["label"],
                        "value": p["value"],
                        "kind": "negative_outlier",
                        "z_score": round(z, 2),
                    })
                elif abs(z) >= 1.4:
                    anomalies.append({
                        "label": p["label"],
                        "value": p["value"],
                        "kind": "high_spike" if z > 0 else "low_drop",
                        "z_score": round(z, 2),
                    })

    summary_part = f"{metric_label} tại {scope} đạt {format_vi_number(computed_total)} {unit}."
    top_part = ""
    if len(points) > 1:
        if top_share is not None:
            top_part = f"Cao nhất là {top['label']} ({format_vi_number(top['value'])} {unit}, chiếm {format_vi_number(top_share, decimals=1)}%)."
        else:
            top_part = f"Cao nhất là {top['label']} ({format_vi_number(top['value'])} {unit})."
    bottom_part = ""
    if len(points) >= 2 and bottom["label"] != top["label"]:
        bottom_part = f"Thấp nhất là {bottom['label']} ({format_vi_number(bottom['value'])} {unit})."
    delta_part = ""
    if delta_info and delta_info["pct"] is not None:
        delta_part = (
            f"Từ {delta_info['from_label']} sang {delta_info['to_label']} {delta_info['direction']} "
            f"{format_vi_number(abs(delta_info['pct']), decimals=1)}% ({format_vi_number(delta_info['diff'], signed=True)} {unit})."
        )
    anom_part = ""
    if anomalies:
        first_anom = anomalies[0]
        kind_vi = "tăng đột biến" if first_anom["kind"] == "high_spike" else "giảm bất thường" if first_anom["kind"] == "low_drop" else "giá trị âm bất thường"
        anom_part = f"Phát hiện điểm {kind_vi} tại {first_anom['label']} ({format_vi_number(first_anom['value'])} {unit}, z={format_vi_number(first_anom['z_score'])})."

    q_lower = (question or "").casefold()
    if any(k in q_lower for k in ("thấp nhất", "ít nhất", "yếu nhất")) and bottom_part:
        ordered = [bottom_part, top_part, summary_part, delta_part, anom_part]
    elif any(k in q_lower for k in ("xu hướng", "diễn biến", "biến động", "tăng", "giảm")) and delta_part:
        ordered = [delta_part, summary_part, top_part, anom_part]
    elif any(k in q_lower for k in ("cao nhất", "dẫn đầu", "top", "cơ cấu", "tỷ trọng", "so sánh", "so với", "đối chiếu")) and top_part:
        ordered = [top_part, bottom_part, summary_part, delta_part, anom_part]
    else:
        ordered = [summary_part, top_part, delta_part, anom_part]

    parts = [p for p in ordered if p]

    allowed = {round(computed_total, 4), round(top["value"], 4), round(bottom["value"], 4)}
    if top_share is not None:
        allowed.add(round(top_share, 1))
    for p in points:
        allowed.add(round(p["value"], 4))
    if delta_info:
        allowed.add(round(abs(delta_info["diff"]), 4))
        if delta_info["pct"] is not None:
            allowed.add(round(abs(delta_info["pct"]), 1))
    for a in anomalies:
        allowed.add(round(abs(a["z_score"]), 2))

    return {
        "total": computed_total,
        "count": len(points),
        "mean": round(mean, 2),
        "top": {**top, "share_pct": top_share},
        "bottom": bottom,
        "delta": delta_info,
        "anomalies": anomalies,
        "narrative": " ".join(parts),
        "allowed_numbers": allowed,
    }


def verify_insight_numbers(
    text: str,
    allowed_numbers: set[float],
    tolerance: float = 0.05,
    ignore_labels: list[str] | None = None,
) -> bool:
    """Verify every numeric literal in an insight narrative exists in the verified statistical facts."""
    cleaned = text
    for lbl in sorted(ignore_labels or [], key=len, reverse=True):
        if lbl:
            cleaned = cleaned.replace(lbl, "")
    cleaned = re.sub(r"\bQ[1-4]\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\bquý\s*[1-4]\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b\d{1,2}/\d{4}\b", "", cleaned)
    tokens = re.findall(r"-?\d+(?:[.,]\d+)*", cleaned)
    for tok in tokens:
        # Handle Vietnamese thousands separator (e.g. 1.300 or 120.450,25) vs decimal
        candidates = []
        if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?", tok):
            candidates.append(float(tok.replace(".", "").replace(",", ".")))
        elif "," in tok and "." not in tok:
            candidates.append(float(tok.replace(",", ".")))
        elif "." in tok and "," not in tok:
            if len(tok.split(".")[-1]) == 3:
                candidates.append(float(tok.replace(".", "")))
            candidates.append(float(tok))
        else:
            candidates.append(float(tok))
        if not any(
            any(abs(cand - ref) <= tolerance or abs(abs(cand) - abs(ref)) <= tolerance for ref in allowed_numbers)
            for cand in candidates
        ):
            return False
    return True
