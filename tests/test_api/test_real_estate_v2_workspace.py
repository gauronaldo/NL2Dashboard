"""End-to-end tests for Canonical Vietnam Real Estate Schema (`real_estate_v2`), Top-N, Ratio KPI, and RLS."""

from __future__ import annotations

import psycopg
import pytest
from fastapi.testclient import TestClient

from src.api import workspace
from src.config import get_settings
from src.main import app

BASE = "/api/v1/workspace"


def _real_estate_v2_ready() -> bool:
    try:
        with psycopg.connect(get_settings().warehouse_dsn, connect_timeout=3) as conn:
            conn.read_only = True
            row = conn.execute("SELECT COUNT(*) FROM real_estate_v2.listings").fetchone()
            return bool(row and row[0] > 0)
    except psycopg.Error:
        return False


@pytest.fixture
def re_v2_clients(tmp_path, monkeypatch):
    if not _real_estate_v2_ready():
        pytest.skip("PostgreSQL `real_estate_v2` schema not seeded on WAREHOUSE_DSN.")
    monkeypatch.setattr(workspace, "DB", tmp_path / "re_v2_ws.sqlite3")
    clients = []
    for name in ("owner", "viewer"):
        client = TestClient(app)
        res = client.post(
            f"{BASE}/auth/register",
            json={"email": f"{name}@re-v2.test", "password": "password-1234", "name": name},
        )
        assert res.status_code == 200
        clients.append(client)
    return clients


def test_real_estate_v2_workspace_full_5_step_flow_and_rls(re_v2_clients):
    owner, viewer = re_v2_clients

    # Step 2: Create project & connect Canonical Real Estate v2 sample
    pid = owner.post(f"{BASE}/projects", json={"name": "Real Estate VN"}).json()["id"]
    root = f"{BASE}/projects/{pid}"
    src = owner.post(f"{root}/sources/real_estate_v2")
    assert src.status_code == 200
    source_id = src.json()["id"]

    # Confirm semantic model and verify 3 Vietnam macro regions
    assert owner.post(f"{root}/sources/{source_id}/semantic/confirm", json={"revision": 0}).status_code == 200
    detail = owner.get(root).json()
    assert detail["available_regions"] == ["Miền Bắc", "Miền Trung", "Miền Nam"]

    # Assign viewer to `Miền Trung`
    assert owner.put(f"{root}/members", json={"email": "viewer@re-v2.test", "role": "viewer", "region": "Miền Trung"}).status_code == 200

    # Step 3 & 4: Create dashboard, verify weighted avg price/sqm ratio KPI & count_distinct listings
    did = owner.post(f"{root}/dashboards", json={"name": "Thị trường BĐS", "source_id": source_id}).json()["id"]
    dash = f"{root}/dashboards/{did}"

    with psycopg.connect(get_settings().warehouse_dsn) as conn:
        conn.read_only = True
        expected_ppsqm = float(
            conn.execute("SELECT SUM(price_million)::numeric / NULLIF(SUM(area_sqm)::numeric, 0) FROM real_estate_v2.listings").fetchone()[0]
        )
        expected_listings = int(conn.execute("SELECT COUNT(DISTINCT listing_id) FROM real_estate_v2.listings").fetchone()[0])

    turn1 = owner.post(f"{dash}/messages", json={"text": "Đơn giá/m² bình quân theo tháng", "expected_version": 0}).json()
    assert turn1["ok"] is True
    assert abs(turn1["result"]["total"] - expected_ppsqm) < 0.01
    assert turn1["result"]["time_scope"] == "06/2025 – 12/2025"
    assert turn1["plan"]["chart"] in ("line", "area")

    # Refinement: group by district with Top 5 in Miền Trung
    turn2 = owner.post(
        f"{dash}/messages",
        json={"text": "Đơn giá/m² bình quân theo quận/huyện Top 5 Miền Trung", "expected_version": 0},
    ).json()
    assert turn2["ok"] is True
    assert turn2["plan"]["metric"] == "avg_ppsqm"
    assert turn2["plan"]["region"] == "Miền Trung"
    assert len(turn2["result"]["series"]) == 5

    # Verify distinct listing_count across full country
    turn3 = owner.post(
        f"{dash}/messages",
        json={"text": "Số lượng tin rao toàn quốc", "expected_version": 0},
    ).json()
    assert turn3["ok"] is True
    assert int(turn3["result"]["total"]) == expected_listings

    # Step 5: Publish & Share frozen artifact scoped to Miền Trung
    assert owner.post(f"{dash}/approve", json={"version": 1}).status_code == 200
    share = owner.post(
        f"{dash}/shares",
        json={"share_type": "link", "scope_region": "Miền Trung", "expires_in_hours": 24},
    )
    assert share.status_code == 200
    token = share.json()["share_token"]
    shared = owner.get(f"{BASE}/shared/{token}").json()
    assert shared["frozen"] is True
    assert shared["scope_region"] == "Miền Trung"
    assert "messages" not in shared["artifact"]

    # Viewer scoped to Miền Trung cannot access Miền Bắc
    assert viewer.get(dash).status_code == 200
    assert viewer.get(dash, params={"region": "Miền Bắc"}).status_code == 403


def test_real_estate_v2_dynamic_filters_list_quarters_and_refilter_pinned_widgets(re_v2_clients):
    owner, viewer = re_v2_clients
    pid = owner.post(f"{BASE}/projects", json={"name": "Bộ lọc động"}).json()["id"]
    root = f"{BASE}/projects/{pid}"
    source_id = owner.post(f"{root}/sources/real_estate_v2").json()["id"]
    assert owner.post(f"{root}/sources/{source_id}/semantic/confirm", json={"revision": 0}).status_code == 200
    assert owner.put(f"{root}/members", json={"email": "viewer@re-v2.test", "role": "viewer", "region": "Miền Trung"}).status_code == 200
    did = owner.post(f"{root}/dashboards", json={"name": "Đơn giá", "source_id": source_id}).json()["id"]
    dash = f"{root}/dashboards/{did}"
    # metric_id keeps the turn deterministic (no LLM call).
    first = owner.post(f"{dash}/messages", json={"text": "Đơn giá/m² bình quân", "metric_id": "avg_ppsqm", "expected_version": 0}).json()
    assert first["ok"] is True

    with psycopg.connect(get_settings().warehouse_dsn) as conn:
        conn.read_only = True
        expected = [row[0] for row in conn.execute(
            "SELECT DISTINCT published_quarter FROM real_estate_v2.listings WHERE published_quarter IS NOT NULL ORDER BY 1")]
    assert owner.get(f"{dash}/filter-options").json() == {"quarters": expected}

    # A pinned widget follows the page filters instead of keeping its unfiltered numbers.
    assert owner.post(f"{dash}/widgets", json={"col_span": 1}).status_code == 200
    quarter = expected[-1]
    filtered = owner.get(dash, params={"quarter": quarter}).json()
    assert filtered["output"]["result"]["time_scope"] == f"{quarter}/2025"
    assert filtered["widgets"]
    assert {w["output"]["result"]["time_scope"] for w in filtered["widgets"]} == {f"{quarter}/2025"}
    by_region = owner.get(dash, params={"region": "Miền Bắc"}).json()
    assert {w["output"]["plan"]["region"] for w in by_region["widgets"]} == {"Miền Bắc"}

    missing = next((q for q in ("Q1", "Q2", "Q3", "Q4") if q not in expected), None)
    if missing:
        base_version = owner.get(dash).json()["output"]["version"]
        no_data_turn = owner.post(
            f"{dash}/messages",
            json={"text": f"Đơn giá/m² bình quân {missing}", "metric_id": "avg_ppsqm", "expected_version": base_version},
        ).json()
        assert no_data_turn["error"]["code"] == "no_data"
        assert no_data_turn["error"]["fallback"]["reason"] == "no_data"
        assert no_data_turn["error"]["fallback"]["scope_options"] == ["Cả năm"]
        assert owner.get(dash).json()["output"]["version"] == base_version

        no_data = owner.get(dash, params={"quarter": missing})
        assert no_data.status_code == 422
        assert no_data.json()["detail"]["code"] == "no_data"
        assert no_data.json()["detail"]["fallback"]["reason"] == "no_data"

    # Viewer filters stay inside their region, including the quarter options.
    version = owner.get(dash).json()["output"]["version"]
    assert owner.post(f"{dash}/approve", json={"version": version + 1}).status_code == 200
    with psycopg.connect(get_settings().warehouse_dsn) as conn:
        conn.read_only = True
        central = [row[0] for row in conn.execute(
            "SELECT DISTINCT l.published_quarter FROM real_estate_v2.listings l "
            "JOIN real_estate_v2.districts d USING (district_id) JOIN real_estate_v2.provinces p USING (province_id) "
            "JOIN real_estate_v2.regions r USING (region_id) WHERE r.region_name = 'Miền Trung' ORDER BY 1")]
    assert viewer.get(f"{dash}/filter-options").json() == {"quarters": central}
    viewed = viewer.get(dash, params={"quarter": quarter}).json()
    assert viewed["output"]["plan"]["region"] == "Miền Trung"
    assert all(w["output"]["plan"]["region"] == "Miền Trung" for w in viewed["widgets"])
    assert viewer.get(dash, params={"region": "Miền Bắc"}).status_code == 403


def test_real_estate_v2_explicit_quarter_and_region_comparisons(re_v2_clients):
    owner, viewer = re_v2_clients
    pid = owner.post(f"{BASE}/projects", json={"name": "So sánh có căn cứ"}).json()["id"]
    root = f"{BASE}/projects/{pid}"
    source_id = owner.post(f"{root}/sources/real_estate_v2").json()["id"]
    assert owner.post(f"{root}/sources/{source_id}/semantic/confirm", json={"revision": 0}).status_code == 200
    did = owner.post(f"{root}/dashboards", json={"name": "So sánh", "source_id": source_id}).json()["id"]
    dash = f"{root}/dashboards/{did}"

    with psycopg.connect(get_settings().warehouse_dsn) as conn:
        conn.read_only = True
        quarter_oracle = [
            (label, float(value))
            for label, value in conn.execute(
                """SELECT published_quarter,
                          SUM(price_million)::numeric / NULLIF(SUM(area_sqm)::numeric, 0)
                   FROM real_estate_v2.listings
                   WHERE published_quarter = ANY(%s)
                   GROUP BY published_quarter ORDER BY published_quarter""",
                (["Q2", "Q3"],),
            ).fetchall()
        ]
        region_oracle = [
            (label, float(value))
            for label, value in conn.execute(
                """SELECT r.region_name,
                          SUM(l.price_million)::numeric / NULLIF(SUM(l.area_sqm)::numeric, 0)
                   FROM real_estate_v2.listings l
                   JOIN real_estate_v2.districts d USING (district_id)
                   JOIN real_estate_v2.provinces p USING (province_id)
                   JOIN real_estate_v2.regions r USING (region_id)
                   WHERE r.region_name = ANY(%s)
                   GROUP BY r.region_name ORDER BY r.region_name""",
                (["Miền Bắc", "Miền Nam"],),
            ).fetchall()
        ]

    quarters = owner.post(
        f"{dash}/messages",
        json={"text": "So sánh Đơn giá/m² bình quân Q2 và Q3", "metric_id": "avg_ppsqm", "expected_version": 0},
    ).json()
    assert quarters.get("ok") is True, quarters
    assert quarters["plan"]["comparison_values"] == ["Q2", "Q3"]
    assert [point["label"] for point in quarters["result"]["series"]] == [label for label, _ in quarter_oracle]
    assert [point["value"] for point in quarters["result"]["series"]] == pytest.approx([value for _, value in quarter_oracle])
    assert quarters["result"]["time_scope"] == "Q2, Q3/2025"
    lowest_quarter = min(quarter_oracle, key=lambda item: item[1])[0]
    highest_quarter = max(quarter_oracle, key=lambda item: item[1])[0]
    assert f"Thấp nhất là {lowest_quarter}" in quarters["result"]["insight"]
    assert f"Cao nhất là {highest_quarter}" in quarters["result"]["insight"]

    regions = owner.post(
        f"{dash}/messages",
        json={
            "text": "So sánh Đơn giá/m² bình quân Miền Bắc với Miền Nam",
            "metric_id": "avg_ppsqm",
            "expected_version": 0,
        },
    ).json()
    assert regions["ok"] is True
    assert regions["plan"]["comparison_values"] == ["Miền Bắc", "Miền Nam"]
    assert [point["label"] for point in regions["result"]["series"]] == [label for label, _ in region_oracle]
    assert [point["value"] for point in regions["result"]["series"]] == pytest.approx([value for _, value in region_oracle])
    assert "Thấp nhất là" in regions["result"]["insight"]
    assert "Cao nhất là" in regions["result"]["insight"]

    assert owner.put(
        f"{root}/members",
        json={"email": "viewer@re-v2.test", "role": "editor", "region": "Miền Bắc"},
    ).status_code == 200
    forbidden = viewer.post(
        f"{dash}/messages",
        json={
            "text": "So sánh Đơn giá/m² bình quân Miền Bắc với Miền Nam",
            "metric_id": "avg_ppsqm",
            "expected_version": 0,
        },
    )
    assert forbidden.status_code == 403
    assert owner.get(dash).json()["output"]["version"] == 0


def test_real_estate_v2_widget_reorder_persists(re_v2_clients):
    owner, _ = re_v2_clients
    pid = owner.post(f"{BASE}/projects", json={"name": "Reorder widgets"}).json()["id"]
    root = f"{BASE}/projects/{pid}"
    source_id = owner.post(f"{root}/sources/real_estate_v2").json()["id"]
    sem = owner.get(f"{root}/sources/{source_id}/semantic").json()
    owner.post(f"{root}/sources/{source_id}/semantic/confirm", json={"revision": sem["revision"]})
    did = owner.post(f"{root}/dashboards", json={"name": "Multi", "source_id": source_id}).json()["id"]
    dash = f"{root}/dashboards/{did}"

    assert owner.post(f"{dash}/messages", json={"text": "Đơn giá/m² bình quân", "metric_id": "avg_ppsqm", "expected_version": 0}).json()["ok"] is True
    w1 = owner.post(f"{dash}/widgets", json={"title": "W1", "col_span": 1}).json()["widget"]["id"]
    w2 = owner.post(f"{dash}/widgets", json={"title": "W2", "col_span": 1}).json()["widget"]["id"]
    w3 = owner.post(f"{dash}/widgets", json={"title": "W3", "col_span": 2}).json()["widget"]["id"]

    res = owner.put(f"{dash}/widgets/reorder", json={"widget_ids": [w3, w1, w2]})
    assert res.status_code == 200
    assert [w["id"] for w in res.json()["widgets"]] == [w3, w1, w2]
    loaded = owner.get(dash).json()
    assert [w["id"] for w in loaded["widgets"]] == [w3, w1, w2]
