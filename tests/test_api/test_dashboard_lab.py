"""Review lab contracts and policy boundaries using isolated JSON runtime files."""

from fastapi.testclient import TestClient

from src.main import app
from src.services import dashboard_lab

client = TestClient(app)


def test_semantic_ambiguity_and_collected_cash():
    ambiguous = dashboard_lab.run("Dashboard doanh thu theo khu vực")
    assert ambiguous["error"]["code"] == "ambiguous_metric"
    assert ambiguous["trace"][-1]["stage"] == "semantic"
    collected = dashboard_lab.run("Tiền đã thu miền Bắc quý 2")
    assert collected["ok"]
    assert collected["result"]["total"] == 1300
    assert collected["trace"][4]["stage"] == "ast"
    assert collected["trace"][3]["detail"]["executed"] is False
    assert "1300" in collected["result"]["insight"]


def test_sql_validation_rejects_mutation_and_multiple_statements():
    for sql in ("DROP TABLE bookings", "SELECT * FROM bookings; DROP TABLE payments", "SELECT made_up FROM bookings"):
        result = dashboard_lab.run("Giá trị đặt mua", sql_override=sql)
        assert result["ok"] is False
        assert result["error"]["code"] in ("unsafe_sql", "invalid_sql")
        assert all(step["stage"] != "data" for step in result["trace"])


def test_approval_version_and_viewer_scope(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard_lab, "RUNTIME", tmp_path)
    session = client.post("/api/v1/lab/sessions").json()
    sid = session["id"]
    first = client.post(f"/api/v1/lab/sessions/{sid}/messages", json={"text": "Giá trị đặt mua miền Bắc"}).json()
    assert first["version"] == 1
    assert client.get("/api/v1/lab/sessions?actor=viewer_north").json() == []
    assert client.get(f"/api/v1/lab/sessions/{sid}?actor=viewer_north").status_code == 403
    assert client.get(f"/api/v1/lab/sessions/{sid}/viewer").status_code == 403
    second = client.post(f"/api/v1/lab/sessions/{sid}/messages", json={"text": "Quý 2, đổi sang biểu đồ đường, đổi tiêu đề thành Theo dõi miền Bắc"}).json()
    assert second["draft"]["result"]["total"] == 1500
    assert [version["version"] for version in second["versions"]] == [1, 2]
    assert client.post(f"/api/v1/lab/sessions/{sid}/approve", json={"version": 1}).status_code == 409
    approved = client.post(f"/api/v1/lab/sessions/{sid}/approve", json={"version": 2}).json()
    assert approved["approved"]["version"] == 2
    assert approved["versions"][-1]["approved"] is True
    metadata = client.get("/api/v1/lab/sessions?actor=viewer_north").json()[0]
    assert set(metadata) == {"id", "title", "version", "approved"}
    assert "draft" not in client.get(f"/api/v1/lab/sessions/{sid}?actor=viewer_north").json()
    viewer = client.get(f"/api/v1/lab/sessions/{sid}/viewer?actor=viewer_north").json()
    assert viewer["result"]["total"] == 1500
    assert viewer["plan"]["chart"] == "line"
    assert viewer["plan"]["title"] == "Theo dõi miền Bắc"
    denied = client.get(f"/api/v1/lab/sessions/{sid}/viewer?actor=viewer_all&region=Miền Nam")
    assert denied.status_code == 403
    assert client.get(f"/api/v1/lab/sessions/{sid}/viewer?actor=viewer_all&region=Không rõ").status_code == 422
    national = client.post("/api/v1/lab/sessions").json()
    national_id = national["id"]
    client.post(f"/api/v1/lab/sessions/{national_id}/messages", json={"text": "Giá trị đặt mua toàn quốc"})
    client.post(f"/api/v1/lab/sessions/{national_id}/approve", json={"version": 1})
    assert client.get(f"/api/v1/lab/sessions/{national_id}/viewer?actor=viewer_north").json()["result"]["total"] == 3950
    assert client.get(f"/api/v1/lab/sessions/{national_id}/viewer?actor=viewer_north&region=Miền Nam").status_code == 403


def test_scenario_report_repeats_with_same_outcomes(tmp_path, monkeypatch):
    monkeypatch.setattr(dashboard_lab, "RUNTIME", tmp_path)
    first = client.post("/api/v1/lab/evaluate").json()
    second = client.post("/api/v1/lab/evaluate").json()
    assert first["total"] >= 20
    assert first["passed"] == first["total"]
    assert second["passed"] == second["total"]
    assert first["metrics"]["numeric_match"]["total"] >= 5
    assert first["metrics"]["hitl_flow"]["passed"] == first["metrics"]["hitl_flow"]["total"]
    assert [(r["id"], r["actual"], r["passed"]) for r in first["results"]] == [(r["id"], r["actual"], r["passed"]) for r in second["results"]]
    assert client.get(f"/api/v1/lab/reports/{first['id']}").status_code == 200
