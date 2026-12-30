# Cache Trace Simulator — Level 1 of 3

A performance engineer on an ML infrastructure team is chasing a slow host-side kernel: the code that packs tensor tiles before they are copied to the GPU. The arithmetic is trivial, so the suspicion is the CPU cache. They have captured a memory-access trace with a binary-instrumentation tool and want a small simulator that replays it through a model of the cache and reports what happened, so they can try different cache shapes and access patterns without touching hardware.

You are writing that simulator. `THEORY.md` explains how a cache maps addresses to lines and sets; the rules you need are also restated below.

## Signature

```python
def simulate_cache(config: str, trace: list[str]) -> dict:
```

## Config

`config` is one line of `key=value` tokens separated by one or more spaces or tabs, in any order, possibly with leading or trailing whitespace. At this level it has exactly two keys:

- `sets=S`: the number of sets, a power of two, `1 ≤ S ≤ 65,536`.
- `line=B`: the line size in bytes, a power of two, `16 ≤ B ≤ 256`.

At this level every set holds **one** line (a direct-mapped cache). The config is always well formed.

## Trace

Each entry of `trace` is one line of raw text from the capture tool. After splitting it on whitespace (spaces and tabs, any amount, leading and trailing ignored):

- A line with no tokens (blank), or whose first token starts with `#` (a comment), is **ignored**.
- A **well-formed access** has exactly three tokens `OP ADDR SIZE`:
  - `OP` is exactly `R` (read) or `W` (write).
  - `ADDR` is `0x` (lowercase x) followed by 1 to 12 hex digits, either case: the byte address.
  - `SIZE` is one or more decimal digits with value `1 ≤ SIZE ≤ 16`: the number of bytes accessed.
- Any other line is **malformed**: it is skipped and counted.

An access covers the bytes `ADDR .. ADDR + SIZE − 1`. At this level every well-formed access stays inside one line.

## Replaying an access

```text
block = ADDR // B        which line-sized chunk of memory the address is in
set   = block % S        which set it must live in
tag   = block // S       identifies the block among those sharing that set
```

Look in the set:

- If it holds a line with this tag, the access is a **hit**.
- Otherwise it is a **miss**: the block is loaded into the set. If the set already held a line (with another tag), that line is thrown out first, which is an **eviction**.

Reads and writes behave the same at this level. The cache starts empty.

## Output

Return a dict with four integer counts:

```python
{"hits": ..., "misses": ..., "evictions": ..., "skipped": ...}
```

`skipped` is the number of malformed lines. Ignored lines (blank or comment) are not counted anywhere.

## Constraints

- Up to 20,000 trace lines.

## Example 1

```python
simulate_cache("sets=4 line=16",
    ["R 0x00 4", "R 0x08 8", "W 0x40 4", "R 0x0c 4", "R 0x104 2", "# warmup done",
     "R 0x3f 1", "R 0x10 4 x", "", "  W   0x40\t4  "])
# -> {"hits": 1, "misses": 6, "evictions": 4, "skipped": 1}
```

`0x00` and `0x08` are both in block 0 (set 0), so the second access hits. `0x40` is block 4, also set 0 but with tag 1, so it evicts block 0, and `0x0c` evicts it back. `0x104` is block 16, set 0 again. `0x3f` is block 3, set 3, still empty. `R 0x10 4 x` has four tokens and is skipped; the comment and the blank line are ignored. The last line is a well-formed write to block 4, which evicts block 16.

## Example 2

```python
simulate_cache("  line=32   sets=1 ", ["R 0x20 4", "W 0x3c 4", "R 0x00 1", "R 0x20 4", "bogus line"])
# -> {"hits": 1, "misses": 3, "evictions": 2, "skipped": 1}
```

With one set, blocks 0 and 1 keep evicting each other. `W 0x3c 4` covers bytes 60-63, the end of block 1, so it hits.

When this level passes, open `level2.md`.
