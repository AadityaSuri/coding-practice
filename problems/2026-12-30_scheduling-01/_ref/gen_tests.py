MAX_BYTES, MAX_BWD, MAX_CAP = 10 ** 9, 10 ** 6, 10 ** 12
CL_KEYS = {"workers", "bandwidth", "latency"}
HIER_KEYS = {"gpus_per_node", "nvlink_bandwidth", "nvlink_latency"}


def _digits(s):
    return isinstance(s, str) and len(s) > 0 and all("0" <= c <= "9" for c in s)


def _int(v, lo, hi):
    return type(v) is int and lo <= v <= hi


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 3):
        return False
    cluster, layers, queries = inp
    if not isinstance(cluster, dict) or not isinstance(layers, list) or not isinstance(queries, list):
        return False
    keys = set(cluster)
    if keys != CL_KEYS and not (level >= 4 and keys == CL_KEYS | HIER_KEYS):
        return False
    if not (_int(cluster["workers"], 1, 4096) and _int(cluster["bandwidth"], 1, 10 ** 6)
            and _int(cluster["latency"], 0, 1000)):
        return False
    if "gpus_per_node" in cluster:
        g = cluster["gpus_per_node"]
        if not (_int(g, 1, 64) and _int(cluster["nvlink_bandwidth"], 1, 10 ** 7)
                and _int(cluster["nvlink_latency"], 0, 1000)) or cluster["workers"] % g:
            return False
    big = level >= 3
    if not all(isinstance(x, str) for x in layers) or not all(isinstance(x, str) for x in queries):
        return False
    names, total, count = set(), 0, 0
    for line in layers:
        tok = line.split()
        if not tok or tok[0].startswith("#"):
            continue
        if len(tok) != 3 or tok[0] in names or not _digits(tok[1]) or not _digits(tok[2]):
            return False
        b, t = int(tok[1]), int(tok[2])
        if b > MAX_BYTES or not 1 <= t <= MAX_BWD:
            return False
        names.add(tok[0])
        total += b
        count += 1
    if not 1 <= count <= (200_000 if big else 2_000):
        return False
    if not 1 <= len(queries) <= (2_000 if big else 200):
        return False
    allowed = {"BUCKETS"} | ({"STEP", "TIMELINE"} if level >= 2 else set()) | ({"BEST"} if big else set())
    n_caps = n_list = 0
    for q in queries:
        tok = q.split()
        if not tok or tok[0] not in allowed:
            return False
        if tok[0] != "BEST" and len(tok) != 2:
            return False
        if len(tok) < 2 or not all(_digits(x) and 1 <= int(x) <= MAX_CAP for x in tok[1:]):
            return False
        if tok[0] in ("STEP", "BEST"):
            n_caps += len(tok) - 1
            if big and any(64 * int(x) < total for x in tok[1:]):
                return False
        else:
            n_list += 1
    if big and (n_caps > 5_000 or n_list > 5):
        return False
    return True


# ----------------------------------------------------------------- examples
EX_LAYERS = ["# layer  param_bytes  bwd_us", "embed 4000 30", "blk0.attn 3000 50", "blk0.mlp 5000 80",
             "blk1.attn 3000 50", "blk1.mlp 5000 80", "head 6000 40"]
EX_CL = {"workers": 4, "bandwidth": 100, "latency": 5}
EX_HIER = {"workers": 8, "bandwidth": 25, "latency": 10,
           "gpus_per_node": 4, "nvlink_bandwidth": 300, "nvlink_latency": 2}


def visible(level):
    if level == 1:
        return [
            [EX_CL, EX_LAYERS, ["BUCKETS 9000", "BUCKETS 20000"]],
            [EX_CL, ["conv1 2400 15", "  conv2\t9600  22 ", "", "fc 1200 5"], ["BUCKETS 5000"]],
        ]
    if level == 2:
        return [
            [EX_CL, EX_LAYERS, ["TIMELINE 9000", "STEP 9000", "TIMELINE 20000", "STEP 20000"]],
            [{"workers": 1, "bandwidth": 100, "latency": 5}, EX_LAYERS, ["TIMELINE 20000", "STEP 20000"]],
        ]
    if level == 3:
        return [[EX_CL, EX_LAYERS, ["BEST 20000 9000 30000", "STEP 30000"]]]
    return [
        [EX_HIER, EX_LAYERS, ["TIMELINE 9000", "STEP 9000", "BEST 9000 20000"]],
        [dict(EX_HIER, gpus_per_node=1), EX_LAYERS, ["TIMELINE 9000", "STEP 9000"]],
    ]


def edge(level):
    cl = dict(EX_CL)
    if level == 1:
        return [
            [cl, ["only 0 7"], ["BUCKETS 1"]],
            [cl, ["a 10 1", "b 10 1", "c 10 1"], ["BUCKETS 20", "BUCKETS 19", "BUCKETS 10", "BUCKETS 9"]],
            [cl, ["a 5 1", "relu 0 3", "b 5 1", "pool 0 2"], ["BUCKETS 10", "BUCKETS 4"]],
            [cl, ["# header", "w 1000000000 1000000", "x 1 1"], ["BUCKETS 1000000000", "BUCKETS 1000000001",
                                                                 "BUCKETS 999999999999"]],
            [cl, ["a 4 1", "b 12 1", "c 4 1", "d 4 1"], ["BUCKETS 8", "BUCKETS 16", "BUCKETS 12"]],
            [cl, ["   # nothing here", "\t", "x 0 1", "y 0 2"], ["BUCKETS 5"]],
        ]
    if level == 2:
        return [
            [cl, ["a 0 5", "b 0 7"], ["TIMELINE 10", "STEP 10"]],
            [cl, ["a 100 1", "b 100 1", "c 0 500"], ["TIMELINE 100", "STEP 100", "STEP 1000"]],
            [{"workers": 3, "bandwidth": 7, "latency": 0}, ["a 1 1", "b 2 1", "c 3 1"],
             ["TIMELINE 1", "TIMELINE 3", "STEP 6"]],
            [{"workers": 4096, "bandwidth": 1, "latency": 1000}, ["w 1000000000 1000000"],
             ["TIMELINE 5", "STEP 5"]],
            [{"workers": 2, "bandwidth": 10, "latency": 1}, ["a 40 10", "b 40 1", "c 40 1", "d 40 1"],
             ["TIMELINE 80", "TIMELINE 40", "STEP 120", "STEP 39"]],
            [{"workers": 1, "bandwidth": 1, "latency": 1000}, ["a 9 3", "b 9 4"], ["TIMELINE 9", "STEP 9"]],
        ]
    if level == 3:
        return [
            [cl, ["a 10 1", "b 10 1"], ["BEST 30 20 25", "BEST 20 30 25", "BEST 7"]],
            [{"workers": 1, "bandwidth": 5, "latency": 3}, ["a 10 1", "b 10 1"], ["BEST 99 7 30 20"]],
            [cl, ["a 0 3"], ["BEST 5 1 3", "STEP 2"]],
            [{"workers": 2, "bandwidth": 1, "latency": 0}, ["a 4 1", "b 4 100", "c 4 1"],
             ["BEST 4 8 12", "BEST 12 8 4 8", "STEP 8"]],
            [cl, EX_LAYERS, ["BEST 9000 9001 8999 9000", "BEST 5500 6000 6500 7000 7500 8000"]],
            [{"workers": 16, "bandwidth": 50, "latency": 40}, EX_LAYERS,
             ["BEST 26000 13000 9000 6500", "BEST 999999999999 26000", "TIMELINE 13000"]],
        ]
    return [
        [dict(EX_HIER, workers=4), EX_LAYERS, ["TIMELINE 9000", "STEP 9000", "BEST 6000 9000 20000"]],
        [dict(EX_HIER, workers=8, gpus_per_node=8), ["a 0 4", "b 0 1"], ["TIMELINE 3", "STEP 3"]],
        [{"workers": 64, "bandwidth": 3, "latency": 7, "gpus_per_node": 8, "nvlink_bandwidth": 1,
          "nvlink_latency": 0}, ["a 50 1", "b 50 1", "c 50 1"], ["TIMELINE 50", "TIMELINE 100", "BEST 50 100 150"]],
        [{"workers": 2, "bandwidth": 1000, "latency": 1000, "gpus_per_node": 1, "nvlink_bandwidth": 1,
          "nvlink_latency": 1000}, ["a 8 1", "b 8 1"], ["TIMELINE 8", "STEP 16"]],
        [{"workers": 4096, "bandwidth": 1, "latency": 1000, "gpus_per_node": 64, "nvlink_bandwidth": 10 ** 7,
          "nvlink_latency": 1000}, ["w 1000000000 1000000", "x 5 1"], ["TIMELINE 5", "STEP 1000000000"]],
        [{"workers": 6, "bandwidth": 2, "latency": 1, "gpus_per_node": 3, "nvlink_bandwidth": 1,
          "nvlink_latency": 5}, ["a 30 40", "b 6 1", "c 6 1", "d 6 1"], ["TIMELINE 6", "STEP 6", "BEST 6 12 54"]],
    ]


# ----------------------------------------------------------------- random
def _cluster(rng, level, small):
    if small:
        cl = {"workers": rng.choice([1, 2, 3, 4, 8]), "bandwidth": rng.choice([1, 2, 5, 10, 64]),
              "latency": rng.choice([0, 1, 3, 10])}
    else:
        cl = {"workers": rng.choice([8, 16, 32, 64, 128, 256, 1024]),
              "bandwidth": rng.choice([3125, 12500, 25000, 50000]),
              "latency": rng.choice([5, 10, 20, 50])}
    if level >= 4 and rng.random() < 0.85:
        g = rng.choice([d for d in (1, 2, 4, 8) if cl["workers"] % d == 0] + [cl["workers"]] * (cl["workers"] <= 64))
        cl.update(gpus_per_node=g,
                  nvlink_bandwidth=rng.choice([1, 3, 20, 50]) if small else rng.choice([150000, 300000, 450000]),
                  nvlink_latency=rng.choice([0, 1, 2]) if small else rng.choice([1, 2, 3]))
    return cl


def _small_layers(rng):
    n = rng.randint(1, 9)
    out = []
    for i in range(n):
        b = rng.choice([0, 0, 4, 4, 8, 8, 12, 16, 20, 32])
        out.append("L%d %d %d" % (i, b, rng.choice([1, 1, 2, 3, 5, 10, 40])))
    if rng.random() < 0.3:
        out.insert(rng.randrange(len(out) + 1), rng.choice(["# profiler dump", "", "  ", "\t# fp32 grads"]))
    if rng.random() < 0.3:
        i = rng.randrange(len(out))
        out[i] = "  " + out[i].replace(" ", rng.choice(["\t", "   "])) + " "
    return out


def _total(layers):
    t = 0
    for line in layers:
        tok = line.split()
        if tok and not tok[0].startswith("#"):
            t += int(tok[1])
    return t


def small(rng, level):
    layers = _small_layers(rng)
    total = _total(layers)
    cmds = ["BUCKETS"] + (["STEP", "TIMELINE", "TIMELINE"] if level >= 2 else [])
    qs = []
    lo = max(1, -(-total // 64)) if level >= 3 else 1
    choices = sorted({max(lo, c) for c in (4, 8, 12, 16, 20, 24, 32, 40, 3, 13, total, total + 1)})
    for _ in range(rng.randint(1, 4)):
        cmd = rng.choice(cmds)
        if level >= 3 and rng.random() < 0.6:
            k = rng.randint(1, 5)
            qs.append("BEST " + " ".join(str(rng.choice(choices)) for _ in range(k)))
        elif level >= 3 and cmd != "STEP" and rng.random() < 0.5:
            continue
        else:
            qs.append("%s %d" % (cmd, rng.choice(choices)))
    if not qs:
        qs.append("STEP %d" % choices[-1] if level >= 2 else "BUCKETS 8")
    return [_cluster(rng, level, True), layers, qs]


BLOCK = [("ln1", 1, 0.02), ("attn.qkv", 3, 1.0), ("attn.out", 1, 0.4), ("ln2", 1, 0.02),
         ("mlp.fc1", 4, 1.3), ("act", 0, 0.3), ("mlp.fc2", 4, 1.3), ("drop", 0, 0.05)]


def _model(rng, n_layers, hidden):
    """A transformer-ish profile: embedding, repeated blocks, head. Bytes are fp32 (4 per param)."""
    out = ["# layer param_bytes bwd_us", "embed %d %d" % (4 * hidden * 3 * hidden, rng.randint(20, 80))]
    unit = 4 * hidden * hidden
    i = 0
    n_layers -= 1                      # room for the head
    while len(out) < n_layers + 1:
        for suffix, mult, cost in BLOCK:
            nb = mult * unit if mult > 1 else (8 * hidden if suffix.startswith("ln") else mult * unit)
            if rng.random() < 0.1:
                nb += 4 * rng.randint(0, hidden)
            t = max(1, int(cost * hidden * hidden / 40000 * rng.uniform(0.8, 1.25)))
            out.append("b%d.%s %d %d" % (i, suffix, nb, min(t, MAX_BWD)))
        i += 1
    del out[n_layers:]
    out.append("head %d %d" % (4 * hidden * rng.randint(1000, 8000), rng.randint(30, 300)))
    return out


def _queries(rng, level, total, n_caps, n_list, step_frac=0.1):
    lo = max(1, -(-total // 64))
    hi = max(lo, total // 2)

    def cap():
        r = rng.random()
        if r < 0.1:
            return lo
        if r < 0.2:
            return max(lo, total // rng.choice([2, 4, 8, 16, 32]))
        return max(lo, min(hi, int(lo * (hi / lo) ** rng.random())))

    qs = []
    if level < 3:
        n_buckets = 0
        for _ in range(n_caps):
            c = rng.randint(1, max(1, total // 3)) if rng.random() < 0.2 else cap()
            if level == 1 or (n_buckets < 3 and rng.random() < 0.1):
                n_buckets += 1
                qs.append("BUCKETS %d" % c)
                if n_buckets >= 6:
                    break
            else:
                qs.append("%s %d" % ("STEP" if rng.random() < 0.7 else "TIMELINE", c))
        return qs
    for _ in range(n_list):
        qs.append("%s %d" % (rng.choice(["BUCKETS", "TIMELINE"]), cap()))
    left = n_caps
    while left > 0:
        if rng.random() < step_frac:
            qs.append("STEP %d" % cap())
            left -= 1
        else:
            k = min(left, rng.randint(1, 2 * max(1, n_caps // 40)))
            cs = [cap() for _ in range(k)]
            if rng.random() < 0.3:
                cs += [cs[0] + 1, max(lo, cs[0] - 1)]
            cs = cs[:left]
            qs.append("BEST " + " ".join(map(str, cs)))
            left -= len(cs)
    rng.shuffle(qs)
    return qs


def medium(rng, level):
    n = rng.randint(300, 1500)
    layers = _model(rng, n, rng.choice([64, 256, 512]))
    q = _queries(rng, level, _total(layers), rng.randint(20, 100) if level < 3 else 300, 2)
    return [_cluster(rng, level, rng.random() < 0.3), layers, q]


def large(rng, level):
    if level < 3:
        layers = _model(rng, 2000, rng.choice([512, 1024]))
        return [_cluster(rng, level, False), layers, _queries(rng, level, _total(layers), 200, 0)]
    layers = _model(rng, 40_000, rng.choice([768, 1024, 2048]))
    return [_cluster(rng, level, False), layers, _queries(rng, level, _total(layers), 4_000, 0)]


def scaled(rng, level, n):
    n = max(4, n)
    if level < 3:
        layers = _model(rng, min(n, 2000), 512)
        return [_cluster(rng, level, False), layers, _queries(rng, level, _total(layers), 50, 0)]
    layers = _model(rng, min(n, 200_000), 1024)
    return [_cluster(rng, level, False), layers,
            _queries(rng, level, _total(layers), min(5_000, max(1, n // 10)), 0)]
