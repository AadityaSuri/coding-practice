# Gradient Bucket Planner — Level 4 of 4

Real clusters are built from **nodes** of several GPUs. GPUs inside a node talk over NVLink, which is far faster than the network between nodes, so a flat ring over every GPU is held back by its slowest links. The framework can instead run a **hierarchical all-reduce** (see the last section of `THEORY.md`).

## Hierarchical clusters

`cluster` may now also contain three more integer fields, always all three together:

- `gpus_per_node` = `g` (`1 ≤ g ≤ 64`, and `g` divides `workers`), so there are `n = p / g` nodes,
- `nvlink_bandwidth` = `β_nv` (bytes per microsecond, `1 ≤ β_nv ≤ 10^7`),
- `nvlink_latency` = `α_nv` (`0 ≤ α_nv ≤ 1000`).

`bandwidth` and `latency` then describe the network between nodes. When these fields are absent, everything behaves exactly as in levels 2-3.

The planner models each bucket's all-reduce as two **stages**, each on its own link:

```text
stage 1, intra-node (NVLink):  dur1(B) = 2·(g − 1)·α_nv + ⌈ 2·(g − 1)·B / (g·β_nv) ⌉
stage 2, inter-node (network): dur2(B) = 2·(n − 1)·α    + ⌈ 2·(n − 1)·B / (g·n·β) ⌉
```

(A real implementation splits the NVLink work into halves around the network step; the planner charges all of it to stage 1.)

- Each link runs one stage at a time, in bucket order.
- Stage 1 of a bucket starts at the later of the bucket's ready time and the end of the previous bucket's stage 1.
- Stage 2 of a bucket starts at the later of the end of its own stage 1 and the end of the previous bucket's stage 2.
- So while bucket `j` is on the network, bucket `j + 1` can already be on NVLink.
- The step ends at the later of the end of backward and the end of the last bucket's stage 2.

`STEP` and `BEST` use this model. For a hierarchical cluster, each `TIMELINE` entry becomes `[stage1_start, stage1_end, stage2_start, stage2_end]`. Constraints are as in level 3.

## Example 1

```python
plan_step({"workers": 8, "bandwidth": 25, "latency": 10,
           "gpus_per_node": 4, "nvlink_bandwidth": 300, "nvlink_latency": 2},
          ["# layer  param_bytes  bwd_us", "embed 4000 30", "blk0.attn 3000 50", "blk0.mlp 5000 80",
           "blk1.attn 3000 50", "blk1.mlp 5000 80", "head 6000 40"],
          ["TIMELINE 9000", "STEP 9000", "BEST 9000 20000"])
# -> [[[40, 82, 82, 162], [170, 222, 222, 322], [300, 352, 352, 452], [352, 384, 452, 512]],
#     512, [9000, 512]]
```

Two nodes of 4 GPUs: `dur1(B) = 12 + ⌈B / 200⌉` and `dur2(B) = 20 + ⌈B / 100⌉`. The last bucket (`embed`) is ready at 330 but NVLink is busy with bucket 2 until 352; it then finishes stage 1 at 384 and waits for the network until 452.

## Example 2

```python
plan_step({"workers": 8, "bandwidth": 25, "latency": 10,
           "gpus_per_node": 1, "nvlink_bandwidth": 300, "nvlink_latency": 2},
          ["# layer  param_bytes  bwd_us", "embed 4000 30", "blk0.attn 3000 50", "blk0.mlp 5000 80",
           "blk1.attn 3000 50", "blk1.mlp 5000 80", "head 6000 40"],
          ["TIMELINE 9000", "STEP 9000"])
# -> [[[40, 40, 40, 600], [170, 170, 600, 1300], [300, 300, 1300, 2000], [330, 330, 2000, 2420]], 2420]
```

With one GPU per node, stage 1 is free and stage 2 is the flat ring over 8 workers from level 2.
