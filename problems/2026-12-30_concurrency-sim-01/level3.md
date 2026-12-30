# Level 3 — Events and host synchronization

Real training loops order work across streams with **events**, and block the CPU until the GPU catches up. Five new calls (`THEORY.md` covers them in detail):

```
RECORD  <event> stream=<s>
WAIT    <event> stream=<s>
SYNC    stream=<s>
EVSYNC  <event>
DEVSYNC
```

Event names follow the same character rules as op names and live in their own namespace.

## Stream markers: RECORD and WAIT

`RECORD` and `WAIT` are **markers**: they go into a stream's order like ops do, but use no engine and take no time.

- A marker is ready at the later of its issue time and the end of the previous item (op or marker) on its stream, and **completes the moment it is ready**. "Previous op on its stream" in level 2's rule now means the previous **item**: an op after a marker is ready once that marker has completed (and its own issue time has passed).
- `RECORD e stream=s` is a marker. It becomes the **latest record** of event `e`; recording the same event again replaces it for every call issued afterwards.
- `WAIT e stream=s` is a marker that additionally cannot be ready before the latest record of `e` (as of the moment the `WAIT` is issued) has completed. If `e` has never been recorded, the `WAIT` behaves like a plain marker.

Items on a stream complete in stream order, so a marker's completion time is never earlier than the end of anything before it on the stream.

## Host synchronization

These calls block the host until a condition holds:

- `SYNC stream=s`: every item issued to stream `s` so far has completed.
- `EVSYNC e`: the latest record of `e` has completed (no-op if `e` was never recorded).
- `DEVSYNC`: every item issued so far, on every stream, has completed.

If the condition already holds, the host clock doesn't change. Otherwise the host clock jumps to the time the condition becomes true. Calls after a sync are issued at the new host clock.

An op ends at `start + duration`, and an engine is idle again at that same time, so a sync waiting on an op that ends at t releases the host at t, and an op issued at t can start at t. The level-2 engine rule is unchanged: it applies to every op whose ready time is ≤ t, no matter when it was issued.

## Constraints

- Up to 200,000 lines. Durations, bytes and host times are as large as before, so the timeline can span billions of microseconds: stepping the clock one microsecond at a time, or rescanning every pending op on each change, is too slow.

## Example 1

```python
simulate(["H2D w stream=1 bytes=5000 bw=1000",
          "RECORD w_ready stream=1",
          "WAIT w_ready stream=2",
          "KERNEL gemm stream=2 dur=6",
          "KERNEL other stream=1 dur=3",
          "SYNC stream=2",
          "HOST 2",
          "D2H out stream=2 bytes=1000 bw=1000",
          "DEVSYNC"])
# -> {"ops": {"w": [0, 5], "gemm": [5, 11], "other": [11, 14], "out": [13, 14]},
#     "makespan": 14, "busy": {"compute": 9, "h2d": 5, "d2h": 1}, "host": 14}
```

`w_ready` completes at 5, when `w` ends, so the `WAIT` on stream 2 and `gemm` are ready at 5. `other` is also ready at 5 (after the record marker); `gemm` was issued first. `SYNC stream=2` blocks the host until `gemm` ends at 11, then the host works until 13 and issues `out`. `DEVSYNC` waits for `other`, the last op to finish.

## Example 2

```python
simulate(["KERNEL a stream=1 dur=4",
          "RECORD e stream=1",
          "KERNEL b stream=1 dur=4",
          "RECORD e stream=1",
          "WAIT e stream=2",
          "WAIT ghost stream=2",
          "H2D c stream=2 bytes=10 bw=5",
          "EVSYNC e",
          "KERNEL d stream=3 dur=1"])
# -> {"ops": {"a": [0, 4], "b": [4, 8], "c": [8, 10], "d": [8, 9]},
#     "makespan": 10, "busy": {"compute": 9, "h2d": 2, "d2h": 0}, "host": 8}
```

The second `RECORD e` replaces the first, so the `WAIT` waits for `b` (8), not `a` (4). `ghost` was never recorded. `EVSYNC e` returns at 8, and `d` is issued then.

When this level passes, open `level4.md`.
