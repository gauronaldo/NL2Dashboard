"""Local dashboard trial API. Role selection is a demo input, not authentication."""

from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field

from src.services.dashboard_mvp import STORE, Draft, apply_intent, fail, get_draft, scope, view

router = APIRouter(prefix="/dashboard", tags=["dashboard MVP"])


class PreviewRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    dashboard_id: str | None = None
    role: str = "builder"


class RoleRequest(BaseModel):
    role: str = "builder"


@router.post("/preview")
def preview(request: PreviewRequest):
    if request.role != "builder":
        fail("access_denied", "Chỉ Builder có thể tạo hoặc chỉnh sửa dashboard.", 403)
    draft = get_draft(request.dashboard_id) if request.dashboard_id else Draft(id=uuid4().hex)
    apply_intent(draft, request.message)
    STORE[draft.id] = draft
    return view(draft, "builder")


@router.get("/demo")
def demo_dashboard():
    """Create a ready-to-view example for a fresh local trial."""
    draft = Draft(id=uuid4().hex, version=1, approved=True)
    STORE[draft.id] = draft
    return view(draft, "viewer_north")


@router.post("/{dashboard_id}/approve")
def approve(dashboard_id: str, request: RoleRequest):
    if request.role != "builder":
        fail("access_denied", "Chỉ Builder có thể duyệt dashboard.", 403)
    draft = get_draft(dashboard_id)
    draft.approved = True
    return view(draft, "builder")


@router.get("/{dashboard_id}/status")
def status(dashboard_id: str, role: str = "builder"):
    scope(role)
    draft = get_draft(dashboard_id)
    if role != "builder" and not draft.approved:
        fail("access_denied", "Viewer chỉ xem được dashboard đã duyệt.", 403)
    return {"dashboard_id": dashboard_id, "version": draft.version,
            "status": "approved" if draft.approved else "draft"}


@router.get("/{dashboard_id}")
def dashboard(dashboard_id: str, role: str = "viewer_north"):
    return view(get_draft(dashboard_id), role)
