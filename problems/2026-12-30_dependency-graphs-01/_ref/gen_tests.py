"""Test generators for the durable workflow orchestrator."""
import heapq
import re

ID_RE = re.compile(r"^[a-z0-9-]+$")
KIND_RE = re.compile(r"^[a-z]+$")
EVENTS = ("STARTED", "HEARTBEAT", "COMPLETED", "FAILED")


def _limit(level):
    return 5000 if level <= 2 else 200_000


def _digits(s):
    return isinstance(s, str) and len(s) > 0 and all("0" <= c <= "9" for c in s)


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _int_in(v, lo, hi):
    return type(v) is int and lo <= v <= hi


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 3):
        return False
    config, workflow, history = inp
    if not (isinstance(config, dict) and isinstance(workflow, list) and isinstance(history, list)):
        return False
    allowed = {"workers"}
    if level >= 2:
        allowed.add("retry")
    if level >= 3:
        allowed |= {"restart_at", "lease"}
    if level >= 4:
        allowed.add("queues")
    if not set(config) <= allowed or not _int_in(config.get("workers"), 1, 1000):
        return False
    max_att = 1
    if "retry" in config:
        r = config["retry"]
        if not isinstance(r, dict) or set(r) != {"max_attempts", "base", "cap"}:
            return False
        if not (_int_in(r["max_attempts"], 1, 10) and _int_in(r["base"], 1, 1000)
                and _int_in(r["cap"], r["base"], 10 ** 6)):
            return False
        max_att = r["max_attempts"]
    queues = config.get("queues", {})
    if not isinstance(queues, dict) or not all(isinstance(k, str) and KIND_RE.match(k) and _int_in(v, 1, 1000)
                                               for k, v in queues.items()):
        return False
    if ("restart_at" in config) != ("lease" in config):
        return False
    if "restart_at" in config:
        if not (_int_in(config["restart_at"], 0, 10 ** 9) and _int_in(config["lease"], 1, 10 ** 6)):
            return False
    elif history:
        return False
    if len(workflow) + len(history) > _limit(level):
        return False
    if not all(isinstance(x, str) for x in workflow + history):
        return False
    steps = {}
    for line in workflow:
        tok = line.split()
        if not tok or tok[0].startswith("#"):
            continue
        if tok[0] != "STEP" or len(tok) < 4 or not ID_RE.match(tok[1]) or not KIND_RE.match(tok[2]):
            return False
        if tok[1] in steps:
            return False
        f = {}
        for field in tok[3:]:
            parts = field.split("=")
            if len(parts) != 2 or parts[0] in f:
                return False
            k, v = parts
            if k == "dur" and _digits(v) and 1 <= int(v) <= 10_000:
                f[k] = int(v)
            elif k == "fail" and level >= 2 and _digits(v) and int(v) <= 10:
                f[k] = int(v)
            elif k == "after":
                deps = v.split(",")
                if not all(ID_RE.match(d) for d in deps) or len(set(deps)) != len(deps):
                    return False
                f[k] = deps
            else:
                return False
        if "dur" not in f:
            return False
        steps[tok[1]] = (tok[2], f["dur"], f.get("after", []), f.get("fail", 0))
    if not all(d in steps for v in steps.values() for d in v[2]):
        return False
    # history well-formedness
    R = config.get("restart_at", 0)
    last_t = 0
    st = {}                     # id -> [state, attempt, start, last_seen]
    for line in history:
        tok = line.split(" ")
        if len(tok) != 4 or tok[0][:1] != "@" or not _digits(tok[0][1:]) or tok[1] not in EVENTS:
            return False
        if not ID_RE.match(tok[2]) or not _digits(tok[3]):
            return False
        t, ev, s, k = int(tok[0][1:]), tok[1], tok[2], int(tok[3])
        if t < last_t or t > R or not 1 <= k <= max_att:
            return False
        last_t = t
        cur = st.get(s, ["idle", 0, 0, 0])
        if ev == "STARTED":
            if cur[0] != "idle" or k != cur[1] + 1:
                return False
            st[s] = ["run", k, t, t]
        else:
            if cur[0] != "run" or cur[1] != k:
                return False
            if ev == "HEARTBEAT":
                cur[3] = t
            elif ev == "COMPLETED":
                cur[0] = "done"
            else:
                cur[0] = "idle" if k < max_att else "dead"
    cap = {"": config["workers"]}
    cap.update(queues)
    for s, (state, k, start, seen) in st.items():
        if state == "run" and s in steps and seen + config["lease"] > R:
            p = steps[s][0] if steps[s][0] in queues else ""
            cap[p] -= 1
            if cap[p] < 0:
                return False
    return True


# ----------------------------------------------------------------- examples
def visible(level):
    if level == 1:
        return [
            [{"workers": 2},
             ["# research agent v3",
              "STEP plan llm dur=3",
              "STEP search-web tool dur=4 after=plan",
              "STEP search-docs tool dur=2 after=plan",
              "",
              "STEP read-db tool dur=5",
              "STEP draft llm after=search-web,search-docs,read-db dur=3"], []],
            [{"workers": 4},
             ["STEP a llm dur=1 after=c", "STEP b tool dur=1 after=a", "STEP c tool dur=1 after=b",
              "STEP d tool dur=1"], []],
        ]
    if level == 2:
        return [
            [{"workers": 1, "retry": {"max_attempts": 3, "base": 2, "cap": 5}},
             ["STEP fetch tool dur=2 fail=2", "STEP summarize llm dur=3 after=fetch", "STEP notify tool dur=1"], []],
            [{"workers": 2, "retry": {"max_attempts": 2, "base": 3, "cap": 4}},
             ["STEP a tool dur=2 fail=5", "STEP b llm dur=1 after=a", "STEP c llm dur=1 after=b",
              "STEP d tool dur=6"], []],
        ]
    if level == 3:
        return [
            [{"workers": 2, "retry": {"max_attempts": 3, "base": 2, "cap": 8}, "restart_at": 10, "lease": 4},
             ["STEP plan llm dur=2", "STEP search tool dur=5 after=plan", "STEP browse tool dur=6 after=plan",
              "STEP answer llm dur=2 after=search,browse"],
             ["@0 STARTED plan 1", "@3 COMPLETED plan 1", "@3 STARTED browse 1", "@3 STARTED search 1",
              "@6 FAILED search 1", "@7 HEARTBEAT browse 1"]],
            [{"workers": 1, "retry": {"max_attempts": 2, "base": 1, "cap": 1}, "restart_at": 20, "lease": 5},
             ["STEP ingest tool dur=4", "STEP embed llm dur=3 after=ingest"],
             ["@0 STARTED ingest 1", "@4 COMPLETED ingest 1", "@4 STARTED embed 1", "@6 HEARTBEAT embed 1"]],
            [{"workers": 2, "restart_at": 5, "lease": 3},
             ["STEP plan llm dur=2", "STEP check-policy tool dur=1", "STEP act tool dur=2 after=plan,check-policy"],
             ["@0 STARTED plan 1", "@2 COMPLETED plan 1", "@2 STARTED act 1"]],
        ]
    return [
        [{"workers": 1, "queues": {"llm": 1}},
         ["STEP a llm dur=3", "STEP b llm dur=2", "STEP c tool dur=2", "STEP d tool dur=1 after=a"], []],
        [{"workers": 2, "queues": {"llm": 1, "human": 1}, "retry": {"max_attempts": 2, "base": 1, "cap": 1},
          "restart_at": 4, "lease": 10},
         ["STEP draft llm dur=3", "STEP review human dur=5 after=draft", "STEP lint tool dur=2 after=draft",
          "STEP polish llm dur=2 after=review"],
         ["@0 STARTED draft 1", "@3 COMPLETED draft 1", "@3 STARTED review 1", "@3 STARTED lint 1"]],
    ]


def edge(level):
    if level == 1:
        return [
            [{"workers": 1}, [], []],
            [{"workers": 3}, ["# only comments", "   "], []],
            [{"workers": 1}, ["STEP s10 tool dur=1", "STEP s9 tool dur=1", "STEP s1 tool dur=1", "STEP s-1 tool dur=1"], []],
            [{"workers": 5}, ["STEP self llm dur=2 after=self", "STEP ok tool dur=1"], []],
            [{"workers": 2}, ["STEP z tool dur=10000", "  STEP   y   llm   dur=1  ", "STEP x tool dur=3 after=y",
                              "STEP w tool dur=1 after=x,z"], []],
            [{"workers": 1000}, ["STEP n%d tool dur=%d" % (i, 1 + i % 3) for i in range(20)] +
             ["STEP sink llm dur=1 after=" + ",".join("n%d" % i for i in range(20))], []],
        ]
    if level == 2:
        R = {"max_attempts": 4, "base": 3, "cap": 10}
        return [
            [{"workers": 1}, ["STEP a tool dur=2 fail=1", "STEP b tool dur=1 after=a", "STEP c tool dur=4"], []],
            [{"workers": 2, "retry": R}, ["STEP a tool dur=1 fail=3", "STEP b tool dur=1 fail=4"], []],
            [{"workers": 1, "retry": {"max_attempts": 10, "base": 1000, "cap": 1000000}},
             ["STEP a tool dur=1 fail=9"], []],
            [{"workers": 2, "retry": {"max_attempts": 2, "base": 1, "cap": 1}},
             ["STEP a tool dur=3 fail=2", "STEP b tool dur=1 fail=2", "STEP c llm dur=1 after=a",
              "STEP d llm dur=1 after=b,c", "STEP e llm dur=1 after=d", "STEP f tool dur=9"], []],
            [{"workers": 1, "retry": R}, ["STEP late tool dur=2 fail=1", "STEP early tool dur=3",
                                          "STEP mid tool dur=1"], []],
            [{"workers": 2, "retry": {"max_attempts": 1, "base": 5, "cap": 5}},
             ["STEP a tool dur=1 fail=0", "STEP b tool dur=2 fail=1 after=a", "STEP c tool dur=1 after=a"], []],
        ]
    if level == 3:
        R = {"max_attempts": 3, "base": 2, "cap": 4}
        return [
            [{"workers": 1, "restart_at": 7, "lease": 2}, ["STEP a tool dur=3", "STEP b tool dur=2 after=a"], []],
            [{"workers": 1, "restart_at": 9, "lease": 2}, ["STEP a tool dur=3"],
             ["@0 STARTED a 1", "@7 HEARTBEAT a 1"]],
            [{"workers": 1, "restart_at": 9, "lease": 2}, ["STEP a tool dur=3"],
             ["@0 STARTED a 1", "@6 HEARTBEAT a 1"]],
            [{"workers": 2, "retry": R, "restart_at": 50, "lease": 5}, ["STEP a tool dur=3 fail=9",
                                                                       "STEP b tool dur=1 after=a"],
             ["@0 STARTED a 1", "@3 FAILED a 1", "@5 STARTED a 2", "@8 FAILED a 2", "@12 STARTED a 3",
              "@15 FAILED a 3"]],
            [{"workers": 2, "restart_at": 4, "lease": 1}, ["STEP a tool dur=3", "STEP b tool dur=1"],
             ["@0 STARTED a 1", "@2 COMPLETED a 1", "@2 STARTED ghost 1"]],
            [{"workers": 2, "retry": R, "restart_at": 3, "lease": 9},
             ["STEP a tool dur=9 fail=1", "STEP b tool dur=1 after=a", "STEP c tool dur=1"],
             ["@0 STARTED c 1", "@1 COMPLETED c 1", "@1 STARTED a 1", "@2 HEARTBEAT a 1"]],
        ]
    return [
        [{"workers": 1, "queues": {"gpu": 2}}, ["STEP a llm dur=2", "STEP b gpu dur=2", "STEP c gpu dur=2",
                                                "STEP d gpu dur=2"], []],
        [{"workers": 3, "queues": {"human": 1}}, ["STEP h%d human dur=%d" % (i, 3 - i % 2) for i in range(4)] +
         ["STEP t tool dur=1 after=h0,h3"], []],
        [{"workers": 1, "queues": {"llm": 1}, "retry": {"max_attempts": 3, "base": 1, "cap": 2}},
         ["STEP a llm dur=2 fail=2", "STEP b llm dur=1", "STEP c tool dur=1 after=b"], []],
        [{"workers": 1, "queues": {"llm": 2}, "restart_at": 10, "lease": 20},
         ["STEP a llm dur=4", "STEP b llm dur=40", "STEP c tool dur=1 after=a"],
         ["@0 STARTED a 1", "@0 STARTED b 1"]],
    ]


# ----------------------------------------------------------------- random
KINDS = ["llm", "tool", "human", "code"]
NAMES = ["plan", "search", "fetch", "read", "rank", "draft", "check", "act", "embed", "judge"]


def _ids(rng, n):
    if n <= 30 and rng.random() < 0.5:
        pool = [a + ("" if i == 0 else "-%d" % i) for i in range(4) for a in NAMES]
        return rng.sample(pool, n)
    return ["s%d" % i for i in range(n)]


def _dag(rng, level, n, maxdeps, window, dur, fail_p, max_fail, kinds):
    ids = _ids(rng, n)
    perm = list(range(n))
    rng.shuffle(perm)        # topological position -> id index
    steps = {}
    for pos in range(n):
        sid = ids[perm[pos]]
        deps = []
        if pos and rng.random() < 0.85:
            lo = max(0, pos - window)
            cand = rng.sample(range(lo, pos), min(pos - lo, rng.randint(1, maxdeps)))
            deps = [ids[perm[c]] for c in cand]
        fail = 0
        if level >= 2 and rng.random() < fail_p:
            fail = rng.randint(1, max_fail)
        steps[sid] = [rng.choice(kinds), rng.randint(*dur), deps, fail]
    return steps


def _render(rng, steps, level, messy, comments=0):
    lines = []
    for sid, (kind, dur, deps, fail) in steps.items():
        fields = ["dur=%d" % dur]
        if deps:
            fields.append("after=" + ",".join(deps))
        if level >= 2 and (fail or (messy and rng.random() < 0.2)):
            fields.append("fail=%d" % fail)
        if messy:
            rng.shuffle(fields)
        toks = ["STEP", sid, kind] + fields
        sep = rng.choice([" ", "  ", "\t"]) if messy else " "
        lines.append(sep.join(toks))
    rng.shuffle(lines)
    for _ in range(comments):
        lines.insert(rng.randint(0, len(lines)), rng.choice(["", "  ", "# generated by agent-sdk", "#retry tuned"]))
    return lines


def _cycle(rng, steps):
    ids = list(steps)
    if len(ids) < 2:
        a = ids[0]
        steps[a][2] = steps[a][2] + [a]
        return
    a, b = rng.sample(ids, 2)
    # add edge b -> a and a -> b (a depends on b and b depends on a)
    if b not in steps[a][2]:
        steps[a][2] = steps[a][2] + [b]
    if a not in steps[b][2]:
        steps[b][2] = steps[b][2] + [a]


def _retry(rng):
    base = rng.choice([1, 1, 2, 3, 5])
    return {"max_attempts": rng.randint(1, 4), "base": base, "cap": base * rng.choice([1, 2, 4, 8, 100])}


def _history(rng, steps, config, crash, hb, death_p, jitter, fail_p):
    """Simulate a pre-crash run and record its events up to `crash`."""
    queues = config.get("queues", {})
    retry = config.get("retry", {})
    A = retry.get("max_attempts", 1)
    base, cap = retry.get("base", 1), retry.get("cap", 1)
    pool = lambda s: steps[s][0] if steps[s][0] in queues else ""
    free = {"": config["workers"]}
    free.update(queues)
    ready = {p: [] for p in free}
    children = {s: [] for s in steps}
    indeg = {}
    for s, v in steps.items():
        indeg[s] = len(v[2])
        for p in v[2]:
            children[p].append(s)
    for s in steps:
        if indeg[s] == 0:
            heapq.heappush(ready[pool(s)], s)
    att = {s: 0 for s in steps}
    rec = []                 # (t, phase, seq, line)
    ev = []
    t = 0
    while t <= crash:
        while ev and ev[0][0] == t:
            _, kind, s, k = heapq.heappop(ev)
            if kind == "retry":
                heapq.heappush(ready[pool(s)], s)
                continue
            free[pool(s)] += 1
            if kind == "ok":
                rec.append((t, 0, len(rec), "@%d COMPLETED %s %d" % (t, s, k)))
                for c in children[s]:
                    indeg[c] -= 1
                    if indeg[c] == 0:
                        heapq.heappush(ready[pool(c)], c)
            else:
                rec.append((t, 0, len(rec), "@%d FAILED %s %d" % (t, s, k)))
                if k < A:
                    heapq.heappush(ev, (t + min(base * 2 ** (k - 1), cap), "retry", s, 0))
        for p, h in ready.items():
            while free[p] and h:
                s = heapq.heappop(h)
                free[p] -= 1
                att[s] += 1
                k = att[s]
                rec.append((t, 2, len(rec), "@%d STARTED %s %d" % (t, s, k)))
                d = max(1, steps[s][1] + rng.randint(-jitter, jitter))
                stop = t + d
                if rng.random() < death_p:
                    stop = t + rng.randint(1, d + 3 * hb)     # worker dies; holds its slot forever
                    end_kind = None
                else:
                    end_kind = "fail" if k <= steps[s][3] or rng.random() < fail_p else "ok"
                hbt = t + hb
                while hbt < stop and hbt <= crash:
                    rec.append((hbt, 1, len(rec), "@%d HEARTBEAT %s %d" % (hbt, s, k)))
                    hbt += hb
                if end_kind:
                    heapq.heappush(ev, (t + d, end_kind, s, k))
        if not ev:
            break
        t = ev[0][0]
    rec.sort()
    return [r[3] for r in rec if r[0] <= crash]


def _mutate(rng, steps, history):
    """Change the workflow code after the crash, often in a nondeterministic way."""
    seen = [ln.split()[2] for ln in history if ln.split()[1] == "STARTED"]
    r = rng.random()
    if seen and r < 0.3:                      # rename a step that already ran
        old = rng.choice(seen)
        new = old + "-v2"
        steps[new] = steps.pop(old)
        for v in steps.values():
            v[2] = [new if d == old else d for d in v[2]]
    elif seen and r < 0.6:                    # insert a new prerequisite before a step that already started
        v = rng.choice(seen)
        steps["guard"] = [rng.choice(KINDS), rng.randint(1, 5), [], 0]
        steps[v][2] = steps[v][2] + ["guard"]
    elif r < 0.8:                             # harmless: retune durations, add an independent step
        for v in steps.values():
            if rng.random() < 0.3:
                v[1] = rng.randint(1, 9)
        steps["audit"] = ["tool", rng.randint(1, 5), [], 0]


def _case(rng, level, n, maxdeps, window, dur, workers, messy, cycle_p=0.0, mutate_p=0.0,
          fail_p=0.15, max_fail=3, comments=0, hb=None, crash_frac=None, sturdy=False):
    kinds = KINDS if level >= 4 else rng.sample(KINDS, rng.randint(1, 4))
    steps = _dag(rng, level, n, maxdeps, window, dur, fail_p, max_fail, kinds)
    config = {"workers": workers}
    if level >= 2 and rng.random() < 0.85:
        config["retry"] = _retry(rng)
        if sturdy:
            config["retry"]["max_attempts"] = rng.randint(max_fail + 1, 6)
    if level >= 4 and rng.random() < 0.85:
        ks = rng.sample(KINDS, rng.randint(1, 3))
        config["queues"] = {k: rng.randint(1, max(1, workers)) for k in ks}
    history = []
    if level >= 3 and rng.random() < 0.9:
        span = n * (dur[0] + dur[1]) // max(1, 2 * workers) + 10
        crash = int(span * (crash_frac if crash_frac is not None else rng.random()))
        hbv = hb or rng.randint(1, 4)
        history = _history(rng, steps, config, crash, hbv, rng.choice([0.0, 0.1, 0.3]),
                           rng.choice([0, 0, 2]), 0.0 if sturdy else rng.choice([0.0, 0.2]))
        config["restart_at"] = crash + rng.choice([0, 0, 1, 3, 10, 50])
        config["lease"] = rng.randint(1, 3 * hbv + 2)
        if rng.random() < mutate_p:
            _mutate(rng, steps, history)
    if rng.random() < cycle_p and steps:
        _cycle(rng, steps)
    return [config, _render(rng, steps, level, messy, comments), history]


def small(rng, level):
    return _case(rng, level, rng.randint(1, 8), 3, 4, (1, rng.choice([2, 4])), rng.randint(1, 3),
                 rng.random() < 0.5, cycle_p=0.1, mutate_p=0.4, fail_p=0.4, max_fail=3,
                 comments=rng.randint(0, 2))


def medium(rng, level):
    return _case(rng, level, rng.randint(100, 800), 3, 30, (1, 20), rng.randint(2, 12), True,
                 cycle_p=0.1, mutate_p=0.3, comments=5, fail_p=0.05, sturdy=rng.random() < 0.5)


def large(rng, level):
    if level < 3:
        return _case(rng, level, 2000, 3, 50, (1, 50), rng.randint(4, 16), False, fail_p=0.03,
                     max_fail=2, sturdy=True)
    return _case(rng, level, 10_000, 3, 200, (1, 50), rng.randint(16, 40), False, hb=40,
                 crash_frac=rng.uniform(0.2, 0.5), fail_p=0.03, max_fail=2, sturdy=True)


def scaled(rng, level, n):
    n = max(2, min(n, 60_000))
    return _case(rng, level, n, 3, 200, (1, 50), 24, False, hb=40, crash_frac=0.3, fail_p=0.03,
                 max_fail=2, sturdy=True)
