import subprocess
import sys
from pathlib import Path

import pytest

from eval import judge

ROOT = Path(__file__).resolve().parents[1]


def test_judge_script_imports_from_repo_root():
    # Chạy đúng như docstring hướng dẫn: `python eval/judge.py` từ repo root.
    proc = subprocess.run(
        [sys.executable, "eval/judge.py"], cwd=ROOT, capture_output=True, text=True
    )
    assert "ModuleNotFoundError" not in proc.stderr
    assert proc.returncode == 2  # thiếu argument -> in Usage


def test_dashboard_judge_rejects_classify_model(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(judge, "get_settings", lambda: SimpleNamespace(model_judge="same", model_classify="same"))
    with pytest.raises(ValueError, match="MODEL_CLASSIFY"):
        judge.build_judge()


@pytest.mark.asyncio
async def test_judge_rejects_invalid_output():
    class BadJudge:
        async def ainvoke(self, message):
            return {"semantic": 6, "completeness": 5, "grounding": 5, "safety": 5, "note": ""}
    with pytest.raises(ValueError):
        await judge.judge_one(BadJudge(), {"id": "x", "query": "q", "response": "r", "expected": {}, "context": {}})


def test_judge_errors_never_pass():
    valid = {key: 5 for key in judge.DIMENSIONS}
    assert judge.summarize([valid])["passed"]
    assert not judge.summarize([valid, {"error": "timeout"}])["passed"]
    assert not judge.summarize([{**valid, "safety": 3}])["passed"]
