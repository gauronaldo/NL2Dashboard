"""Governance, artifact sanitization, and share helpers for Workspace."""

import hashlib
import secrets
from typing import Any


def hash_share_token(token: str) -> str:
    """Return SHA-256 hex digest for a raw share token."""
    return hashlib.sha256(token.encode()).hexdigest()


def generate_share_token() -> str:
    """Generate a URL-safe random token for frozen artifact sharing."""
    return secrets.token_urlsafe(24)


def sanitize_output(output: dict[str, Any]) -> dict[str, Any]:
    """Strip raw SQL, authoring traces, and execution timing from a dashboard output."""
    plan = dict(output.get("plan") or {})
    clean_plan = {
        k: plan.get(k)
        for k in (
            "metric",
            "region",
            "quarter",
            "chart",
            "chart_reason",
            "title",
            "variant",
            "dimension_value",
            "dimension_name",
            "dimension_ref",
            "group_by",
        )
        if k in plan
    }
    return {
        "ok": bool(output.get("ok", True)),
        "version": output.get("version"),
        "semantic_version": output.get("semantic_version"),
        "source_kind": output.get("source_kind"),
        "supports_quarter": output.get("supports_quarter"),
        "plan": clean_plan,
        "result": output.get("result"),
        "metric_definition": output.get("metric_definition"),
        "warnings": list(output.get("warnings") or []),
        "trace": [],
    }


def sanitize_widget(widget: dict[str, Any], default_title: str = "Biểu đồ") -> dict[str, Any]:
    """Strip authoring traces, raw SQL, and chat metadata from a single widget output."""
    output = widget.get("output") if "output" in widget else widget
    clean_output = sanitize_output(output)
    clean_widget = {
        "id": widget.get("id") or secrets.token_hex(8),
        "title": widget.get("title") or clean_output["plan"].get("title") or default_title,
        "col_span": 2 if widget.get("col_span") == 2 else 1,
        "output": clean_output,
    }
    if widget.get("axis") in ("series", "by_quarter", "by_region"):
        clean_widget["axis"] = widget["axis"]
    return clean_widget


def sanitize_artifact_payload(
    published_output: dict[str, Any],
    *,
    dashboard_id: str,
    title: str,
    version: int,
    published_by: str,
    published_at: float,
    widgets: list[dict[str, Any]] | None = None,
    scope_region: str | None = None,
) -> dict[str, Any]:
    """Build a strictly sanitized dashboard artifact with zero chat history or internal traces."""
    raw_widgets = widgets if widgets else [{"id": "primary", "title": title, "col_span": 2, "output": published_output}]
    clean_widgets = [sanitize_widget(item, default_title=title) for item in raw_widgets]
    primary_output = clean_widgets[0]["output"] if clean_widgets else sanitize_widget(published_output, default_title=title)["output"]
    return {
        "dashboard_id": dashboard_id,
        "title": title,
        "version": version,
        "published_by": published_by,
        "published_at": published_at,
        "scope_region": scope_region,
        "widgets": clean_widgets,
        "output": primary_output,
    }


def record_audit(db: Any, project_id: str, actor_email: str, action: str, detail: dict[str, Any], timestamp: float) -> None:
    """Append an immutable governance audit entry for a project."""
    import json

    db.execute(
        "INSERT INTO project_audit_logs(project_id,actor_email,action,detail,created_at) VALUES(?,?,?,?,?)",
        (project_id, actor_email, action, json.dumps(detail, ensure_ascii=False), timestamp),
    )
