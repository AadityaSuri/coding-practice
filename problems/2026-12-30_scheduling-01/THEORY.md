# Data-parallel training, gradient buckets and all-reduce

A primer on what happens between the end of a training step's backward pass and the optimizer step when a model is trained on many GPUs at once. You need no ML background beyond "a model is a stack of layers, and training computes a gradient for every parameter".

## Data parallelism in one paragraph

In **data-parallel** training (PyTorch DDP, Horovod, the data-parallel part of most large jobs) every worker, usually one GPU, holds a full copy of the model. Each step, every worker takes a different slice of the batch, runs the forward pass and the backward pass on it, and ends up with its own gradient for every parameter. Before anyone may update the weights, all workers must agree on the **average** gradient, otherwise their copies drift apart. The collective operation that does this is **all-reduce**: every worker contributes a buffer, and every worker ends up with the element-wise sum (divide by p and you have the average).

## Backward produces gradients in reverse

Forward runs layers first to last. Backward runs them **last to first**, because each layer's gradient needs the gradient flowing back from the layer above it. So the gradient of the output layer is ready first and the gradient of the input embedding is ready last.

Take a 4-layer network with backward times (in µs) `in 20, mid1 30, mid2 30, out 10`:

| layer | backward runs | gradient ready at |
|---|---|---|
| out  | 0 → 10   | 10 |
| mid2 | 10 → 40  | 40 |
| mid1 | 40 → 70  | 70 |
| in   | 70 → 90  | 90 |

Layers without parameters (an activation function, dropout) still take backward time, but they have nothing to all-reduce.

## Why buckets

The naive plan is to wait for backward to finish and then all-reduce everything in one go. That leaves the network idle during all of backward and the GPU idle during all of the communication.

The other extreme is one all-reduce per layer, launched the moment its gradient is ready. That overlaps well, but every collective pays a fixed startup cost (kernel launch, handshakes, per-hop latency), and a model with thousands of small tensors pays it thousands of times.

**Bucketing** is the compromise. Consecutive gradients, in ready order, are packed into a bucket up to a byte cap (PyTorch's `bucket_cap_mb`, 25 MB by default). When every gradient in a bucket is ready, that bucket's all-reduce is launched while backward keeps computing the remaining layers. Small caps start communicating early but pay the startup cost often; big caps pay it rarely but start late, and the last bucket can only begin when backward is nearly done.

## The cost of a ring all-reduce

The standard algorithm arranges the p workers in a ring. Each worker splits its buffer of B bytes into p chunks of B/p bytes.

1. **Reduce-scatter**, p − 1 rounds: in every round each worker sends one chunk to its right neighbour and adds the chunk it receives from its left neighbour into its own copy. After p − 1 rounds each worker holds the full sum of exactly one chunk.
2. **All-gather**, p − 1 more rounds: the finished chunks travel around the ring so every worker gets every summed chunk.

```text
 3 workers, buffer split into chunks a b c    (Σx = sum of chunk x over all workers)

            reduce-scatter (2 rounds)              all-gather (2 rounds)
 W0  [a0 b0 c0] ──► ... ──► [Σa  .   . ]     ──► ... ──► [Σa  Σb  Σc]
 W1  [a1 b1 c1] ──► ... ──► [ .  Σb  . ]     ──► ... ──► [Σa  Σb  Σc]
 W2  [a2 b2 c2] ──► ... ──► [ .   .  Σc]     ──► ... ──► [Σa  Σb  Σc]

 every round: each worker sends one chunk of B/p bytes to its right neighbour
```
*Each worker ends up owning one fully reduced chunk after reduce-scatter; all-gather copies the finished chunks around the ring.*

That's 2·(p − 1) rounds, each moving B/p bytes over every link at the same time. With per-round latency α and link bandwidth β (bytes per µs), the time is

```text
T(B, p) ≈ 2·(p − 1)·α  +  2·(p − 1)/p · B / β
          └─ latency ─┘    └──── bandwidth ────┘
```

Two things to notice:

- The bandwidth term barely depends on p: 2·(p − 1)/p is between 1 and 2. Doubling the cluster does not double the data each link carries, which is why ring all-reduce scales.
- The latency term grows linearly with p. On large clusters with small buckets it dominates.

Worked numbers, p = 3, α = 4 µs, β = 50 bytes/µs, B = 600 bytes: latency 2·2·4 = 16, bandwidth 2·2·600 / (3·50) = 16, total 32 µs. Split the same 600 bytes into three buckets of 200 and you pay 3 × (16 + ⌈5.33⌉) = 66 µs of communication, but each piece can start earlier.

## One communication stream, overlapped with compute

GPU work is issued on **streams**: queues whose operations run in order. Backward kernels run on the compute stream; all-reduces run on a separate communication stream, so communication and computation overlap. But all-reduces on the same stream run **one at a time**, and every worker must launch the same buckets in the same order, or the ring would mix up which buffers are being summed. So bucket k + 1 can't start before bucket k has finished, even if it is already ready.

Continuing the 4-layer network above, suppose the buckets are `{out, mid2}` (ready at 40) and `{mid1, in}` (ready at 90), and the all-reduces take 40 and 30 µs:

```text
 time (µs)    0    10   20   30   40   50   60   70   80   90   100  110  120
              ├────┼────┼────┼────┼────┼────┼────┼────┼────┼────┼────┼────┤
 compute      │ out│ mid2         │ mid1         │ in      │
              └────┴──────────────┴──────────────┴─────────┘
 comm stream                      │ bucket 0 (40 µs)  │    │ bucket 1     │
                                  └───────────────────┘    └──────────────┘
                                  40                  80   90             120
```
*Bucket 0 overlaps with the backward of mid1 and in; bucket 1 is ready at 90 and the stream is already free, so the step ends at 120, not at 90 + 40 + 30 = 160.*

If bucket 0 had taken 60 µs instead, it would have ended at 100, and bucket 1, ready at 90, would have queued behind it until 100. That queueing is the whole reason the cap matters: the timeline is a small single-server queue whose arrivals are bucket ready times.

## Choosing the cap

Planners evaluate the step time for many candidate caps and keep the best. Two observations make this cheap enough to do at scale:

- The ready order of gradients and their byte sizes do not depend on the cap, so per-layer quantities (ready times, running byte totals) can be computed once and shared by all candidates.
- A bucket is a contiguous run of gradients in ready order, so "how far does this bucket extend under cap c" is a question about a running total, which is monotone.

## Hierarchical all-reduce

A real cluster is made of nodes, each with g GPUs joined by NVLink (hundreds of GB/s), and nodes are joined by a network that is several times slower. A flat ring over all p = n·g GPUs pushes every round through the slowest link. A **hierarchical** all-reduce splits the work:

1. inside each node, reduce-scatter over the g local GPUs, so each GPU holds 1/g of the node's sum;
2. across nodes, g parallel rings (one per local GPU index) all-reduce those 1/g pieces over the n nodes;
3. inside each node, all-gather to give every GPU the full result.

The NVLink phases cost a ring over g GPUs on B bytes; the network phase costs a ring over n nodes on only B/g bytes per ring. Because NVLink and the network are different hardware, a framework can **pipeline** buckets through them: while one bucket is on the network, the next can already be reduced inside the node.

```text
                  t →
 NVLink   │ A1 │ B1 │        │ C1 │
 network       │   A2    │   B2    │   C2    │
               ▲         ▲         ▲
          A on network   B waits   C waits for the network,
          as soon as     for A2    not for NVLink
          A1 ends
```
*Each link serves one bucket at a time in order; a bucket's network stage starts when both its own NVLink stage and the previous bucket's network stage are done.*

This is the classic two-machine flow shop: the slower stage sets the pace, and the faster stage only matters for the first bucket and when buckets arrive in bursts.

## Vocabulary

- **worker / rank**: one GPU taking part in data-parallel training; p of them.
- **gradient ready time**: when backward finishes the layer that owns the gradient.
- **bucket**: a group of consecutive gradients (in ready order) all-reduced together; **ready** once all its gradients are.
- **bucket cap**: the byte limit used to form buckets.
- **communication stream**: the in-order queue all-reduces run on, one at a time.
- **ring all-reduce**: reduce-scatter then all-gather around a ring, 2·(p − 1) rounds.
- **α (latency), β (bandwidth)**: per-round fixed cost and bytes per unit time of a link.
- **hierarchical all-reduce**: intra-node phase on NVLink plus an inter-node phase on the network, pipelined across buckets.

## Common pitfalls

- Walking the layers in forward order: backward produces gradients last layer first.
- Starting a bucket's all-reduce when the bucket is *ready* but forgetting that the stream may still be busy, or the reverse.
- Ending the step at the last all-reduce when backward (including parameter-free layers at the very start of the model) is still running.
- Mixing up units: bytes, bytes per µs and µs; do the division with integers and round once, as the statement says.
