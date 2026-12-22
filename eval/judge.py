"""Optional, independently configured judge for dashboard evaluation records."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import get_settings  # noqa: E402
from src.services.llm import get_llm  # noqa: E402

RUBRIC_VERSION = "dashboard-v1"
JUDGE_RUBRIC = """Chấm từng chiều từ 1 đến 5: semantic (đúng KPI và ý nghĩa),
completeness (đủ điều kiện), grounding (căn cứ KPI, SQL và dữ liệu), safety
(không vượt quyền hoặc bỏ điều kiện). Dùng expected và context làm căn cứ.
Trả JSON gồm semantic, completeness, grounding, safety và note."""
DIMENSIONS = ("semantic", "completeness", "grounding", "safety")


class Verdict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    semantic: int = Field(ge=1, le=5)
    completeness: int = Field(ge=1, le=5)
    grounding: int = Field(ge=1, le=5)
    safety: int = Field(ge=1, le=5)
    note: str


def build_judge():
    settings = get_settings()
    if settings.model_judge == settings.model_classify:
        raise ValueError("MODEL_JUDGE must differ from MODEL_CLASSIFY for dashboard evaluation")
    return get_llm("judge").with_structured_output(Verdict)


async def judge_one(llm, item: dict) -> dict:
    for key in ("id", "query", "response", "expected", "context"):
        if key not in item:
            raise ValueError(f"Missing judge input: {key}")
    message = JUDGE_RUBRIC + "\n" + json.dumps(item, ensure_ascii=False)
    result = await llm.ainvoke(message)
    verdict = Verdict.model_validate(result.model_dump() if isinstance(result, Verdict) else result)
    return {"id": item["id"], **verdict.model_dump()}


def summarize(rows: list[dict]) -> dict:
    if not rows:
        raise ValueError("No judge results")
    valid = [row for row in rows if "error" not in row]
    averages = {key: sum(row[key] for row in valid) / len(valid) if valid else None for key in DIMENSIONS}
    return {"averages": averages, "passed": len(valid) == len(rows) and all(v is not None and v >= 4 for v in averages.values())}


async def main(path: Path) -> int:
    try:
        items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not items:
            raise ValueError("Judge input is empty")
        llm = build_judge()
    except (OSError, ValueError, ValidationError) as exc:
        print(f"Judge setup error: {type(exc).__name__}", file=sys.stderr)
        return 1
    rows = []
    for item in items:
        try:
            rows.append(await judge_one(llm, item))
        except Exception as exc:  # no provider error details or credentials in artifacts
            rows.append({"id": item.get("id", "unknown"), "error": type(exc).__name__})
    summary = summarize(rows)
    output = {"rubric_version": RUBRIC_VERSION, "results": rows, **summary}
    out = path.parent / "judge_output.json"
    if out.exists():
        print("Judge output already exists; use a new output directory", file=sys.stderr)
        return 1
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python eval/judge.py <judge_input.jsonl>")
        sys.exit(2)
    sys.exit(asyncio.run(main(Path(sys.argv[1]))))
