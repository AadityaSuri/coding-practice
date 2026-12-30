# Level 3 of 3 — Queue admission at fleet scale

The scheduler now asks admission questions about each GPU's **queue**. A GPU's queue is the list of requests assigned to it, in the order they appear in `requests`. Positions in a queue are 0-based. Requests in a queue are admitted strictly in order: the scheduler never skips ahead.

## New queries

| query | answer |
|---|---|
| `BATCH gpu_id start` | starting from an empty pool, admit the GPU's queue from position `start` onward, in order, each request taking its `blocks`, and stop at the first request whose blocks no longer fit in what's left of `capacity` (or at the end of the queue). The answer is how many requests were admitted. |
| `HEADROOM gpu_id start count` | if the `count` requests at positions `start .. start + count − 1` are all running together, the blocks still free: `capacity` minus their total blocks. −1 if their total exceeds `capacity`. |

- `0 ≤ start ≤` queue length, so `BATCH` can start just past the end (answer 0).
- `count ≥ 0` and `start + count ≤` queue length. With `count = 0` nothing runs and the answer is `capacity`.
- If the request at `start` alone doesn't fit, `BATCH` answers 0, even if later requests would fit.

The earlier queries behave exactly as before.

## Constraints

This level raises the scale:

- Up to **50,000 requests** and **50,000 queries**, with up to 50 models and 200 GPUs.
- A single GPU's queue can hold all the requests, and its pool can hold thousands of requests at once, so one `BATCH` or `HEADROOM` query can cover a large part of a queue.

## Example 1

```python
plan_memory(
    ["mini,4,8,128,fp16", "tiny,2,1,64,fp32"],
    ["dev0,40,mini,37,16,25", "t4-x,16,tiny,15"],
    ["q0,dev0,20,12", "q1,dev0,40,8", "x0,t4-x,100,0", "q2,dev0,10,7", "q3,dev0,64,16",
     "q4,dev0,5,3"],
    ["CAPACITY dev0", "BATCH dev0 0", "BATCH dev0 1", "BATCH dev0 3", "BATCH dev0 5",
     "HEADROOM dev0 0 3", "HEADROOM dev0 2 3", "HEADROOM dev0 0 4", "HEADROOM dev0 4 0",
     "BATCH t4-x 0"])
# -> [9, 3, 2, 2, 0, 2, 1, -1, 9, 1]
```

`mini` uses 2 × 4 × 8 × 128 × 2 = 16,384 bytes per token, so a 16-token block is 262,144 bytes. `dev0` has 3 MiB free, keeps 75% of it (2,359,296 bytes), and holds 9 blocks.

The queue of `dev0` is `q0, q1, q2, q3, q4` (`x0` belongs to `t4-x`), needing 2, 3, 2, 5 and 1 blocks.

- `BATCH dev0 0`: 2 + 3 + 2 = 7 fit; adding `q3` would make 12 > 9, so 3 are admitted.
- `BATCH dev0 1`: 3 + 2 = 5, then `q3` would make 10, so 2.
- `BATCH dev0 3`: 5 + 1 = 6, then the queue ends, so 2. `BATCH dev0 5` starts past the end: 0.
- `HEADROOM dev0 0 3`: 9 − 7 = 2. `HEADROOM dev0 2 3`: `q2, q3, q4` need 8, leaving 1. `HEADROOM dev0 0 4` needs 12: −1.
