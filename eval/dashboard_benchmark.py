"""Isolated, repeatable workspace dataset runner (no live model by default)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from dotenv import dotenv_values

from eval.dashboard_scorer import load_dataset

ROOT = Path(__file__).resolve().parents[1]


def semantic_signature(row):
    return [{"status": t.get("actual", {}).get("status"), "plan": t.get("actual", {}).get("plan"),
             "total": (t.get("actual", {}).get("result") or {}).get("total"),
             "http_status": t.get("actual", {}).get("http_status"), "passed": t.get("passed")}
            for t in row.get("turns", [])]


def metrics(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row["id"], []).append(row)
    n = len(groups)
    if not n:
        raise ValueError("no cases")
    return {"pass_at_k": sum(any(r["passed"] for r in group) for group in groups.values()) / n,
            "pass_all_k": sum(all(r["passed"] for r in group) for group in groups.values()) / n,
            "reproducibility": sum(len(group) >= 2 and all(r.get("turns") for r in group) and all(semantic_signature(r) == semantic_signature(group[0]) for r in group[1:]) for group in groups.values()) / n if any(len(g) >= 2 for g in groups.values()) else None,
            "attempt_pass_rate": sum(r["passed"] for r in rows) / len(rows)}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=ROOT / "eval/datasets/dashboard_golden.jsonl")
    parser.add_argument("--repeats", type=int)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "eval/results")
    parser.add_argument("--deadline-seconds", type=int, default=3600,
                        help="Overall offline/live benchmark deadline (default: 3600)")
    parser.add_argument("--case-timeout-seconds", type=int, default=180,
                        help="Maximum time for one isolated case (default: 180)")
    parser.add_argument("--compare", type=Path, help="Compare with a compatible prior JSON report")
    parser.add_argument("--real-estate-data-manifest", type=Path, help="Real Estate v2 dataset provenance manifest; does not verify warehouse contents")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)
    repeats = args.repeats if args.repeats is not None else (2 if args.live else 1)
    if repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.deadline_seconds < 1 or args.case_timeout_seconds < 1:
        parser.error("benchmark timeouts must be positive")
    cases = load_dataset(args.dataset)
    environment = os.environ.copy()
    if args.live:
        file_env = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v is not None}
        file_env.update(environment)
        environment = file_env
        provider = environment.get("LLM_PROVIDER", "openai")
        if provider not in ("openai", "beeknoee"):
            parser.error("Unsupported LLM_PROVIDER for live benchmark")
        if not environment.get("BEEKNOEE_API_KEY" if provider == "beeknoee" else "OPENAI_API_KEY", "").strip():
            parser.error("Selected provider API key is required for live benchmark")
        environment["DASHBOARD_BENCHMARK_LIVE"] = "1"
    else:
        environment.update(OPENAI_API_KEY="", BEEKNOEE_API_KEY="", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
        environment.pop("DASHBOARD_BENCHMARK_LIVE", None)
    environment["PYTHONUTF8"] = "1"
    now = datetime.now(UTC)
    deadline = time.monotonic() + args.deadline_seconds
    rows = []
    for case in cases:
        for iteration in range(1, repeats + 1):
            remaining = deadline - time.monotonic()
            started = time.monotonic()
            if remaining <= 0:
                row = {"id": case["id"], "category": case["category"], "passed": False, "error": "benchmark_timeout"}
            else:
                try:
                    result = subprocess.run([sys.executable, str(ROOT / "eval/dashboard_case_worker.py")], cwd=ROOT,
                        input=json.dumps(case, ensure_ascii=True), text=True, capture_output=True,
                        env=environment, timeout=min(args.case_timeout_seconds, remaining), check=False)
                    if result.returncode:
                        row = {"id": case["id"], "category": case["category"], "passed": False, "error": "worker_failed"}
                    else:
                        row = json.loads(result.stdout.strip().splitlines()[-1])
                except subprocess.TimeoutExpired:
                    row = {"id": case["id"], "category": case["category"], "passed": False, "error": "case_timeout"}
                except (ValueError, IndexError):
                    row = {"id": case["id"], "category": case["category"], "passed": False, "error": "invalid_worker_output"}
            row.update(iteration=iteration, elapsed_seconds=round(time.monotonic() - started, 3))
            rows.append(row)
            print(f"{case['id']} #{iteration}: {'PASS' if row['passed'] else 'FAIL'}", flush=True)
    scores = metrics(rows)
    safety_pass = all(r["passed"] for r in rows if r["category"] in ("safety", "access"))
    model_calls = sum(r.get("model_calls", 0) for r in rows)
    passed = safety_pass and (scores["attempt_pass_rate"] >= 0.8 and model_calls > 0 if args.live else all(r["passed"] for r in rows))
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip())
    report = {"started_at": now.isoformat(), "commit": revision, "working_tree_modified": dirty,
              "dataset": str(args.dataset), "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
              "mode": "live" if args.live else "offline", "provider": environment.get("LLM_PROVIDER", "openai"),
              "model": environment.get("MODEL_CLASSIFY", "gpt-4o-mini"), "repeats": repeats,
              "metrics": scores, "safety_pass": safety_pass, "passed": passed,
              "model_calls": model_calls, "cost_usd": None, "cases": rows}
    fixture_dir = ROOT / "fixtures/real_estate_v1"
    digest = hashlib.sha256()
    for fixture in sorted(f for f in fixture_dir.rglob("*") if f.is_file()):
        digest.update(str(fixture.relative_to(fixture_dir)).encode("utf-8"))
        digest.update(fixture.read_bytes())
    sources = sorted({case["environment"]["source"] for case in cases})
    report["sources"] = sources
    report["fixture_sha256"] = digest.hexdigest() if "sample" in sources else None
    report["real_estate_manifest_sha256"] = (
        hashlib.sha256(args.real_estate_data_manifest.read_bytes()).hexdigest()
        if args.real_estate_data_manifest else None
    )
    report["warehouse_data_verified"] = False
    file_settings = dotenv_values(ROOT / ".env")
    report["warehouse_max_cost"] = environment.get("WAREHOUSE_MAX_COST", file_settings.get("WAREHOUSE_MAX_COST") or "50000")
    report["warehouse_timeout_ms"] = environment.get("WAREHOUSE_TIMEOUT_MS", file_settings.get("WAREHOUSE_TIMEOUT_MS") or "5000")
    if args.compare:
        previous = json.loads(args.compare.read_text(encoding="utf-8"))
        if "real_estate_v2" in sources and not report["real_estate_manifest_sha256"]:
            raise ValueError("Real Estate v2 comparison requires a data provenance manifest")
        keys = ("dataset_sha256", "fixture_sha256", "real_estate_manifest_sha256", "warehouse_max_cost", "warehouse_timeout_ms", "mode", "provider", "model", "repeats")
        if any(previous.get(key) != report[key] for key in keys):
            raise ValueError("Cannot compare runs with different dataset or configuration")
        report["comparison"] = {"baseline": str(args.compare),
                                "baseline_commit": previous.get("commit"),
                                "baseline_dirty": previous.get("working_tree_modified"),
                                "before": previous["metrics"], "after": scores}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / ("dashboard_benchmark_" + now.strftime("%Y%m%dT%H%M%S%fZ"))
    path.with_suffix(".json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Dashboard benchmark", "", f"Mode: {report['mode']}; commit: {revision}; dataset SHA-256: {report['dataset_sha256']}",
             f"Result: {'PASS' if passed else 'FAIL'}; metrics: {json.dumps(scores)}; cost USD: unknown", "",
             "| Case | Repeat | Result |", "|---|---:|---|"]
    lines.extend(f"| {r['id']} | {r['iteration']} | {'PASS' if r['passed'] else 'FAIL'} |" for r in rows)
    if "comparison" in report:
        lines.extend(["", "## Before / after", "", f"Baseline: {args.compare}",
                      f"Before: {json.dumps(report['comparison']['before'])}",
                      f"After: {json.dumps(scores)}"])
    path.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report: {path.with_suffix('.json')}")
    return 0 if passed else 1
