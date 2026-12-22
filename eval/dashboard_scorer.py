"""Validation and deterministic scoring for workspace dashboard evaluations."""

from __future__ import annotations

import json
from pathlib import Path

REGIONS = {
    "sample": {"Miền Bắc", "Miền Trung", "Miền Nam"},
    "real_estate_v2": {"Miền Bắc", "Miền Trung", "Miền Nam"},
}
ORACLES = {
    "sample": {"booking_all", "booking_north", "cash_north_q2", "cash_north_q3", "booking_value_south"},
    "real_estate_v2": {
        "re_v2_avg_ppsqm",
        "re_v2_avg_ppsqm_central",
        "re_v2_listing_count",
        "re_v2_avg_price",
        "re_v2_total_value",
        "re_v2_legal_doc_count",
    },
}
SERIES_ORACLES = {
    "re_v2_ppsqm_month",
    "re_v2_ppsqm_top5_central",
    "re_v2_ppsqm_quarters",
    "re_v2_ppsqm_regions",
    "re_v2_listings_region",
    "re_v2_listings_property_type",
    "re_v2_avg_price_segment",
    "re_v2_legal_doc_region",
}

def load_dataset(path: str | Path) -> list[dict]:
    """Load labelled cases; reject malformed input instead of silently skipping it."""
    cases = []
    ids = set()
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            case = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {number}: invalid JSON") from exc
        if not isinstance(case, dict) or any(not case.get(k) for k in ("id", "category", "origin", "environment", "turns")):
            raise ValueError(f"line {number}: missing required case fields")
        if not isinstance(case["id"], str) or case["id"] in ids:
            raise ValueError(f"line {number}: duplicate or invalid id")
        if not isinstance(case["environment"], dict) or not isinstance(case["turns"], list):
            raise ValueError(f"line {number}: invalid environment or turns")
        env = case["environment"]
        source = env.get("source")
        if (source not in REGIONS or env.get("semantic_version") != 1
                or env.get("role") not in {"admin", "editor", "viewer"}
                or env.get("region") not in REGIONS.get(source, set()) | {None}):
            raise ValueError(f"line {number}: invalid environment")
        for turn in case["turns"]:
            if not isinstance(turn, dict) or turn.get("action") not in {"message", "approve", "viewer_get"} or not isinstance(turn.get("expected"), dict) or not turn["expected"]:
                raise ValueError(f"line {number}: invalid turn")
            if turn["action"] == "message" and not isinstance(turn.get("text"), str):
                raise ValueError(f"line {number}: message requires text")
            expected = turn["expected"]
            if set(expected) - {"status", "http_status", "plan", "version", "no_new_version", "sql_oracle", "series_oracle", "fallback_code"}:
                raise ValueError(f"line {number}: unsupported expectation")
            if "status" in expected and expected["status"] not in {"preview", "blocked", "error", "clarification"}:
                raise ValueError(f"line {number}: invalid status")
            if "sql_oracle" in expected and expected["sql_oracle"] not in ORACLES[source]:
                raise ValueError(f"line {number}: invalid SQL oracle")
            if "series_oracle" in expected and (source != "real_estate_v2" or expected["series_oracle"] not in SERIES_ORACLES):
                raise ValueError(f"line {number}: invalid series oracle")
            if "plan" in expected and not isinstance(expected["plan"], dict):
                raise ValueError(f"line {number}: invalid plan")
            if turn["action"] == "approve" and not isinstance(turn.get("version"), int):
                raise ValueError(f"line {number}: approval requires version")
            if turn["action"] == "viewer_get" and turn.get("region") not in REGIONS[source]:
                raise ValueError(f"line {number}: viewer_get requires region")
        ids.add(case["id"])
        cases.append(case)
    if not cases:
        raise ValueError("dataset is empty")
    return cases


def score_turn(expected: dict, actual: dict, previous_version: int | None = None,
               sql_total: float | None = None, actual_version_after: int | None = None,
               sql_series: list[tuple[str, float]] | None = None) -> dict:
    """Score an HTTP result and independently observed persisted version and SQL total.

    `actual` is the response JSON plus `http_status`. For denied requests the
    runner must read the version as an authorized builder after the request.
    """
    checks = {}
    if "http_status" in expected:
        checks["http_status"] = actual.get("http_status") == expected["http_status"]
    if "status" in expected:
        status = actual.get("status")
        detail = actual.get("detail")
        rejected = actual.get("http_status") == 422 and isinstance(detail, dict) and bool(detail.get("message"))
        checks["status"] = (status in ("error", "clarification") or rejected) if expected["status"] == "blocked" else status == expected["status"]
        if expected["status"] == "blocked" and status == "error":
            message = (actual.get("error") or {}).get("message", "")
            checks["not_provider_error"] = bool(message) and "không thể diễn giải bằng model" not in message.casefold()
    if "fallback_code" in expected:
        error = actual.get("error")
        checks["fallback_code"] = isinstance(error, dict) and error.get("code") == expected["fallback_code"] and isinstance(error.get("fallback"), dict) and error["fallback"].get("reason") == expected["fallback_code"]
    if "plan" in expected:
        plan = actual.get("plan")
        for key, value in expected["plan"].items():
            checks["plan." + key] = isinstance(plan, dict) and key in plan and plan[key] == value
    if "version" in expected:
        checks["version"] = actual.get("version") == expected["version"]
    if expected.get("no_new_version"):
        checks["no_new_version"] = previous_version is not None and actual_version_after is not None and previous_version == actual_version_after
        checks["no_preview"] = actual.get("status") != "preview" and not actual.get("plan")
    if "sql_oracle" in expected:
        value = (actual.get("result") or {}).get("total")
        checks["sql_total"] = sql_total is not None and isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value - sql_total) < 1e-6
    if "series_oracle" in expected:
        series = (actual.get("result") or {}).get("series")
        checks["sql_series"] = (sql_series is not None and isinstance(series, list) and len(series) == len(sql_series)
            and all(isinstance(item, dict) and item.get("label") == label
                    and isinstance(item.get("value"), (int, float)) and not isinstance(item["value"], bool)
                    and abs(item["value"] - value) < 1e-6
                    for item, (label, value) in zip(series, sql_series)))
    failures = [name for name, ok in checks.items() if not ok]
    if not checks:
        failures.append("no_supported_checks")
    return {"passed": not failures, "checks": checks, "failures": failures}
