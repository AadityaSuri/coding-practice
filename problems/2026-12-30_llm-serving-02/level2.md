# Level 2 of 3 — Token budget and chunked prefill

Running a 10,000-token prefill in one step stalls every decode in the batch for that step. The engine now caps the work per step and splits long prefills across several steps.

## Config

`config` may now contain `"token_budget": T` with `B ≤ T ≤ 100,000`. Without it, the budget is unlimited and everything behaves exactly as in level 1.

## Costs

Each step has `T` tokens of budget:

- A decode (a running request generating its next token) costs 1.
- Prefill costs 1 per prompt token processed. A request's prefill can now be **chunked**: if it gets `k` tokens of budget in a step, it processes `k` more of its prompt tokens. The step that processes its last prompt token produces its first output token (and finishes it if `O = 1`). That first token costs nothing extra.

## The step, refined

At step `s`:

1. Arrivals join the back of the waiting queue (as before).
2. **Decodes.** Every running request that already has its first token generates one token, costing 1 each. (`T ≥ B`, so all decodes always fit.)
3. **Prefill in progress.** Running requests whose prefill isn't complete yet get `min(prompt tokens left, budget left)` each, in the order they were admitted.
4. **Admission.** While the batch has a free slot, the waiting queue is non-empty and **at least 1 token of budget is left**, admit the front request and give it `min(P, budget left)` tokens of prefill right away. A request that can't get at least one token this step stays at the front of the queue.

A partially prefilled request holds its batch slot. Slots work as in level 1: a request occupies its slot from its admission step through its finish step.

## Constraints

- Up to 10,000 log lines; the same guarantees on arrival lines as level 1.

## Example 1

```python
schedule({"max_batch": 3, "token_budget": 8},
         ["ARRIVE 0 a prompt=20 output=3",
          "ARRIVE 1 b prompt=4 output=2",
          "ARRIVE 6 c prompt=3 output=1"])
# -> {"a": [2, 4], "b": [2, 3], "c": [6, 6]}
```

| step | decodes | prefill in progress | admitted | budget left |
|---|---|---|---|---|
| 0 | none | none | `a` gets 8 (12 left) | 0 |
| 1 | none | `a` gets 8 (4 left) | none (`b` waits: no budget) | 0 |
| 2 | none | `a` gets 4, first token | `b` gets 4, first token | 0 |
| 3 | `a`, `b` (`b` finishes) | none | none | 6 |
| 4 | `a` (finishes) | none | none | 7 |
| 6 | none | none | `c` gets 3, first token, finishes | 5 |

## Example 2

```python
schedule({"max_batch": 2, "token_budget": 4},
         ["ARRIVE 0 x prompt=4 output=3", "ARRIVE 0 y prompt=6 output=2"])
# -> {"x": [0, 2], "y": [2, 3]}
```

At step 0, `x` uses the whole budget, so `y` isn't admitted even though a slot is free. At step 1, `x`'s decode costs 1 and `y` is admitted with the remaining 3; at step 2 it gets 3 more and produces its first token.

When this level passes, open `level3.md`.
