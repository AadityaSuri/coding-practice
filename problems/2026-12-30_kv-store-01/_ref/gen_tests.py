import re

TXN = re.compile(r"[A-Za-z0-9_]{1,20}")
KEY = re.compile(r"[A-Za-z0-9_:./-]{1,40}")
VAL = re.compile(r"[A-Za-z0-9_:./-]{1,40}")
NUM = re.compile(r"0|[1-9][0-9]{0,9}")
MAX_N = 10 ** 9
TXN_KINDS = ("BEGIN", "PUT", "DEL", "COMMIT", "ABORT")
CKPT_KINDS = ("CKPT_BEGIN", "SNAP", "CKPT_END")
ARITY = {"BEGIN": 3, "PUT": 5, "DEL": 4, "COMMIT": 3, "ABORT": 3,
         "CKPT_BEGIN": 2, "SNAP": 4, "CKPT_END": 2}


def _limit(level):
    return 50_000 if level >= 3 else 10_000


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 2 and all(isinstance(x, list) for x in inp)):
        return False
    log, queries = inp
    if not all(isinstance(s, str) for s in log + queries):
        return False
    if len(log) > _limit(level) or len(queries) > _limit(level):
        return False
    if level < 3 and queries:
        return False
    kinds = TXN_KINDS + (CKPT_KINDS if level >= 2 else ())

    prev = None
    truncated = False
    began, ended, stray_end = set(), {}, {}
    state, pending = {}, {}
    in_ckpt, ckpt_lsn, ckpt_state, snap = False, None, None, None
    complete = []          # (begin lsn, snapshot ok?)
    for i, line in enumerate(log):
        p = line.split(" ")
        if len(p) < 2 or not NUM.fullmatch(p[0]) or p[1] not in kinds or len(p) != ARITY[p[1]]:
            return False
        lsn, kind = int(p[0]), p[1]
        if lsn < 1 or lsn > MAX_N:
            return False
        if prev is None:
            if lsn != 1:
                if level < 2:
                    return False
                truncated = True
                if kind in ("SNAP", "CKPT_END"):
                    return False
        elif lsn != prev + 1:
            return False
        prev = lsn
        if kind in TXN_KINDS:
            t = p[2]
            if not TXN.fullmatch(t):
                return False
            if kind == "BEGIN":
                if t in began or t in stray_end or t in ended:
                    return False
                began.add(t)
                pending[t] = {}
                continue
            if t in ended:
                return False
            if t not in began:
                if not truncated:
                    return False
                stray_end.setdefault(t, None)
            if kind in ("PUT", "DEL"):
                if not KEY.fullmatch(p[3]) or (kind == "PUT" and not VAL.fullmatch(p[4])):
                    return False
                if t in pending:
                    pending[t][p[3]] = p[4] if kind == "PUT" else None
            else:
                ended[t] = lsn
                if t in stray_end:
                    stray_end[t] = lsn
                w = pending.pop(t, None)
                if kind == "COMMIT" and w:
                    for k, v in w.items():
                        if v is None:
                            state.pop(k, None)
                        else:
                            state[k] = v
        elif kind == "CKPT_BEGIN":
            if in_ckpt:
                return False
            in_ckpt, ckpt_lsn, ckpt_state, snap = True, lsn, dict(state), {}
        elif kind == "SNAP":
            if not in_ckpt or not KEY.fullmatch(p[2]) or not VAL.fullmatch(p[3]) or p[2] in snap:
                return False
            snap[p[2]] = p[3]
        else:  # CKPT_END
            if not in_ckpt:
                return False
            in_ckpt = False
            complete.append((ckpt_lsn, snap == ckpt_state))

    start = complete[-1][0] if complete else 0
    if truncated:
        if not complete:
            return False
        for t, end in stray_end.items():
            if end is None or end >= start:
                return False
    elif not all(ok for _, ok in complete):
        return False   # a full log's snapshots must match its own replay

    for q in queries:
        p = q.split(" ")
        if p[0] == "GET":
            if len(p) != 3 or not KEY.fullmatch(p[1]):
                return False
        elif p[0] == "SIZE":
            if len(p) != 2:
                return False
        else:
            return False
        if not NUM.fullmatch(p[-1]) or int(p[-1]) > MAX_N or int(p[-1]) < start:
            return False
    return True


# ----------------------------------------------------------------- examples
L1_EX1 = ["1 BEGIN t1", "2 PUT t1 user:7 alice", "3 BEGIN t2", "4 PUT t2 user:7 bob",
          "5 PUT t2 cart:7 3", "6 COMMIT t2", "7 DEL t1 cart:7", "8 COMMIT t1",
          "9 BEGIN t3", "10 PUT t3 user:9 carol", "11 ABORT t3", "12 BEGIN t4",
          "13 PUT t4 user:9 dave"]
L1_EX2 = ["1 BEGIN a", "2 PUT a k v1", "3 DEL a k", "4 PUT a k2 x", "5 DEL a missing", "6 COMMIT a"]
L2_EX1 = ["40 BEGIN t8", "41 PUT t7 color blue", "42 COMMIT t7", "43 PUT t8 color red",
          "44 CKPT_BEGIN", "45 SNAP color blue", "46 BEGIN t9", "47 SNAP shape circle",
          "48 PUT t9 shape square", "49 COMMIT t9", "50 CKPT_END", "51 COMMIT t8",
          "52 CKPT_BEGIN", "53 SNAP color red"]
L2_EX2 = ["1 BEGIN a", "2 PUT a x 1", "3 CKPT_BEGIN", "4 CKPT_END", "5 COMMIT a"]
L3_EX1 = ["1 BEGIN t1", "2 PUT t1 a 10", "3 PUT t1 b 20", "4 BEGIN t2", "5 COMMIT t1",
          "6 PUT t2 a 11", "7 DEL t2 b", "8 COMMIT t2", "9 BEGIN t3", "10 PUT t3 c 5"]
L3_Q1 = ["GET a 4", "GET a 5", "GET a 7", "GET a 8", "GET b 8", "SIZE 0", "SIZE 5",
         "SIZE 8", "GET c 100", "SIZE 100"]
L3_EX2 = ["20 CKPT_BEGIN", "21 SNAP k old", "22 CKPT_END", "23 BEGIN t5", "24 PUT t5 k new",
          "25 COMMIT t5"]
L3_Q2 = ["GET k 20", "GET k 24", "GET k 25", "SIZE 20", "GET zz 25"]


def visible(level):
    if level == 1:
        return [[L1_EX1, []], [L1_EX2, []]]
    if level == 2:
        return [[L2_EX1, []], [L2_EX2, []]]
    return [[L3_EX1, L3_Q1], [L3_EX2, L3_Q2]]


def _num(lines, first=1):
    return ["%d %s" % (first + i, s) for i, s in enumerate(lines)]


def edge(level):
    if level == 1:
        return [
            [[], []],
            [_num(["BEGIN a", "PUT a k 1", "BEGIN b", "PUT b k 2", "COMMIT a", "COMMIT b"]), []],
            [_num(["BEGIN a", "PUT a k 1", "BEGIN b", "PUT b k 2", "COMMIT b", "COMMIT a"]), []],
            [_num(["BEGIN a", "PUT a k 1", "COMMIT a", "BEGIN b", "DEL b k", "PUT b k 9",
                   "ABORT b", "BEGIN c", "DEL c k"]), []],
            [_num(["BEGIN a", "COMMIT a", "BEGIN b", "DEL b nothing", "COMMIT b",
                   "BEGIN c", "PUT c K up", "PUT c k low", "COMMIT c"]), []],
            [_num(["BEGIN x", "PUT x k 1", "BEGIN y", "PUT y j 2", "PUT x k 3", "DEL y j",
                   "PUT y j 4", "COMMIT y", "DEL x k", "COMMIT x"]), []],
        ]
    if level == 2:
        return [
            # newest checkpoint never finished: recover from the older complete one
            [_num(["BEGIN a", "PUT a k 1", "COMMIT a", "CKPT_BEGIN", "SNAP k 1", "CKPT_END",
                   "BEGIN b", "PUT b k 2", "COMMIT b", "CKPT_BEGIN"]), []],
            # truncated: stray txn records before the checkpoint are ignored
            [_num(["PUT old k zzz", "COMMIT old", "PUT gone j 5", "ABORT gone", "CKPT_BEGIN",
                   "SNAP k 7", "CKPT_END"], first=100), []],
            # txn begun before checkpoint, committed during it
            [_num(["BEGIN a", "PUT a k 1", "CKPT_BEGIN", "COMMIT a", "CKPT_END"]), []],
            # txn committed during checkpoint, deleting a snapshotted key
            [_num(["CKPT_BEGIN", "SNAP p 1", "SNAP q 2", "BEGIN d", "DEL d p",
                   "COMMIT d", "CKPT_END", "BEGIN e", "PUT e r 3"], first=7), []],
            # two complete checkpoints, truncated log starting at the older one
            [_num(["CKPT_BEGIN", "SNAP a 1", "CKPT_END", "BEGIN t", "PUT t a 2", "COMMIT t",
                   "BEGIN u", "PUT u b 3", "CKPT_BEGIN", "SNAP a 2", "CKPT_END", "COMMIT u"],
                  first=5), []],
            # crash in the middle of the only checkpoint of a full log
            [_num(["BEGIN a", "PUT a k 1", "COMMIT a", "CKPT_BEGIN", "SNAP k 1"]), []],
        ]
    return [
        [_num(["BEGIN a", "PUT a k 1", "COMMIT a"]),
         ["GET k 0", "GET k 2", "GET k 3", "SIZE 2", "SIZE 3", "GET k 1000000000"]],
        [[], ["SIZE 0", "GET k 5", "SIZE 1000000000"]],
        [_num(["BEGIN a", "PUT a k 1", "BEGIN b", "PUT b k 2", "COMMIT b", "COMMIT a",
               "BEGIN c", "DEL c k", "COMMIT c", "BEGIN d", "PUT d k 4", "ABORT d"]),
         ["GET k %d" % n for n in range(13)] + ["SIZE %d" % n for n in range(13)]],
        [_num(["PUT old k x", "COMMIT old", "CKPT_BEGIN", "SNAP k x", "SNAP m y", "BEGIN a",
               "DEL a m", "COMMIT a", "CKPT_END", "BEGIN b", "PUT b m z", "COMMIT b"], first=50),
         ["GET m %d" % n for n in range(52, 63)] + ["SIZE 52", "SIZE 57", "SIZE 61", "GET k 52"]],
        [_num(["BEGIN a", "PUT a k 1", "PUT a k 1", "COMMIT a", "BEGIN b", "PUT b k 1",
               "COMMIT b", "BEGIN c", "COMMIT c"]),
         ["GET k 4", "GET k 7", "SIZE 7", "SIZE 9", "GET K 9"]],
        [_num(["BEGIN a", "PUT a k 1", "COMMIT a", "CKPT_BEGIN", "SNAP k 1", "CKPT_END",
               "BEGIN b", "DEL b k", "COMMIT b", "CKPT_BEGIN"]),
         ["GET k 4", "GET k 8", "GET k 9", "SIZE 4", "SIZE 9", "SIZE 10"]],
    ]


# ----------------------------------------------------------------- random
def _make(rng, level, n, keys, vals, max_active=4, p_ckpt=0.0, p_trunc=0.0, n_q=0,
          p_abort=0.25, w_op=3.0):
    """Simulate a store writing its WAL; returns [log, queries]."""
    recs = []            # record bodies (without LSN)
    active = []          # open txns
    ops_of = {}
    state = {}
    tid = 0
    begin_pos, end_pos = {}, {}
    ckpt = None          # (begin index, remaining snapshot items)
    complete = []        # (begin index, end index)
    while len(recs) < n:
        r = rng.random()
        if ckpt is not None and rng.random() < 0.4:
            if ckpt[1]:
                k, v = ckpt[1].pop()
                recs.append("SNAP %s %s" % (k, v))
            else:
                recs.append("CKPT_END")
                complete.append((ckpt[0], len(recs) - 1))
                ckpt = None
            continue
        if ckpt is None and level >= 2 and rng.random() < p_ckpt:
            items = sorted(state.items())
            rng.shuffle(items)
            ckpt = (len(recs), items)
            recs.append("CKPT_BEGIN")
            continue
        if not active or (len(active) < max_active and r < 0.2):
            tid += 1
            t = "t%d" % tid
            active.append(t)
            ops_of[t] = []
            begin_pos[t] = len(recs)
            recs.append("BEGIN " + t)
            continue
        t = rng.choice(active)
        if r < 0.2 + 0.8 * w_op / (w_op + 1):
            k = rng.choice(keys)
            if rng.random() < 0.25:
                recs.append("DEL %s %s" % (t, k))
                ops_of[t].append((k, None))
            else:
                v = rng.choice(vals)
                recs.append("PUT %s %s %s" % (t, k, v))
                ops_of[t].append((k, v))
        else:
            active.remove(t)
            end_pos[t] = len(recs)
            if rng.random() < p_abort:
                recs.append("ABORT " + t)
            else:
                recs.append("COMMIT " + t)
                for k, v in ops_of[t]:
                    if v is None:
                        state.pop(k, None)
                    else:
                        state[k] = v
    cut = 0
    if level >= 2 and complete and rng.random() < p_trunc:
        b = complete[-1][0]
        hi = b
        for t, bp in begin_pos.items():
            if t not in end_pos or end_pos[t] > b:
                hi = min(hi, bp)
        cut = rng.randint(0, hi)
        for cb, ce in complete + ([(ckpt[0], len(recs))] if ckpt else []):
            if cb < cut <= ce:
                cut = cb
    first = 1 if cut == 0 else rng.randint(cut + 1, cut + 1000)
    log = ["%d %s" % (first + i, s) for i, s in enumerate(recs[cut:])]
    queries = []
    if level >= 3 and n_q:
        start = 0
        if complete:
            start = first + complete[-1][0] - cut
        last = first + len(log)
        for _ in range(n_q):
            nn = rng.randint(start, last + 2) if rng.random() < 0.97 else rng.randint(start, MAX_N)
            if rng.random() < 0.3:
                queries.append("SIZE %d" % nn)
            else:
                k = rng.choice(keys) if rng.random() < 0.95 else "absent_key"
                queries.append("GET %s %d" % (k, nn))
    return [log, queries]


def small(rng, level):
    keys = rng.sample(["a", "b", "c", "k", "user:1", "cfg/x"], rng.randint(1, 4))
    vals = ["0", "1", "v", "old", "new"][:rng.randint(1, 5)]
    return _make(rng, level, rng.randint(0, 30), keys, vals, max_active=rng.randint(1, 4),
                 p_ckpt=0.12, p_trunc=0.6, n_q=rng.randint(1, 12))


def medium(rng, level):
    keys = ["key%d" % i for i in range(rng.randint(10, 300))]
    vals = ["v%d" % i for i in range(50)]
    return _make(rng, level, rng.randint(300, 3000), keys, vals, max_active=rng.randint(2, 12),
                 p_ckpt=0.01, p_trunc=0.6, n_q=rng.randint(300, 3000))


def large(rng, level):
    if level < 3:
        keys = ["session:%d" % i for i in range(rng.choice([50, 2000]))]
        return _make(rng, level, 10_000, keys, ["v%d" % i for i in range(1000)],
                     max_active=8, p_ckpt=0.002, p_trunc=0.7, n_q=0)
    keys = ["session:%d" % i for i in range(rng.choice([100, 5000]))]
    return _make(rng, level, 30_000, keys, ["v%d" % i for i in range(1000)],
                 max_active=8, p_ckpt=0.0003, p_trunc=0.5, n_q=20_000)


def scaled(rng, level, n):
    n = max(4, min(n, _limit(level)))
    keys = ["session:%d" % i for i in range(max(2, n // 10))]
    return _make(rng, level, n, keys, ["v%d" % i for i in range(1000)], max_active=8,
                 p_ckpt=0.0005 if level >= 2 else 0.0, p_trunc=0.5, n_q=n if level >= 3 else 0)
