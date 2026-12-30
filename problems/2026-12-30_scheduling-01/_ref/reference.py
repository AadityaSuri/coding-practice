from bisect import bisect_right


def _ceil_div(a, b):
    return -(-a // b)


class StepPlanner:
    def __init__(self, cluster, layer_lines):
        names, nbytes, bwd = [], [], []
        for line in layer_lines:
            tok = line.split()
            if not tok or tok[0].startswith("#"):
                continue
            names.append(tok[0])
            nbytes.append(int(tok[1]))
            bwd.append(int(tok[2]))
        # gradients in the order backward produces them (last layer first)
        self.g_names, self.g_ready = [], []
        prefix = [0]
        t = 0
        for i in range(len(names) - 1, -1, -1):
            t += bwd[i]
            if nbytes[i] > 0:            # parameter-free layers have no gradient
                self.g_names.append(names[i])
                self.g_ready.append(t)
                prefix.append(prefix[-1] + nbytes[i])
        self.prefix = prefix
        self.backward_end = t
        p = cluster["workers"]
        self.hier = "gpus_per_node" in cluster
        g = cluster.get("gpus_per_node", 1)
        n = p // g
        self.intra = (2 * (g - 1) * cluster.get("nvlink_latency", 0),
                      2 * (g - 1), g * cluster.get("nvlink_bandwidth", 1))
        self.inter = (2 * (n - 1) * cluster["latency"], 2 * (n - 1), g * n * cluster["bandwidth"])

    def _cost(self, params, nbytes):
        lat, mul, den = params
        return lat + _ceil_div(mul * nbytes, den)

    def bucket_ranges(self, cap):
        P, n, out, s = self.prefix, len(self.g_names), [], 0
        while s < n:
            e = bisect_right(P, P[s] + cap, s + 1) - 1
            if e == s:
                e = s + 1                # an oversized gradient goes alone
            out.append((s, e))
            s = e
        return out

    def timeline(self, cap):
        rows, e1, e2 = [], 0, 0
        P = self.prefix
        for s, e in self.bucket_ranges(cap):
            b = P[e] - P[s]
            s1 = max(self.g_ready[e - 1], e1)
            e1 = s1 + self._cost(self.intra, b)
            s2 = max(e1, e2)
            e2 = s2 + self._cost(self.inter, b)
            rows.append([s1, e1, s2, e2] if self.hier else [s2, e2])
        return rows, max(self.backward_end, e2)

    def step_time(self, cap):
        P, ready, n = self.prefix, self.g_ready, len(self.g_ready)
        la, ma, da = self.intra
        lb, mb, db = self.inter
        e1 = e2 = s = 0
        while s < n:
            base = P[s]
            e = bisect_right(P, base + cap, s + 1) - 1
            if e == s:
                e = s + 1
            b = P[e] - base
            r = ready[e - 1]
            e1 = (r if r > e1 else e1) + la - (-(ma * b) // da)
            e2 = (e1 if e1 > e2 else e2) + lb - (-(mb * b) // db)
            s = e
        return max(self.backward_end, e2)


def plan_step(cluster, layers, queries):
    pl = StepPlanner(cluster, layers)
    out = []
    for q in queries:
        tok = q.split()
        cmd, caps = tok[0], [int(x) for x in tok[1:]]
        if cmd == "BUCKETS":
            out.append([pl.g_names[s:e] for s, e in pl.bucket_ranges(caps[0])])
        elif cmd == "TIMELINE":
            out.append(pl.timeline(caps[0])[0])
        elif cmd == "STEP":
            out.append(pl.step_time(caps[0]))
        else:                            # BEST: fastest cap, ties to the smallest cap
            best = None
            for c in caps:
                t = pl.step_time(c)
                if best is None or (t, c) < best:
                    best = (t, c)
            out.append([best[1], best[0]])
    return out
