# CUDA streams, engines and synchronization

A short primer on how a GPU program's API calls turn into work on the device. You don't need to know how to write a kernel: everything here is about ordering and timing.

## The host and the device

A CUDA program runs on the CPU (the **host**) and submits work to the GPU (the **device**). Almost every submission is **asynchronous**: `cudaLaunchKernel` or `cudaMemcpyAsync` puts the work in a queue and returns at once, long before the work runs. The host keeps going, issuing more calls or doing its own computation.

So there are two timelines. The host timeline says *when each call was issued*. The device timeline says *when each piece of work actually ran*. A profiler like Nsight Systems shows both, one above the other. Performance problems usually live in the gap between them: the device idling because the host was slow to issue, or the host stalling because it waited for the device.

## Streams: in-order queues

A **stream** is a queue of device work. The one rule of a stream:

- work in the same stream runs **in issue order**, each item starting only after the previous one has finished;
- work in different streams has **no ordering** between it, so it may run at the same time.

Streams are how you tell the GPU what may overlap. Putting everything in one stream is always correct and never concurrent.

## Engines

A GPU has several independent hardware units. The ones that matter here:

- the **compute engine** (the SMs), which runs kernels;
- one or more **copy engines** (DMA engines), which move data over PCIe or NVLink. Many GPUs have a dedicated engine per direction: one for host-to-device (**H2D**) and one for device-to-host (**D2H**).

Because they are separate units, a kernel, an H2D copy and a D2H copy can all be in flight at the same instant, *if* they are in different streams. That is the classic **copy/compute overlap** pattern: while the GPU computes batch i, it uploads batch i+1 and downloads the results of batch i−1.

Here is a three-stage loop on different data, first in one stream, then spread over three streams (U = upload, K = kernel, D = download, each 2 µs):

```text
 one stream (µs)
  h2d engine        │ U1│       │ U2│       │ U3│
  compute engine        │ K1│       │ K2│       │ K3│
  d2h engine                │ D1│       │ D2│       │ D3│
                    0   2   4   6   8   10  12  14  16  18

 three streams (µs)
  h2d engine        │ U1│ U2│ U3│
  compute engine        │ K1│ K2│ K3│
  d2h engine                │ D1│ D2│ D3│
                    0   2   4   6   8   10
```
*One stream serializes all nine steps (18 µs); with one stream per batch the engines work side by side and the whole thing takes 10 µs.*

Within each engine, work still runs one item at a time (real GPUs can run several small kernels concurrently, but a single compute queue is a common and useful simplification). When an engine frees up and several streams have work ready for it, some arbitration rule picks which goes next.

## Events: ordering across streams

Sometimes stream B must wait for something in stream A, but not for *everything* in A. **Events** express that:

- `cudaEventRecord(e, A)` puts a **marker** into stream A. The marker takes no time and uses no engine; it "fires" (completes) when everything before it in A has finished.
- `cudaStreamWaitEvent(B, e)` puts a marker into stream B that cannot complete until the most recent record of `e` has fired. Everything after it in B waits too.

The wait binds to the record that is latest **when the wait is issued**. Recording `e` again later doesn't affect waits that were already issued; it only affects waits issued afterwards. Waiting on an event that was never recorded completes immediately.

Worked example, on different data. Stream A uploads weights then runs a long kernel; stream B needs only the weights:

```text
 calls (issue order):  H2D wts → A,  RECORD ev → A,  KERNEL big → A,
                       WAIT ev → B,  KERNEL sml → B

  stream A  │    wts    │          big          │
                        ▲ ev fires
                        └─► WAIT in B done, sml ready
  stream B                                      │  sml  │
            0           3                       9       11
```
*The record fires at 3, so `sml` is ready at 3 instead of 9; it still has to queue for the compute engine behind `big`.*

Step by step:

| time | event                           | stream A          | stream B           |
|------|---------------------------------|-------------------|--------------------|
| 0    | H2D wts starts                  | wts running       | wait pending       |
| 3    | wts ends, ev fires, big starts  | big running       | wait done, sml ready |
| 9    | big ends, sml starts            | idle              | sml running        |
| 11   | sml ends                        | idle              | idle               |

Without the event, B would have to wait for all of A (for example with a host sync in between), losing the chance to start early. Had `sml` been a copy instead, it would have run 3-5 on the copy engine, fully overlapped.

## Host synchronization

The host can block until the device catches up:

- `cudaStreamSynchronize(s)`: wait until everything issued to `s` so far has finished;
- `cudaEventSynchronize(e)`: wait until the latest record of `e` has fired;
- `cudaDeviceSynchronize()`: wait until all issued work, on all streams, has finished.

While blocked, the host issues nothing, so the device may run dry: once the last piece of work ends, nothing new is queued until the host wakes up and issues again. A sync in the middle of a training step is a common cause of idle gaps. Implicit syncs (`cudaMemcpy` without `Async`, `.item()` in PyTorch, printing a GPU tensor) do the same thing in disguise.

## The legacy default stream

Calls that don't name a stream go to **stream 0**, the **legacy default stream**. For historical reasons it doesn't behave like an ordinary stream: it synchronizes with every other *blocking* stream.

- Work issued to stream 0 waits for all work issued earlier to blocking streams.
- Work issued to a blocking stream waits for all work issued earlier to stream 0.

Streams created with `cudaStreamNonBlocking` opt out of both rules. (CUDA also has a "per-thread" default stream that behaves like a normal stream; we don't model it.)

```text
 calls: KERNEL p → s1,  KERNEL q → s2,  H2D x → stream 0,  KERNEL r → s1,
        H2D y → s3 (non-blocking)

  s1 (blocking)   │         p         │       │   r   │
  s2 (blocking)                       │ q │
  stream 0                                │ x │
  s3 (nonblock)   │   y   │
                  0       2           5   6   7       9
```
*q is ready at 0 but queues behind p for the compute engine. `x` on stream 0 can't start until both p and q are done, and `r` on s1 must wait for `x`. The copy `y` on the non-blocking stream ignores the barrier and overlaps with p.*

This is why "my H2D copy doesn't overlap with compute" is so often a default-stream problem: a single innocent call with no stream argument (a `cudaMemset`, an allocator's internal copy) acts as a barrier across the whole device. The fix is to move work to explicitly created non-blocking streams.

## Pitfalls

- **Ready is not started.** Work can be ready (all its predecessors done) and still wait for its engine.
- **Markers are free but not optional.** A record or wait takes no time and no engine, yet it sits in its stream's order: later work in that stream waits for it, and on stream 0 a marker is also a barrier.
- **Which record?** A wait binds to the latest record issued before the wait, not before the work runs.
- **Syncs move the host clock, not the device.** The device keeps running; only issue times after the sync change.

## Vocabulary

- **Host / device**: the CPU issuing calls / the GPU running the work.
- **Stream**: an in-order queue of device work.
- **Engine**: a hardware unit that runs one kind of work (compute, H2D copy, D2H copy).
- **Event record / wait**: a marker that fires when its stream reaches it / a marker that blocks its stream until a recorded event fires.
- **Blocking / non-blocking stream**: whether a stream takes part in the legacy default stream's implicit synchronization.
- **Makespan**: the time the last piece of device work finishes.
