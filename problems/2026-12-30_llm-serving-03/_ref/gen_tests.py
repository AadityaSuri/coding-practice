MAX_TOKEN = 99_999
MAX_BS = 64


def _limits(level):
    # (max ops, max num_blocks, max total prompt tokens)
    return (20_000, 20_000, 200_000) if level <= 2 else (200_000, 200_000, 1_000_000)


def _int(x):
    return type(x) is int


def _sid(x):
    return isinstance(x, str) and 1 <= len(x) <= 32


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    max_ops, max_n, max_tok = _limits(level)
    if not isinstance(inp, list) or not 1 <= len(inp) <= max_ops + 1:
        return False
    if not all(isinstance(op, list) and op and isinstance(op[0], str) for op in inp):
        return False
    init = inp[0]
    if init[0] != "__init__" or len(init) not in (3, 4):
        return False
    if not (_int(init[1]) and 1 <= init[1] <= max_n and _int(init[2]) and 1 <= init[2] <= MAX_BS):
        return False
    if len(init) == 4 and (level < 3 or type(init[3]) is not bool):
        return False
    total = 0
    for op in inp[1:]:
        name, args = op[0], op[1:]
        if name == "allocate":
            if len(args) != 2 or not _sid(args[0]) or not isinstance(args[1], list) or not args[1]:
                return False
            if not all(_int(t) and 0 <= t <= MAX_TOKEN for t in args[1]):
                return False
            total += len(args[1])
        elif name == "append_token":
            if len(args) != 2 or not _sid(args[0]) or not _int(args[1]) or not 0 <= args[1] <= MAX_TOKEN:
                return False
        elif name in ("free", "block_table"):
            if len(args) != 1 or not _sid(args[0]):
                return False
        elif name == "num_free":
            if args:
                return False
        elif name == "fork":
            if level < 2 or len(args) != 2 or not _sid(args[0]) or not _sid(args[1]):
                return False
        elif name == "rollback":
            if level < 4 or len(args) != 2 or not _sid(args[0]) or not _int(args[1]):
                return False
            if abs(args[1]) > 10 ** 9:
                return False
        else:
            return False
    return total <= max_tok


# ----------------------------------------------------------------- examples
def visible(level):
    if level == 1:
        return [
            [["__init__", 6, 4],
             ["allocate", "a", [11, 12, 13, 14, 15]],
             ["allocate", "b", [21, 22, 23]],
             ["append_token", "a", 16],
             ["append_token", "b", 24],
             ["append_token", "b", 25],
             ["num_free"],
             ["free", "a"],
             ["allocate", "c", [1, 2, 3, 4, 5, 6, 7, 8, 9]],
             ["block_table", "c"],
             ["allocate", "d", [1, 2, 3, 4, 5]],
             ["num_free"]],
            [["__init__", 2, 2],
             ["allocate", "x", [7, 7, 7]],
             ["allocate", "x", [1]],
             ["append_token", "y", 3],
             ["append_token", "x", 8],
             ["append_token", "x", 9],
             ["free", "x"],
             ["free", "x"],
             ["block_table", "x"],
             ["allocate", "x", [5]],
             ["block_table", "x"]],
        ]
    if level == 2:
        return [
            [["__init__", 8, 4],
             ["allocate", "p", [5, 6, 7, 8, 9, 10]],
             ["fork", "p", "q"],
             ["fork", "p", "q"],
             ["append_token", "q", 11],
             ["append_token", "p", 12],
             ["append_token", "p", 13],
             ["append_token", "p", 14],
             ["block_table", "p"],
             ["block_table", "q"],
             ["free", "p"],
             ["num_free"]],
        ]
    if level == 3:
        return [
            [["__init__", 10, 2, True],
             ["allocate", "a", [1, 2, 3, 4, 5]],
             ["allocate", "b", [1, 2, 3, 4, 9]],
             ["allocate", "c", [1, 2, 7, 7]],
             ["free", "a"],
             ["free", "b"],
             ["allocate", "d", [1, 2, 3, 4, 5, 6]],
             ["block_table", "d"],
             ["num_free"]],
            [["__init__", 3, 2, True],
             ["allocate", "x", [1, 2, 3, 4]],
             ["free", "x"],
             ["allocate", "y", [8, 8]],
             ["free", "y"],
             ["allocate", "z", [1, 2, 3, 4]],
             ["free", "z"],
             ["allocate", "w", [9, 9, 9, 9]],
             ["allocate", "v", [1, 2, 3, 4]],
             ["num_free"]],
        ]
    return [
        [["__init__", 6, 4, True],
         ["allocate", "s", [1, 2, 3, 4, 5, 6]],
         ["append_token", "s", 7],
         ["append_token", "s", 8],
         ["rollback", "s", 3],
         ["append_token", "s", 9],
         ["block_table", "s"],
         ["allocate", "t", [1, 2, 3, 4, 5, 6, 7, 8]],
         ["rollback", "s", 5],
         ["append_token", "s", 10],
         ["block_table", "s"],
         ["rollback", "s", 2]],
        [["__init__", 4, 2],
         ["allocate", "a", [1, 2, 3]],
         ["append_token", "a", 4],
         ["rollback", "a", 3],
         ["append_token", "a", 5],
         ["append_token", "a", 6],
         ["block_table", "a"],
         ["num_free"]],
    ]


def edge(level):
    if level == 1:
        return [
            [["__init__", 1, 1], ["allocate", "a", [1]], ["append_token", "a", 2], ["free", "a"],
             ["append_token", "a", 2], ["allocate", "a", [3]], ["block_table", "a"], ["num_free"]],
            [["__init__", 3, 4], ["allocate", "a", [1, 2, 3, 4]], ["append_token", "a", 5],
             ["allocate", "b", [1, 2, 3, 4, 5]], ["allocate", "b", [9]], ["num_free"]],
            [["__init__", 4, 2], ["allocate", "a", [1, 2]], ["allocate", "b", [3, 4, 5]], ["free", "b"],
             ["free", "a"], ["allocate", "c", [1, 1, 1, 1, 1, 1, 1]], ["allocate", "c", [1, 1, 1, 1, 1, 1, 1, 1]],
             ["block_table", "c"]],
            [["__init__", 2, 64], ["allocate", "a", list(range(64))], ["append_token", "a", 1],
             ["append_token", "a", 2], ["block_table", "a"], ["free", "nobody"], ["block_table", "nobody"]],
        ]
    if level == 2:
        return [
            [["__init__", 2, 2], ["allocate", "a", [1, 2, 3]], ["fork", "a", "b"], ["append_token", "a", 4],
             ["append_token", "b", 5], ["num_free"], ["fork", "zz", "c"], ["fork", "a", "a"]],
            [["__init__", 3, 2], ["allocate", "a", [1, 2]], ["fork", "a", "b"], ["append_token", "b", 3],
             ["block_table", "a"], ["block_table", "b"], ["free", "a"], ["num_free"], ["free", "b"], ["num_free"]],
            [["__init__", 4, 3], ["allocate", "a", [1]], ["fork", "a", "b"], ["fork", "b", "c"],
             ["append_token", "c", 1], ["append_token", "b", 1], ["append_token", "a", 1],
             ["block_table", "a"], ["block_table", "b"], ["block_table", "c"], ["free", "b"], ["free", "a"],
             ["num_free"]],
            [["__init__", 2, 1], ["allocate", "a", [1, 2]], ["fork", "a", "b"], ["free", "a"],
             ["fork", "b", "a"], ["free", "b"], ["free", "a"], ["num_free"], ["allocate", "c", [9, 9]],
             ["block_table", "c"]],
        ]
    if level == 3:
        return [
            [["__init__", 4, 2, True], ["allocate", "a", [1, 2, 3, 4]], ["allocate", "b", [1, 2, 3, 4]],
             ["free", "a"], ["free", "b"], ["allocate", "c", [1, 2]], ["block_table", "c"], ["num_free"]],
            [["__init__", 4, 2, True], ["allocate", "a", [1, 2, 3]], ["append_token", "a", 4],
             ["allocate", "b", [1, 2, 3, 4, 5]], ["block_table", "b"], ["free", "a"], ["free", "b"],
             ["allocate", "c", [5, 5, 5, 5, 5, 5]], ["allocate", "d", [1, 2, 3, 4]], ["block_table", "d"]],
            [["__init__", 3, 1, True], ["allocate", "a", [1, 2, 3]], ["free", "a"], ["allocate", "b", [2, 3]],
             ["block_table", "b"], ["allocate", "c", [1, 2, 3]], ["block_table", "c"]],
            [["__init__", 6, 2, True], ["allocate", "a", [1, 2, 3]], ["fork", "a", "b"],
             ["append_token", "a", 4], ["append_token", "b", 4], ["block_table", "a"], ["block_table", "b"],
             ["free", "a"], ["free", "b"], ["allocate", "c", [1, 2, 3, 4]], ["block_table", "c"]],
            [["__init__", 2, 2, False], ["allocate", "a", [1, 2]], ["free", "a"], ["allocate", "b", [1, 2]],
             ["block_table", "b"]],
            [["__init__", 3, 2, True], ["allocate", "a", [1, 2, 3, 4]], ["free", "a"], ["allocate", "b", [7]],
             ["allocate", "c", [1, 2, 3, 4]], ["block_table", "c"], ["allocate", "d", [1, 2, 3, 4, 5, 6]]],
        ]
    return [
        [["__init__", 4, 2, True], ["allocate", "a", [1, 2, 3, 4]], ["rollback", "a", 1],
         ["append_token", "a", 4], ["block_table", "a"], ["num_free"], ["rollback", "a", 0],
         ["rollback", "a", 4], ["rollback", "a", -1], ["rollback", "zz", 1]],
        [["__init__", 4, 2], ["allocate", "a", [1, 2, 3, 4]], ["rollback", "a", 1], ["append_token", "a", 9],
         ["block_table", "a"], ["rollback", "a", 2], ["append_token", "a", 9], ["block_table", "a"]],
        [["__init__", 2, 2, True], ["allocate", "a", [1, 2, 3, 4]], ["rollback", "a", 1],
         ["append_token", "a", 9], ["rollback", "a", 2], ["append_token", "a", 9], ["num_free"]],
        [["__init__", 5, 2, True], ["allocate", "a", [1, 2, 3]], ["fork", "a", "b"], ["append_token", "a", 4],
         ["rollback", "a", 2], ["append_token", "a", 7], ["append_token", "a", 8], ["allocate", "c", [1, 2, 7, 8]],
         ["block_table", "a"], ["block_table", "c"]],
        [["__init__", 4, 2, True], ["allocate", "a", [1, 2, 3, 4]], ["allocate", "b", [5, 6]], ["free", "b"],
         ["rollback", "a", 2], ["append_token", "a", 3], ["append_token", "a", 5], ["block_table", "a"],
         ["allocate", "c", [1, 2, 3, 5]], ["block_table", "c"]],
        [["__init__", 3, 1, True], ["allocate", "a", [1, 2, 3]], ["rollback", "a", 2], ["append_token", "a", 2],
         ["append_token", "a", 9], ["block_table", "a"], ["free", "a"], ["allocate", "b", [1, 2, 3]],
         ["block_table", "b"]],
    ]


# ----------------------------------------------------------------- random
def _ops(rng, level, n_ops, n_blocks, bs, caching, vocab, families, cap, prompt_len, query_p=0.05,
         table_p=0.3):
    init = ["__init__", n_blocks, bs] + ([caching] if level >= 3 else [])
    out = [init]
    active = {}          # name -> approx length (assumes success)
    retired = []
    counter = [0]

    def fresh_name():
        counter[0] += 1
        return f"s{counter[0]}"

    def pick():
        r = rng.random()
        if active and r < 0.9:
            return rng.choice(list(active)) if len(active) < 64 else _choice_fast()
        if retired and r < 0.97:
            return rng.choice(retired)
        return "ghost"

    keys = []

    def _choice_fast():
        while True:
            k = rng.choice(keys)
            if k in active:
                return k

    def tok():
        return rng.randrange(vocab)

    w = {"allocate": 0.22, "append_token": 0.43, "free": 0.17, "query": query_p}
    if level >= 2:
        w["fork"] = 0.07
    if level >= 4:
        w["rollback"] = 0.08
    names = list(w)
    weights = [w[k] for k in names]
    while len(out) < n_ops + 1:
        kind = rng.choices(names, weights)[0]
        if len(active) > cap and kind in ("allocate", "fork"):
            kind = "free"
        if kind == "allocate":
            name = fresh_name() if not retired or rng.random() < 0.8 else rng.choice(retired)
            if rng.random() < 0.03 and active:
                name = rng.choice(list(active)) if len(active) < 64 else _choice_fast()
            if families and rng.random() < 0.85:
                fam = rng.choice(families)
                cut = len(fam) if rng.random() < 0.7 else rng.randint(1, len(fam))
                prompt = fam[:cut] + [tok() for _ in range(rng.randint(0 if cut else 1, prompt_len))]
            else:
                prompt = [tok() for _ in range(rng.randint(1, prompt_len))]
            out.append(["allocate", name, prompt])
            if name not in active:
                active[name] = len(prompt)
                keys.append(name)
        elif kind == "append_token":
            name = pick()
            out.append(["append_token", name, tok()])
            if name in active:
                active[name] += 1
        elif kind == "free":
            name = pick()
            out.append(["free", name])
            if name in active:
                del active[name]
                retired.append(name)
        elif kind == "fork":
            parent = pick()
            child = fresh_name() if rng.random() < 0.95 or not active else pick()
            out.append(["fork", parent, child])
            if parent in active and child not in active:
                active[child] = active[parent]
                keys.append(child)
        elif kind == "rollback":
            name = pick()
            ln = active.get(name, 3)
            r = rng.random()
            k = rng.randint(1, max(1, min(ln - 1, 3 * bs))) if r < 0.9 else rng.choice([0, ln, ln + 1, -1])
            out.append(["rollback", name, k])
            if name in active and 1 <= k < ln:
                active[name] -= k
        else:
            if rng.random() < table_p:
                out.append(["block_table", pick()])
            else:
                out.append(["num_free"])
        if len(keys) > 4 * cap + 100:
            keys[:] = [k for k in keys if k in active]
    return out


def _families(rng, count, lo, hi, vocab):
    return [[rng.randrange(vocab) for _ in range(rng.randint(lo, hi))] for _ in range(count)]


def small(rng, level):
    bs = rng.randint(1, 4)
    vocab = rng.randint(1, 3)
    fams = _families(rng, rng.randint(0, 3), 1, 3 * bs, vocab)
    caching = level >= 3 and rng.random() < 0.85
    return _ops(rng, level, rng.randint(4, 30), rng.randint(1, 12), bs, caching, vocab, fams,
                cap=rng.randint(1, 5), prompt_len=rng.randint(1, 3 * bs), query_p=0.15, table_p=0.6)


def medium(rng, level):
    bs = rng.choice([1, 2, 4, 8, 16])
    vocab = rng.choice([2, 5, 50])
    fams = _families(rng, rng.randint(1, 10), bs, 6 * bs, vocab)
    caching = level >= 3 and rng.random() < 0.9
    return _ops(rng, level, rng.randint(300, 3000), rng.randint(20, 600), bs, caching, vocab, fams,
                cap=rng.randint(5, 60), prompt_len=4 * bs, query_p=0.08)


def large(rng, level):
    if level <= 2:
        bs = rng.choice([4, 16])
        fams = _families(rng, 20, bs, 4 * bs, 100)
        return _ops(rng, level, 12_000, 20_000, bs, False, 100, fams, cap=200, prompt_len=3 * bs,
                    query_p=0.03, table_p=0.05)
    bs = rng.choice([2, 4])
    fams = _families(rng, 120, 3 * bs, 8 * bs, 1000)
    return _ops(rng, level, 36_000, 200_000, bs, True, 1000, fams, cap=250, prompt_len=2 * bs,
                query_p=0.02, table_p=0.05)


def scaled(rng, level, n):
    max_ops, max_n, _ = _limits(level)
    n = max(8, min(n, max_ops))
    bs = 4
    fams = _families(rng, 50, 3 * bs, 8 * bs, 1000)
    return _ops(rng, level, n, min(max_n, max(16, n)), bs, level >= 3, 1000, fams, cap=200,
                prompt_len=2 * bs, query_p=0.02, table_p=0.05)
