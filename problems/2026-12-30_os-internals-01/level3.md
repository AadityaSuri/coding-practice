# Level 3 of 3 — Write policies and line-crossing accesses

Hit rates alone don't explain the slowdown; the engineer wants to see memory traffic, and the packing code does unaligned stores. This level adds a write policy and lets accesses straddle a line boundary.

Some details of this level are intentionally unspecified, the way they would be in a real interview. Ask the interviewer (press `i` in the TUI) about anything you'd need to know before writing the code.

## Config

The config may contain a new key `write=back` or `write=through`. If it is absent, everything behaves exactly as in level 2 and the output is unchanged.

## Write policies

When `write=` is present, track memory traffic:

- **Fills**: every time a block is loaded into the cache, the line is read from memory: `mem_reads += 1`.
- **write=back**: a write that hits marks the line **dirty**. Lines loaded by a read start clean. When a dirty line is evicted, it is written to memory first: `mem_writes += 1`. Evicting a clean line costs nothing.
- **write=through**: lines are never dirty. Every write is also sent straight to memory: `mem_writes += 1`. Evictions cost nothing.

Hits and evictions are counted, and LRU order is updated, exactly as in level 2.

## Line-crossing accesses

From this level on, a well-formed access may cover bytes in two consecutive lines (for example `R 0x0e 4` with 16-byte lines covers bytes 14-17). Such an access touches both lines. Because `SIZE ≤ 16 ≤ B`, an access never touches more than two lines.

## Output

When `write=` is present, the dict has two more keys:

```python
{"hits": ..., "misses": ..., "evictions": ..., "skipped": ...,
 "mem_reads": ..., "mem_writes": ...}
```

Without `write=`, it has the same four keys as before.

## Constraints

- Up to 100,000 trace lines, up to 65,536 ways, `S × W ≤ 131,072`, as in level 2.

## Example 1

```python
simulate_cache("sets=1 line=16 ways=1 write=back", ["R 0x00 4", "W 0x04 4", "R 0x10 4", "R 0x20 4"])
# -> {"hits": 1, "misses": 3, "evictions": 2, "skipped": 0, "mem_reads": 3, "mem_writes": 1}
```

The write hits block 0 and makes it dirty. Loading block 1 evicts it, which writes it back. Loading block 2 evicts the clean block 1 for free.

## Example 2

```python
simulate_cache("sets=1 line=16 ways=2 write=through",
    ["R 0x00 4", "W 0x08 4", "W 0x0c 2", "R 0x10 4", "R 0x00 4"])
# -> {"hits": 3, "misses": 2, "evictions": 0, "skipped": 0, "mem_reads": 2, "mem_writes": 2}
```

Both writes hit block 0 and each goes straight to memory.
