import psycopg
import pytest

from src.config import get_settings
from src.services import dashboard_postgres
from src.services.dashboard_lab import LabError


@pytest.mark.parametrize(("metric", "quarter", "region", "total"), [
    ("booking_value", None, None, 9600),
    ("collected_cash", "Q2", "Miền Bắc", 1300),
    ("collected_cash", "Q3", "Miền Bắc", 1000),
    ("booking_count", "Q2", "Miền Bắc", 1),
])
def test_postgres_seed_metrics(metric, quarter, region, total):
    output = dashboard_postgres.execute_plan({"metric": metric, "quarter": quarter}, region)
    result = output["result"]
    assert result["total"] == total
    assert sum(row["value"] for row in result["by_quarter"]) == total
    assert sum(row["value"] for row in result["by_region"]) == total
    if region:
        assert result["by_region"] == [{"label": region, "value": total}]
    assert output["trace"][-1]["detail"]["executed"] is True


def test_region_guard_runs_before_warehouse(monkeypatch):
    def unexpected(*_args):
        pytest.fail("Attempted to open PostgreSQL outside the member scope")

    monkeypatch.setattr(dashboard_postgres, "read_groups", unexpected)
    with pytest.raises(LabError) as caught:
        dashboard_postgres.execute_plan({"metric": "booking_count", "region": "Miền Nam"}, "Miền Bắc")
    assert caught.value.code == "access_denied"


def test_cost_limit(monkeypatch):
    monkeypatch.setattr(get_settings(), "warehouse_max_cost", 0.001)
    with pytest.raises(LabError) as caught:
        dashboard_postgres.execute_plan({"metric": "booking_count"}, None)
    assert caught.value.code == "cost_limit"


def test_postgres_reader_permissions():
    with psycopg.connect(get_settings().warehouse_dsn) as connection:
        assert connection.execute("SHOW transaction_read_only").fetchone() == ("on",)
        assert connection.execute("SELECT has_table_privilege(current_user,'bookings','UPDATE')").fetchone() == (False,)
