# Level 4 of 4 — Rolling back speculative tokens

The engine now uses **speculative decoding**: a small draft model proposes several tokens, they are appended to the sequence, and the large model then verifies them in one pass. Rejected tokens must be taken back off the end of the sequence. Their KV entries are simply abandoned; the block manager only has to forget them.

## New method

```python
def rollback(self, seq: str, k: int) -> int: ...
```

Removes the last `k` tokens of the sequence. With `L` tokens before the call, the sequence has `L' = L − k` tokens afterwards and keeps only the first `⌈L' / block_size⌉` entries of its block table. The dropped entries are released from the last to the first, exactly like `free` releases blocks: each count decreases by 1, and blocks reaching 0 go to the back of the queue in that order (cached blocks stay cached). Returns the number of blocks that reached 0, which can be 0.

Returns `-1` and changes nothing if `seq` isn't active or `k` isn't in `1 ≤ k < L` (a sequence never becomes empty). `k` can be any integer.

## Writing after a rollback

After a rollback the sequence's last block may hold more tokens than the sequence still uses: the tokens after position `L' mod block_size` in that block are stale. `append_token` now decides as follows when the last block has room from the sequence's point of view (`L' mod block_size ≠ 0`):

- **In place** if the block's reference count is 1 and it is **not** cached. The token is written at position `L' mod block_size` of the block; whatever stale tokens followed it are gone.
- **Copy-on-write** if its count is greater than 1 **or it is cached**: a cached block's contents must stay intact for future hits even if nobody else uses it right now. As in level 2, take a new block from the front of the queue, copy the sequence's own `L' mod block_size` tokens of the old block into it, write the new token, replace the table's last entry, and decrease the old block's count by 1. If that count reaches 0, the old block goes to the back of the queue (after the new block was taken, and still cached). If the queue is empty, return `-1` and change nothing.

When `L' mod block_size = 0`, a new block is taken as before. A block that becomes full again, by either path, is registered in the prefix cache under the rules of level 3, using the sequence's current tokens as its prefix.

Without any `rollback` calls everything behaves exactly as in level 3. Rollbacks also work when prefix caching is disabled; then only the reference count matters.

## Constraints

Same as level 3: up to 200,000 operations and pools of up to 200,000 blocks.

## Example 1

```python
["__init__", 6, 4, True]
["allocate", "s", [1, 2, 3, 4, 5, 6]]          # 2   s -> [0, 1]; block 0 cached
["append_token", "s", 7]                       # 1
["append_token", "s", 8]                       # 1   block 1 is full and cached
["rollback", "s", 3]                           # 0   s has 5 tokens, still 2 blocks
["append_token", "s", 9]                       # 2   block 1 is cached: copy [5] into block 2,
                                               #     then block 1 reaches 0 (still cached)
["block_table", "s"]                           # [0, 2]
["allocate", "t", [1, 2, 3, 4, 5, 6, 7, 8]]    # 0   hits on block 0 and idle block 1
["rollback", "s", 5]                           # 1   s has 1 token; block 2 reaches 0
["append_token", "s", 10]                      # 3   block 0 is shared with t: copy-on-write
["block_table", "s"]                           # [3]
["rollback", "s", 2]                           # -1  s has only 2 tokens
```

Expected output: `[null, 2, 1, 1, 0, 2, [0, 2], 0, 1, 3, [3], -1]`.

## Example 2

```python
["__init__", 4, 2]
["allocate", "a", [1, 2, 3]]   # 2   a -> [0, 1]
["append_token", "a", 4]       # 1
["rollback", "a", 3]           # 1   a = [1]; block 1 reaches 0
["append_token", "a", 5]       # 0   in place: block 0 now holds [1, 5]
["append_token", "a", 6]       # 2   queue was 2 3 1
["block_table", "a"]           # [0, 2]
["num_free"]                   # 2
```

Expected output: `[null, 2, 1, 1, 0, 2, [0, 2], 2]`.
