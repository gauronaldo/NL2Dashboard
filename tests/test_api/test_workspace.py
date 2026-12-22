import json
import sqlite3

import psycopg
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from src.api import workspace
from src.config import get_settings
from src.main import app
from src.services.analytics_insights import format_vi_number


@pytest.fixture
def clients(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "workspace.db")
    result = []
    for name in ("admin", "editor", "viewer", "outsider"):
        client = TestClient(app)
        assert (
            client.post(
                "/api/v1/workspace/auth/register",
                json={"email": name + "@test.vn", "password": "password-1234", "name": name},
            ).status_code
            == 200
        )
        result.append(client)
    return result


BASE = "/api/v1/workspace"


def test_provider_timeout_uses_grounded_plan_without_leaking_error(clients, monkeypatch):
    from types import SimpleNamespace

    from src.agents import semantic_dashboard

    admin, *_ = clients
    project = admin.post(BASE + "/projects", json={"name": "Timeout"}).json()["id"]
    path = f"{BASE}/projects/{project}"
    source = admin.post(path + "/sources/sample").json()["id"]
    assert admin.post(f"{path}/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    dashboard = admin.post(path + "/dashboards", json={"name": "Timeout", "source_id": source}).json()["id"]
    dash = f"{path}/dashboards/{dashboard}"
    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))

    class TimedOut:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            raise TimeoutError("sensitive-provider-error")

    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: TimedOut())
    response = admin.post(dash + "/messages", json={"text": "Số giao dịch", "expected_version": 0})
    assert response.status_code == 200
    assert response.json()["status"] == "preview"
    assert "sensitive-provider-error" not in response.text
    current = admin.get(dash).json()
    assert current["history"] == []
    assert current["output"]["plan"]["metric"] == "booking_count"
    retry = admin.post(dash + "/messages", json={"text": "Số giao dịch", "expected_version": 1})
    assert retry.status_code == 409


def test_warehouse_failure_returns_service_fallback_without_saving(clients, monkeypatch):
    from fastapi import HTTPException

    admin = clients[0]
    project = admin.post(BASE + "/projects", json={"name": "Warehouse unavailable"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    source = admin.post(root + "/sources/sample").json()["id"]
    assert admin.post(root + f"/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    dashboard = admin.post(root + "/dashboards", json={"name": "Unavailable", "source_id": source}).json()["id"]
    path = root + "/dashboards/" + dashboard

    def unavailable(*args, **kwargs):
        raise HTTPException(503, detail={"message": "internal connection detail"})

    monkeypatch.setattr(workspace, "execute_source_dashboard", unavailable)
    response = admin.post(
        path + "/messages",
        json={"text": "Số giao dịch", "metric_id": "booking_count", "expected_version": 0},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["error"]["code"] == "service_unavailable"
    assert body["error"]["fallback"]["reason"] == "service_unavailable"
    assert "internal connection detail" not in response.text
    current = admin.get(path).json()
    assert current["output"] is None and current["history"] == []


def test_cash_by_quarter_from_free_text_matches_postgres(clients):
    builder, _, viewer, _ = clients
    with psycopg.connect(get_settings().warehouse_dsn) as reader:
        reader.read_only = True
        expected = dict(reader.execute("""
            SELECT p.quarter, SUM(p.amount_million)
            FROM payments p
            JOIN bookings b USING (booking_id)
            JOIN units u USING (unit_id)
            JOIN projects j USING (project_id)
            JOIN regions r USING (region_id)
            WHERE r.region_name = %s AND b.status = 'active' AND p.quarter IN ('Q2','Q3')
            GROUP BY p.quarter
        """, ("Miền Bắc",)).fetchall())
    assert expected == {"Q2": 1300, "Q3": 1000}

    project = builder.post(BASE + "/projects", json={"name": "Cash QA"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    assert builder.put(root + "/members", json={"email": "viewer@test.vn", "role": "viewer", "region": "Miền Bắc"}).status_code == 200
    source = builder.post(root + "/sources/sample").json()["id"]
    assert builder.post(f"{root}/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    direct_id = builder.post(root + "/dashboards", json={"name": "Câu hỏi tự nhiên", "source_id": source}).json()["id"]
    direct_path = f"{root}/dashboards/{direct_id}"
    for prompt, quarter in (("Miền Bắc đã thu được bao nhiêu tiền trong quý 2?", "Q2"), ("Còn quý 3?", "Q3")):
        response = builder.post(direct_path + "/messages", json={"text": prompt, "expected_version": 0})
        assert response.status_code == 200
        output = response.json()
        assert output["status"] == "preview" and output["version"] == 0
        assert (output["plan"]["metric"], output["plan"]["region"], output["plan"]["quarter"]) == ("collected_cash", "Miền Bắc", quarter)
        assert output["result"]["total"] == expected[quarter]
    dash = builder.post(root + "/dashboards", json={"name": "Cash", "source_id": source}).json()["id"]
    path = f"{root}/dashboards/{dash}"
    question = builder.post(path + "/messages", json={"text": "Doanh thu miền Bắc quý 2", "expected_version": 0}).json()
    assert question["status"] == "clarification"
    assert builder.get(path).json()["output"] is None

    for step, (prompt, quarter) in enumerate((("Tiền đã thu", "Q2"), ("Quý 3", "Q3")), start=1):
        expected_ver = 0 if step == 1 else 1
        result = builder.post(path + "/messages", json={"text": prompt, "expected_version": expected_ver})
        assert result.status_code == 200
        output = result.json()
        assert output["status"] == "preview" and output["version"] == expected_ver
        assert (output["plan"]["metric"], output["plan"]["region"], output["plan"]["quarter"]) == ("collected_cash", "Miền Bắc", quarter)
        assert output["result"]["total"] == expected[quarter]
        assert [(point["label"], point["value"]) for point in output["result"]["series"]] == [(quarter, expected[quarter])]
        insight = output["result"]["insight"]
        assert all(word in insight for word in ("Tiền đã thu", "Miền Bắc", quarter, format_vi_number(expected[quarter]), "triệu VND"))
        assert builder.get(path).json()["messages"][-1]["text"] == insight
        if step == 1:
            assert builder.post(path + "/approve", json={"version": 1}).status_code == 200

    assert viewer.get(path).json()["output"]["result"]["total"] == expected["Q2"]
    assert viewer.post(path + "/messages", json={"text": "Quý 4"}).status_code == 403
    assert viewer.get(path, params={"region": "Miền Nam"}).status_code == 403
    invalid = builder.post(path + "/messages", json={"text": "Quý 5", "expected_version": 1}).json()
    assert invalid["status"] == "error" and len(builder.get(path).json()["history"]) == 1
    assert builder.post(path + "/approve", json={"version": 1}).status_code == 409
    assert builder.post(path + "/approve", json={"version": 2}).status_code == 200
    assert viewer.get(path).json()["output"]["result"]["total"] == expected["Q3"]


def test_guided_conflict_persists_without_query_or_version_change(clients, monkeypatch):
    admin, editor, _, _ = clients
    project = admin.post(BASE + "/projects", json={"name": "Guided QA"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    assert admin.put(root + "/members", json={"email": "editor@test.vn", "role": "editor"}).status_code == 200
    source = admin.post(root + "/sources/sample").json()["id"]
    assert admin.post(f"{root}/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    dash = admin.post(root + "/dashboards", json={"name": "Cash", "source_id": source}).json()["id"]
    path = f"{root}/dashboards/{dash}"

    def send(text, version, metric_id=None):
        payload = {"text": text, "expected_version": version}
        if metric_id is not None:
            payload["metric_id"] = metric_id
        return admin.post(path + "/messages", json=payload)

    original = send("Số giao dịch", 0).json()
    assert original["version"] == 0
    assert admin.post(path + "/approve", json={"version": 1}).status_code == 200
    with monkeypatch.context() as checks:
        checks.setattr(workspace, "execute_source_dashboard", lambda *_: pytest.fail("Unexpected warehouse query"))
        assert send("Tiền đã thu", 1, "absent").json()["status"] == "error"
        question = send("Tiền đã thu miền Bắc quý 2", 1, "booking_count").json()["clarification"]
        assert {choice["id"] for choice in question["choices"]} == {"booking_count", "collected_cash"}
        assert editor.get(path).json()["clarification"] is None
        assert admin.post(BASE + "/logout").status_code == 200
        assert admin.post(BASE + "/auth/login", json={"email": "admin@test.vn", "password": "password-1234"}).status_code == 200
        restored = admin.get(path).json()
        assert restored["clarification"] == question
        assert restored["published_version"] == 1 and len(restored["history"]) == 1
        assert send("Tiền đã thu", 0, "collected_cash").status_code == 409

    result = send("Tiền đã thu", 1, "collected_cash").json()
    assert (result["version"], result["plan"]["metric"], result["result"]["total"]) == (1, "collected_cash", 1300)
    restored = admin.get(path).json()
    assert restored["clarification"] is None and restored["published_version"] == 1
    assert len(restored["history"]) == 1


def test_sample_schema_confirmation_and_legacy_compatibility(clients):
    admin, _, viewer, _ = clients
    project = admin.post(BASE + "/projects", json={"name": "Sample"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    legacy = admin.post(root + "/dashboards", json={"name": "Legacy"}).json()["id"]
    sample = admin.post(root + "/sources/sample")
    assert sample.status_code == 200
    source_id = sample.json()["id"]
    assert admin.post(root + "/sources/sample").json()["id"] == source_id
    path = root + "/sources/" + source_id + "/semantic"
    state = admin.get(path).json()
    assert len(state["model"]["metrics"]) == 3 and state["confirmed_version"] is None
    assert admin.get(root + "/sources").json()[0]["metrics"] == []
    assert admin.post(root + "/dashboards", json={"name": "Blocked", "source_id": source_id}).status_code == 422
    assert admin.post(path + "/confirm", json={"revision": 0}).status_code == 200
    assert [item["label"] for item in admin.get(root + "/sources").json()[0]["metrics"]] == ["Giá trị đặt mua", "Tiền đã thu", "Số giao dịch"]
    dash = admin.post(root + "/dashboards", json={"name": "Doanh thu", "source_id": source_id}).json()["id"]
    dashboard = root + "/dashboards/" + dash
    question = admin.post(dashboard + "/messages", json={"text": "Doanh thu miền Bắc quý 2"}).json()
    assert question["status"] == "clarification"
    result = admin.post(dashboard + "/messages", json={"text": "Tiền đã thu"}).json()
    assert result["result"]["total"] == 1300 and result["plan"]["quarter"] == "Q2"
    assert admin.post(dashboard + "/approve", json={"version": 1}).status_code == 200
    assert admin.put(root + "/members", json={"email": "viewer@test.vn", "role": "viewer", "region": "Miền Bắc"}).status_code == 200
    south_id = admin.post(root + "/dashboards", json={"name": "Miền Nam", "source_id": source_id}).json()["id"]
    south = root + "/dashboards/" + south_id
    assert admin.post(south + "/messages", json={"text": "Tiền đã thu miền Nam"}).json()["ok"]
    assert admin.post(south + "/approve", json={"version": 1}).status_code == 200
    assert south_id not in [item["id"] for item in viewer.get(root).json()["dashboards"]]
    assert viewer.get(south).status_code == 403
    changed = admin.post(path + "/messages", json={"revision": 0, "text": "đổi phép tính KPI collected_cash thành avg payments.amount_million"})
    assert changed.status_code == 200
    assert admin.post(path + "/confirm", json={"revision": 1}).status_code == 200
    assert admin.post(dashboard + "/approve", json={"version": 1}).status_code == 409
    assert viewer.get(dashboard).json()["output"]["result"]["total"] == 1300
    revised = admin.post(dashboard + "/messages", json={"text": "đổi sang biểu đồ đường", "expected_version": 1}).json()
    assert revised["metric_definition"]["formula"] == "AVG(payments.amount_million)"
    assert revised["version"] == 1
    assert viewer.get(dashboard).json()["output"]["result"]["total"] == 1300
    assert admin.post(root + "/dashboards/" + legacy + "/messages", json={"text": "Tiền đã thu"}).json()["ok"]


def test_existing_workspace_is_backed_up_before_source_tables(tmp_path, monkeypatch):
    path = tmp_path / "legacy.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE dashboards(id TEXT PRIMARY KEY,project_id TEXT,title TEXT,draft TEXT,published TEXT,version INTEGER)")
        db.execute("INSERT INTO dashboards VALUES('old','project','Existing',NULL,'approved',3)")
    monkeypatch.setattr(workspace, "DB", path)
    with workspace.database() as db:
        assert db.execute("SELECT published,version FROM dashboards WHERE id='old'").fetchone()[0] == "approved"
        assert db.execute("SELECT name FROM sqlite_master WHERE name='sources'").fetchone()
    backup = path.with_name("legacy.before_sources.sqlite3")
    with sqlite3.connect(backup) as db:
        assert db.execute("SELECT published,version FROM dashboards WHERE id='old'").fetchone() == ("approved", 3)
        assert db.execute("SELECT name FROM sqlite_master WHERE name='sources'").fetchone() is None
    with workspace.database() as db:
        assert db.execute("SELECT COUNT(*) FROM dashboards").fetchone()[0] == 1
        link = db.execute("""SELECT ds.semantic_version,s.kind,sv.model FROM dashboard_sources ds
                             JOIN sources s ON s.id=ds.source_id JOIN semantic_versions sv ON sv.source_id=s.id
                             WHERE ds.dashboard_id='old'""").fetchone()
        assert link["semantic_version"] == 1 and link["kind"] == "legacy_sample"
        assert '"catalog_version": 1' in link["model"]
        assert db.execute("SELECT published,version FROM dashboards WHERE id='old'").fetchone()[0] == "approved"
    linked_backup = path.with_name("legacy.before_legacy_links.sqlite3")
    with sqlite3.connect(linked_backup) as db:
        assert db.execute("SELECT COUNT(*) FROM dashboard_sources").fetchone()[0] == 0
        assert db.execute("SELECT published,version FROM dashboards WHERE id='old'").fetchone() == ("approved", 3)


def test_legacy_link_migration_preserves_published_output_and_audit(clients):
    admin, _, viewer, _ = clients
    project = admin.post(BASE + "/projects", json={"name": "Legacy migration"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    assert admin.put(root + "/members", json={"email": "viewer@test.vn", "role": "viewer", "region": "Miền Bắc"}).status_code == 200
    dashboard_id = admin.post(root + "/dashboards", json={"name": "Old dashboard"}).json()["id"]
    dashboard = root + "/dashboards/" + dashboard_id
    assert admin.post(dashboard + "/messages", json={"text": "Tiền đã thu miền Bắc quý 2"}).json()["result"]["total"] == 1300
    assert admin.post(dashboard + "/approve", json={"version": 1}).status_code == 200
    before = viewer.get(dashboard).json()["output"]
    with workspace.database() as db:
        audit = tuple(db.execute("SELECT version,author,approved_by,approved_at FROM versions WHERE dashboard_id=?", (dashboard_id,)).fetchone())
        db.execute("DELETE FROM workspace_migrations WHERE name='legacy_source_v1'")
    after = viewer.get(dashboard).json()["output"]
    assert after["plan"] == before["plan"] and after["result"] == before["result"] and after["version"] == before["version"]
    listing = viewer.get(root).json()["dashboards"]
    assert listing[0]["id"] == dashboard_id and listing[0]["version"] == 1
    with workspace.database() as db:
        linked = db.execute("SELECT source_id,semantic_version FROM dashboard_sources WHERE dashboard_id=?", (dashboard_id,)).fetchone()
        assert linked and linked["semantic_version"] == 1
        assert tuple(db.execute("SELECT version,author,approved_by,approved_at FROM versions WHERE dashboard_id=?", (dashboard_id,)).fetchone()) == audit
    source_id = linked["source_id"]
    assert admin.post(root + "/dashboards", json={"name": "New", "source_id": source_id}).status_code == 422
    assert admin.get(root + "/sources/" + source_id + "/semantic").status_code == 422
    assert admin.post(dashboard + "/messages", json={"text": "Đổi sang biểu đồ đường", "expected_version": 1}).json()["version"] == 1
    published = viewer.get(dashboard).json()["output"]
    assert published["plan"] == before["plan"] and published["result"] == before["result"] and published["version"] == 1


def test_source_revalidation_during_preview_prevents_commit(clients, monkeypatch):
    admin = clients[0]
    project = admin.post(BASE + "/projects", json={"name": "Concurrent schema"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    source = admin.post(root + "/sources/sample").json()["id"]
    assert admin.post(root + f"/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    dashboard = admin.post(root + "/dashboards", json={"name": "Sales", "source_id": source}).json()["id"]
    execute = workspace.execute_source_dashboard
    def race(context, plan, region, dimension_value=None, original_question=None):
        output = execute(context, plan, region, dimension_value, original_question=original_question)
        with workspace.database() as db:
            db.execute("INSERT INTO source_revalidation VALUES(?)", (source,))
        return output
    monkeypatch.setattr(workspace, "execute_source_dashboard", race)
    path = root + "/dashboards/" + dashboard
    assert admin.post(path + "/messages", json={"text": "Tiền đã thu"}).status_code == 409
    with workspace.database() as db:
        assert db.execute("SELECT version,draft FROM dashboards WHERE id=?", (dashboard,)).fetchone()["version"] == 0
        assert db.execute("SELECT COUNT(*) FROM dashboard_messages WHERE dashboard_id=?", (dashboard,)).fetchone()[0] == 0


def test_existing_filtered_draft_keeps_its_dimension_when_refined(clients):
    admin = clients[0]
    project = admin.post(BASE + "/projects", json={"name": "Old filtered draft"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    source = admin.post(root + "/sources/sample").json()["id"]
    assert admin.post(root + f"/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    dashboard_id = admin.post(root + "/dashboards", json={"name": "Old filter", "source_id": source}).json()["id"]
    dashboard = root + "/dashboards/" + dashboard_id
    result = admin.post(dashboard + "/messages", json={"text": "Tiền đã thu lọc quarter = Q2"}).json()
    assert result["version"] == 0 and result["plan"]["dimension_value"] == "Q2"
    with workspace.database() as db:
        draft = json.loads(db.execute("SELECT draft FROM dashboards WHERE id=?", (dashboard_id,)).fetchone()[0])
        draft["plan"].pop("dimension_ref")
        db.execute("UPDATE dashboards SET draft=? WHERE id=?", (json.dumps(draft), dashboard_id))
    refined = admin.post(dashboard + "/messages", json={"text": "biểu đồ đường", "expected_version": 0}).json()
    assert refined["version"] == 0 and refined["plan"]["dimension_value"] == "Q2"
    assert refined["plan"]["dimension_ref"] == {"table": "payments", "column": "quarter"}


def test_dashboard_title_cannot_silently_change_approved_scope(clients):
    admin = clients[0]
    project = admin.post(BASE + "/projects", json={"name": "Title scope"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    source = admin.post(root + "/sources/sample").json()["id"]
    assert admin.post(root + f"/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    dashboard_id = admin.post(root + "/dashboards", json={"name": "Cash", "source_id": source}).json()["id"]
    dashboard = root + "/dashboards/" + dashboard_id
    result = admin.post(dashboard + "/messages", json={"text": "Tiền đã thu miền Bắc quý 2 biểu đồ đường"}).json()
    assert result["result"]["total"] == 1300
    title = "Số giao dịch miền Nam quý 4 biểu đồ cột"
    changed = admin.post(dashboard + "/messages", json={"text": "Đổi tiêu đề thành " + title, "expected_version": 0}).json()
    assert changed["result"]["total"] == 1300
    assert changed["plan"]["title"] == title and changed["plan"]["metric"] == "collected_cash"
    assert changed["plan"]["region"] == "Miền Bắc" and changed["plan"]["quarter"] == "Q2" and changed["plan"]["chart"] == "line"


def test_missing_join_identifies_tables_and_does_not_create_preview(clients):
    admin = clients[0]
    project = admin.post(BASE + "/projects", json={"name": "Missing join"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    source = admin.post(root + "/sources/sample").json()["id"]
    semantic = root + f"/sources/{source}/semantic"
    result = admin.post(semantic + "/messages", json={"revision": 0, "text": "bỏ quan hệ payments.booking_id đến bookings.booking_id"})
    assert result.status_code == 200
    assert admin.post(semantic + "/confirm", json={"revision": 1}).status_code == 200
    preview = admin.post(semantic + "/preview", json={"revision": 1, "metric_id": "collected_cash"})
    assert preview.status_code == 422
    assert "payments" in preview.json()["detail"]["message"] and "bookings" in preview.json()["detail"]["message"]
    dashboard_id = admin.post(root + "/dashboards", json={"name": "Cash", "source_id": source}).json()["id"]
    dashboard = root + "/dashboards/" + dashboard_id
    response = admin.post(dashboard + "/messages", json={"text": "Tiền đã thu"})
    assert response.status_code == 422 and "bookings" in response.json()["detail"]["message"]
    with workspace.database() as db:
        assert db.execute("SELECT version,draft FROM dashboards WHERE id=?", (dashboard_id,)).fetchone()["version"] == 0


def test_clarification_and_chat_survive_login(clients):
    admin = clients[0]
    project = admin.post(BASE + "/projects", json={"name": "Recovery"}).json()["id"]
    path = f"{BASE}/projects/{project}/dashboards"
    dashboard = admin.post(path, json={"name": "Revenue"}).json()["id"]
    path += "/" + dashboard
    response = admin.post(path + "/messages", json={"text": "Doanh thu miền Bắc quý 2"})
    assert response.json()["status"] == "clarification"
    assert admin.post(BASE + "/logout").status_code == 200
    assert admin.post(BASE + "/auth/login", json={"email": "admin@test.vn", "password": "password-1234"}).status_code == 200
    restored = admin.get(path).json()
    assert restored["clarification"] and len(restored["messages"]) == 2
    output = admin.post(path + "/messages", json={"text": "Tiền đã thu"}).json()
    assert output["result"]["total"] == 1300
    assert len(admin.get(path).json()["messages"]) == 4


def test_delete_conversation_removes_only_target_and_requires_editor(clients):
    admin, editor, viewer, outsider = clients
    project = admin.post(BASE + "/projects", json={"name": "History"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    for email, role in (("editor@test.vn", "editor"), ("viewer@test.vn", "viewer")):
        assert admin.put(root + "/members", json={"email": email, "role": role}).status_code == 200
    first = admin.post(root + "/dashboards", json={"name": "First"}).json()["id"]
    second = admin.post(root + "/dashboards", json={"name": "Second"}).json()["id"]
    path = root + "/dashboards/" + first
    assert admin.post(path + "/messages", json={"text": "Tiền đã thu"}).json()["ok"]
    assert admin.post(path + "/approve", json={"version": 1}).status_code == 200
    assert viewer.delete(path).status_code == 403
    assert outsider.delete(path).status_code == 403
    assert editor.delete(path).status_code == 200
    assert admin.get(path).status_code == 404
    assert admin.get(root + "/dashboards/" + second).status_code == 200
    with workspace.database() as db:
        for table in ("versions", "dashboard_messages", "clarifications", "dashboard_sources"):
            assert db.execute(f"SELECT COUNT(*) FROM {table} WHERE dashboard_id=?", (first,)).fetchone()[0] == 0


def test_delete_history_checks_scope_and_snapshot(clients):
    admin, _, viewer, outsider = clients
    project = admin.post(BASE + "/projects", json={"name": "Scope"}).json()["id"]
    other = admin.post(BASE + "/projects", json={"name": "Other"}).json()["id"]
    root = f"{BASE}/projects/{project}"
    default = admin.post(root + "/dashboards", json={"name": "Default"}).json()["id"]
    other_dashboard = admin.post(f"{BASE}/projects/{other}/dashboards", json={"name": "Other"}).json()["id"]
    with workspace.database() as db:
        db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?,?,?)", ("custom", project, "Custom", "postgresql", "", "{}", "public", 0))
        db.execute("INSERT INTO dashboards(id,project_id,title,version) VALUES(?,?,?,0)", ("linked", project, "Linked"))
        db.execute("INSERT INTO dashboard_sources VALUES(?,?,?)", ("linked", "custom", 1))
    endpoint = root + "/dashboards/delete-history"
    assert viewer.post(endpoint, json={"source_id": None, "dashboard_ids": [default]}).status_code == 403
    assert outsider.post(endpoint, json={"source_id": None, "dashboard_ids": [default]}).status_code == 403
    assert admin.post(endpoint, json={"source_id": None, "dashboard_ids": [default, other_dashboard]}).status_code == 409
    assert admin.post(endpoint, json={"source_id": None, "dashboard_ids": [default]}).json()["deleted"] == 1
    assert admin.get(root + "/dashboards/linked").status_code == 409  # source remains, with missing test model
    assert admin.get(f"{BASE}/projects/{other}/dashboards/{other_dashboard}").status_code == 200
    assert admin.post(endpoint, json={"source_id": "custom", "dashboard_ids": ["linked"]}).json()["deleted"] == 1
    with workspace.database() as db:
        assert db.execute("SELECT COUNT(*) FROM sources WHERE id='custom'").fetchone()[0] == 1


def test_source_credentials_are_encrypted_and_project_scoped(clients, monkeypatch):
    admin, editor, viewer, outsider = clients
    monkeypatch.setattr(get_settings(), "source_encryption_key", Fernet.generate_key().decode())
    pid = admin.post(BASE + "/projects", json={"name": "Sources"}).json()["id"]
    path = BASE + f"/projects/{pid}/sources"
    warehouse_port = int(psycopg.conninfo.conninfo_to_dict(get_settings().warehouse_dsn).get("port", 5432))
    payload = {"name": "Example", "host": "127.0.0.1", "port": warehouse_port,
               "database": "dashboard", "username": "dashboard_reader", "password": "local_reader",
               "schema_name": "public", "sslmode": "disable"}
    assert outsider.get(path).status_code == 403
    response = admin.post(path, json=payload)
    assert response.status_code == 200
    assert len(response.json()["metadata"]["tables"]) == 5
    assert "local_reader" not in response.text
    listing = admin.get(path)
    assert len(listing.json()) == 1 and "credentials" not in listing.text
    with workspace.database() as db:
        secret = db.execute("SELECT credentials FROM sources").fetchone()[0]
        assert "local_reader" not in secret and "127.0.0.1" not in secret
    assert viewer.get(path).status_code == 403
    semantic_path = path + "/" + response.json()["id"] + "/semantic"
    state = admin.get(semantic_path).json()
    assert state["revision"] == 0 and len(state["model"]["columns"]) > 0
    assert admin.post(semantic_path + "/confirm", json={"revision": 0}).status_code == 422
    model = state["model"]
    model["metrics"] = [{"id": "cash", "label": "Tiền thu", "unit": "triệu VND", "aggregation": "sum",
                         "column": {"table": "payments", "column": "amount_million"},
                         "dimensions": [{"table": "payments", "column": "quarter"}]}]
    assert admin.put(semantic_path, json={"revision": 0, "model": model}).json()["revision"] == 1
    preview = admin.post(semantic_path + "/preview", json={"revision": 1, "metric_id": "cash"})
    assert preview.status_code == 200 and preview.json()["value"] > 0
    assert "SUM" in preview.json()["sql"]
    assert admin.post(semantic_path + "/preview", json={"revision": 0, "metric_id": "cash"}).status_code == 409
    assert admin.put(semantic_path, json={"revision": 0, "model": model}).status_code == 409
    assert admin.post(semantic_path + "/confirm", json={"revision": 0}).status_code == 409
    assert admin.post(semantic_path + "/confirm", json={"revision": 1}).json()["version"] == 1
    reconnected = admin.post(path + "/" + response.json()["id"] + "/reconnect")
    assert reconnected.status_code == 200 and reconnected.json()["id"] == response.json()["id"]
    assert admin.get(semantic_path).json()["confirmed_version"] == 1
    assert outsider.post(path + "/" + response.json()["id"] + "/reconnect").status_code == 403
    with monkeypatch.context() as changes:
        changes.setattr(workspace, "inspect_schema", lambda *_args: {"tables": {}})
        assert admin.post(path + "/" + response.json()["id"] + "/reconnect").status_code == 409
    invalid_edit = admin.post(semantic_path + "/messages", json={"revision": 1, "text": "đổi tên bookings.quarter thành Quý; ẩn missing.field"})
    assert invalid_edit.status_code == 422
    assert admin.get(semantic_path).json()["revision"] == 1
    edited = admin.post(semantic_path + "/messages", json={"revision": 1, "text": "đổi tên bookings.quarter thành Quý; ẩn bookings.status"})
    assert edited.status_code == 200 and edited.json()["revision"] == 2
    assert next(col for col in edited.json()["model"]["columns"] if col["source"] == {"table": "bookings", "column": "quarter"})["label"] == "Quý"
    assert admin.post(semantic_path + "/messages", json={"revision": 1, "text": "ẩn bookings.status"}).status_code == 409
    assert outsider.get(semantic_path).status_code == 403
    dashboard = admin.post(BASE + f"/projects/{pid}/dashboards", json={"name": "Báo cáo", "source_id": response.json()["id"]}).json()["id"]
    dash_path = BASE + f"/projects/{pid}/dashboards/{dashboard}"
    result = admin.post(dash_path + "/messages", json={"text": "Tiền thu"})
    assert result.status_code == 200 and result.json()["result"]["total"] == preview.json()["value"]
    assert admin.post(dash_path + "/approve", json={"version": 1}).status_code == 200
    saved = admin.get(dash_path).json()
    assert saved["output"]["semantic_version"] == 1
    assert [message["text"] for message in saved["messages"]] == ["Tiền thu", result.json()["result"]["insight"]]
    filtered = admin.get(dash_path, params={"dimension_value": "Q2"})
    assert filtered.status_code == 200 and filtered.json()["output"]["result"]["dimension_value"] == "Q2"
    assert [item["label"] for item in filtered.json()["output"]["result"]["series"]] == ["Q2"]
    with monkeypatch.context() as changes:
        changes.setattr("src.services.semantic_query.inspect_connection", lambda *_args: {"tables": {}})
        assert admin.get(dash_path, params={"dimension_value": "Q2"}).status_code == 422
    assert admin.put(BASE + f"/projects/{pid}/members", json={"email": "viewer@test.vn", "role": "viewer", "region": "Miền Bắc"}).status_code == 200
    assert dashboard not in [item["id"] for item in viewer.get(BASE + f"/projects/{pid}").json()["dashboards"]]
    denied = viewer.get(dash_path)
    assert denied.status_code == 422
    assert "ánh xạ" in denied.json()["detail"]["message"] and "Miền Bắc" in denied.json()["detail"]["message"]
    with monkeypatch.context() as changes:
        import copy
        expanded = copy.deepcopy(response.json()["metadata"])
        expanded["tables"]["payments"].append({"table_name": "payments", "column_name": "new_column", "data_type": "text", "ordinal_position": 99, "is_nullable": "YES"})
        changes.setattr(workspace, "inspect_schema", lambda *_args: expanded)
        assert admin.post(path + "/" + response.json()["id"] + "/reconnect").json()["changed"] is True
        assert admin.post(BASE + f"/projects/{pid}/dashboards", json={"name": "Blocked", "source_id": response.json()["id"]}).status_code == 409
        assert admin.get(semantic_path).json()["revision"] == 3
        assert admin.post(path + "/" + response.json()["id"] + "/reconnect").json()["changed"] is False
        assert admin.get(semantic_path).json()["requires_revalidation"] is True
        assert admin.post(semantic_path + "/confirm", json={"revision": 3}).status_code == 200
        assert admin.get(semantic_path).json()["requires_revalidation"] is False


def test_workspace_permissions_and_versions(clients):
    admin, editor, viewer, outsider = clients
    pid = admin.post(BASE + "/projects", json={"name": "Sales"}).json()["id"]
    path = BASE + "/projects/" + pid
    for email, role in [("editor@test.vn", "editor"), ("viewer@test.vn", "viewer")]:
        assert (
            admin.put(
                path + "/members",
                json={"email": email, "role": role, "region": "Miền Bắc" if role == "viewer" else None},
            ).status_code
            == 200
        )
    assert outsider.get(path).status_code == 403
    assert outsider.get(BASE + "/projects").json() == []
    did = editor.post(path + "/dashboards", json={"name": "Cash"}).json()["id"]
    dash = path + "/dashboards/" + did
    assert viewer.post(path + "/dashboards", json={"name": "No"}).status_code == 403
    assert editor.post(dash + "/messages", json={"text": "tiền đã thu"}).json()["ok"]
    assert viewer.get(dash).json()["output"] is None
    assert editor.post(dash + "/approve", json={"version": 1}).status_code == 403
    assert admin.post(dash + "/approve", json={"version": 1}).status_code == 200
    output = viewer.get(dash).json()["output"]
    assert output["plan"]["region"] == "Miền Bắc"
    assert all(x["label"] == "Miền Bắc" for x in output["result"]["by_region"])
    assert viewer.get(dash + "?region=Miền Nam").status_code == 403
    assert editor.post(dash + "/messages", json={"text": "giá trị đặt mua"}).json()["version"] == 1
    assert viewer.get(dash).json()["output"]["version"] == 1
    assert admin.post(dash + "/approve", json={"version": 1}).status_code == 409
    assert (
        admin.put(path + "/members", json={"email": "editor@test.vn", "role": "editor", "approve": True}).status_code
        == 200
    )
    assert editor.post(dash + "/approve", json={"version": 2}).status_code == 200
    assert viewer.get(dash).json()["output"]["version"] == 2
    history = admin.get(dash).json()["history"]
    assert history[0]["approved_by"] == "editor@test.vn"
    assert (
        admin.put(path + "/members", json={"email": "editor@test.vn", "role": "editor", "approve": False}).status_code
        == 200
    )
    assert editor.post(dash + "/approve", json={"version": 2}).status_code == 403
    assert admin.put(path + "/members", json={"email": "admin@test.vn", "role": "viewer"}).status_code == 409
    assert outsider.get(dash).status_code == 403


def test_auth_and_persistence(clients):
    admin, *_ = clients
    assert TestClient(app).get(BASE + "/projects").status_code == 401
    assert (
        TestClient(app)
        .post(BASE + "/auth/login", json={"email": "admin@test.vn", "password": "wrong-password"})
        .status_code
        == 401
    )
    admin.post(BASE + "/projects", json={"name": "Persistent"})
    assert admin.post(BASE + "/logout").status_code == 200
    assert admin.get(BASE + "/projects").status_code == 401
    assert (
        admin.post(BASE + "/auth/login", json={"email": "admin@test.vn", "password": "password-1234"}).status_code
        == 200
    )
    assert admin.get(BASE + "/projects").json()[0]["name"] == "Persistent"


def test_clarification_survives_login_and_preserves_version(clients):
    admin, editor, *_ = clients
    pid = admin.post(BASE + "/projects", json={"name": "Sales"}).json()["id"]
    path = f"{BASE}/projects/{pid}"
    admin.put(path + "/members", json={"email": "editor@test.vn", "role": "editor"})
    did = admin.post(path + "/dashboards", json={"name": "Cash"}).json()["id"]
    dash = f"{path}/dashboards/{did}"
    reply = admin.post(dash + "/messages", json={"text": "Doanh thu miền Bắc quý 2", "expected_version": 0}).json()
    assert reply["status"] == "clarification"
    assert editor.get(dash).json()["clarification"] is None
    admin.post(BASE + "/logout")
    admin.post(BASE + "/auth/login", json={"email": "admin@test.vn", "password": "password-1234"})
    assert admin.get(dash).json()["clarification"] == reply["clarification"]
    preview = admin.post(dash + "/messages", json={"text": "Tiền đã thu", "expected_version": 0}).json()
    assert preview["version"] == 0
    assert preview["result"]["total"] == 1300
    assert admin.get(dash).json()["clarification"] is None
    assert editor.post(dash + "/messages", json={"text": "Số giao dịch", "expected_version": 1}).status_code == 409


def test_project_grouping_refinement_and_approval(clients, monkeypatch):
    from types import SimpleNamespace

    from src.agents import semantic_dashboard

    calls = []
    commands = iter(["booking_count theo projects.project_name", "miền Bắc"])

    class FakeModel:
        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            calls.append(messages)
            return semantic_dashboard.InterpretedTurn(command=next(commands))

    monkeypatch.setattr(semantic_dashboard, "get_settings", lambda: SimpleNamespace(llm_api_key="test"))
    monkeypatch.setattr(semantic_dashboard, "get_llm", lambda task: FakeModel())
    admin, _, viewer, _ = clients
    pid = admin.post(BASE + "/projects", json={"name": "Grouping"}).json()["id"]
    root = f"{BASE}/projects/{pid}"
    admin.put(root + "/members", json={"email": "viewer@test.vn", "role": "viewer", "region": "Miền Bắc"})
    source = admin.post(root + "/sources/sample").json()["id"]
    assert admin.post(f"{root}/sources/{source}/semantic/confirm", json={"revision": 0}).status_code == 200
    did = admin.post(root + "/dashboards", json={"name": "Bookings", "source_id": source}).json()["id"]
    path = f"{root}/dashboards/{did}"
    for step, text in enumerate(("Show bookings by project", "Only north")):
        reply = admin.post(path + "/messages", json={"text": text, "expected_version": 0}).json()
        assert reply["status"] == "clarification"
        assert viewer.get(path).json()["output"] is None
        assert admin.post(path + "/approve", json={"version": 1 if step == 0 else 2}).status_code == 409
        reply = admin.post(path + "/messages", json={"text": "Xác nhận cách hiểu", "expected_version": 0}).json()
        assert reply["version"] == 0
    assert len(calls) == 2
    assert reply["plan"]["group_by"] == {"table": "projects", "column": "project_name"}
    assert {p["label"]: p["value"] for p in reply["result"]["series"]} == {"Hà Nội Riverside": 3.0}
    assert admin.post(path + "/approve", json={"version": 1}).status_code == 200
    assert viewer.get(path).json()["output"]["plan"]["region"] == "Miền Bắc"
