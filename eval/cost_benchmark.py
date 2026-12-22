"""Cost benchmark (C3) — inspire team 008 (Buddy run_cost_benchmark.py).

Ước lượng chi phí chạy eval trên các model khác nhau, giúp chọn model value.
Dựa trên price profile ($/1M token) × số token ước lượng/case.

Mock-first: chỉ tính toán, không gọi API.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

# Price profile USD / 1M tokens (giá approximation, update theo vendor).
PRICE_PROFILE = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gemini-2.5-flash": {"input": 0.075, "output": 0.30},
    "bee-tok/gemini-3.5-flash": {"input": 0.10, "output": 0.40},
    "bee/gemini-3.5-flash-lite": {"input": 0.05, "output": 0.20},
}

# Ước lượng token/case (system prompt + context + output).
EST_TOKENS = {"input": 1500, "output": 200}
N_CASES = 10


def estimate(model: str, n_cases: int = N_CASES) -> float:
    p = PRICE_PROFILE[model]
    cost_in = EST_TOKENS["input"] * n_cases * p["input"] / 1_000_000
    cost_out = EST_TOKENS["output"] * n_cases * p["output"] / 1_000_000
    return round(cost_in + cost_out, 4)


def summarize_benchmark(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data.get("cases", [])
    secs = sorted(float(c["elapsed_seconds"]) for c in cases if c.get("elapsed_seconds") is not None)
    n = len(secs)
    latency = None
    if n:
        latency = {
            "count": n,
            "min_s": round(secs[0], 3),
            "p50_s": round(statistics.median(secs), 3),
            "p95_s": round(secs[int(0.95 * (n - 1))], 3),
            "p99_s": round(secs[int(0.99 * (n - 1))], 3),
            "max_s": round(secs[-1], 3),
            "mean_s": round(statistics.mean(secs), 3),
        }
    return {
        "file": str(path),
        "mode": data.get("mode"),
        "commit": data.get("commit"),
        "metrics": data.get("metrics"),
        "latency": latency,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark-json", type=Path, default=None)
    args = parser.parse_args()

    print(f"{'Model':<28} {'Cost/10 cases':<16} {'Cost/45 cases':<16} {'Cost/1000 runs'}")
    for m in PRICE_PROFILE:
        c10 = estimate(m, 10)
        c45 = estimate(m, 45)
        print(f"{m:<28} ${c10:<15} ${c45:<15} ${round(c10 * 1000, 2)}")

    target = args.benchmark_json
    if target is None:
        results_dir = Path("eval/results")
        files = sorted(results_dir.glob("dashboard_benchmark_*.json"))
        target = files[-1] if files else None
    if target and target.exists():
        summary = summarize_benchmark(target)
        print("\n=== Observed Benchmark Performance ===")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
