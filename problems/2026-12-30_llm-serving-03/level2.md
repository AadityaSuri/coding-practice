# Level 2 of 4 — Forked sequences and copy-on-write

Parallel sampling and beam search generate several continuations of the same prompt. Copying the prompt's KV blocks for every branch wastes memory, so a branch is created by **forking**: the child shares all of its parent's physical blocks, and a shared block is copied only when one of its holders needs to write into it.

## Reference counts

Every block now has a **reference count**: the number of active sequences whose block table contains it. A block taken from the free queue starts at 1. A block is free (in the queue) exactly when its count is 0.

## New method

```python
def fork(self, parent: str, child: str) -> int: ...
```

Creates sequence `child` as an exact copy of `parent`: the same tokens and a block table with the same physical blocks in the same order. Every block in the table gets its reference count increased by 1. No block is taken from the queue. Returns the length of the child's block table.

Returns `-1` and changes nothing if `parent` isn't active or `child` is already active (this includes `child == parent`).

## Changed behaviour of existing methods

- **`free(seq)`** walks the table from the last entry to the first and decreases each block's reference count by 1. Only blocks whose count reaches 0 go to the back of the queue (in that walk order). It returns the number of blocks that reached 0. The other holders are unaffected.
- **`append_token(seq, token)`**, when the last block still has room:
  - if that block's reference count is 1, the token is written into it, as before;
  - if its count is greater than 1, the block is shared and must not be modified. **Copy-on-write**: take a new block from the front of the queue, copy the sequence's tokens from the old block into it, write the new token after them, replace the old block with the new one as the table's last entry, and decrease the old block's count by 1. Returns the new block's id. If the queue is empty, return `-1` and change nothing.

  When the last block is full, a new block is taken as in level 1, shared or not: nothing in a full block needs to change.

Without any `fork` calls everything behaves exactly as in level 1.

## Constraints

Same as level 1.

## Example 1

```python
["__init__", 8, 4]
["allocate", "p", [5, 6, 7, 8, 9, 10]]   # 2   p -> [0, 1]
["fork", "p", "q"]                       # 2   q -> [0, 1]; blocks 0 and 1 have count 2
["fork", "p", "q"]                       # -1  q already exists
["append_token", "q", 11]                # 2   block 1 is shared: q copies it into block 2
["append_token", "p", 12]                # 1   block 1 now has count 1: write in place
["append_token", "p", 13]                # 1
["append_token", "p", 14]                # 3   block 1 is full: new block
["block_table", "p"]                     # [0, 1, 3]
["block_table", "q"]                     # [0, 2]
["free", "p"]                            # 2   blocks 3 and 1 reach 0; block 0 drops to 1
["num_free"]                             # 6
```

Expected output: `[null, 2, 2, -1, 2, 1, 1, 3, [0, 1, 3], [0, 2], 2, 6]`.
