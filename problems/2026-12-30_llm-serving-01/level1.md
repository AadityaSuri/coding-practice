# KV-Cache Memory Planner — Level 1 of 3

You're on the inference-platform team of a company that serves open-weight LLMs on a fleet of GPUs. Every GPU loads one model's weights, and whatever memory is left over holds the **KV cache**: for every token of every running request, each transformer layer stores a key vector and a value vector for each KV head. Running out of KV-cache memory is the most common reason a request gets rejected, so the scheduler asks a planning service, before admitting work, how much memory requests need and whether they fit. You're writing that planner.

The planner is batch-style: it receives the fleet description and a list of requests as raw text, then answers a list of queries.

## Signature

```python
def plan_memory(models: list[str], gpus: list[str], requests: list[str], queries: list[str]) -> list[int]:
```

Return a list with one integer answer per query, in query order.

## Models

Each entry of `models` is

```
name,layers,kv_heads,head_dim,dtype
```

- `name` is a non-empty string of letters, digits, `_`, `.` and `-`. Model names are unique.
- `layers` (1-128), `kv_heads` (1-64) and `head_dim` (1-512) are integers.
- `dtype` is the element type of the cache: `fp32` (4 bytes), `fp16` (2 bytes), `bf16` (2 bytes) or `fp8` (1 byte).

One token's KV cache takes

```
bytes_per_token = 2 × layers × kv_heads × head_dim × bytes_per_element
```

The 2 is because every layer stores both a K and a V vector.

## GPUs

Each entry of `gpus` is

```
gpu_id,memory_mib,model,weights_mib
```

- `gpu_id` uses the same character set as model names; GPU ids are unique.
- `memory_mib` (1-200,000) is the GPU's total memory and `weights_mib` (0 ≤ `weights_mib` ≤ `memory_mib`) is what the model's weights occupy, both in MiB (1 MiB = 1,048,576 bytes).
- `model` is always one of the listed models.

The GPU's **KV budget** in bytes is `(memory_mib − weights_mib) × 1,048,576`.

## Requests

Each entry of `requests` is

```
req_id,gpu_id,prompt_tokens,max_new_tokens
```

- `req_id` uses the same character set; request ids are unique. `gpu_id` is always a listed GPU.
- `prompt_tokens` is 1-200,000 and `max_new_tokens` is 0-100,000.

The planner is conservative: a request's KV cache must hold `prompt_tokens + max_new_tokens` tokens, using the model of its GPU.

## Queries

Each query's parts are separated by single spaces. Every id named in a query exists.

| query | answer |
|---|---|
| `KV req_id` | the request's KV-cache size in bytes: `(prompt_tokens + max_new_tokens) × bytes_per_token` |
| `FITS req_id` | 1 if that size is ≤ its GPU's KV budget when the request runs alone on the GPU, otherwise 0 |

All arithmetic is exact integer arithmetic; Python integers are unbounded, so no answer overflows.

## Constraints

- Up to 50 models, 200 GPUs, 10,000 requests and 10,000 queries.

## Example 1

```python
plan_memory(
    ["llama-8b,32,8,128,bf16", "tiny,2,1,64,fp32"],
    ["l4-a,24576,llama-8b,16384", "t4-x,16,tiny,15"],
    ["r1,l4-a,1000,500", "r2,l4-a,60000,6000", "r3,l4-a,65000,536",
     "q1,t4-x,1000,24", "q2,t4-x,1000,25"],
    ["KV r1", "FITS r1", "FITS r2", "KV r3", "FITS r3", "KV q1", "FITS q1", "FITS q2"])
# -> [196608000, 1, 0, 8589934592, 1, 1048576, 1, 0]
```

`llama-8b` needs 2 × 32 × 8 × 128 × 2 = 131,072 bytes per token. GPU `l4-a` has 24576 − 16384 = 8192 MiB = 8,589,934,592 bytes of KV budget, which is exactly 65,536 tokens. `r1` needs 1500 tokens = 196,608,000 bytes. `r2` needs 66,000 tokens, too many. `r3` needs exactly 65,536 tokens, which fills the budget to the byte and still fits.

`tiny` needs 2 × 2 × 1 × 64 × 4 = 1024 bytes per token and `t4-x` has 1 MiB of budget, so 1024 tokens fit (`q1`) and 1025 don't (`q2`).

When this level passes, open `level2.md`.
