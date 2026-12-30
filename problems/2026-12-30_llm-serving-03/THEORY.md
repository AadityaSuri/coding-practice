# Paged attention and KV-cache block management

A primer on how inference engines (vLLM, SGLang, TensorRT-LLM) manage the GPU memory that holds a sequence's attention state. No ML background is needed: this is memory management, much like virtual memory in an operating system.

## Why the KV cache is paged

To produce token `n + 1`, a transformer looks back at a **key** and a **value** vector for every earlier token. Recomputing them each step would be wasteful, so the engine stores them: the **KV cache**. It grows by one entry per token, and for a large model one token's entry is hundreds of kilobytes.

Early engines reserved one contiguous buffer per request, sized for the longest output it might produce. Most requests stop early, so much of that memory sat unused, and holes between buffers fragmented the rest.

**Paged attention** borrows the OS idea of pages. GPU memory is divided into a fixed pool of equal **physical blocks**, each holding the KV entries of `block_size` consecutive tokens. A sequence sees a contiguous run of **logical blocks** (its tokens 0..3 are logical block 0, tokens 4..7 logical block 1, ...), and a per-sequence **block table** maps each logical block to whichever physical block was free when it was needed, exactly like a page table maps virtual pages to physical frames.

```text
  sequence "chat-9": 10 tokens, block_size = 4

  logical blocks          block table
  ┌──────────────┐        ┌────┬────┐
  │ L0  t0 .. t3 │ ─────► │ L0 │ p7 │
  ├──────────────┤        ├────┼────┤
  │ L1  t4 .. t7 │ ─────► │ L1 │ p2 │
  ├──────────────┤        ├────┼────┤
  │ L2  t8 t9 -- │ ─────► │ L2 │ p5 │
  └──────────────┘        └────┴────┘

  physical pool
  ┌────┬────┬────┬────┬────┬────┬────┬────┐
  │ p0 │ p1 │ p2 │ p3 │ p4 │ p5 │ p6 │ p7 │
  │    │    │ L1 │    │    │ L2 │    │ L0 │
  └────┴────┴────┴────┴────┴────┴────┴────┘
```
*Logical blocks are contiguous; their physical blocks (p7, p2, p5) can be anywhere in the pool. Only the last block (L2, two of four slots used) has spare room, so at most block_size − 1 slots are wasted per sequence.*

Growing a sequence is cheap: when its last block fills up, one more physical block is taken from the free pool and added to the table. Finishing a request returns all its blocks to the pool.

## Sharing blocks: reference counts

Some requests produce several outputs from one prompt: parallel sampling ("give me 4 completions") or beam search (keep the best k partial outputs). All branches share the prompt's KV entries, so there is no reason to store them more than once.

A branch is made by **forking**: the new sequence's block table is a copy of the parent's, pointing at the same physical blocks. Each physical block carries a **reference count**, the number of block tables that contain it. A fork increments the count of every block in the table; finishing a sequence decrements them, and a block goes back to the free pool only when its count reaches zero.

## Copy-on-write

Full shared blocks are never modified again, so sharing them is always safe. The only block a sequence writes into is its partially filled last block, and after a fork that block is shared. If one branch wrote its next token there, the other branch would see it.

The fix is the OS trick of **copy-on-write**: when a sequence is about to write into a block whose reference count is above 1, it first takes a fresh block, copies its own tokens from the shared block into it, points its table at the copy, and decrements the old block's count. Then it writes. The last holder of a block has count 1 and simply writes in place.

```text
  block_size = 4. "beam-1" holds 6 tokens in physical blocks [3, 8]. Fork "beam-2".

  after fork                              beam-2 appends token x
  beam-1 [3, 8] ──┐                       beam-1 [3, 8] ──┐
  beam-2 [3, 8] ──┤                       beam-2 [3, 4] ──┤
                  ▼                                       ▼
  ┌────────────┬────────────┐            ┌────────────┬────────────┬────────────┐
  │ p3         │ p8         │            │ p3         │ p8         │ p4         │
  │ a b c d    │ e f · ·    │            │ a b c d    │ e f · ·    │ e f x ·    │
  │ ref 2      │ ref 2      │            │ ref 2      │ ref 1      │ ref 1      │
  └────────────┴────────────┘            └────────────┴────────────┴────────────┘
```
*Only the partially filled block is copied. p3 stays shared; p8 drops to count 1, so beam-1's next token is written into p8 directly.*

| event | p3 ref | p8 ref | p4 ref |
|---|---|---|---|
| fork beam-2 | 2 | 2 | - |
| beam-2 appends x (copy-on-write into p4) | 2 | 1 | 1 |
| beam-1 appends y (in place, p8 = e f y) | 2 | 1 | 1 |
| beam-1 finishes | 1 | 0 (free) | 1 |

## Prefix caching

Across *different* requests, prompts often begin with the same tokens: a fixed system prompt, a shared document, the previous turns of a chat. **Prefix caching** (vLLM calls it automatic prefix caching) lets a new request reuse full blocks computed for an earlier one.

The subtle part is what makes two blocks interchangeable. A token's key and value depend on **every token before it**, not just on the tokens in its own block. So a block is identified by its whole **prefix**: all tokens from the start of the sequence through the end of that block. Two blocks with identical contents but different histories are different blocks.

```text
  block_size = 3

  req A:  [ S Y S ][ q 1 2 ][ q 3 ]        prefixes of A's full blocks:
  req B:  [ S Y S ][ q 1 2 ][ r 7 7 ]        A0 = SYS
  req C:  [ q 1 2 ][ S Y S ]                 A1 = SYS q12

  prefix tree of cached full blocks

                (start)
           ┌───────┴────────┐
         "SYS"            "q12"      ← C's first block: same tokens as A1,
           │                │           but a different prefix
       "SYS q12"        "q12 SYS"
           │
     "SYS q12 r77"
```
*B reuses A's first two blocks and adds one of its own. C contains the same token groups as A but in another order, so none of its blocks match.*

Real engines name a block by combining the identity of the previous block with the tokens of this block (a chained hash), so a block's name covers its whole prefix without re-reading the prefix every time.

A new request walks its prompt block by block from the start and reuses cached blocks while they match. Once one block misses, every later block has a different prefix from anything that was continued from the cached path, so the walk stops there and the rest of the prompt gets fresh blocks.

Only **full** blocks are cached. A partially filled block is still being written to, so its contents are not final.

## Keeping finished blocks around

When a request finishes, its blocks' counts drop to zero. Without caching they are simply free. With caching, throwing their contents away would waste them: the next request with the same system prompt is probably seconds away. So a block with count zero goes back to the free pool **with its contents still cached**:

- it can be handed out as a fresh block like any other free block; at that moment its contents are overwritten, so it leaves the cache (**eviction**);
- or a new request can hit it in the cache, which pulls it back out of the free pool with count 1.

The order of the free pool then doubles as the eviction policy. If freed blocks join at the back and fresh blocks are taken from the front, the blocks evicted first are the ones that have been idle longest: least recently used.

```text
  free pool (front → back), * = idle but still cached

    front                       back
  ┌────┬────┬─────┬────┬─────┬─────┐
  │ p6 │ p0 │ p9* │ p1 │ p4* │ p2* │ ← p2 was released most recently
  └────┴────┴─────┴────┴─────┴─────┘
     │                    ▲
     │                    └── a new request hits p4's prefix: p4 leaves
     │                        from the middle of the pool, wherever it sits
     ▼
  next fresh block (never cached, nothing lost). Once p6 and p0 are used up,
  p9 is next: it is evicted, its prefix leaves the cache, the block is reused.
```
*Cache hits remove blocks from anywhere in the pool, while fresh blocks always come from the front.*

## Pitfalls

- A block's cache identity is its whole prefix, never only its own tokens.
- "Free" and "cached" are independent: an idle cached block is both.
- The walk for hits stops at the first miss, even if a later prefix happens to be cached.
- Count space before changing anything: a request that cannot fit must leave the pool, the counts and the cache exactly as they were. Idle blocks it would hit are themselves in the free pool, so claiming them uses up free space too.
- Copy-on-write copies the writer's tokens only, and the old block keeps its own contents for whoever still uses it.

## Vocabulary

- **physical block**: a fixed-size slot in the GPU pool, identified by an integer id.
- **logical block / block table**: a sequence's i-th group of `block_size` tokens / the list mapping logical to physical blocks.
- **reference count**: how many block tables contain a physical block.
- **fork**: create a sequence that shares all of another's blocks.
- **copy-on-write (COW)**: copy a shared block before writing into it.
- **prefix**: all tokens from the start of a sequence through the end of a given full block.
- **hit / miss**: a prompt block whose prefix is / isn't in the cache.
- **eviction**: dropping an idle cached block's contents so the block can be reused.
