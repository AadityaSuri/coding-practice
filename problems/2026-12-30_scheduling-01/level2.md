# Gradient Bucket Planner — Level 2 of 4

Now predict when the step finishes.

## The timeline

Time is in integer microseconds. Backward starts at time 0 and runs the layers back to back in reverse order, so a layer's gradient is ready at the sum of the `bwd_us` of itself and every layer after it in the profile. Backward ends when the first layer's backward ends.

- A bucket is **ready** when the last gradient in it is ready.
- All workers share one **communication stream**: it runs one all-reduce at a time, in bucket order (bucket 0 first). A bucket's all-reduce starts at the later of the time the bucket is ready and the time the previous bucket's all-reduce ends (time 0 for bucket 0). Compute and communication run in parallel, so backward never waits for the network.
- An all-reduce of `B` bytes over `p` workers takes, with `α = latency` and `β = bandwidth` (bytes per microsecond):

  ```text
  duration(B) = 2·(p − 1)·α + ⌈ 2·(p − 1)·B / (p·β) ⌉
  ```

  This is the ring all-reduce model from `THEORY.md`. With one worker it is 0.
- The **step ends** at the later of the end of backward and the end of the last all-reduce (just the end of backward if there are no buckets).

## Queries

Two new query types, each taking a cap like `BUCKETS`:

- `TIMELINE <cap>` → a list with one `[start, end]` pair per bucket, in bucket order: when its all-reduce starts and ends.
- `STEP <cap>` → the time the step ends, an integer.

Constraints are as in level 1.

## Example 1

```python
plan_step({"workers": 4, "bandwidth": 100, "latency": 5},
          ["# layer  param_bytes  bwd_us", "embed 4000 30", "blk0.attn 3000 50", "blk0.mlp 5000 80",
           "blk1.attn 3000 50", "blk1.mlp 5000 80", "head 6000 40"],
          ["TIMELINE 9000", "STEP 9000", "TIMELINE 20000", "STEP 20000"])
# -> [[[40, 160], [170, 320], [320, 470], [470, 560]], 560,
#     [[250, 565], [565, 700]], 700]
```

Gradients are ready at `head` 40, `blk1.mlp` 120, `blk1.attn` 170, `blk0.mlp` 250, `blk0.attn` 300, `embed` 330; backward ends at 330. With 4 workers, `duration(B) = 30 + ⌈6·B / 400⌉`. For cap 9000, bucket 0 (`head`, 6000 bytes) is ready at 40 and takes 30 + 90 = 120. Bucket 1 (8000 bytes) is ready at 170, after the stream is free at 160, and takes 150. Bucket 2 is ready at 300 but has to wait for the stream until 320. The last all-reduce ends at 560, after backward, so the step ends at 560.

## Example 2

```python
plan_step({"workers": 1, "bandwidth": 100, "latency": 5},
          ["# layer  param_bytes  bwd_us", "embed 4000 30", "blk0.attn 3000 50", "blk0.mlp 5000 80",
           "blk1.attn 3000 50", "blk1.mlp 5000 80", "head 6000 40"],
          ["TIMELINE 20000", "STEP 20000"])
# -> [[[250, 250], [330, 330]], 330]
```

A single worker has nothing to exchange: every all-reduce takes 0 and the step ends with backward.

When this level passes, open `level3.md`.
