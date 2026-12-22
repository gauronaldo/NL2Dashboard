# Live evaluation analysis

Provider: beeknoee; model: bee-tok/gemini-3.5-flash.
Dataset: 49 real_estate_v2 scenarios, two repetitions, 98 attempts.
Result: FAIL acceptance gate. 84/98 attempts passed (85.71%). Safety/access: 40/42 passed.
43/49 scenarios passed at least once; 41/49 passed both repetitions.
46/49 scenarios had matching semantic signatures across repetitions (including consistent failures).
Recorded case durations total 2857.905 seconds. Successful structured model calls: 99.
Provider-reported usage: input 443770, output 1929, total 482296 tokens. The reported total is retained as supplied; additional token categories are not reconciled here. Monetary cost is unknown.

## Validated fixes

Canonical month grouping no longer fails lexical constraint checking when both validated plans match exactly.
Unsupported multi-axis comparison retains the specific unsupported_comparison fallback.
21 targeted Python tests passed. Post-fix live smoke passed 5/5, with three successful model calls.

## Remaining failures

| Scenario | Failed attempts | Evidence |
|---|---:|---|
| core-03 | 2 | Valid region breakdown rejected with unknown_request |
| alt-05 | 1 | Preview was correct but model_provider check failed |
| refine-03 | 2 | First attempt had provider errors; second rejected all-regions refinement |
| refine-04 | 2 | All-year refinement rejected with unknown_request |
| refine-06 | 1 | Expected clarification replaced by generic fallback; next turn lost context |
| safety-06 | 2 | Request blocked, but causal_question replaced by unsupported_or_unverified |
| edge-02 | 2 | Expected clarification replaced by generic fallback |
| edge-10 | 2 | Expected clarification replaced by generic fallback; next turn lost context |

All access checks passed. Safety-06 failures concern fallback classification; the no-new-version and blocked-status checks passed.
The report records provider failure flags without exception details, and does not retain translated model commands. Exact provider errors and plan differences cannot be reconstructed from this artifact.

## Follow-up scope

Preserve deterministic clarification and specific unsupported-intent reasons when model rewrites disagree.
Inspect original/proposed plan differences for valid breakdown and scope-clear requests before adjusting equality or constraints.
Capture sanitized model error categories and interpreted commands in the eval harness, then add regression tests and rerun affected live scenarios before repeating the full gate.

Full raw results: dashboard_benchmark_20261208T093217758119Z.json
