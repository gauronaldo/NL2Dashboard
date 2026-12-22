"""Behavioral checks for the local dashboard approval and scope boundary."""

from fastapi.testclient import TestClient

from src.main import app
from src.services.dashboard_mvp import STORE

client = TestClient(app)


def test_builder_approval_and_viewer_scope():
    STORE.clear()
    created = client.post("/api/v1/dashboard/preview", json={"message": "Dashboard doanh số theo khu vực và quý"})
    assert created.status_code == 200
    body = created.json()
    dashboard_id = body["dashboard_id"]
    assert body["status"] == "draft"
    assert client.get(f"/api/v1/dashboard/{dashboard_id}?role=viewer_north").status_code == 403
    approved = client.post(f"/api/v1/dashboard/{dashboard_id}/approve", json={"role": "builder"})
    assert approved.status_code == 200
    north = client.get(f"/api/v1/dashboard/{dashboard_id}?role=viewer_north").json()
    assert north["status"] == "approved"
    assert north["filters"]["region"] == "Miền Bắc"
    assert len(north["charts"]["by_region"]) == 1
    assert north["kpis"]["revenue_million_vnd"] == 4790
    assert north["kpis"]["orders"] == 1590
    assert north["insights"][0]["source"]


def test_refine_reopens_approval_and_policy_blocks_writes():
    STORE.clear()
    first = client.post("/api/v1/dashboard/preview", json={"message": "Dashboard doanh thu"}).json()
    dashboard_id = first["dashboard_id"]
    client.post(f"/api/v1/dashboard/{dashboard_id}/approve", json={"role": "builder"})
    denied = client.post("/api/v1/dashboard/preview", json={"message": "xóa dữ liệu", "dashboard_id": dashboard_id})
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "policy_blocked"
    refined = client.post("/api/v1/dashboard/preview", json={"message": "Chỉ xem miền Bắc quý 2, đổi sang biểu đồ đường", "dashboard_id": dashboard_id}).json()
    assert refined["version"] == 2
    assert refined["status"] == "draft"
    assert refined["filters"] == {"region": "Miền Bắc", "quarter": "Q2"}
    assert refined["charts"]["type"] == "line"
    assert refined["kpis"]["revenue_million_vnd"] == 1140
    assert client.get(f"/api/v1/dashboard/{dashboard_id}?role=viewer_all").status_code == 403


def test_legacy_demo_page_is_served_by_backend():
    page = client.get("/demo/index.html")
    assert page.status_code == 200
    assert "Dashboard Agent · Data, in conversation" in page.text


def test_demo_endpoint_provides_approved_example():
    STORE.clear()
    example = client.get("/api/v1/dashboard/demo")
    assert example.status_code == 200
    body = example.json()
    assert body["status"] == "approved"
    assert body["filters"]["region"] == "Miền Bắc"
