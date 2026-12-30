# Paged KV-Cache Block Manager — Level 1 of 4

You're on the runtime team of an LLM inference engine. While a sequence is being generated, the GPU keeps a key/value entry for every token it has seen (the **KV cache**). Instead of one contiguous buffer per sequence, GPU memory is cut into a fixed pool of equal-sized **physical blocks**, each holding the KV entries of `block_size` consecutive tokens. Each sequence has a **block table**: the list of physical block ids holding its tokens, in order. `THEORY.md` explains paged attention and the vocabulary if it's new to you.

You're writing the block manager: the bookkeeping that hands out blocks, grows sequences one token at a time, and takes blocks back. The KV data itself isn't modelled, only which tokens live in which block.

## Interface

```python
class BlockManager:
    def __init__(self, num_blocks: int, block_size: int): ...
    def allocate(self, seq: str, tokens: list[int]) -> int: ...
    def append_token(self, seq: str, token: int) -> int: ...
    def free(self, seq: str) -> int: ...
    def block_table(self, seq: str) -> list[int]: ...
    def num_free(self) -> int: ...
```

Tests call the methods in order, as a list of operations such as `[["__init__", 6, 4], ["allocate", "a", [11, 12]], ["num_free"]]`; the expected output is the list of every call's return value (`None` for `__init__`).

## The pool and the free queue

Physical blocks are numbered `0 .. num_blocks − 1`. A block is either **in use** (it belongs to a sequence) or **free**. Free blocks wait in a **free queue**:

- At the start every block is free, and the queue holds `0, 1, ..., num_blocks − 1` from front to back.
- Whenever a block is needed, the block at the **front** of the queue is taken.
- A block that becomes free is put at the **back** of the queue.

## Sequences

A sequence (an active request) is identified by a string id. Its tokens fill its blocks in order: tokens `0 .. block_size − 1` live in its first block, the next `block_size` tokens in the second, and so on. Only the last block can be partially filled. A sequence with `L` tokens holds exactly `⌈L / block_size⌉` blocks.

### `allocate(seq, tokens) -> int`

Registers a new sequence with the given prompt (a non-empty list of token ids) and gives it `⌈len(tokens) / block_size⌉` blocks, taken from the front of the queue one after another; the first block taken becomes table entry 0, and so on. Returns the number of blocks taken.

Returns `-1` and changes nothing if `seq` is already an active sequence, or if the queue holds fewer blocks than needed (no partial allocation).

### `append_token(seq, token) -> int`

Adds one generated token to the end of the sequence and returns the id of the physical block the token was written into.

- If the sequence's last block still has room, the token goes there.
- If its last block is full (its length is a multiple of `block_size`), a new block is taken from the front of the queue and appended to the table, and the token goes into it.

Returns `-1` and changes nothing if `seq` isn't active, or if a new block is needed and the queue is empty.

### `free(seq) -> int`

The request finished. All of its blocks become free, released **from the last table entry to the first**, each going to the back of the queue in that order. The sequence stops being active; its id may be allocated again later. Returns the number of blocks that became free. Returns `-1` if `seq` isn't active.

### `block_table(seq) -> list[int]` and `num_free() -> int`

`block_table` returns a copy of the sequence's block table (`[]` if it isn't active). `num_free` returns the number of blocks in the free queue.

## Constraints

- `1 ≤ num_blocks ≤ 20,000`, `1 ≤ block_size ≤ 64`.
- Up to 20,000 operations; the prompts passed to `allocate` hold at most 200,000 tokens in total.
- Token ids are integers in `[0, 99,999]`. Sequence ids are strings of 1 to 32 characters.
- Operations may name sequences that don't exist; handle them as described above.

## Example 1

```python
["__init__", 6, 4]                              # None
["allocate", "a", [11, 12, 13, 14, 15]]         # 2   a -> [0, 1]
["allocate", "b", [21, 22, 23]]                 # 1   b -> [2]
["append_token", "a", 16]                       # 1   a's last block has room
["append_token", "b", 24]                       # 2   fills block 2
["append_token", "b", 25]                       # 3   block 2 is full: take block 3
["num_free"]                                    # 2   queue: 4, 5
["free", "a"]                                   # 2   releases 1, then 0 -> queue: 4, 5, 1, 0
["allocate", "c", [1, 2, 3, 4, 5, 6, 7, 8, 9]]  # 3
["block_table", "c"]                            # [4, 5, 1]
["allocate", "d", [1, 2, 3, 4, 5]]              # -1  needs 2 blocks, only 1 free
["num_free"]                                    # 1
```

## Example 2

```python
["__init__", 2, 2]
["allocate", "x", [7, 7, 7]]   # 2   x -> [0, 1]
["allocate", "x", [1]]         # -1  x is already active
["append_token", "y", 3]       # -1  unknown sequence
["append_token", "x", 8]       # 1
["append_token", "x", 9]       # -1  needs a new block, none free; x keeps 4 tokens
["free", "x"]                  # 2   queue: 1, 0
["free", "x"]                  # -1
["block_table", "x"]           # []
["allocate", "x", [5]]         # 1
["block_table", "x"]           # [1]
```

Expected output of example 2: `[null, 2, -1, -1, 1, -1, 2, -1, [], 1, [1]]`.
