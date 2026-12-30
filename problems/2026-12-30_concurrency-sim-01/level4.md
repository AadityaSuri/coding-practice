# Level 4 — The legacy default stream

The data-loader bug turned out to be the **default stream**. Stream `0` now appears in traces: it is the legacy default stream, the one a CUDA call uses when no stream is given. It is ordered like any other stream, and it also **synchronizes implicitly** with the other streams. `THEORY.md` has the background.

A stream is **blocking** unless it was created non-blocking. A new call declares that:

```
CREATE_STREAM stream=<s> flags=<default|nonblocking>
```

It is issued like any call but enqueues nothing. `flags=nonblocking` makes `s` non-blocking; `flags=default` declares an ordinary blocking stream. Streams that are never created are blocking. Guarantees: `1 ≤ s ≤ 64` (stream 0 is never created), each stream is created at most once, and before any other call names it.

## Implicit dependencies

On top of stream order and `WAIT`, items (ops and markers) get these dependencies:

- An item on stream `0` cannot be ready before **every item issued earlier to a blocking stream** has completed.
- An item on a blocking stream cannot be ready before **every item issued earlier to stream 0** has completed.
- Items on non-blocking streams get no implicit dependencies, in either direction.

In general an item is ready at the latest of its issue time and the completion times of everything it depends on; a marker still completes the moment it is ready. `SYNC stream=0` waits for the items issued to stream 0 itself (whose dependencies already cover the earlier blocking-stream work); the other sync calls are unchanged.

## Constraints

- Up to 200,000 lines; streams are `0 ≤ s ≤ 64`.

## Example 1

```python
simulate(["CREATE_STREAM stream=2 flags=nonblocking",
          "KERNEL k1 stream=1 dur=10",
          "H2D next stream=0 bytes=3000 bw=1000",
          "KERNEL k2 stream=1 dur=5",
          "H2D pre stream=2 bytes=3000 bw=1000"])
# -> {"ops": {"k1": [0, 10], "next": [10, 13], "k2": [13, 18], "pre": [0, 3]},
#     "makespan": 18, "busy": {"compute": 15, "h2d": 6, "d2h": 0}, "host": 0}
```

The copy `next` on the default stream can't start until `k1` (stream 1, blocking) is done, and `k2` has to wait for `next`. The same copy on non-blocking stream 2 (`pre`) overlaps with `k1`.

## Example 2

```python
simulate(["KERNEL a stream=3 dur=6",
          "RECORD mark stream=0",
          "KERNEL b stream=4 dur=2",
          "KERNEL c stream=0 dur=1",
          "SYNC stream=0",
          "KERNEL d stream=5 dur=1"])
# -> {"ops": {"a": [0, 6], "b": [6, 8], "c": [8, 9], "d": [9, 10]},
#     "makespan": 10, "busy": {"compute": 10, "h2d": 0, "d2h": 0}, "host": 9}
```

Markers count: `mark` waits for `a`, and `b` on stream 4 waits for `mark`. `c` waits for `b`, and the host waits for `c`.

This is the last level.
