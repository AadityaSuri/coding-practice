# Level 3 of 4 — Prefix caching

Most traffic shares long prompt prefixes: the same system prompt, the same few-shot examples, the same chat history resent with one more user turn. Recomputing their KV entries for every request wastes GPU time. With **prefix caching**, a full block is remembered by its contents, and a new sequence whose prompt starts with the same tokens reuses the existing block instead of computing a new one. Blocks that are no longer used by any sequence keep their contents until the space is actually needed, so a prefix that was used a moment ago is still there for the next request. `THEORY.md` has a section on this.

## Constructor

```python
def __init__(self, num_blocks: int, block_size: int, enable_prefix_caching: bool = False): ...
```

With `enable_prefix_caching` false or omitted, everything behaves exactly as in level 2. The rest of this level describes what changes when it is true.

## Prefix identity

Block `i` of a sequence (table entry `i`) is **full** when it holds `block_size` tokens. A full block's **prefix** is the sequence's first `(i + 1) · block_size` tokens: everything up to and including that block. Two full blocks hold interchangeable KV data exactly when their prefixes are equal, because a token's KV entry depends on every token before it.

The **prefix cache** maps a prefix to at most one physical block; a block is the cache entry for at most one prefix.

- **Registering.** Whenever a block becomes full, either in `allocate` (a newly taken block that receives `block_size` prompt tokens) or in `append_token` (the token just written fills the block, including a block just made by copy-on-write), it becomes the cache entry for its prefix, unless some block is already cached for that prefix. In that case it stays uncached. Nothing else ever registers a block.
- **Idle cached blocks.** When a cached block's reference count drops to 0 it goes to the back of the free queue as usual, but it **stays in the cache**.
- **Eviction.** Whenever a block is taken from the front of the queue (for `allocate`, for a new block in `append_token`, or for copy-on-write) and it is cached, it is removed from the cache first: its contents are about to be overwritten.

## `allocate(seq, tokens)` with caching

1. **Find hits.** For `i = 0, 1, 2, ...` over the prompt's full blocks (`(i + 1) · block_size ≤ len(tokens)`): if a block is cached for the prefix `tokens[0 : (i + 1) · block_size]`, block `i` is a **hit** and will reuse that cached block. Stop at the first full block that isn't a hit. The blocks after it, including any partial last block, are all taken fresh, even if a later prefix happens to be cached.
2. **Check space.** Let `f` be the number of fresh blocks needed and `h₀` the number of hit blocks whose reference count is currently 0 (they are sitting in the free queue). If the queue size minus `h₀` is less than `f`, return `-1` and change nothing: no hits are claimed and no blocks are taken or evicted.
3. **Claim hits first.** Each hit block's count increases by 1. A hit block whose count was 0 is removed from its place in the free queue (wherever it is).
4. **Then take fresh blocks** from the front of the queue for the remaining table entries, in order, registering each one that becomes full.

`allocate` returns `f`, the number of fresh blocks taken; hits don't count. The other methods are unchanged: `fork`, `free` and copy-on-write work on cached blocks exactly as on any other block, and `num_free` counts every block in the queue, cached or not.

## Constraints

- `1 ≤ num_blocks ≤ 200,000`.
- **Up to 200,000 operations**; the prompts passed to `allocate` hold at most 1,000,000 tokens in total.
- Other limits as in level 1. Expect pools of up to 200,000 blocks that are mostly free, and long prompts that share prefixes.

## Example 1

```python
["__init__", 10, 2, True]
["allocate", "a", [1, 2, 3, 4, 5]]      # 3  a -> [0, 1, 2]; blocks 0 and 1 are cached
["allocate", "b", [1, 2, 3, 4, 9]]      # 1  hits on 0 and 1; one fresh block -> [0, 1, 3]
["allocate", "c", [1, 2, 7, 7]]         # 1  hit on 0; [1, 2, 7, 7] is new -> [0, 4]
["free", "a"]                           # 1  block 2 reaches 0; queue: 5 6 7 8 9 2
["free", "b"]                           # 2  blocks 3 and 1 reach 0; queue: 5 6 7 8 9 2 3 1
["allocate", "d", [1, 2, 3, 4, 5, 6]]   # 1  hits on 0 and on idle block 1; fresh block 5
["block_table", "d"]                    # [0, 1, 5]
["num_free"]                            # 6
```

Expected output: `[null, 3, 1, 1, 1, 2, 1, [0, 1, 5], 6]`.

## Example 2

```python
["__init__", 3, 2, True]
["allocate", "x", [1, 2, 3, 4]]   # 2   x -> [0, 1], both cached
["free", "x"]                     # 2   queue: 2 1 0 (both still cached)
["allocate", "y", [8, 8]]         # 1   takes block 2
["free", "y"]                     # 1   queue: 1 0 2
["allocate", "z", [1, 2, 3, 4]]   # 0   both blocks are hits: z -> [0, 1]; queue: 2
["free", "z"]                     # 2   queue: 2 1 0
["allocate", "w", [9, 9, 9, 9]]   # 2   takes 2 and 1, evicting [8, 8] and [1, 2, 3, 4]
["allocate", "v", [1, 2, 3, 4]]   # -1  hit on idle block 0, but no block left for the second
["num_free"]                      # 1
```

Expected output: `[null, 2, 2, 1, 1, 0, 2, 2, -1, 1]`.
