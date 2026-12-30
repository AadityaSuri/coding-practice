# Level 2 — Many streams, three engines

Traces now use **several streams** (still `1 ≤ s ≤ 64`). Ops on different streams have no ordering between them, but they share the hardware. The device has three **engines**, each of which runs at most one op at a time:

| engine    | runs        |
|-----------|-------------|
| `compute` | `KERNEL`    |
| `h2d`     | `H2D` copies|
| `d2h`     | `D2H` copies|

So a kernel and two copies in opposite directions can run at the same moment, but two kernels never overlap, and neither do two H2D copies.

## When an op runs

An op is **ready** at the later of its issue time and the end of the previous op on its stream (its issue time if it is the first op of its stream). Ops never start before they are ready, and once started they run to completion.

Each engine is **work-conserving**: whenever it is idle at time t and at least one of its ops is ready (ready time ≤ t) and not started, it starts one at time t. If several are waiting, it picks the one with the **earliest ready time**, breaking ties by **issue order** (earlier line first). An engine that finishes an op at time t is idle again at time t.

Different engines decide independently. The output format is unchanged.

## Constraints

- Up to 5,000 lines.

## Example 1

```python
simulate(["H2D a.in stream=1 bytes=6000 bw=1000",
          "KERNEL a.k stream=1 dur=4",
          "H2D b.in stream=2 bytes=2000 bw=1000",
          "KERNEL b.k stream=2 dur=5",
          "KERNEL c.k stream=3 dur=9",
          "D2H a.out stream=1 bytes=3000 bw=1000"])
# -> {"ops": {"a.in": [0, 6], "a.k": [9, 13], "b.in": [6, 8], "b.k": [13, 18],
#             "c.k": [0, 9], "a.out": [13, 16]},
#     "makespan": 18, "busy": {"compute": 18, "h2d": 8, "d2h": 3}, "host": 0}
```

`b.in` is ready at 0 but the H2D engine is busy with `a.in` until 6. `c.k` has the compute engine from 0 to 9, while the copies run. At 9, `a.k` (ready at 6) and `b.k` (ready at 8) are waiting, so `a.k` goes first.

## Example 2

```python
simulate(["KERNEL long stream=1 dur=10",
          "KERNEL tail stream=1 dur=2",
          "HOST 3",
          "KERNEL p stream=2 dur=4",
          "KERNEL q stream=3 dur=4"])
# -> {"ops": {"long": [0, 10], "tail": [18, 20], "p": [10, 14], "q": [14, 18]},
#     "makespan": 20, "busy": {"compute": 20, "h2d": 0, "d2h": 0}, "host": 3}
```

`tail` was issued first but only becomes ready at 10, when `long` ends; `p` and `q` have been ready since 3. `p` and `q` tie on ready time, so issue order decides.

When this level passes, open `level3.md`.
