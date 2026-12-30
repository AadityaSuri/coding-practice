# CPU caches in one page (well, a few)

## Why caches exist

A load from DRAM costs on the order of 100 ns; a load from the L1 cache costs about 1 ns. A CPU hides that gap by keeping recently used memory in small, fast caches. Two habits of real programs make this work: **temporal locality** (data used now is likely to be used again soon) and **spatial locality** (data next to it is likely to be used soon). So caches never move single bytes. They move fixed-size **lines** (also called blocks), typically 64 bytes, and a "slow kernel" is very often one whose access pattern defeats those two habits.

## Lines, sets, ways

A cache with capacity C bytes and line size B holds C / B lines. They are grouped into **S sets** of **W ways** each (S × W lines in total). A given memory block may live only in **one** set, but in any of that set's ways.

- `W = 1`: **direct-mapped**. Each block has exactly one possible slot. Cheap, but two hot blocks that map to the same slot keep kicking each other out (**conflict misses**) even when the rest of the cache is empty.
- `S = 1`: **fully associative**. Any block can go anywhere. No conflict misses, but finding a line means checking every way.
- Everything in between is **W-way set-associative**. Real L1 data caches are usually 8- or 12-way, L2 caches 8-16 way.

## Splitting an address

Because B and S are powers of two, the hardware just slices the address bits:

```text
  byte address (e.g. 48 bits)
  ┌──────────────────────────────┬───────────────┬─────────────────┐
  │             tag              │   set index   │   byte offset   │
  │   the remaining high bits    │  log2(S) bits │   log2(B) bits  │
  └──────────────────────────────┴───────────────┴─────────────────┘

  offset = addr % B                block = addr // B
  set    = block % S               tag   = block // S
```
*The offset picks a byte inside the line, the set index picks the set, and the tag is stored with the line so the cache can tell which of the many blocks that share a set is actually there.*

Worked example with 32-byte lines and 8 sets: address `0x1a4` = 420.

```text
  420 = 0b 1 101 00100
           │  │    └── offset = 420 % 32  = 4
           │  └─────── set    = 13 % 8    = 5     (block = 420 // 32 = 13)
           └────────── tag    = 13 // 8   = 1
```
*Addresses 416-447 all share block 13; the next block (14) lands in set 6, so a sequential scan walks through the sets one after another.*

## Looking up and replacing

```text
           set 0      set 1      set 2      set 3          4 sets × 3 ways
         ┌───────┐  ┌───────┐  ┌───────┐  ┌───────┐
  way 0  │ tag 7 │  │ tag 2 │  │       │  │ tag 0 │
         ├───────┤  ├───────┤  ├───────┤  ├───────┤
  way 1  │ tag 1 │  │       │  │       │  │ tag 9 │
         ├───────┤  ├───────┤  ├───────┤  ├───────┤
  way 2  │ tag 4 │  │       │  │       │  │ tag 5 │
         └───────┘  └───────┘  └───────┘  └───────┘
                        ▲
                        └── block 13 → set 13 % 4 = 1, tag 13 // 4 = 3:
                            compared with set 1's tags only (tag 2) → miss
```
*A lookup checks only the ways of one set. Set 0 is full, so the next new block that maps there must evict one of tags 7, 1 or 4.*

On a **miss** in a full set, a **replacement policy** chooses the victim. **LRU** (least recently used) evicts the line that has gone longest without being touched; every access, hit or miss, makes its line the most recently used. Keeping each set as a recency order is the cleanest mental model:

```text
  3-way set, accesses to blocks  A  B  C  A  D

  after A     [A]              LRU ─────────► MRU
  after B     [A, B]
  after C     [A, B, C]        full
  after A     [B, C, A]        hit: A moves to the MRU end
  after D     [C, A, D]        miss: B (the LRU end) is evicted
```
*A FIFO policy would have evicted A at the last step, because it was loaded first; LRU keeps it because it was used recently.*

The three kinds of miss are useful vocabulary for the engineer's report: **compulsory** (first touch of a block), **capacity** (the working set is bigger than the cache) and **conflict** (too many hot blocks in one set).

## Writes

A write that hits changes the cached copy. When does memory see the change?

- **Write-through**: every write is also sent to memory immediately. Memory is always up to date, lines never need to be written back, but every store costs memory bandwidth.
- **Write-back**: only the cached copy changes, and the line is marked **dirty**. A dirty line is written to memory when it is evicted (or when the cache is flushed). Many stores to one line cost a single write-back, which is why most CPU caches are write-back.

A write that **misses** raises a separate design question with two standard answers:

- **write-allocate**: fetch the line into the cache (a fill, which may evict something), then perform the write on it.
- **no-write-allocate** (write-around): send the write to memory and leave the cache alone.

A cache's write-hit policy and its write-miss policy are separate choices; a simulator has to know both to count traffic correctly.

## Unaligned accesses

An access of `size` bytes at address `a` covers bytes `a .. a + size − 1`. If those bytes lie in two different blocks, the access **straddles** a line boundary and the hardware must touch both lines. For example, with 64-byte lines an 8-byte load at `0x7c` covers 124-131: bytes 124-127 in block 1 and 128-131 in block 2. Packed structs and unaligned SIMD loads do this constantly, and it is a classic hidden source of extra misses.

## Pitfalls

- Mixing up the order of the split: the set comes from the **low** bits of the block number, not of the address.
- Forgetting that a hit also changes LRU order.
- Counting an eviction when a set still had a free way.
- Treating `0x` addresses as decimal, or forgetting that hex digits may be uppercase.
