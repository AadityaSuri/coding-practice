# Gradient Bucket Planner — Level 3 of 4

The tuning job sweeps many candidate caps on the real model profile, which is big.

## New query

`BEST <cap_1> <cap_2> ... <cap_k>` (`k ≥ 1`, each `1 ≤ cap_i ≤ 10^12`, not necessarily sorted or distinct) → `[cap, step_end]`: the candidate cap whose step (as `STEP` defines it) ends earliest, and that step end time.

Some details are intentionally left unspecified. Ask the interviewer (press `i` in the TUI) when something isn't pinned down.

## Constraints

From this level on, inputs are large:

- Up to 200,000 layers and 2,000 queries.
- Let `G` be the total `param_bytes` of all layers. Every cap in a `STEP` or `BEST` query satisfies `64·cap ≥ G`.
- Across all `STEP` and `BEST` queries there are at most 5,000 caps in total.
- At most 5 queries are `BUCKETS` or `TIMELINE` (their caps are unrestricted).

Everything from levels 1-2 still applies. Re-walking every layer for every candidate cap will be too slow.

## Example

```python
plan_step({"workers": 4, "bandwidth": 100, "latency": 5},
          ["# layer  param_bytes  bwd_us", "embed 4000 30", "blk0.attn 3000 50", "blk0.mlp 5000 80",
           "blk1.attn 3000 50", "blk1.mlp 5000 80", "head 6000 40"],
          ["BEST 20000 9000 30000", "STEP 30000"])
# -> [[9000, 560], 750]
```

From level 2, cap 9000 ends at 560 and cap 20000 at 700. Cap 30000 puts all 26000 bytes in one bucket, ready at 330, which takes 30 + 390 = 420: the step ends at 750. Small buckets start communicating early; a single big bucket waits for all of backward.

When this level passes, open `level4.md`.
