"""Governance, immutable project owner, multi-widget, and frozen artifact share tests."""

import json

import pytest
from fastapi.testclient import TestClient

from src.api import workspace
from src.main import app

BASE = "/api/v1/workspace"


def _mock_output(region: str | None = None, metric: str = "collected_cash", total: float = 1300.0, title: str = "Tiền đã thu"):
    return {
        "ok": True,
        "status": "preview",
        "plan": {
            "metric": metric,
            "region": region,
            "quarter": "Q2",
            "chart": "bar",
            "title": title,
            "variant": "baseline",
        },
        "sql": "SELECT amount_million FROM payments WHERE region = 'SECRET_SQL'",
        "metric_definition": {
            "label": "Tiền đã thu",
            "unit": "triệu VND",
            "formula": "SUM(payments.amount_million)",
            "filters": ["bookings.status = active"],
        },
        "result": {
            "total": total,
            "unit": "triệu VND",
            "by_region": [{"label": region or "Toàn quốc", "value": total}],
            "by_quarter": [{"label": "Q2", "value": total}],
            "series": [{"label": "Q2", "value": total}],
            "insight": f"Tiền đã thu: {total:g} triệu VND.",
            "source": "Bất động sản mẫu",
        },
        "warnings": [],
        "trace": [{"stage": "sql_check", "decision": "ok", "detail": {"internal": True}, "elapsed_ms": 2}],
        "elapsed_ms": 5,
    }


@pytest.fixture
def clients(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "governance.sqlite3")

    def fake_execute_plan(plan, member_region=None):
        region = member_region or plan.get("region")
        total = 1300.0 if region == "Miền Bắc" else 4200.0
        return _mock_output(region=region, metric=plan.get("metric", "collected_cash"), total=total, title=plan.get("title") or "Báo cáo")

    monkeypatch.setattr(workspace, "execute_plan", fake_execute_plan)
    result = []
    for name in ("owner", "admin2", "editor", "viewer", "outsider"):
        client = TestClient(app)
        assert (
            client.post(
                f"{BASE}/auth/register",
                json={"email": f"{name}@test.vn", "password": "password-1234", "name": name},
            ).status_code
            == 200
        )
        result.append(client)
    return result


def test_owner_is_immutable_until_transfer(clients):
    owner, admin2, editor, viewer, _ = clients
    project = owner.post(f"{BASE}/projects", json={"name": "Omni BI"}).json()["id"]
    root = f"{BASE}/projects/{project}"

    # Creator is recorded as immutable owner
    proj_list = owner.get(f"{BASE}/projects").json()
    assert proj_list[0]["role"] == "owner"
    assert proj_list[0]["is_owner"] is True

    # Owner promotes admin2 and editor
    assert owner.put(f"{root}/members", json={"email": "admin2@test.vn", "role": "admin"}).status_code == 200
    assert owner.put(f"{root}/members", json={"email": "editor@test.vn", "role": "editor"}).status_code == 200

    # Admin2 cannot demote, change region, or delete the Owner
    assert admin2.put(f"{root}/members", json={"email": "owner@test.vn", "role": "viewer"}).status_code == 403
    assert admin2.delete(f"{root}/members/owner@test.vn").status_code == 403
    # Owner cannot self-demote via /members without transferring ownership
    assert owner.put(f"{root}/members", json={"email": "owner@test.vn", "role": "editor"}).status_code == 409
    # Cannot assign owner via regular PUT /members
    assert owner.put(f"{root}/members", json={"email": "editor@test.vn", "role": "owner"}).status_code == 422

    # Transfer requires matching project name
    bad_transfer = owner.post(
        f"{root}/transfer-ownership",
        json={"target_email": "admin2@test.vn", "confirm_project_name": "Wrong Name"},
    )
    assert bad_transfer.status_code == 422

    # Non-owner admin2 cannot initiate transfer
    assert (
        admin2.post(
            f"{root}/transfer-ownership",
            json={"target_email": "editor@test.vn", "confirm_project_name": "Omni BI"},
        ).status_code
        == 403
    )

    # Owner transfers ownership to admin2, keeping previous owner as editor
    ok = owner.post(
        f"{root}/transfer-ownership",
        json={"target_email": "admin2@test.vn", "confirm_project_name": "Omni BI", "previous_owner_role": "editor"},
    )
    assert ok.status_code == 200
    assert ok.json()["new_owner_email"] == "admin2@test.vn"

    # Now admin2 is owner and CAN demote/remove previous owner
    assert admin2.put(f"{root}/members", json={"email": "owner@test.vn", "role": "viewer", "region": "Miền Bắc"}).status_code == 200
    assert admin2.delete(f"{root}/members/owner@test.vn").status_code == 200

    # New owner cannot be removed by anyone
    assert admin2.delete(f"{root}/members/admin2@test.vn").status_code == 403


def test_multi_widget_and_frozen_artifact_share_excludes_chat_history(clients):
    owner, _, _, viewer, outsider = clients
    project = owner.post(f"{BASE}/projects", json={"name": "Real Estate Hub"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    assert owner.put(f"{root}/members", json={"email": "viewer@test.vn", "role": "viewer", "region": "Miền Bắc"}).status_code == 200

    did = owner.post(f"{root}/dashboards", json={"name": "Doanh thu tổng hợp"}).json()["id"]
    dash = f"{root}/dashboards/{did}"

    # Author sends private prompts & pins 2 widgets
    secret_prompt = "Tiền đã thu"
    res1 = owner.post(f"{dash}/messages", json={"text": secret_prompt, "expected_version": 0})
    assert res1.status_code == 200 and res1.json()["version"] == 0
    pin1 = owner.post(f"{dash}/widgets", json={"title": "Widget Tiền thu", "col_span": 1})
    assert pin1.status_code == 200 and len(pin1.json()["widgets"]) == 1

    res2 = owner.post(f"{dash}/messages", json={"text": "Giá trị đặt mua", "expected_version": 0})
    assert res2.status_code == 200 and res2.json()["version"] == 0
    pin2 = owner.post(f"{dash}/widgets", json={"title": "Widget Đặt mua", "col_span": 1})
    assert pin2.status_code == 200 and len(pin2.json()["widgets"]) == 2
    w2_id = pin2.json()["widget"]["id"]

    # Resize widget 2 to span 2
    patched = owner.patch(f"{dash}/widgets/{w2_id}", json={"col_span": 2})
    assert patched.status_code == 200 and patched.json()["widgets"][1]["col_span"] == 2

    # Cannot share before publishing
    assert owner.post(f"{dash}/shares", json={"share_type": "link"}).status_code == 422

    # Approve version 1
    assert owner.post(f"{dash}/approve", json={"version": 1}).status_code == 200

    # Create frozen link scoped to Miền Bắc (narrowing national dashboard)
    share_res = owner.post(
        f"{dash}/shares",
        json={"share_type": "link", "scope_region": "Miền Bắc", "expires_in_hours": 24},
    )
    assert share_res.status_code == 200
    token = share_res.json()["share_token"]
    share_id = share_res.json()["id"]

    # Public reader (outsider without cookie) accesses frozen artifact
    public_client = TestClient(app)
    shared = public_client.get(f"{BASE}/shared/{token}")
    assert shared.status_code == 200
    body = shared.json()
    raw_text = json.dumps(body, ensure_ascii=False)

    assert body["frozen"] is True
    assert body["scope_region"] == "Miền Bắc"
    assert len(body["artifact"]["widgets"]) == 2
    assert body["artifact"]["widgets"][0]["output"]["result"]["total"] == 1300.0
    # Zero chat history, zero prompts, zero internal SQL/traces
    assert "messages" not in body["artifact"]
    assert "clarifications" not in body["artifact"]
    assert "SECRET_SQL" not in raw_text
    assert body["artifact"]["widgets"][0]["output"]["trace"] == []

    # Direct user share to outsider
    user_share = owner.post(
        f"{dash}/shares",
        json={"share_type": "user", "target_email": "outsider@test.vn", "scope_region": "Miền Bắc"},
    )
    assert user_share.status_code == 200
    shared_list = outsider.get(f"{BASE}/shared-with-me").json()
    assert len(shared_list) == 1
    direct = outsider.get(f"{BASE}/shared-with-me/{shared_list[0]['id']}").json()
    assert "messages" not in direct["artifact"]
    assert direct["artifact"]["widgets"][0]["output"]["result"]["total"] == 1300.0

    # Revoke link and confirm 410 Gone
    assert owner.delete(f"{dash}/shares/{share_id}").status_code == 200
    assert public_client.get(f"{BASE}/shared/{token}").status_code == 410
