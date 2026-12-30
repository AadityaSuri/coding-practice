"""Naive timeline: advance the clock one microsecond at a time and rescan every call."""

ENG = {"KERNEL": "compute", "H2D": "h2d", "D2H": "d2h"}


def simulate(trace):
    lines = [l.split() for l in trace]
    lines = [t for t in lines if t and not t[0].startswith("#")]
    items = []      # dicts: stream, engine, dur, deps, issue, ready, start, end, name
    record, nonblocking = {}, set()
    h, pc, t = 0, 0, 0
    block = None    # list of item indices that must be complete, or "all"

    def kv(toks):
        return {a.split("=")[0]: a.split("=")[1] for a in toks}

    def done(i):
        return items[i]["end"] is not None and items[i]["end"] <= t

    def blocking(s):
        return s != 0 and s not in nonblocking

    def issue(stream, engine, dur, name, extra):
        deps = [i for i, it in enumerate(items) if it["stream"] == stream]
        if extra is not None:
            deps.append(extra)
        for i, it in enumerate(items):
            if stream == 0 and blocking(it["stream"]):
                deps.append(i)
            if blocking(stream) and it["stream"] == 0:
                deps.append(i)
        items.append({"stream": stream, "engine": engine, "dur": dur, "deps": deps, "issue": h,
                      "ready": None, "start": None, "end": None, "name": name})
        return len(items) - 1

    def settle():
        changed = True
        while changed:
            changed = False
            for it in items:
                if it["ready"] is None and it["issue"] <= t and all(done(d) for d in it["deps"]):
                    it["ready"] = t
                    changed = True
                    if it["engine"] is None:
                        it["start"] = it["end"] = t

    while True:
        settle()
        if block is not None:
            if (block == "all" and all(done(i) for i in range(len(items)))) or \
                    (block != "all" and all(done(i) for i in block)):
                block = None
                h = t
        while block is None and pc < len(lines) and h == t:
            tok = lines[pc]
            pc += 1
            cmd = tok[0]
            if cmd in ENG:
                f = kv(tok[2:])
                if cmd == "KERNEL":
                    dur = int(f["dur"])
                else:
                    dur = (int(f["bytes"]) + int(f["bw"]) - 1) // int(f["bw"])
                issue(int(f["stream"]), ENG[cmd], dur, tok[1], None)
            elif cmd == "HOST":
                h += int(tok[1])
            elif cmd == "RECORD":
                record[tok[1]] = issue(int(kv(tok[2:])["stream"]), None, 0, None, None)
            elif cmd == "WAIT":
                issue(int(kv(tok[2:])["stream"]), None, 0, None, record.get(tok[1]))
            elif cmd == "CREATE_STREAM":
                f = kv(tok[1:])
                if f["flags"] == "nonblocking":
                    nonblocking.add(int(f["stream"]))
            else:
                if cmd == "SYNC":
                    s = int(kv(tok[1:])["stream"])
                    want = [i for i, it in enumerate(items) if it["stream"] == s]
                elif cmd == "EVSYNC":
                    want = [record[tok[1]]] if tok[1] in record else []
                else:
                    want = "all"
                settle()
                ok = all(done(i) for i in range(len(items))) if want == "all" else all(done(i) for i in want)
                if not ok:
                    block = want
            settle()
        for eng in ("compute", "h2d", "d2h"):
            if any(it["engine"] == eng and it["start"] is not None and it["end"] > t for it in items):
                continue
            cands = [(it["ready"], i) for i, it in enumerate(items)
                     if it["engine"] == eng and it["start"] is None and it["ready"] is not None]
            if cands:
                _, i = min(cands)
                items[i]["start"] = t
                items[i]["end"] = t + items[i]["dur"]
        if pc >= len(lines) and block is None and all(it["end"] is not None and it["end"] <= t for it in items):
            break
        t += 1

    ops = {}
    busy = {"compute": 0, "h2d": 0, "d2h": 0}
    for it in items:
        if it["name"] is not None:
            ops[it["name"]] = [it["start"], it["end"]]
            busy[it["engine"]] += it["dur"]
    makespan = max([it["end"] for it in items if it["name"] is not None], default=0)
    return {"ops": ops, "makespan": makespan, "busy": busy, "host": h}
