# Level 2 of 3 — Paged block pools and headroom

Allocating one contiguous byte range per request fragments GPU memory badly, so the serving engine now manages the KV cache as a pool of fixed-size **blocks** (pages). A block holds the K and V vectors of `block_tokens` consecutive tokens of one request, across all layers. A request always occupies whole blocks, and the engine also holds back a percentage of the free memory as headroom for activations and CUDA workspace.

## Paged GPUs

An entry of `gpus` may now have two more fields:

```
gpu_id,memory_mib,model,weights_mib,block_tokens,reserve_pct
```

- `block_tokens` is 1-256 and `reserve_pct` is 0-90.
- A GPU line with only the original four fields behaves as `block_tokens = 1`, `reserve_pct = 0`.

For a GPU, compute, all in integers:

```
block_bytes  = block_tokens × bytes_per_token          (bytes_per_token of the GPU's model)
usable_bytes = ⌊ (memory_mib − weights_mib) × 1,048,576 × (100 − reserve_pct) / 100 ⌋
capacity     = ⌊ usable_bytes / block_bytes ⌋          (whole blocks in the pool)
```

Multiply first, then divide once for `usable_bytes`: compute `free_bytes × (100 − reserve_pct)`, then floor-divide by 100.

A request on that GPU needs

```
blocks = ⌈ (prompt_tokens + max_new_tokens) / block_tokens ⌉
```

## What changes

- `KV req_id` is now the memory the request reserves: `blocks × block_bytes`.
- `FITS req_id` is 1 if `blocks ≤ capacity` of its GPU, otherwise 0.

For four-field GPUs these give exactly the level-1 answers.

## New queries

| query | answer |
|---|---|
| `BLOCKS req_id` | the number of blocks the request needs |
| `CAPACITY gpu_id` | the GPU's `capacity` in blocks (can be 0) |

## Constraints

- Same limits as level 1: up to 50 models, 200 GPUs, 10,000 requests and 10,000 queries.

## Example 1

```python
plan_memory(
    ["llama-8b,32,8,128,bf16"],
    ["h100-a,81920,llama-8b,49152,16,10", "l4-a,24576,llama-8b,16384"],
    ["a,h100-a,1000,24", "b,h100-a,1000,25", "c,l4-a,1000,25", "d,h100-a,200000,35920",
     "e,h100-a,200000,35921"],
    ["BLOCKS a", "BLOCKS b", "KV b", "CAPACITY h100-a", "FITS d", "FITS e", "BLOCKS c",
     "CAPACITY l4-a", "KV c"])
# -> [64, 65, 136314880, 14745, 1, 0, 1025, 65536, 134348800]
```

On `h100-a` a block holds 16 tokens, so `block_bytes` = 16 × 131,072 = 2,097,152. `a` has 1024 tokens = exactly 64 blocks. `b` has one token more and needs a 65th block, so it reserves 65 × 2,097,152 = 136,314,880 bytes.

The free memory is 32,768 MiB = 34,359,738,368 bytes. Keeping 90% of it gives ⌊34,359,738,368 × 90 / 100⌋ = 30,923,764,531 bytes, and ⌊30,923,764,531 / 2,097,152⌋ = 14,745 blocks. `d` needs 235,920 tokens = 14,745 blocks and just fits; `e` needs one more block.

`l4-a` is an old-style GPU: one-token blocks and no reserve, so `c` needs 1025 blocks and its `KV` is 1025 × 131,072 bytes, the same as at level 1.

When this level passes, open `level3.md`.
