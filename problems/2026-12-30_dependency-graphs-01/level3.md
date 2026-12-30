# Level 3 of 4 — Crash recovery by replaying history

The orchestrator crashed. Its event history survived (it is written durably before anything else happens), and a new orchestrator process starts at time `R`. It must pick up where the old one left off **without re-running work that already finished**: recorded results are replayed from the history, not re-executed. Read `THEORY.md` now if you haven't.

## Input additions

- `config` may have `"restart_at": R` (`0 ≤ R ≤ 10^9`) and `"lease": L` (`1 ≤ L ≤ 10^6`); they always come together. Without them, `history` is `[]` and everything behaves as in level 2.
- `history` is the recorded event log, oldest first. Each line is exactly `@<t> <EVENT> <step> <attempt>`, single spaces, with `EVENT` one of `STARTED`, `HEARTBEAT`, `COMPLETED`, `FAILED`.

Guarantees about the history: times never decrease and are all `≤ R`. Per step id, events follow the attempt life cycle: `STARTED k` (with `k` = 1, or right after `FAILED k−1`), then any number of `HEARTBEAT k`, then optionally `COMPLETED k` or `FAILED k`; nothing follows a `COMPLETED`; every attempt number is `≤ A`, and nothing follows `FAILED A`.

## Nondeterminism check

The workflow code may have been redeployed between the crash and the restart, so `workflow` can disagree with the history. Before resuming, walk the history in order. The first line that is either

- an event for a step id that isn't in the workflow, or
- a `STARTED` for a step some of whose `after` dependencies (per the current workflow) have no `COMPLETED` event on an **earlier** history line,

makes the restart impossible: return `{"error": "NONDETERMINISM", "line": i}`, where `i` is that line's 0-based index in `history`. `CYCLE` is still checked first.

## Rebuilding the state at R

If the history is consistent, the recorded events are taken as fact, even when they disagree with the current `dur` or `fail` values:

- `COMPLETED k` at `t`: the step completed at `t`. Its first attempt's start comes from the history too.
- `FAILED k` at `t`: handled as in level 2, except a retry can't start before the orchestrator is back: it becomes ready at `max(R, t + backoff(k))`. If `k = A`, the step failed at `t` and its dependents are cancelled.
- An attempt with a `STARTED` but no `COMPLETED`/`FAILED` is **in flight**. Its worker renews a lease with each heartbeat. Let `last` be the time of its latest `STARTED` or `HEARTBEAT` line. If `last + L > R`, the lease is live: the worker is still running it, it keeps its worker, and it ends at `max(start + dur, R)`, succeeding or failing by the `fail` rule. Otherwise (`last + L ≤ R`) the worker is presumed dead: the attempt counts as **failed at time R** (it uses up that attempt number), and is handled like any other failure at `R`.
- A step with no events whose dependencies have all completed is ready at `R`.

Then scheduling continues from instant `R` exactly as in level 2, with all `W` workers available apart from those held by live in-flight attempts (the history guarantees there are never more of those than workers). Attempts ending at `R` are processed at instant `R` like any other.

## Output

As in level 2. `steps[id]` uses the first attempt's start (from the history if it started there). `makespan` is the latest end of any attempt: recorded `COMPLETED`/`FAILED` times, dead attempts at `R`, and everything after.

## Constraints

From this level on, tests are large: workflow lines plus history lines total up to 200,000, with at most 200,000 `after` entries.

## Example 1

```python
orchestrate({"workers": 2, "retry": {"max_attempts": 3, "base": 2, "cap": 8},
             "restart_at": 10, "lease": 4},
            ["STEP plan llm dur=2", "STEP search tool dur=5 after=plan",
             "STEP browse tool dur=6 after=plan", "STEP answer llm dur=2 after=search,browse"],
            ["@0 STARTED plan 1", "@3 COMPLETED plan 1", "@3 STARTED browse 1",
             "@3 STARTED search 1", "@6 FAILED search 1", "@7 HEARTBEAT browse 1"])
# -> {"status": "COMPLETED", "makespan": 17,
#     "steps": {"plan": [0, 3], "browse": [3, 10], "search": [3, 15], "answer": [15, 17]}}
```

`plan` took 3 ms in the recorded run, and that result stands. `search`'s retry would be ready at 8 but waits for the restart at 10. `browse`'s lease runs to 7 + 4 = 11 > 10, so it is still running and ends at max(3 + 6, 10) = 10. At 10, `search` attempt 2 starts; `answer` runs 15-17.

## Example 2

```python
orchestrate({"workers": 1, "retry": {"max_attempts": 2, "base": 1, "cap": 1},
             "restart_at": 20, "lease": 5},
            ["STEP ingest tool dur=4", "STEP embed llm dur=3 after=ingest"],
            ["@0 STARTED ingest 1", "@4 COMPLETED ingest 1", "@4 STARTED embed 1",
             "@6 HEARTBEAT embed 1"])
# -> {"status": "COMPLETED", "makespan": 24, "steps": {"ingest": [0, 4], "embed": [4, 24]}}
```

`embed`'s lease expired at 11 ≤ 20: attempt 1 failed at 20, attempt 2 runs 21-24.

## Example 3

```python
orchestrate({"workers": 2, "restart_at": 5, "lease": 3},
            ["STEP plan llm dur=2", "STEP check-policy tool dur=1",
             "STEP act tool dur=2 after=plan,check-policy"],
            ["@0 STARTED plan 1", "@2 COMPLETED plan 1", "@2 STARTED act 1"])
# -> {"error": "NONDETERMINISM", "line": 2}
```

The new code put `check-policy` in front of `act`, but the recorded run already started `act`.

When this level passes, open `level4.md`.
