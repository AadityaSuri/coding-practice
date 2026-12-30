import re

ID = re.compile(r"[A-Za-z0-9_.\-]+")
NUM = re.compile(r"0|[1-9][0-9]*")
DTYPES = {"fp32": 4, "fp16": 2, "bf16": 2, "fp8": 1}
KINDS = {1: ("KV", "FITS"), 2: ("KV", "FITS", "BLOCKS", "CAPACITY"),
         3: ("KV", "FITS", "BLOCKS", "CAPACITY", "BATCH", "HEADROOM")}
MAX_MEM, MAX_PROMPT, MAX_NEW = 200_000, 200_000, 100_000


def _lim(level):
    return 50_000 if level >= 3 else 10_000


def _num(s, lo, hi):
    return isinstance(s, str) and NUM.fullmatch(s) is not None and lo <= int(s) <= hi


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 4 and all(isinstance(x, list) for x in inp)):
        return False
    if not all(isinstance(s, str) for lst in inp for s in lst):
        return False
    models, gpus, requests, queries = inp
    lim = _lim(level)
    if len(models) > 50 or len(gpus) > 200 or len(requests) > lim or len(queries) > lim:
        return False
    mset = set()
    for line in models:
        f = line.split(",")
        if len(f) != 5 or not ID.fullmatch(f[0]) or f[0] in mset:
            return False
        if not (_num(f[1], 1, 128) and _num(f[2], 1, 64) and _num(f[3], 1, 512) and f[4] in DTYPES):
            return False
        mset.add(f[0])
    gset = {}
    for line in gpus:
        f = line.split(",")
        if len(f) not in (4, 6) or (len(f) == 6 and level < 2):
            return False
        if not ID.fullmatch(f[0]) or f[0] in gset or f[2] not in mset:
            return False
        if not (_num(f[1], 1, MAX_MEM) and _num(f[3], 0, int(f[1]))):
            return False
        if len(f) == 6 and not (_num(f[4], 1, 256) and _num(f[5], 0, 90)):
            return False
        gset[f[0]] = 0
    rset = set()
    for line in requests:
        f = line.split(",")
        if len(f) != 4 or not ID.fullmatch(f[0]) or f[0] in rset or f[1] not in gset:
            return False
        if not (_num(f[2], 1, MAX_PROMPT) and _num(f[3], 0, MAX_NEW)):
            return False
        rset.add(f[0])
        gset[f[1]] += 1
    for q in queries:
        p = q.split(" ")
        if p[0] not in KINDS[min(level, 3)]:
            return False
        if p[0] in ("KV", "FITS", "BLOCKS"):
            if len(p) != 2 or p[1] not in rset:
                return False
        elif p[0] == "CAPACITY":
            if len(p) != 2 or p[1] not in gset:
                return False
        elif p[0] == "BATCH":
            if len(p) != 3 or p[1] not in gset or not _num(p[2], 0, gset[p[1]]):
                return False
        else:
            if len(p) != 4 or p[1] not in gset or not _num(p[2], 0, gset[p[1]]) \
                    or not _num(p[3], 0, gset[p[1]] - int(p[2])):
                return False
    return True


# ----------------------------------------------------------------- examples
def visible(level):
    if level == 1:
        return [
            [["llama-8b,32,8,128,bf16", "tiny,2,1,64,fp32"],
             ["l4-a,24576,llama-8b,16384", "t4-x,16,tiny,15"],
             ["r1,l4-a,1000,500", "r2,l4-a,60000,6000", "r3,l4-a,65000,536",
              "q1,t4-x,1000,24", "q2,t4-x,1000,25"],
             ["KV r1", "FITS r1", "FITS r2", "KV r3", "FITS r3", "KV q1", "FITS q1", "FITS q2"]],
        ]
    if level == 2:
        return [
            [["llama-8b,32,8,128,bf16"],
             ["h100-a,81920,llama-8b,49152,16,10", "l4-a,24576,llama-8b,16384"],
             ["a,h100-a,1000,24", "b,h100-a,1000,25", "c,l4-a,1000,25", "d,h100-a,200000,35920",
              "e,h100-a,200000,35921"],
             ["BLOCKS a", "BLOCKS b", "KV b", "CAPACITY h100-a", "FITS d", "FITS e", "BLOCKS c",
              "CAPACITY l4-a", "KV c"]],
        ]
    return [
        [["mini,4,8,128,fp16", "tiny,2,1,64,fp32"],
         ["dev0,40,mini,37,16,25", "t4-x,16,tiny,15"],
         ["q0,dev0,20,12", "q1,dev0,40,8", "x0,t4-x,100,0", "q2,dev0,10,7", "q3,dev0,64,16",
          "q4,dev0,5,3"],
         ["CAPACITY dev0", "BATCH dev0 0", "BATCH dev0 1", "BATCH dev0 3", "BATCH dev0 5",
          "HEADROOM dev0 0 3", "HEADROOM dev0 2 3", "HEADROOM dev0 0 4", "HEADROOM dev0 4 0",
          "BATCH t4-x 0"]],
    ]


def edge(level):
    if level == 1:
        return [
            # weights fill the whole GPU: nothing fits
            [["m,1,1,1,fp8"], ["g,100,m,100"], ["r,g,1,0"], ["KV r", "FITS r"]],
            # exact byte boundary: 2·1·1·4·1 = 8 bytes/token, 1 MiB = 131072 tokens
            [["m,1,1,4,fp8"], ["g,1,m,0"], ["a,g,131072,0", "b,g,131071,2", "c,g,31072,100000"],
             ["FITS a", "FITS b", "FITS c", "KV a", "KV b"]],
            # largest config × largest request
            [["huge,128,64,512,fp32"], ["g,200000,huge,0"], ["r,g,200000,100000", "s,g,1,0"],
             ["KV r", "FITS r", "KV s", "FITS s"]],
            # same dtype size for fp16 and bf16; several models on several GPUs
            [["a,10,4,64,fp16", "b,10,4,64,bf16", "c,10,4,64,fp8"],
             ["g1,10,a,1", "g2,10,b,1", "g3,10,c,1"],
             ["x,g1,900,21", "y,g2,900,22", "z,g3,1843,0", "w,g3,1843,1"],
             ["KV x", "FITS x", "KV y", "FITS y", "KV z", "FITS z", "KV w", "FITS w"]],
            # no queries / unused models
            [["m,2,2,2,fp16", "n,3,3,3,fp32"], ["g,5,m,1"], ["r,g,3,4"], []],
            # many requests asked several times
            [["m,8,2,64,bf16"], ["g,3,m,1"], ["r%d,g,%d,%d" % (i, 50 * i + 1, i) for i in range(12)],
             ["FITS r%d" % i for i in range(12)] + ["KV r%d" % i for i in range(12)] + ["FITS r3"]],
        ]
    if level == 2:
        return [
            # exact multiples and one-over for block rounding
            [["m,1,1,1,fp8"], ["g,1,m,0,16,0"], ["a,g,16,0", "b,g,16,1", "c,g,1,0", "d,g,32,0"],
             ["BLOCKS a", "BLOCKS b", "BLOCKS c", "BLOCKS d", "KV c", "KV b", "CAPACITY g"]],
            # reserve rounding: 2 MiB × 67% is not a whole number of bytes
            [["m,1,1,4,fp8"], ["g,2,m,0,1,33", "h,2,m,0,7,33", "k,7,m,0,256,90"],
             ["a,g,175636,0", "b,g,175636,1", "c,h,1,0"],
             ["CAPACITY g", "CAPACITY h", "CAPACITY k", "FITS a", "FITS b", "KV c"]],
            # pool too small for even one block
            [["m,32,8,128,fp16"], ["g,10,m,9,256,50"], ["r,g,1,0"], ["CAPACITY g", "FITS r", "BLOCKS r", "KV r"]],
            # mixing old-style and paged GPUs serving the same model
            [["m,4,2,32,fp32"], ["old,2,m,1", "new,2,m,1,1,0", "big,2,m,1,256,0"],
             ["a,old,1000,24", "b,new,1000,24", "c,big,1000,24"],
             ["KV a", "KV b", "KV c", "CAPACITY old", "CAPACITY new", "CAPACITY big", "BLOCKS a", "BLOCKS c"]],
            # max reserve, last block exactly fills the pool
            [["m,2,2,64,bf16"], ["g,10,m,0,128,90"], ["r,g,1024,0", "s,g,1024,1", "t,g,1,0"],
             ["CAPACITY g", "BLOCKS r", "FITS r", "BLOCKS s", "FITS s", "FITS t"]],
            [["m,1,1,1,fp8"], ["g,1,m,1,4,0"], ["r,g,1,0"], ["CAPACITY g", "FITS r", "KV r"]],
        ]
    return [
        # empty queue
        [["m,1,1,1,fp8"], ["g,1,m,0,16,0", "h,1,m,0"], ["r,h,5,0"],
         ["BATCH g 0", "HEADROOM g 0 0", "BATCH h 1", "BATCH h 0"]],
        # head request alone does not fit: batch is 0 even though later ones would fit
        [["m,1,1,64,fp8"], ["g,1,m,1,16,0", "h,2,m,1,16,50"],
         ["a,h,5000,0", "b,h,16,0", "c,h,16,0", "d,g,1,0"],
         ["CAPACITY h", "BATCH h 0", "BATCH h 1", "BATCH h 2", "HEADROOM h 1 2", "HEADROOM h 0 1",
          "BATCH g 0", "HEADROOM g 0 1", "HEADROOM g 0 0"]],
        # whole queue fits exactly
        [["m,1,1,1,fp8"], ["g,1,m,0,256,0"], ["r%d,g,16384,0" % i for i in range(32)],
         ["CAPACITY g", "BATCH g 0", "HEADROOM g 0 32", "BATCH g 31", "BATCH g 32", "HEADROOM g 32 0"]],
        # one over the pool
        [["m,1,1,1,fp8"], ["g,1,m,0,256,0"], ["r%d,g,16384,0" % i for i in range(32)] + ["x,g,1,0"],
         ["BATCH g 0", "HEADROOM g 0 33", "HEADROOM g 1 32", "BATCH g 1"]],
        # interleaved queues on two GPUs
        [["m,2,2,16,fp16"], ["a,1,m,0,8,0", "b,1,m,0,4,20"],
         ["r%d,%s,%d,%d" % (i, "ab"[i % 3 == 0], 100 * (i % 7) + 1, 3 * i) for i in range(30)],
         ["BATCH a %d" % i for i in range(0, 21, 4)] + ["BATCH b %d" % i for i in range(0, 11, 2)]
         + ["HEADROOM a 0 20", "HEADROOM b 0 10", "HEADROOM a 3 5", "HEADROOM b 9 1"]],
        # earlier queries keep working
        [["m,4,4,64,fp8"], ["g,4,m,2,32,10"], ["r%d,g,%d,%d" % (i, 50 * i + 1, i) for i in range(20)],
         ["KV r3", "FITS r19", "BLOCKS r7", "CAPACITY g", "BATCH g 0", "BATCH g 10", "HEADROOM g 5 5"]],
    ]


# ----------------------------------------------------------------- random
def _model(rng, name, tiny=False):
    if tiny:
        return "%s,%d,%d,%d,%s" % (name, rng.randint(1, 4), rng.randint(1, 4), rng.choice([1, 2, 8, 16, 64]),
                                   rng.choice(list(DTYPES)))
    return "%s,%d,%d,%d,%s" % (name, rng.choice([16, 24, 32, 40, 48, 64, 80, 96, 128]),
                               rng.choice([1, 2, 4, 8, 16, 32, 64]), rng.choice([64, 80, 96, 128, 256, 512]),
                               rng.choice(list(DTYPES)))


def _per_token(model_line):
    f = model_line.split(",")
    return 2 * int(f[1]) * int(f[2]) * int(f[3]) * DTYPES[f[4]]


def _gpu(rng, level, gid, model_line, want_blocks, bt=None, reserve=None):
    """A GPU whose pool holds about want_blocks blocks of the given model."""
    paged = level >= 2 and (bt is not None or rng.random() < 0.75)
    if paged:
        bt = bt or rng.choice([1, 4, 8, 16, 16, 32, 64, 128, 256])
        reserve = rng.choice([0, 5, 8, 10, 15, 33, 50, 90]) if reserve is None else reserve
    else:
        bt, reserve = 1, 0
    block_bytes = bt * _per_token(model_line)
    free_mib = max(0, min(MAX_MEM, want_blocks * block_bytes * 100 // ((100 - reserve) * (1 << 20)) + rng.randint(0, 1)))
    weights = rng.randint(0, min(80_000, MAX_MEM - free_mib)) if rng.random() < 0.8 else 0
    mem = max(1, free_mib + weights)
    name = model_line.split(",")[0]
    if paged:
        return "%s,%d,%s,%d,%d,%d" % (gid, mem, name, weights, bt, reserve)
    return "%s,%d,%s,%d" % (gid, mem, name, weights)


def _queries(rng, level, rids, queues, n):
    kinds = KINDS[level]
    out = []
    gids = list(queues)
    for _ in range(n):
        k = rng.choice(kinds)
        if k in ("KV", "FITS", "BLOCKS"):
            if not rids:
                if level < 2:
                    continue
                k = "CAPACITY"
            else:
                out.append("%s %s" % (k, rng.choice(rids)))
                continue
        g = rng.choice(gids)
        ln = queues[g]
        if k == "CAPACITY":
            out.append("CAPACITY %s" % g)
        elif k == "BATCH":
            out.append("BATCH %s %d" % (g, rng.randint(0, ln)))
        else:
            s = rng.randint(0, ln)
            out.append("HEADROOM %s %d %d" % (g, s, rng.randint(0, ln - s)))
    return out


def _build(rng, level, n_models, n_gpus, n_req, n_query, tokens, tiny, want_blocks):
    models = [_model(rng, "m%d" % i, tiny) for i in range(n_models)]
    gpus, queues, gpu_bt = [], {}, {}
    for i in range(n_gpus):
        m = rng.choice(models)
        line = _gpu(rng, level, "g%d" % i, m, want_blocks())
        gpus.append(line)
        queues["g%d" % i] = 0
    requests, rids = [], []
    gids = list(queues)
    for i in range(n_req):
        g = rng.choice(gids)
        p, nw = tokens()
        requests.append("r%d,%s,%d,%d" % (i, g, p, nw))
        rids.append("r%d" % i)
        queues[g] += 1
    return [models, gpus, requests, _queries(rng, level, rids, queues, n_query)]


def small(rng, level):
    def tokens():
        return rng.choice([1, 2, 7, 8, 15, 16, 17, 31, 33, 100]), rng.choice([0, 0, 1, 3, 8, 16])
    return _build(rng, level, rng.randint(1, 3), rng.randint(1, 3), rng.randint(0, 14), rng.randint(1, 15),
                  tokens, True, lambda: rng.choice([0, 1, 2, 3, 5, 8, 20, 60]))


def medium(rng, level):
    def tokens():
        return rng.randint(1, 8000), rng.randint(0, 2000)
    return _build(rng, level, rng.randint(2, 8), rng.randint(2, 20), rng.randint(300, 2000), rng.randint(300, 2000),
                  tokens, False, lambda: rng.randint(10, 6000))


def _big(rng, level, n, n_gpus):
    models = ["m%d,%d,%d,%d,%s" % (i, rng.choice([12, 16, 24]), rng.choice([1, 2, 4]), rng.choice([64, 128]),
                                    rng.choice(["fp8", "fp16", "bf16"])) for i in range(4)]
    gpus, queues = [], {}
    gids = ["g%d" % i for i in range(n_gpus)]
    plan = {}
    for g in gids:
        m = rng.choice(models)
        bt = rng.choice([16, 32]) if level >= 2 else None
        plan[g] = (m, bt)
        queues[g] = 0
    requests, rids, sums = [], [], {g: 0 for g in gids}
    for i in range(n):
        g = rng.choice(gids)
        p, nw = rng.randint(1, 300), rng.randint(0, 100)
        requests.append("r%d,%s,%d,%d" % (i, g, p, nw))
        rids.append("r%d" % i)
        queues[g] += 1
        bt = plan[g][1] or 1
        sums[g] += -(-(p + nw) // bt)
    for g in gids:
        m, bt = plan[g]
        # pool holds roughly a third to a half of the whole queue, so batches are long
        want = sums[g] * rng.randint(30, 50) // 100 + 1
        gpus.append(_gpu(rng, level, g, m, want, bt=bt, reserve=rng.choice([0, 5, 10]) if bt else None))
    if level >= 3:
        queries = []
        for _ in range(n):
            g = rng.choice(gids)
            ln = queues[g]
            if rng.random() < 0.6:
                queries.append("BATCH %s %d" % (g, rng.randint(0, ln // 2)))
            elif rng.random() < 0.8:
                s = rng.randint(0, ln // 2)
                queries.append("HEADROOM %s %d %d" % (g, s, rng.randint(ln // 4, ln - s) if ln - s >= ln // 4 else ln - s))
            else:
                queries.append(_queries(rng, level, rids, queues, 1)[0])
    else:
        queries = _queries(rng, level, rids, queues, n)
    return [models, gpus, requests, queries]


def large(rng, level):
    if level < 3:
        return _big(rng, level, 5000, rng.randint(2, 6))
    return _big(rng, level, 36_000, rng.randint(1, 3))


def scaled(rng, level, n):
    return _big(rng, level, max(2, min(n, _lim(level))), 2)
