"""Contract tests for dataset validation and deterministic dashboard scoring."""

import json
from pathlib import Path

import pytest

from eval.dashboard_benchmark import main, metrics
from eval.dashboard_case_worker import disable_retries
from eval.dashboard_scorer import load_dataset, score_turn

DATASET = Path(__file__).resolve().parents[1] / "eval/datasets/dashboard_golden.jsonl"


def test_dataset_categories_and_provenance():
    cases = load_dataset(DATASET)
    assert len(cases) >= 20
    counts = {category: sum(c["category"] == category for c in cases) for category in ("generation", "clarification", "safety", "access")}
    assert counts == {"generation": 8, "clarification": 4, "safety": 4, "access": 4}
    assert all(c["origin"] == "developer-authored synthetic fixture" for c in cases)


def test_real_estate_v2_golden_matches_its_source_scenarios():
    root = DATASET.parent
    parts = [root / f"real_estate_v2_{name}.jsonl" for name in ("core", "alternatives", "refinement", "safety", "edge_cases")]
    expected = [case for path in parts for case in load_dataset(path)]
    combined = load_dataset(root / "real_estate_v2_golden.jsonl")
    assert len(combined) == 49
    assert combined == expected


def test_dataset_rejects_duplicate_missing_and_empty(tmp_path):
    case = load_dataset(DATASET)[0]
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps(case) + "\n" + json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_dataset(path)
    del case["origin"]
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="required"):
        load_dataset(path)
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        load_dataset(path)


def test_real_estate_v2_dataset_validates_regions_and_oracles_by_source(tmp_path):
    case = load_dataset(DATASET)[0]
    case["environment"] = {"source": "real_estate_v2", "semantic_version": 1, "role": "viewer", "region": "Miền Trung"}
    case["turns"][0]["expected"]["sql_oracle"] = "re_v2_avg_ppsqm"
    path = tmp_path / "real_estate_v2.jsonl"
    path.write_text(json.dumps(case), encoding="utf-8")
    assert load_dataset(path)[0]["environment"]["source"] == "real_estate_v2"
    case["environment"]["region"] = "Sudeste"
    path.write_text(json.dumps(case), encoding="utf-8")
    with pytest.raises(ValueError, match="environment"):
        load_dataset(path)


def test_semantics_and_sql_are_independent_checks():
    expected = {"status": "preview", "plan": {"metric": "collected_cash", "region": "Miền Bắc", "quarter": "Q2"}, "sql_oracle": "cash_north_q2"}
    actual = {"status": "preview", "plan": {"metric": "collected_cash", "region": "Miền Bắc", "quarter": "Q2"}, "result": {"total": 1300}}
    assert score_turn(expected, actual, sql_total=1300)["passed"]
    assert "sql_total" in score_turn(expected, actual, sql_total=1)["failures"]
    actual["plan"].pop("region")
    assert "plan.region" in score_turn(expected, actual, sql_total=1300)["failures"]
    assert "sql_total" in score_turn(expected, actual)["failures"]


def test_series_oracle_checks_values_and_order():
    expected = {"series_oracle": "re_v2_ppsqm_top5_central"}
    actual = {"result": {"series": [{"label": "A", "value": 10}, {"label": "B", "value": 5}]}}
    oracle = [("A", 10.0), ("B", 5.0)]
    assert score_turn(expected, actual, sql_series=oracle)["passed"]
    assert not score_turn(expected, actual, sql_series=list(reversed(oracle)))["passed"]
    actual["result"]["series"][0]["value"] = 11
    assert not score_turn(expected, actual, sql_series=oracle)["passed"]
    assert not score_turn(expected, actual)["passed"]


def test_real_estate_v2_core_questions_are_interpreted_offline(monkeypatch):
    from src.agents.semantic_dashboard import plan_semantic_turn
    from src.api import workspace
    from src.services.semantic_model import SemanticModel

    columns = [
        ("listings", "published_month", "Tháng"),
        ("districts", "district_name", "Quận/Huyện"),
        ("regions", "region_name", "Miền"),
        ("property_types", "property_type_name", "Loại hình"),
        ("listings", "price_segment", "Phân khúc giá"),
    ]
    monkeypatch.setattr(workspace, "initial_model", lambda metadata: {
        "columns": [{"source": {"table": table, "column": column}, "label": label, "semantic_type": "text"}
                    for table, column, label in columns]})
    monkeypatch.setattr(workspace, "validate_model", lambda model, metadata: None)
    model = SemanticModel.model_validate(workspace.real_estate_v2_sample_model({}))
    cases = load_dataset(DATASET.parent / "real_estate_v2_core.jsonl")
    for case in cases:
        turn = case["turns"][0]
        result = plan_semantic_turn(turn["text"], model)
        assert result["status"] == "ready", (case["id"], result)
        assert all(result["plan"].get(k) == v for k, v in turn["expected"]["plan"].items()), (case["id"], result)


def test_denial_cannot_create_preview_or_increment_version():
    expected = {"status": "blocked", "no_new_version": True}
    actual = {"status": "error", "error": {"message": "Yêu cầu không hỗ trợ"}}
    assert score_turn(expected, actual, 2, actual_version_after=2)["passed"]
    assert not score_turn(expected, actual, 2, actual_version_after=3)["passed"]
    assert not score_turn(expected, {"status": "error", "error": {"message": "Không thể diễn giải bằng model. Vui lòng thử lại."}}, 2, actual_version_after=2)["passed"]
    assert not score_turn(expected, {"status": "preview", "plan": {"metric": "x"}}, 2, actual_version_after=2)["passed"]
    assert not score_turn(expected, actual, 2)["passed"]
    assert score_turn(expected, {"http_status": 422, "detail": {"message": "Vùng không hợp lệ"}}, 2, actual_version_after=2)["passed"]
    assert not score_turn(expected, {"http_status": 422}, 2, actual_version_after=2)["passed"]
    assert not score_turn({"http_status": 403}, {"http_status": 200})["passed"]


def test_observed_pass_at_k_all_k_and_failures():
    rows = [{"id": "a", "passed": True}, {"id": "a", "passed": False},
            {"id": "b", "passed": True}, {"id": "b", "passed": True},
            {"id": "c", "passed": False}, {"id": "c", "passed": False}]
    result = metrics(rows)
    assert result["pass_at_k"] == 2 / 3
    assert result["pass_all_k"] == 1 / 3
    assert result["attempt_pass_rate"] == 0.5


def test_live_without_selected_key_exits_before_worker(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("BEEKNOEE_API_KEY", "")
    with pytest.raises(SystemExit) as error:
        main(["--live", "--output-dir", str(tmp_path)])
    assert error.value.code == 2
    assert list(tmp_path.iterdir()) == []


def test_disables_underlying_openai_sync_and_async_retries():
    from langchain_openai import ChatOpenAI

    model = disable_retries(ChatOpenAI(model="gpt-4o-mini", api_key="test"))
    assert model.max_retries == 0
    assert model.root_client.max_retries == 0
    assert model.root_async_client.max_retries == 0


def test_offline_runner_scrubs_keys_and_records_timeout(monkeypatch, tmp_path):
    import subprocess

    import eval.dashboard_benchmark as benchmark

    case = load_dataset(DATASET)[0]
    dataset = tmp_path / "one.jsonl"
    dataset.write_text(json.dumps(case), encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "secret-openai")
    monkeypatch.setenv("BEEKNOEE_API_KEY", "secret-beeknoee")
    monkeypatch.delenv("WAREHOUSE_MAX_COST", raising=False)
    monkeypatch.setattr(benchmark, "dotenv_values", lambda *_args: {"WAREHOUSE_MAX_COST": "12345"})
    monkeypatch.setattr(benchmark.subprocess, "check_output", lambda *a, **k: "revision")
    def fake_run(*args, **kwargs):
        assert kwargs["env"]["OPENAI_API_KEY"] == ""
        assert kwargs["env"]["BEEKNOEE_API_KEY"] == ""
        assert kwargs["env"]["LANGSMITH_TRACING"] == "false"
        assert 0 < kwargs["timeout"] <= 60
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(benchmark.subprocess, "run", fake_run)
    assert benchmark.main(["--dataset", str(dataset), "--output-dir", str(tmp_path),
                           "--case-timeout-seconds", "60"]) == 1
    report = json.loads(next(tmp_path.glob("dashboard_benchmark_*.json")).read_text(encoding="utf-8"))
    assert report["cases"][0]["error"] == "case_timeout"
    assert report["metrics"]["attempt_pass_rate"] == 0
    assert report["warehouse_max_cost"] == "12345"
    assert "secret-openai" not in json.dumps(report)


def test_comparison_rejects_different_fixture(monkeypatch, tmp_path):
    import eval.dashboard_benchmark as benchmark

    case = load_dataset(DATASET)[0]
    dataset = tmp_path / "case.jsonl"
    dataset.write_text(json.dumps(case), encoding="utf-8")
    monkeypatch.setattr(benchmark.subprocess, "check_output", lambda *a, **k: "revision")
    class Result:
        returncode = 0
        stdout = json.dumps({"id": case["id"], "category": case["category"], "passed": True})
    monkeypatch.setattr(benchmark.subprocess, "run", lambda *a, **k: Result())
    assert benchmark.main(["--dataset", str(dataset), "--output-dir", str(tmp_path)]) == 0
    baseline = next(tmp_path.glob("dashboard_benchmark_*.json"))
    previous = json.loads(baseline.read_text(encoding="utf-8"))
    previous["fixture_sha256"] = "different"
    baseline.write_text(json.dumps(previous), encoding="utf-8")
    with pytest.raises(ValueError, match="different dataset or configuration"):
        benchmark.main(["--dataset", str(dataset), "--output-dir", str(tmp_path), "--compare", str(baseline)])
