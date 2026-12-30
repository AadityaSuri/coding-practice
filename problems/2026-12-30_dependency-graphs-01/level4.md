# Level 4 of 4 — Task queues per step kind

Human approvals and GPU-backed LLM calls shouldn't compete with cheap tool calls for the same workers. Steps are now routed to **task queues** by kind, each with its own worker pool.

## Input addition

`config` may have `"queues": {kind: workers, ...}` (lowercase kinds, `1 ≤ workers ≤ 1000` each). A step whose kind is a key of `queues` runs only on that queue's workers. Every other step runs on the shared pool of `config["workers"]` workers. Without `queues`, everything behaves as in level 3.

## Scheduling changes

Each pool dispatches independently: at every instant, after attempts end and steps become ready (exactly as before), each pool starts its own ready steps on its own free workers, smallest id first. A step waiting for its queue never takes a shared worker, and the other way round. Retries go back to the step's own pool. After a restart, a live in-flight attempt holds a worker of its step's pool (the history guarantees no pool is over-committed).

All the rules of levels 1-3 still apply, at the same scale (up to 200,000 lines in total).

## Example 1

```python
orchestrate({"workers": 1, "queues": {"llm": 1}},
            ["STEP a llm dur=3", "STEP b llm dur=2", "STEP c tool dur=2", "STEP d tool dur=1 after=a"],
            [])
# -> {"status": "COMPLETED", "makespan": 5,
#     "steps": {"a": [0, 3], "b": [3, 5], "c": [0, 2], "d": [3, 4]}}
```

At 0 the `llm` queue takes `a` and the shared worker takes `c`; `b` waits for the `llm` worker even though the shared one is idle from 2.

## Example 2

```python
orchestrate({"workers": 2, "queues": {"llm": 1, "human": 1},
             "retry": {"max_attempts": 2, "base": 1, "cap": 1}, "restart_at": 4, "lease": 10},
            ["STEP draft llm dur=3", "STEP review human dur=5 after=draft",
             "STEP lint tool dur=2 after=draft", "STEP polish llm dur=2 after=review"],
            ["@0 STARTED draft 1", "@3 COMPLETED draft 1", "@3 STARTED review 1", "@3 STARTED lint 1"])
# -> {"status": "COMPLETED", "makespan": 10,
#     "steps": {"draft": [0, 3], "review": [3, 8], "lint": [3, 5], "polish": [8, 10]}}
```

Both in-flight attempts have live leases: `review` holds the `human` worker until 8, `lint` a shared worker until 5.
