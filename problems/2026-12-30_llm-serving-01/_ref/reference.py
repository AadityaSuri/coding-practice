from bisect import bisect_right

DTYPE_BYTES = {"fp32": 4, "fp16": 2, "bf16": 2, "fp8": 1}
MIB = 1 << 20


def plan_memory(models, gpus, requests, queries):
    per_token = {}                                    # model -> KV bytes per token
    for line in models:
        name, layers, kv_heads, head_dim, dtype = line.split(",")
        per_token[name] = 2 * int(layers) * int(kv_heads) * int(head_dim) * DTYPE_BYTES[dtype]

    gpu = {}                                          # gpu_id -> (block_tokens, block_bytes, capacity)
    for line in gpus:
        f = line.split(",")
        gid, mem, model, weights = f[0], int(f[1]), f[2], int(f[3])
        block_tokens, reserve = (int(f[4]), int(f[5])) if len(f) == 6 else (1, 0)
        usable = (mem - weights) * MIB * (100 - reserve) // 100
        block_bytes = block_tokens * per_token[model]
        gpu[gid] = (block_tokens, block_bytes, usable // block_bytes)

    req = {}                                          # req_id -> (gpu_id, blocks)
    prefix = {gid: [0] for gid in gpu}                # gpu_id -> prefix sums of blocks in queue order
    for line in requests:
        rid, gid, prompt, new = line.split(",")
        bt = gpu[gid][0]
        blocks = (int(prompt) + int(new) + bt - 1) // bt
        req[rid] = (gid, blocks)
        p = prefix[gid]
        p.append(p[-1] + blocks)

    out = []
    for q in queries:
        p = q.split(" ")
        kind = p[0]
        if kind == "KV":
            gid, blocks = req[p[1]]
            out.append(blocks * gpu[gid][1])
        elif kind == "FITS":
            gid, blocks = req[p[1]]
            out.append(1 if blocks <= gpu[gid][2] else 0)
        elif kind == "BLOCKS":
            out.append(req[p[1]][1])
        elif kind == "CAPACITY":
            out.append(gpu[p[1]][2])
        elif kind == "BATCH":
            pre, start = prefix[p[1]], int(p[2])
            cap = gpu[p[1]][2]
            end = bisect_right(pre, pre[start] + cap) - 1
            out.append(end - start)
        elif kind == "HEADROOM":
            pre, start, count = prefix[p[1]], int(p[2]), int(p[3])
            used = pre[start + count] - pre[start]
            cap = gpu[p[1]][2]
            out.append(cap - used if used <= cap else -1)
    return out
