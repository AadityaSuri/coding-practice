# Level 2 of 4 — Activity failures and retries

Tool calls time out, LLM endpoints return 529s. Each run of a step is now an **attempt**, and failed attempts are retried with exponential backoff.

## Input additions

- A `STEP` line may have a field `fail=<n>` with `0 ≤ n ≤ 10` (default 0): the step's first `n` attempts fail; every later attempt succeeds.
- `config` may have `"retry": {"max_attempts": A, "base": b, "cap": c}` with `1 ≤ A ≤ 10`, `1 ≤ b ≤ 1000`, `b ≤ c ≤ 1,000,000`. Without it, `A = 1` (no retries).

## Attempts

Attempts are numbered 1, 2, 3, ... per step. Every attempt takes the step's `dur` and occupies a worker for that time, whether it succeeds or fails; the outcome is known when it ends.

When attempt `k` of a step fails at time `t`:

- if `k < A`, the step becomes ready again at `t + backoff(k)`, where `backoff(k) = min(b × 2^(k−1), c)`. It does not hold a worker while it waits.
- if `k = A`, the step has **failed** permanently. Every step that depends on it, directly or through other steps, is **cancelled** and never starts. Steps that don't depend on it keep running normally.

The instant rules from level 1 become: at each `t`, first every attempt ending at `t` finishes (successes complete their step; failures are handled as above), then steps whose backoff ends at `t` and steps whose dependencies are now all complete become ready, then dispatch by smallest id among **all** ready steps, retries included.

## Output changes

- `steps[id]` is `[start of the first attempt, end of the successful attempt]`, only for steps that completed.
- `makespan` is the time the last attempt of any step ended, successful or not.
- If at least one step failed, the status is `"FAILED"` and the result also has `"failed"` (ids of the failed steps) and `"cancelled"` (ids of the cancelled steps), both sorted by plain string order. When no step failed, the output is exactly as in level 1, with no extra keys.

`CYCLE` is still checked first and wins over everything else.

## Example 1

```python
orchestrate({"workers": 1, "retry": {"max_attempts": 3, "base": 2, "cap": 5}},
            ["STEP fetch tool dur=2 fail=2", "STEP summarize llm dur=3 after=fetch",
             "STEP notify tool dur=1"], [])
# -> {"status": "COMPLETED", "makespan": 15,
#     "steps": {"fetch": [0, 12], "notify": [2, 3], "summarize": [12, 15]}}
```

| time | event |
|---|---|
| 0 | `fetch` attempt 1 starts (`fetch` < `notify`) |
| 2 | attempt 1 fails, backoff 2 → ready at 4; `notify` starts |
| 3 | `notify` completes |
| 4 | `fetch` attempt 2 starts |
| 6 | attempt 2 fails, backoff min(4, 5) = 4 → ready at 10 |
| 10 | `fetch` attempt 3 starts, completes at 12; `summarize` runs 12-15 |

## Example 2

```python
orchestrate({"workers": 2, "retry": {"max_attempts": 2, "base": 3, "cap": 4}},
            ["STEP a tool dur=2 fail=5", "STEP b llm dur=1 after=a",
             "STEP c llm dur=1 after=b", "STEP d tool dur=6"], [])
# -> {"status": "FAILED", "makespan": 7, "steps": {"d": [0, 6]},
#     "failed": ["a"], "cancelled": ["b", "c"]}
```

`a` fails at 2, retries at 5 and fails for good at 7. `b` and `c` are cancelled; `d` is independent and completes.

When this level passes, open `level3.md`.
