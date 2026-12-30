import re

HEX = re.compile(r"0x[0-9a-fA-F]{1,12}")
DEC = re.compile(r"[0-9]+")
KEYS = {1: ("sets", "line"), 2: ("sets", "line", "ways"), 3: ("sets", "line", "ways", "write")}
MAX_SETS, MAX_WAYS, MAX_LINES_TOTAL = 65536, 65536, 131072


def _limit(level):
    return 20_000 if level == 1 else 100_000


def _pow2(x):
    return x > 0 and x & (x - 1) == 0


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _parse_config(config, level):
    if not isinstance(config, str):
        return None
    cfg = {}
    for tok in config.split():
        if tok.count("=") != 1:
            return None
        k, v = tok.split("=")
        if k in cfg or k not in KEYS[level]:
            return None
        if k == "write":
            if v not in ("back", "through"):
                return None
        elif not DEC.fullmatch(v):
            return None
        cfg[k] = v
    if "sets" not in cfg or "line" not in cfg:
        return None
    sets, line, ways = int(cfg["sets"]), int(cfg["line"]), int(cfg.get("ways", "1"))
    if not (_pow2(sets) and sets <= MAX_SETS and _pow2(line) and 16 <= line <= 256):
        return None
    if not (1 <= ways <= MAX_WAYS and sets * ways <= MAX_LINES_TOTAL):
        return None
    return sets, line, ways


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 2 and isinstance(inp[1], list)):
        return False
    cfg = _parse_config(inp[0], level)
    if cfg is None:
        return False
    trace = inp[1]
    if len(trace) > _limit(level) or not all(isinstance(s, str) and "\n" not in s for s in trace):
        return False
    if level < 3:
        line = cfg[1]
        for raw in trace:
            p = raw.split()
            if len(p) == 3 and p[0] in ("R", "W") and HEX.fullmatch(p[1]) and DEC.fullmatch(p[2]) \
                    and 1 <= int(p[2]) <= 16:
                a, s = int(p[1][2:], 16), int(p[2])
                if a // line != (a + s - 1) // line:
                    return False
    return True


# ----------------------------------------------------------------- helpers
def _config(rng, level, sets, line, ways=None, write=None):
    toks = ["sets=%d" % sets, "line=%d" % line]
    if ways is not None:
        toks.append("ways=%d" % ways)
    if write is not None:
        toks.append("write=" + write)
    rng.shuffle(toks)
    out = ""
    for i, t in enumerate(toks):
        out += (rng.choice([" ", "  ", "\t"]) if i else rng.choice(["", "", " "])) + t
    return out + rng.choice(["", "", " ", "\t"])


JUNK = ["R 0x1f40", "W 0x10 4 extra", "X 0x40 4", "r 0x40 4", "R 1f40 4", "R 0xzz 4",
        "R 0x40 0", "W 0x40 17", "R 0x40 four", "R 0X40 4", "READ 0x40 4", "W 0x 8",
        "R 0x40 4 # load", "R,0x40,4", "W 0x40 -4", "R 0x1234567890abc 4"]
IGNORED = ["", "   ", "\t", "# kernel: gemm_tile", "  # warmup", "#R 0x40 4"]


def _line(rng, op, addr, size):
    sep = rng.choice([" ", " ", " ", "  ", "\t"])
    hx = "%x" % addr if rng.random() < 0.8 else "%X" % addr
    pre = rng.choice(["", "", "", "  ", "\t"])
    post = rng.choice(["", "", "", " ", "\t"])
    return "%s%s%s0x%s%s%d%s" % (pre, op, sep, hx, rng.choice([" ", " ", "\t"]), size, post)


def _access(rng, level, block, line, wfrac):
    op = "W" if rng.random() < wfrac else "R"
    size = rng.choice([1, 2, 4, 4, 8, 8, 16])
    if level >= 3 and rng.random() < 0.15:
        off = line - rng.randint(1, size - 1) if size > 1 else line - 1   # straddles if size > 1
    else:
        off = rng.randint(0, line - size)
    return op, block * line + off, size


def _trace(rng, level, n, line, pick_block, wfrac, mess):
    out = []
    for _ in range(n):
        r = rng.random()
        if r < mess:
            out.append(rng.choice(JUNK))
        elif r < mess * 1.6:
            out.append(rng.choice(IGNORED))
        else:
            out.append(_line(rng, *_access(rng, level, pick_block(), line, wfrac)))
    return out


def _policy(rng, level):
    if level < 3:
        return None
    return rng.choice(["back", "through", "back", "through", None])


# ----------------------------------------------------------------- examples
EX1 = ["sets=4 line=16",
       ["R 0x00 4", "R 0x08 8", "W 0x40 4", "R 0x0c 4", "R 0x104 2", "# warmup done",
        "R 0x3f 1", "R 0x10 4 x", "", "  W   0x40\t4  "]]
EX1B = ["  line=32   sets=1 ", ["R 0x20 4", "W 0x3c 4", "R 0x00 1", "R 0x20 4", "bogus line"]]
EX2 = ["sets=1 line=16 ways=2",
       ["R 0x00 4", "R 0x10 4", "R 0x04 4", "R 0x20 4", "R 0x10 4", "R 0x00 8"]]
EX2B = ["ways=2 sets=2 line=16",
        ["R 0x00 4", "R 0x20 4", "R 0x10 4", "R 0x40 4", "R 0x00 4"]]
EX3 = ["sets=1 line=16 ways=1 write=back",
       ["R 0x00 4", "W 0x04 4", "R 0x10 4", "R 0x20 4"]]
EX3B = ["sets=1 line=16 ways=2 write=through",
        ["R 0x00 4", "W 0x08 4", "W 0x0c 2", "R 0x10 4", "R 0x00 4"]]


def visible(level):
    return {1: [EX1, EX1B], 2: [EX2, EX2B], 3: [EX3, EX3B]}[level]


def edge(level):
    if level == 1:
        return [
            ["sets=1 line=16", []],
            ["sets=1 line=16", ["# only comments", "", "   "]],
            ["sets=1 line=16", JUNK[:12]],
            ["sets=2 line=16", ["R 0x0 1", "R 0xf 1", "R 0x10 16", "R 0x20 1", "W 0x0 1", "R 0x30 1"]],
            ["sets=65536 line=256", ["R 0xffffffffffff 1", "R 0xffffffffff00 16", "W 0x0 1",
                                     "R 0x1000000 1", "R 0x0 4"]],
            ["sets=4 line=64", ["W 0x%x 8" % (i * 256) for i in range(5)] + ["R 0x0 8", "R 0x100 8"]],
        ]
    if level == 2:
        return [
            ["sets=1 line=16 ways=3", ["R 0x%x 4" % (16 * b) for b in [0, 1, 2, 0, 3, 1, 0, 2]]],
            ["sets=2 line=16 ways=1", ["R 0x0 4", "R 0x20 4", "R 0x0 4"]],
            ["sets=1 line=16 ways=4", ["R 0x%x 4" % (16 * b) for b in [0, 1, 2, 3, 4, 0, 1, 2, 3, 4]]],
            ["sets=1 line=16 ways=4", ["R 0x%x 4" % (16 * b) for b in [0, 1, 2, 3, 0, 4, 0, 5, 0, 1]]],
            ["ways=65536 sets=2 line=16", ["R 0x%x 4" % (16 * b) for b in range(50)] * 2],
            ["sets=4 line=32 ways=2", ["W 0x0 4", "R 0x80 4", "W 0x100 4", "R 0x0 4", "  R 0x80 4", "x"]],
        ]
    return [
        ["sets=1 line=16 ways=1 write=back", ["W 0x0 4", "W 0x10 4", "R 0x20 4"]],
        ["sets=1 line=16 ways=2 write=through", ["W 0x0 4", "R 0x0 4", "W 0x0 4", "W 0x10 4", "R 0x10 4"]],
        ["sets=1 line=16 ways=2 write=back", ["R 0x0c 8", "R 0x00 4", "R 0x1c 8", "R 0x10 1"]],
        ["sets=1 line=16 ways=2 write=through", ["W 0x0e 4", "R 0x0e 4", "W 0x0e 4"]],
        ["sets=2 line=16 ways=1 write=back", ["W 0x1f 2", "W 0x2f 2", "R 0x0 1", "W 0x40 1"]],
        ["sets=2 line=16 ways=2", ["R 0x0f 2", "W 0x1f 2", "R 0x30 4", "R 0x0 4"]],
    ]


# ----------------------------------------------------------------- random
def small(rng, level):
    line = rng.choice([16, 32])
    sets = rng.choice([1, 1, 2, 4])
    ways = rng.choice([1, 2, 3, 4]) if level >= 2 else None
    nblocks = rng.randint(1, 3 * sets * (ways or 1) + 2)
    blocks = rng.sample(range(64), min(64, nblocks))
    cfg = _config(rng, level, sets, line, ways, _policy(rng, level))
    trace = _trace(rng, level, rng.randint(0, 25), line, lambda: rng.choice(blocks), rng.random(), 0.15)
    return [cfg, trace]


def medium(rng, level):
    line = rng.choice([16, 32, 64, 128])
    sets = rng.choice([1, 4, 16, 64])
    ways = rng.choice([1, 2, 4, 8, 16]) if level >= 2 else None
    cap = sets * (ways or 1)
    nb = rng.randint(cap // 2 + 1, cap * 3 + 4)
    blocks = rng.sample(range(nb * 4), nb)
    hot = blocks[: max(1, nb // 10)]
    pick = lambda: rng.choice(hot) if rng.random() < 0.4 else rng.choice(blocks)  # noqa: E731
    cfg = _config(rng, level, sets, line, ways, _policy(rng, level))
    return [cfg, _trace(rng, level, rng.randint(500, 3000), line, pick, rng.random() * 0.5, 0.03)]


def _big(rng, level, n, sets, ways, line, write):
    cap = sets * (ways or 1)
    nb = max(2, int(cap * 1.15))
    base = rng.randrange(1 << 12)
    state = {"seq": 0}

    def pick():
        if state["seq"] < cap and rng.random() < 0.7:     # warm up with a sweep, like a tile load
            state["seq"] += 1
            return base + state["seq"] - 1
        return base + rng.randrange(nb)

    cfg = _config(rng, level, sets, line, ways, write)
    return [cfg, _trace(rng, level, n, line, pick, 0.3, 0.005)]


def large(rng, level):
    line = rng.choice([32, 64])
    if level == 1:
        return _big(rng, 1, 20_000, rng.choice([256, 4096, 65536]), None, line, None)
    sets = rng.choice([1, 2])
    ways = rng.choice([32768, 65536]) // sets
    return _big(rng, level, 100_000, sets, ways, line, (_policy(rng, level) or "back") if level >= 3 else None)


def scaled(rng, level, n):
    if level == 1:
        return _big(rng, 1, min(n, _limit(1)), 1024, None, 64, None)
    ways = max(1, min(MAX_WAYS, n // 2))
    return _big(rng, level, min(n, _limit(level)), 1, ways, 64, "back" if level >= 3 else None)
