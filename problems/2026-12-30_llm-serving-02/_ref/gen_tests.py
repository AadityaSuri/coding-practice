MAX_STEP, MAX_TOK, MAX_SUM = 1_000_000, 10_000, 1_000_000
MAX_BATCH, MAX_BUDGET = 64, 100_000


def _limit(level):
    return 100_000 if level >= 3 else 10_000


def _int(s):
    return isinstance(s, str) and len(s) > 0 and all("0" <= c <= "9" for c in s)


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 2):
        return False
    config, log = inp
    if not isinstance(config, dict) or not isinstance(log, list):
        return False
    allowed = {"max_batch"} if level < 2 else {"max_batch", "token_budget"}
    if "max_batch" not in config or not set(config) <= allowed:
        return False
    if not all(type(v) is int for v in config.values()):
        return False
    b = config["max_batch"]
    if not 1 <= b <= MAX_BATCH:
        return False
    if "token_budget" in config and not b <= config["token_budget"] <= MAX_BUDGET:
        return False
    if len(log) > _limit(level) or not all(isinstance(x, str) for x in log):
        return False
    ids, total = set(), 0
    for line in log:
        tok = line.split()
        if not tok or tok[0].startswith("#"):
            continue
        if tok[0] == "CANCEL":
            if level < 3:
                return False            # CANCEL lines only appear from level 3 on
            if len(tok) == 3 and _int(tok[1]) and int(tok[1]) > MAX_STEP:
                return False
            continue
        if any(t.startswith("prio=") for t in tok) and level < 3:
            return False                # priorities only appear from level 3 on
        if tok[0] != "ARRIVE" or len(tok) < 3 or not _int(tok[1]):
            continue
        kv, bad = {}, False
        for t in tok[3:]:
            p = t.split("=")
            if len(p) != 2 or p[0] not in ("prompt", "output", "prio") or p[0] in kv or not _int(p[1]):
                bad = True
                break
            kv[p[0]] = int(p[1])
        if bad or kv.get("prompt", 0) < 1 or kv.get("output", 0) < 1 or kv.get("prio", 0) > 9:
            continue
        if int(tok[1]) > MAX_STEP or kv["prompt"] > MAX_TOK or kv["output"] > MAX_TOK:
            return False
        if tok[2] in ids:
            return False
        ids.add(tok[2])
        total += kv["prompt"] + kv["output"]
    return total <= MAX_SUM


# ----------------------------------------------------------------- examples
def visible(level):
    if level == 1:
        return [
            [{"max_batch": 2},
             ["ARRIVE 0 chat-a prompt=40 output=3",
              "ARRIVE 1 chat-b prompt=12 output=1",
              "   ",
              "# replayed from gateway log",
              "ARRIVE 1 chat-c output=2",
              "ARRIVE 2 chat-c prompt=7 output=2",
              "ARRIVE  5\tchat-d   output=2 prompt=9  "]],
            [{"max_batch": 1},
             ["ARRIVE 3 job-2 prompt=5 output=2", "ARRIVE 0 job-1 prompt=5 output=4",
              "arrive 1 job-3 prompt=5 output=1", "ARRIVE 2 job-4 prompt=5 output=1 temperature=7"]],
        ]
    if level == 2:
        return [
            [{"max_batch": 3, "token_budget": 8},
             ["ARRIVE 0 a prompt=20 output=3",
              "ARRIVE 1 b prompt=4 output=2",
              "ARRIVE 6 c prompt=3 output=1"]],
            [{"max_batch": 2, "token_budget": 4},
             ["ARRIVE 0 x prompt=4 output=3", "ARRIVE 0 y prompt=6 output=2"]],
        ]
    return [
        [{"max_batch": 1, "token_budget": 10},
         ["ARRIVE 0 batch-1 prompt=4 output=3 prio=7",
          "ARRIVE 1 batch-2 prompt=4 output=1 prio=7",
          "ARRIVE 1 chat-1 prompt=4 output=2 prio=1",
          "ARRIVE 2 chat-2 prompt=4 output=1",
          "CANCEL 3 batch-2",
          "CANCEL 4 nobody"]],
        [{"max_batch": 2, "token_budget": 6},
         ["ARRIVE 0 p prompt=2 output=9", "ARRIVE 0 q prompt=2 output=2 prio=2",
          "CANCEL 3 p", "CANCEL 1 later", "ARRIVE 2 later prompt=1 output=1"]],
    ]


def edge(level):
    if level == 1:
        return [
            [{"max_batch": 1}, []],
            [{"max_batch": 1}, ["", "  ", "# nothing", "ARRIVE", "ARRIVE 0", "HEALTHCHECK 0 ok"]],
            [{"max_batch": 2}, ["ARRIVE 0 r3 prompt=1 output=1", "ARRIVE 0 r1 prompt=1 output=1",
                                "ARRIVE 0 r2 prompt=1 output=1", "ARRIVE 0 r0 prompt=1 output=1"]],
            [{"max_batch": 1}, ["ARRIVE 1000000 late prompt=10000 output=3", "ARRIVE 0 early prompt=1 output=2"]],
            [{"max_batch": 3}, ["ARRIVE 2 z output=2 prompt=3", "ARRIVE 2 y prompt=0 output=2",
                                "ARRIVE 2 y prompt=3 output=2 prompt=3", "ARRIVE x2 w prompt=3 output=2",
                                "ARRIVE 2 v prompt=3 output=-1", "ARRIVE 2 u prompt=3 output=2 =",
                                "ARRIVE 2 t prompt=3 output=2", "ARRIVE 2 s prompt=3 output"]],
            [{"max_batch": 2}, ["ARRIVE 4 b prompt=2 output=3", "ARRIVE 4 a prompt=2 output=3",
                                "ARRIVE 5 c prompt=2 output=1", "ARRIVE 6 d prompt=2 output=1",
                                "ARRIVE 6 e prompt=2 output=2"]],
        ]
    if level == 2:
        return [
            [{"max_batch": 1, "token_budget": 1}, ["ARRIVE 0 a prompt=3 output=2", "ARRIVE 0 b prompt=1 output=1"]],
            [{"max_batch": 4, "token_budget": 4}, ["ARRIVE 0 r%d prompt=1 output=3" % i for i in range(6)]],
            [{"max_batch": 2, "token_budget": 5}, ["ARRIVE 0 a prompt=5 output=1", "ARRIVE 0 b prompt=5 output=1",
                                                   "ARRIVE 0 c prompt=5 output=1"]],
            [{"max_batch": 3, "token_budget": 7}, ["ARRIVE 0 a prompt=2 output=4", "ARRIVE 0 b prompt=3 output=4",
                                                   "ARRIVE 0 c prompt=9 output=2", "ARRIVE 1 d prompt=1 output=1"]],
            [{"max_batch": 2}, ["ARRIVE 0 a prompt=10000 output=2", "ARRIVE 1 b prompt=10000 output=1",
                                "ARRIVE 1 c prompt=1 output=1"]],
            [{"max_batch": 2, "token_budget": 3}, ["ARRIVE 0 a prompt=7 output=2", "ARRIVE 9 b prompt=2 output=2",
                                                   "ARRIVE 9 c prompt=2 output=1"]],
        ]
    return [
        [{"max_batch": 1, "token_budget": 4}, ["ARRIVE 0 a prompt=2 output=5", "CANCEL 2 a",
                                               "ARRIVE 1 b prompt=2 output=1", "CANCEL 3 a"]],
        [{"max_batch": 1, "token_budget": 4}, ["ARRIVE 0 a prompt=2 output=2", "CANCEL 1 a",
                                               "ARRIVE 0 b prompt=2 output=1"]],
        [{"max_batch": 2, "token_budget": 4}, ["ARRIVE 0 a prompt=2 output=1", "CANCEL 5 a",
                                               "ARRIVE 0 b prompt=2 output=3", "CANCEL 2 b", "CANCEL 2 b"]],
        [{"max_batch": 1, "token_budget": 2}, ["ARRIVE 0 a prompt=6 output=2", "ARRIVE 0 b prompt=1 output=1 prio=0",
                                               "CANCEL 1 a", "ARRIVE 1 c prompt=1 output=1 prio=9"]],
        [{"max_batch": 1}, ["ARRIVE 0 a prompt=1 output=3 prio=9", "ARRIVE 1 b prompt=1 output=1 prio=0",
                            "ARRIVE 1 c prompt=1 output=1 prio=00", "ARRIVE 1 d prompt=1 output=1 prio=10",
                            "CANCEL 2", "CANCEL x b", "CANCEL 0 b", "ARRIVE 1 e prompt=1 output=1 prio=5"]],
        [{"max_batch": 2, "token_budget": 3}, ["ARRIVE 0 a prompt=1 output=4", "ARRIVE 0 b prompt=1 output=4",
                                               "ARRIVE 1 c prompt=2 output=1 prio=0", "CANCEL 3 a", "CANCEL 4 b",
                                               "CANCEL 5 c", "ARRIVE 4 d prompt=1 output=1 prio=9"]],
    ]


# ----------------------------------------------------------------- random
JUNK = ["", "   ", "\t", "# keepalive", "  # drained replica 3", "HEARTBEAT 4", "arrive 2 q prompt=3 output=2",
        "ARRIVE", "ARRIVE 7", "ARRIVE -1 q prompt=3 output=2", "ARRIVE 3 q prompt=3", "ARRIVE 3 q output=4",
        "ARRIVE 3 q prompt=0 output=2", "ARRIVE 3 q prompt=3 output=0", "ARRIVE 3 q prompt=3 output=2 top_p=9",
        "ARRIVE 3 q prompt=3 output=2 output=2", "ARRIVE 3.5 q prompt=3 output=2", "ARRIVE 3 q prompt=3x output=2",
        "ARRIVE 3 q prompt=3 output=2 stream", "ARRIVE 3 q prompt==3 output=2", "METRICS flush"]
JUNK3 = ["CANCEL", "CANCEL 4", "CANCEL x q", "CANCEL 4 q now", "cancel 4 q",
         "ARRIVE 3 q prompt=3 output=2 prio=12", "ARRIVE 3 q prompt=3 output=2 prio=-1"]


def _sep(rng):
    return rng.choice([" ", " ", " ", "  ", "\t", " \t "])


def _render(rng, toks, messy):
    if not messy:
        return " ".join(toks)
    line = toks[0]
    for t in toks[1:]:
        line += _sep(rng) + t
    return rng.choice(["", "", " ", "  ", "\t"]) + line + rng.choice(["", "", " ", "\t "])


def _build(rng, level, reqs, cancels, junk_rate, messy, budget, batch):
    """reqs: list of (step, id, prompt, output, prio or None); cancels: list of (step, id)."""
    lines = []
    for step, rid, p, o, pr in reqs:
        fields = ["prompt=%d" % p, "output=%d" % o]
        if pr is not None:
            fields.append("prio=%d" % pr)
        if messy:
            rng.shuffle(fields)
        lines.append(_render(rng, ["ARRIVE", str(step), rid] + fields, messy))
    for step, rid in cancels:
        lines.append(_render(rng, ["CANCEL", str(step), rid], messy))
    rng.shuffle(lines)
    junk = JUNK + (JUNK3 if level >= 3 else [])
    out = []
    for ln in lines:
        if junk_rate and rng.random() < junk_rate:
            out.append(rng.choice(junk))
        out.append(ln)
    config = {"max_batch": batch}
    if budget is not None:
        config["token_budget"] = budget
    return [config, out]


def _random(rng, level, n_req, max_step, plen, olen, batch, budget, n_cancel, junk_rate, messy):
    reqs = []
    for i in range(n_req):
        pr = None
        if level >= 3 and rng.random() < 0.8:
            pr = rng.choice([0, 1, 2, 5, 5, 7, 9])
        reqs.append((rng.randint(0, max_step), "r%d" % i, rng.randint(*plen), rng.randint(*olen), pr))
    cancels = []
    if level >= 3:
        for _ in range(n_cancel):
            rid = "r%d" % rng.randrange(n_req + 1) if n_req else "r0"
            cancels.append((rng.randint(0, max_step + 3 * olen[1]), rid))
    if level < 2:
        budget = None
    return _build(rng, level, reqs, cancels, junk_rate, messy, budget, batch)


def small(rng, level):
    batch = rng.randint(1, 4)
    budget = rng.choice([None, batch, batch + rng.randint(0, 10)]) if level >= 2 else None
    return _random(rng, level, rng.randint(1, 8), rng.choice([0, 3, 6]), (1, rng.choice([3, 8])), (1, 4),
                   batch, budget, rng.randint(0, 5), 0.15, rng.random() < 0.5)


def medium(rng, level):
    batch = rng.randint(2, 16)
    budget = batch + rng.randint(0, 60) if level >= 2 else None
    return _random(rng, level, rng.randint(200, 1500), rng.randint(50, 500), (1, 60), (1, 20),
                   batch, budget, rng.randint(20, 200), 0.05, True)


def _big(rng, level, n):
    """Heavy burst: most requests arrive early, so the waiting queue grows long."""
    batch = rng.choice([8, 16])
    budget = batch * rng.choice([3, 4]) if level >= 2 else None
    n_cancel = n // 20 if level >= 3 else 0
    return _random(rng, level, n - n_cancel, max(1, n // 50), (1, 12), (1, 4), batch, budget,
                   n_cancel, 0.0, False)


def large(rng, level):
    if level < 3:
        return _big(rng, level, 2000)
    return _big(rng, level, 28_000)


def scaled(rng, level, n):
    return _big(rng, level, max(8, min(n, _limit(level))))
