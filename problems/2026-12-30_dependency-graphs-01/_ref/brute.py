"""Naive orchestrator written from the statement: rescans every step at every instant."""


def orchestrate(config, workflow, history):
    steps = {}
    for line in workflow:
        tok = line.split()
        if not tok or tok[0][0] == "#":
            continue
        st = {"id": tok[1], "kind": tok[2], "dur": 0, "deps": [], "fail": 0,
              "state": "pending", "att": 0, "first": None, "end": None, "until": None}
        for f in tok[3:]:
            k, v = f.split("=")
            if k == "after":
                st["deps"] = v.split(",")
            else:
                st[k] = int(v)
        steps[st["id"]] = st

    # cycle check: repeatedly peel steps whose deps are all peeled
    peeled = set()
    changed = True
    while changed:
        changed = False
        for s in steps.values():
            if s["id"] not in peeled and all(d in peeled for d in s["deps"]):
                peeled.add(s["id"])
                changed = True
    if len(peeled) != len(steps):
        return {"error": "CYCLE"}

    retry = config.get("retry", {})
    A = retry.get("max_attempts", 1)

    def backoff(k):
        return min(retry.get("base", 1) * 2 ** (k - 1), retry.get("cap", 1))

    queues = config.get("queues", {})

    def pool_of(s):
        return s["kind"] if s["kind"] in queues else "*"

    cap = dict(queues)
    cap["*"] = config["workers"]
    ends = []
    now = 0
    # states: pending, running (until, ok, holds), backoff (until), done, failed
    if "restart_at" in config:
        R = now = config["restart_at"]
        recs = [ln.split() for ln in history]
        for i, tok in enumerate(recs):
            t, ev, sid, k = int(tok[0][1:]), tok[1], tok[2], int(tok[3])
            if sid not in steps:
                return {"error": "NONDETERMINISM", "line": i}
            s = steps[sid]
            if ev == "STARTED":
                for d in s["deps"]:
                    if steps[d]["state"] != "done":
                        return {"error": "NONDETERMINISM", "line": i}
                s["state"], s["att"], s["seen"], s["start"] = "running", k, t, t
                if s["first"] is None:
                    s["first"] = t
            elif ev == "HEARTBEAT":
                s["seen"] = t
            elif ev == "COMPLETED":
                s["state"], s["end"] = "done", t
                ends.append(t)
            else:
                ends.append(t)
                if k < A:
                    s["state"], s["until"] = "backoff", max(R, t + backoff(k))
                else:
                    s["state"] = "failed"
        for s in steps.values():
            if s["state"] == "running":
                if s["seen"] + config["lease"] > R:
                    s["until"], s["holds"] = max(s["start"] + s["dur"], R), True
                    s["ok"] = s["att"] > s["fail"]
                else:
                    s["until"], s["holds"], s["ok"] = R, False, False

    while True:
        # attempts ending now
        for s in steps.values():
            if s["state"] == "running" and s["until"] == now:
                ends.append(now)
                if s["ok"]:
                    s["state"], s["end"] = "done", now
                elif s["att"] < A:
                    s["state"], s["until"] = "backoff", now + backoff(s["att"])
                else:
                    s["state"] = "failed"
        busy = {p: 0 for p in cap}
        for s in steps.values():
            if s["state"] == "running" and s["holds"]:
                busy[pool_of(s)] += 1
        cands = []
        for s in steps.values():
            if s["state"] == "pending" and all(steps[d]["state"] == "done" for d in s["deps"]):
                cands.append(s)
            elif s["state"] == "backoff" and s["until"] <= now:
                cands.append(s)
        cands.sort(key=lambda s: s["id"])
        for s in cands:
            p = pool_of(s)
            if busy[p] < cap[p]:
                busy[p] += 1
                s["att"] += 1
                s["state"], s["until"], s["holds"] = "running", now + s["dur"], True
                s["ok"] = s["att"] > s["fail"]
                if s["first"] is None:
                    s["first"] = now
        nxt = [s["until"] for s in steps.values() if s["state"] in ("running", "backoff")]
        if not nxt:
            break
        now = min(x for x in nxt if x > now) if any(x > now for x in nxt) else now + 1

    failed = sorted(s["id"] for s in steps.values() if s["state"] == "failed")
    out = {"status": "FAILED" if failed else "COMPLETED", "makespan": max(ends, default=0),
           "steps": {s["id"]: [s["first"], s["end"]] for s in steps.values() if s["state"] == "done"}}
    if failed:
        out["failed"] = failed
        out["cancelled"] = sorted(s["id"] for s in steps.values() if s["state"] == "pending")
    return out
