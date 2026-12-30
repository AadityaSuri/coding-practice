# Level 2 of 3 — Set-associative caches with LRU

The engineer's real machine has a 16-way L2 and a large shared L3, and they want to try fully associative models too. Each set can now hold several lines.

## Config

The config may contain a new key:

- `ways=W`: how many lines each set holds, `1 ≤ W ≤ 65,536`. If absent, `W = 1` (as in level 1).
- `S × W ≤ 131,072`.

`sets=1` with a large `ways` is a **fully associative** cache: every block competes for the same set.

## Replacement

The mapping of an address to its set and tag is unchanged. Within a set:

- A hit makes that line the set's **most recently used**.
- A miss loads the block as the most recently used line. If the set already holds `W` lines, the **least recently used** one is evicted first (one eviction). If it holds fewer, nothing is evicted.

Reads and writes still behave the same. Every access, hit or miss, counts as a use.

## Constraints

- Up to 100,000 trace lines.
- Up to 65,536 ways per set. The large tests use caches with tens of thousands of lines in one or two sets, so the work per access must not grow with `W`.

## Example 1

```python
simulate_cache("sets=1 line=16 ways=2",
    ["R 0x00 4", "R 0x10 4", "R 0x04 4", "R 0x20 4", "R 0x10 4", "R 0x00 8"])
# -> {"hits": 1, "misses": 5, "evictions": 3, "skipped": 0}
```

| access | block | result | set contents, LRU → MRU |
|---|---|---|---|
| `R 0x00 4` | 0 | miss | 0 |
| `R 0x10 4` | 1 | miss | 0, 1 |
| `R 0x04 4` | 0 | hit | 1, 0 |
| `R 0x20 4` | 2 | miss, evicts 1 | 0, 2 |
| `R 0x10 4` | 1 | miss, evicts 0 | 2, 1 |
| `R 0x00 8` | 0 | miss, evicts 2 | 1, 0 |

## Example 2

```python
simulate_cache("ways=2 sets=2 line=16", ["R 0x00 4", "R 0x20 4", "R 0x10 4", "R 0x40 4", "R 0x00 4"])
# -> {"hits": 0, "misses": 5, "evictions": 2, "skipped": 0}
```

Blocks 0, 2 and 4 all map to set 0, so with two ways they evict each other; block 1 sits alone in set 1.

When this level passes, open `level3.md`.
