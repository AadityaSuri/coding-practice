MAX_LINES = {1: 10_000, 2: 5_000, 3: 200_000, 4: 200_000}
OPS = ("KERNEL", "H2D", "D2H")
NAME_CH = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-.:")


def _num(s, lo, hi):
    return isinstance(s, str) and 0 < len(s) <= 10 and s.isascii() and s.isdigit() and lo <= int(s) <= hi


def _name(s):
    return 0 < len(s) <= 40 and set(s) <= NAME_CH


def _fields(toks, keys):
    out = {}
    for t in toks:
        p = t.split("=")
        if len(p) != 2 or p[0] not in keys or p[0] in out:
            return None
        out[p[0]] = p[1]
    return out if set(out) == set(keys) else None


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 1 and isinstance(inp[0], list)):
        return False
    trace = inp[0]
    if len(trace) > MAX_LINES[level] or not all(isinstance(x, str) for x in trace):
        return False
    smin = 0 if level >= 4 else 1
    names, used, created, streams = set(), set(), set(), set()
    for line in trace:
        tok = line.split()
        if not tok or tok[0].startswith("#"):
            continue
        cmd, n = tok[0], len(tok)
        if cmd in OPS:
            keys = ("stream", "dur") if cmd == "KERNEL" else ("stream", "bytes", "bw")
            if n != 2 + len(keys) or not _name(tok[1]) or tok[1] in names:
                return False
            f = _fields(tok[2:], keys)
            if f is None or not _num(f["stream"], smin, 64):
                return False
            if cmd == "KERNEL":
                if not _num(f["dur"], 1, 10_000):
                    return False
            else:
                if not (_num(f["bytes"], 1, 10**9) and _num(f["bw"], 1, 10**6)):
                    return False
                if -(-int(f["bytes"]) // int(f["bw"])) > 10_000:
                    return False
            names.add(tok[1])
            s = int(f["stream"])
        elif cmd == "HOST":
            if n != 2 or not _num(tok[1], 0, 10**6):
                return False
            continue
        elif cmd in ("RECORD", "WAIT"):
            if level < 3 or n != 3 or not _name(tok[1]):
                return False
            f = _fields(tok[2:], ("stream",))
            if f is None or not _num(f["stream"], smin, 64):
                return False
            s = int(f["stream"])
        elif cmd == "SYNC":
            if level < 3 or n != 2:
                return False
            f = _fields(tok[1:], ("stream",))
            if f is None or not _num(f["stream"], smin, 64):
                return False
            s = int(f["stream"])
        elif cmd == "EVSYNC":
            if level < 3 or n != 2 or not _name(tok[1]):
                return False
            continue
        elif cmd == "DEVSYNC":
            if level < 3 or n != 1:
                return False
            continue
        elif cmd == "CREATE_STREAM":
            if level < 4 or n != 3:
                return False
            f = _fields(tok[1:], ("stream", "flags"))
            if f is None or not _num(f["stream"], 1, 64) or f["flags"] not in ("default", "nonblocking"):
                return False
            s = int(f["stream"])
            if s in used or s in created:
                return False
            created.add(s)
            continue
        else:
            return False
        used.add(s)
        if cmd in OPS or cmd in ("RECORD", "WAIT"):
            streams.add(s)
    if level == 1 and len(streams) > 1:
        return False
    return True


# ----------------------------------------------------------------- examples
def visible(level):
    if level == 1:
        return [
            [["# resnet step, single stream",
              "H2D   x0   stream=1 bytes=4000 bw=1000",
              "KERNEL conv1 dur=7 stream=1",
              "HOST 20",
              "",
              "KERNEL\tconv2 stream=1  dur=5",
              "D2H y0 bw=1000 stream=1 bytes=2500"]],
            [["HOST 3", "KERNEL a stream=7 dur=2", "KERNEL b stream=7 dur=2", "HOST 10"]],
        ]
    if level == 2:
        return [
            [["H2D a.in stream=1 bytes=6000 bw=1000",
              "KERNEL a.k stream=1 dur=4",
              "H2D b.in stream=2 bytes=2000 bw=1000",
              "KERNEL b.k stream=2 dur=5",
              "KERNEL c.k stream=3 dur=9",
              "D2H a.out stream=1 bytes=3000 bw=1000"]],
            [["KERNEL long stream=1 dur=10",
              "KERNEL tail stream=1 dur=2",
              "HOST 3",
              "KERNEL p stream=2 dur=4",
              "KERNEL q stream=3 dur=4"]],
        ]
    if level == 3:
        return [
            [["H2D w stream=1 bytes=5000 bw=1000",
              "RECORD w_ready stream=1",
              "WAIT w_ready stream=2",
              "KERNEL gemm stream=2 dur=6",
              "KERNEL other stream=1 dur=3",
              "SYNC stream=2",
              "HOST 2",
              "D2H out stream=2 bytes=1000 bw=1000",
              "DEVSYNC"]],
            [["KERNEL a stream=1 dur=4",
              "RECORD e stream=1",
              "KERNEL b stream=1 dur=4",
              "RECORD e stream=1",
              "WAIT e stream=2",
              "WAIT ghost stream=2",
              "H2D c stream=2 bytes=10 bw=5",
              "EVSYNC e",
              "KERNEL d stream=3 dur=1"]],
        ]
    return [
        [["CREATE_STREAM stream=2 flags=nonblocking",
          "KERNEL k1 stream=1 dur=10",
          "H2D next stream=0 bytes=3000 bw=1000",
          "KERNEL k2 stream=1 dur=5",
          "H2D pre stream=2 bytes=3000 bw=1000"]],
        [["KERNEL a stream=3 dur=6",
          "RECORD mark stream=0",
          "KERNEL b stream=4 dur=2",
          "KERNEL c stream=0 dur=1",
          "SYNC stream=0",
          "KERNEL d stream=5 dur=1"]],
    ]


def edge(level):
    if level == 1:
        return [
            [[]],
            [["# only comments", "   ", "\t"]],
            [["HOST 0", "HOST 0", "KERNEL k stream=64 dur=1"]],
            [["H2D big stream=2 bytes=1000000000 bw=100000", "D2H tiny stream=2 bytes=1 bw=1000000"]],
            [["KERNEL a stream=1 dur=5", "HOST 5", "KERNEL b stream=1 dur=1", "HOST 1",
              "KERNEL c stream=1 dur=1"]],
            [["H2D x stream=3 bytes=7 bw=2", "HOST 100"]],
        ]
    if level == 2:
        return [
            [["KERNEL a stream=1 dur=3", "KERNEL b stream=2 dur=3", "KERNEL c stream=3 dur=3"]],
            [["H2D a stream=1 bytes=4 bw=1", "D2H b stream=2 bytes=4 bw=1", "KERNEL c stream=3 dur=4"]],
            [["KERNEL a stream=1 dur=5", "H2D b stream=2 bytes=2 bw=1", "KERNEL c stream=2 dur=1",
              "KERNEL d stream=1 dur=1", "HOST 2", "KERNEL e stream=3 dur=1"]],
            [["KERNEL a stream=1 dur=4", "HOST 4", "KERNEL b stream=2 dur=1", "KERNEL c stream=1 dur=1"]],
            [["H2D a stream=5 bytes=3 bw=1", "H2D b stream=6 bytes=3 bw=1", "KERNEL ka stream=5 dur=2",
              "KERNEL kb stream=6 dur=2", "D2H oa stream=5 bytes=1 bw=1", "D2H ob stream=6 bytes=1 bw=1"]],
        ]
    if level == 3:
        return [
            [["DEVSYNC", "SYNC stream=4", "EVSYNC never", "WAIT never stream=1", "RECORD e stream=2"]],
            [["KERNEL a stream=1 dur=3", "RECORD e stream=1", "EVSYNC e", "EVSYNC e", "KERNEL b stream=2 dur=1"]],
            [["KERNEL a stream=1 dur=3", "SYNC stream=1", "KERNEL b stream=1 dur=2", "HOST 5", "DEVSYNC"]],
            [["RECORD e stream=1", "KERNEL a stream=1 dur=4", "RECORD e stream=1", "WAIT e stream=2",
              "KERNEL b stream=2 dur=1", "RECORD f stream=2", "WAIT f stream=1", "KERNEL c stream=1 dur=1"]],
            [["KERNEL a stream=1 dur=5", "RECORD e stream=1", "WAIT e stream=2", "WAIT e stream=3",
              "H2D b stream=2 bytes=1 bw=1", "KERNEL c stream=3 dur=1", "KERNEL d stream=1 dur=1", "DEVSYNC"]],
            [["KERNEL a stream=1 dur=2", "SYNC stream=2", "HOST 1", "SYNC stream=1", "KERNEL b stream=1 dur=1"]],
        ]
    return [
        [["KERNEL a stream=0 dur=2", "KERNEL b stream=1 dur=2", "KERNEL c stream=0 dur=2"]],
        [["CREATE_STREAM stream=1 flags=default", "CREATE_STREAM stream=2 flags=nonblocking",
          "H2D a stream=1 bytes=5 bw=1", "H2D b stream=2 bytes=5 bw=1", "KERNEL z stream=0 dur=1",
          "H2D c stream=1 bytes=1 bw=1", "H2D d stream=2 bytes=1 bw=1"]],
        [["WAIT nothing stream=0", "RECORD r stream=0", "SYNC stream=0", "SYNC stream=9"]],
        [["KERNEL a stream=2 dur=4", "RECORD e stream=2", "WAIT e stream=0", "D2H o stream=0 bytes=2 bw=1",
          "KERNEL k stream=3 dur=1", "EVSYNC e", "KERNEL m stream=4 dur=1"]],
        [["CREATE_STREAM stream=7 flags=nonblocking", "KERNEL a stream=0 dur=5", "KERNEL b stream=7 dur=1",
          "KERNEL c stream=8 dur=1", "DEVSYNC", "KERNEL d stream=0 dur=1"]],
        [["SYNC stream=0", "DEVSYNC", "KERNEL a stream=0 dur=1"]],
    ]


# ----------------------------------------------------------------- random traces
def _fmt(rng, cmd, head, fields, messy):
    fields = list(fields)
    if messy:
        rng.shuffle(fields)
        sep = lambda: rng.choice([" ", " ", "  ", "\t"])  # noqa: E731
        toks = [cmd] + head + [f"{k}={v}" for k, v in fields]
        out = sep().join(toks)
        if rng.random() < 0.1:
            out = " " + out + " "
        return out
    return " ".join([cmd] + head + [f"{k}={v}" for k, v in fields])


def _trace(rng, level, n, big=False, messy=True, nstreams=None):
    maxd = 2000 if big else rng.choice([3, 6, 10])
    hostmax = 3000 if big else rng.choice([2, 5, 12])
    if level == 1:
        streams = [rng.randint(1, 64)]
    else:
        k = nstreams or rng.randint(2, 4 if not big else 8)
        streams = rng.sample(range(1, 65), k)
    nonblocking_decl = []
    if level >= 4:
        streams.append(0)
        for s in streams:
            if s and rng.random() < 0.4:
                nonblocking_decl.append(s)
    events = [f"ev{i}" for i in range(rng.randint(1, 3 if not big else 12))]
    out = []
    for s in nonblocking_decl:
        flag = "nonblocking" if rng.random() < 0.7 else "default"
        out.append(_fmt(rng, "CREATE_STREAM", [], [("stream", s), ("flags", flag)], messy))
    w_op, w_host = 10, 2
    w_ev = 5 if level >= 3 else 0
    w_sync = (0.3 if big else 1.5) if level >= 3 else 0
    kinds = ["op", "host", "rec", "wait", "sync", "evsync", "devsync"]
    weights = [w_op, w_host, w_ev, w_ev, w_sync, w_sync, w_sync / 3]
    i = 0
    while len(out) < n:
        if messy and rng.random() < 0.03:
            out.append(rng.choice(["", "  ", "# profiler marker", "#-- iteration --"]))
            continue
        kind = rng.choices(kinds, weights)[0]
        if level >= 4:
            s = 0 if rng.random() < (0.05 if big else 0.25) else rng.choice(streams)
        else:
            s = rng.choice(streams)
        if kind == "op":
            cmd = rng.choice(OPS)
            name = f"{cmd[0].lower()}{i}" if big else f"{rng.choice(['fwd', 'bwd', 'ld', 'st', 'mm'])}{i}"
            i += 1
            if cmd == "KERNEL":
                out.append(_fmt(rng, cmd, [name], [("stream", s), ("dur", rng.randint(1, maxd))], messy))
            else:
                bw = rng.choice([1, 2, 3, 1000, 12000]) if not big else rng.choice([1000, 12000, 25000])
                dur = rng.randint(1, maxd)
                b = max(1, dur * bw - rng.randint(0, bw - 1))
                out.append(_fmt(rng, cmd, [name], [("stream", s), ("bytes", b), ("bw", bw)], messy))
        elif kind == "host":
            out.append(f"HOST {rng.randint(0, hostmax)}")
        elif kind in ("rec", "wait"):
            ev = rng.choice(events) if rng.random() < 0.95 else "ghost"
            out.append(_fmt(rng, "RECORD" if kind == "rec" else "WAIT", [ev], [("stream", s)], messy))
        elif kind == "sync":
            out.append(_fmt(rng, "SYNC", [], [("stream", s)], messy))
        elif kind == "evsync":
            out.append(f"EVSYNC {rng.choice(events)}")
        else:
            out.append("DEVSYNC")
    return [out]


def small(rng, level):
    return _trace(rng, level, rng.randint(1, 16))


def medium(rng, level):
    return _trace(rng, level, rng.randint(300, 1500), messy=True)


def large(rng, level):
    if level < 3:
        return _trace(rng, level, 3000 if level == 2 else 8000, big=True, messy=False)
    return _trace(rng, level, 30_000, big=True, messy=False)


def scaled(rng, level, n):
    return _trace(rng, level, n, big=True, messy=False)
