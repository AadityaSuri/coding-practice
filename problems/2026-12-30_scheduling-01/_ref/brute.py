def _layers(lines):
    out = []
    for line in lines:
        parts = line.split()
        if len(parts) == 0 or parts[0][0] == "#":
            continue
        out.append((parts[0], int(parts[1]), int(parts[2])))
    return out


def _buckets(layers, cap):
    """Walk backward; returns list of buckets, each a list of (name, bytes, ready_time)."""
    buckets, cur, cur_bytes, clock = [], [], 0, 0
    for name, nb, bwd in reversed(layers):
        clock += bwd
        if nb == 0:
            continue
        if cur and cur_bytes + nb > cap:
            buckets.append(cur)
            cur, cur_bytes = [], 0
        cur.append((name, nb, clock))
        cur_bytes += nb
    if cur:
        buckets.append(cur)
    return buckets, clock


def _ring(k, nbytes, bw_den, lat):
    # 2(k-1) latency hops plus ceil(2(k-1) * bytes / den)
    if k == 1:
        return 0
    num = 2 * (k - 1) * nbytes
    return 2 * (k - 1) * lat + (num + bw_den - 1) // bw_den


def _simulate(cluster, layers, cap):
    buckets, bwd_end = _buckets(layers, cap)
    p = cluster["workers"]
    rows = []
    if "gpus_per_node" in cluster:
        g = cluster["gpus_per_node"]
        n = p // g
        nv_free = net_free = 0
        for b in buckets:
            size = sum(x[1] for x in b)
            ready = b[-1][2]
            a0 = max(ready, nv_free)
            a1 = a0 + _ring(g, size, g * cluster["nvlink_bandwidth"], cluster["nvlink_latency"])
            nv_free = a1
            b0 = max(a1, net_free)
            b1 = b0 + _ring(n, size, g * n * cluster["bandwidth"], cluster["latency"])
            net_free = b1
            rows.append([a0, a1, b0, b1])
        end = max([bwd_end] + [r[3] for r in rows])
    else:
        free = 0
        for b in buckets:
            size = sum(x[1] for x in b)
            start = max(b[-1][2], free)
            free = start + _ring(p, size, p * cluster["bandwidth"], cluster["latency"])
            rows.append([start, free])
        end = max([bwd_end] + [r[1] for r in rows])
    return buckets, rows, end


def plan_step(cluster, layers, queries):
    layers = _layers(layers)
    res = []
    for q in queries:
        parts = q.split()
        if parts[0] == "BUCKETS":
            bs, _ = _buckets(layers, int(parts[1]))
            res.append([[x[0] for x in b] for b in bs])
        elif parts[0] == "TIMELINE":
            res.append(_simulate(cluster, layers, int(parts[1]))[1])
        elif parts[0] == "STEP":
            res.append(_simulate(cluster, layers, int(parts[1]))[2])
        elif parts[0] == "BEST":
            best_cap, best_t = None, None
            for c in sorted(int(x) for x in parts[1:]):
                t = _simulate(cluster, layers, c)[2]
                if best_t is None or t < best_t:
                    best_cap, best_t = c, t
            res.append([best_cap, best_t])
    return res
