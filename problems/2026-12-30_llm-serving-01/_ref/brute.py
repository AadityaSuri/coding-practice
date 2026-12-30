def plan_memory(models, gpus, requests, queries):
    sizes = {"fp32": 4, "fp16": 2, "bf16": 2, "fp8": 1}
    model_cfg = {}
    for line in models:
        name, layers, heads, dim, dtype = line.split(",")
        model_cfg[name] = (int(layers), int(heads), int(dim), sizes[dtype])

    gpu_cfg = {}
    for line in gpus:
        f = line.split(",")
        if len(f) == 4:
            f = f + ["1", "0"]
        gpu_cfg[f[0]] = (int(f[1]), f[2], int(f[3]), int(f[4]), int(f[5]))

    def token_bytes(gid):
        layers, heads, dim, size = model_cfg[gpu_cfg[gid][1]]
        return 2 * layers * heads * dim * size

    def capacity(gid):
        mem, _, weights, bt, reserve = gpu_cfg[gid]
        free = (mem - weights) * 1024 * 1024
        usable = free * (100 - reserve) // 100
        return usable // (bt * token_bytes(gid))

    req = {}
    queue = {g: [] for g in gpu_cfg}
    for line in requests:
        rid, gid, prompt, new = line.split(",")
        tokens = int(prompt) + int(new)
        bt = gpu_cfg[gid][3]
        blocks = tokens // bt + (1 if tokens % bt else 0)
        req[rid] = (gid, blocks)
        queue[gid].append(blocks)

    out = []
    for q in queries:
        p = q.split()
        if p[0] == "KV":
            gid, blocks = req[p[1]]
            out.append(blocks * gpu_cfg[gid][3] * token_bytes(gid))
        elif p[0] == "FITS":
            gid, blocks = req[p[1]]
            out.append(int(blocks <= capacity(gid)))
        elif p[0] == "BLOCKS":
            out.append(req[p[1]][1])
        elif p[0] == "CAPACITY":
            out.append(capacity(p[1]))
        elif p[0] == "BATCH":
            free = capacity(p[1])
            n = 0
            for b in queue[p[1]][int(p[2]):]:
                if b > free:
                    break
                free -= b
                n += 1
            out.append(n)
        elif p[0] == "HEADROOM":
            s, c = int(p[2]), int(p[3])
            used = sum(queue[p[1]][s:s + c])
            cap = capacity(p[1])
            out.append(cap - used if used <= cap else -1)
    return out
