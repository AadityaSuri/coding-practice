# Gradient Bucket Planner — Level 1 of 4

You're on the training-infrastructure team. Large models are trained **data-parallel**: every GPU (a **worker**) holds a full copy of the model, runs forward and backward on its own slice of the batch, and then all workers average their gradients with an **all-reduce** before the optimizer step. Sending each layer's gradient on its own would pay a fixed network latency thousands of times, so the training framework packs gradients into **buckets** and all-reduces one bucket at a time, while backward is still computing the earlier layers. `THEORY.md` explains data-parallel training, buckets and all-reduce if they're new to you.

Choosing the bucket size cap is a tuning knob that people currently guess. The team wants a planner that predicts one training step's timeline from a layer profile, so the cap can be picked from numbers instead. This level builds the first piece: how gradients get packed into buckets.

## Signature

```python
def plan_step(cluster: dict, layers: list[str], queries: list[str]) -> list:
```

Return a list with one result per query, in query order.

`cluster` is `{"workers": p, "bandwidth": β, "latency": α}`. It describes the network and isn't used until level 2, but it's always present (`1 ≤ p ≤ 4096`, `1 ≤ β ≤ 10^6`, `0 ≤ α ≤ 1000`, all integers).

## The layer profile

`layers` is a profiler dump, one string per line, with layers in **forward order** (the first line is the layer closest to the input). Split each line on runs of whitespace (spaces and tabs; leading and trailing whitespace is ignored):

- A line with no tokens, or whose first token starts with `#`, is a comment and is skipped.
- Every other line is exactly `<name> <param_bytes> <bwd_us>`: the layer's name (unique, no whitespace), the size in bytes of its gradient (the same as the size of its parameters), and how long its backward computation takes, in microseconds.

`0 ≤ param_bytes ≤ 10^9` and `1 ≤ bwd_us ≤ 10^6`. There is at least one layer.

## Forming buckets

Backward runs the layers in **reverse** order: the last layer first, the first layer last. A layer's gradient becomes **ready** the moment its own backward computation ends.

Buckets are formed greedily, walking the gradients in the order they become ready, against a byte cap `cap`:

- The first gradient opens bucket 0.
- Each later gradient joins the current bucket if there is room for it under the cap. Otherwise the current bucket is closed and the gradient opens the next bucket.
- A gradient larger than `cap` by itself still gets a bucket: it opens a bucket on its own, which is then closed by the next gradient (since nothing more can fit).

Some details are intentionally left unspecified. Ask the interviewer (press `i` in the TUI) when something isn't pinned down.

## Queries

Each query is a string `BUCKETS <cap>` with `1 ≤ cap ≤ 10^12`. Its result is the list of buckets in the order they were formed, each bucket being the list of its layer names in the order they became ready.

## Constraints

- Up to 2,000 layers and 200 queries.

## Example 1

```python
plan_step({"workers": 4, "bandwidth": 100, "latency": 5},
          ["# layer  param_bytes  bwd_us",
           "embed 4000 30",
           "blk0.attn 3000 50",
           "blk0.mlp 5000 80",
           "blk1.attn 3000 50",
           "blk1.mlp 5000 80",
           "head 6000 40"],
          ["BUCKETS 9000", "BUCKETS 20000"])
# -> [[["head"], ["blk1.mlp", "blk1.attn"], ["blk0.mlp", "blk0.attn"], ["embed"]],
#     [["head", "blk1.mlp", "blk1.attn", "blk0.mlp"], ["blk0.attn", "embed"]]]
```

Backward produces gradients in the order `head, blk1.mlp, blk1.attn, blk0.mlp, blk0.attn, embed`. With cap 9000, `head` (6000) can't take `blk1.mlp` (6000 + 5000 = 11000), so it closes alone; `blk1.mlp` and `blk1.attn` fit together (8000), but `blk0.mlp` would make 13000. With cap 20000 the first bucket grows to 19000 before `blk0.attn` would push it to 22000.

## Example 2

```python
plan_step({"workers": 4, "bandwidth": 100, "latency": 5},
          ["conv1 2400 15", "  conv2\t9600  22 ", "", "fc 1200 5"],
          ["BUCKETS 5000"])
# -> [[["fc"], ["conv2"], ["conv1"]]]
```

`conv2` (9600 bytes) is bigger than the cap, so it gets a bucket to itself.

When this level passes, open `level2.md`.
