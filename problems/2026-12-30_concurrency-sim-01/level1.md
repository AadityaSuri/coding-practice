# GPU Stream Timeline Simulator — Level 1 of 4

You're on the performance team of an ML training platform. A user reports that their data loader's host-to-device copies never overlap with compute, and the profiler output is hard to read. Before digging into a real profile, the team wants a deterministic simulator: feed it the **host-side trace** of GPU API calls (in the order the CPU issued them) and it reports when each operation ran on the device.

`THEORY.md` explains CUDA streams, copy engines and synchronization. Level 1 needs only the first section.

## Signature

```python
def simulate(trace: list[str]) -> dict:
```

## The trace

`trace` is a list of lines copied from a log file. Split each line on runs of whitespace (spaces and tabs; leading and trailing whitespace is ignored). A line with no tokens, or whose first token starts with `#`, is skipped. Every other line is a well-formed call. Commands are upper-case:

```
KERNEL <name> stream=<s> dur=<us>
H2D    <name> stream=<s> bytes=<n> bw=<bytes_per_us>
D2H    <name> stream=<s> bytes=<n> bw=<bytes_per_us>
HOST   <us>
```

- `KERNEL` launches a kernel that runs for `dur` microseconds.
- `H2D` copies host memory to the device, `D2H` copies device memory back to the host. A copy of `n` bytes at `bw` bytes per microsecond takes `⌈n / bw⌉` microseconds.
- `HOST` is CPU work between calls: the host spends `us` microseconds before issuing the next call.
- The `key=value` fields after the name come **in any order**.

`KERNEL`, `H2D` and `D2H` are the **operations** (ops). All times are integer microseconds.

## The model

The host has a clock that starts at 0. It goes through the trace in order. Issuing an op takes no host time and does not wait for the device (GPU calls are asynchronous); only `HOST` lines move the host clock forward. An op's **issue time** is the host clock when its line is reached.

The device executes the ops of a stream **in issue order, one after another**: an op starts at the later of its issue time and the end of the previous op on the same stream, and ends `duration` microseconds later.

At this level every op in a trace uses the **same stream**.

## Output

```python
{
  "ops":      {name: [start, end], ...},   # every op
  "makespan": T,                           # latest op end; 0 if there are no ops
  "busy":     {"compute": a, "h2d": b, "d2h": c},
  "host":     H                            # host clock after the last line
}
```

`busy` is the total duration of the kernels (`compute`), the H2D copies (`h2d`) and the D2H copies (`d2h`). All three keys are always present.

## Constraints

- Up to 10,000 lines.
- Op names are unique, made of letters, digits and `_ - . :`, and at most 40 characters.
- `1 ≤ s ≤ 64`, `1 ≤ dur ≤ 10,000`, `1 ≤ n ≤ 10⁹`, `1 ≤ bw ≤ 10⁶`, every copy takes at most 10,000 µs, `0 ≤ us ≤ 10⁶`.

## Example 1

```python
simulate(["# resnet step, single stream",
          "H2D   x0   stream=1 bytes=4000 bw=1000",
          "KERNEL conv1 dur=7 stream=1",
          "HOST 20",
          "",
          "KERNEL\tconv2 stream=1  dur=5",
          "D2H y0 bw=1000 stream=1 bytes=2500"])
# -> {"ops": {"x0": [0, 4], "conv1": [4, 11], "conv2": [20, 25], "y0": [25, 28]},
#     "makespan": 28, "busy": {"compute": 12, "h2d": 4, "d2h": 3}, "host": 20}
```

`x0` and `conv1` are both issued at time 0, so `conv1` waits for `x0`. The host then works for 20 µs; `conv2` is issued at 20, after the stream went idle at 11. `y0` takes ⌈2500 / 1000⌉ = 3 µs.

## Example 2

```python
simulate(["HOST 3", "KERNEL a stream=7 dur=2", "KERNEL b stream=7 dur=2", "HOST 10"])
# -> {"ops": {"a": [3, 5], "b": [5, 7]}, "makespan": 7,
#     "busy": {"compute": 4, "h2d": 0, "d2h": 0}, "host": 13}
```

When this level passes, open `level2.md`.
