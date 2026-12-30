"""Reference: durable agent-workflow orchestrator (all levels)."""
import heapq


def _parse(workflow):
    steps = {}
    for line in workflow:
        tok = line.split()
        if not tok or tok[0].startswith("#"):
            continue
        sid, kind = tok[1], tok[2]
        dur, deps, fail = 0, [], 0
        for field in tok[3:]:
            key, val = field.split("=", 1)
            if key == "after":
                deps = val.split(",")
            elif key == "dur":
                dur = int(val)
            elif key == "fail":
                fail = int(val)
        steps[sid] = (kind, dur, deps, fail)
    return steps


def _has_cycle(steps, children):
    deg = {s: len(v[2]) for s, v in steps.items()}
    stack = [s for s, d in deg.items() if d == 0]
    seen = 0
    while stack:
        s = stack.pop()
        seen += 1
        for c in children[s]:
            deg[c] -= 1
            if deg[c] == 0:
                stack.append(c)
    return seen < len(steps)


def orchestrate(config, workflow, history):
    steps = _parse(workflow)
    children = {s: [] for s in steps}
    for s, (_, _, deps, _) in steps.items():
        for p in deps:
            children[p].append(s)
    if _has_cycle(steps, children):
        return {"error": "CYCLE"}

    retry = config.get("retry", {})
    max_att = retry.get("max_attempts", 1)
    base, cap = retry.get("base", 1), retry.get("cap", 1)
    queues = config.get("queues", {})
    free = {"": config["workers"]}
    free.update(queues)
    ready = {p: [] for p in free}

    def pool(s):
        k = steps[s][0]
        return k if k in queues else ""

    def backoff(k):
        return min(base * 2 ** (k - 1), cap)

    indeg = {s: len(v[2]) for s, v in steps.items()}
    attempts = {s: 0 for s in steps}
    first_start, done, failed = {}, {}, []
    events = []          # (time, phase 0=end 1=retry, step, attempt, ok, holds_worker)
    makespan = 0

    def complete(s, t):
        done[s] = t
        for c in children[s]:
            indeg[c] -= 1

    t0 = 0
    if "restart_at" in config:
        t0 = R = config["restart_at"]
        lease = config["lease"]
        inflight, retry_at = {}, {}
        for i, line in enumerate(history):
            tok = line.split()
            t, ev, s, k = int(tok[0][1:]), tok[1], tok[2], int(tok[3])
            if s not in steps:
                return {"error": "NONDETERMINISM", "line": i}
            if ev == "STARTED":
                if any(p not in done for p in steps[s][2]):
                    return {"error": "NONDETERMINISM", "line": i}
                attempts[s] = k
                first_start.setdefault(s, t)
                inflight[s] = [t, t]
                retry_at.pop(s, None)
            elif ev == "HEARTBEAT":
                inflight[s][1] = t
            else:
                del inflight[s]
                makespan = max(makespan, t)
                if ev == "COMPLETED":
                    complete(s, t)
                elif k < max_att:
                    retry_at[s] = t + backoff(k)
                else:
                    failed.append(s)
        for s, rt in retry_at.items():
            heapq.heappush(events, (max(R, rt), 1, s, 0, False, False))
        for s, (start, last) in inflight.items():
            k = attempts[s]
            if last + lease > R:
                free[pool(s)] -= 1
                ok = k > steps[s][3]
                heapq.heappush(events, (max(start + steps[s][1], R), 0, s, k, ok, True))
            else:
                heapq.heappush(events, (R, 0, s, k, False, False))

    for s in steps:
        if indeg[s] == 0 and attempts[s] == 0 and s not in done:
            heapq.heappush(ready[pool(s)], s)

    t = t0
    while True:
        while events and events[0][0] == t:
            _, phase, s, k, ok, holds = heapq.heappop(events)
            if phase == 1:
                heapq.heappush(ready[pool(s)], s)
                continue
            makespan = max(makespan, t)
            if holds:
                free[pool(s)] += 1
            if ok:
                complete(s, t)
                for c in children[s]:
                    if indeg[c] == 0:
                        heapq.heappush(ready[pool(c)], c)
            elif k < max_att:
                heapq.heappush(events, (t + backoff(k), 1, s, 0, False, False))
            else:
                failed.append(s)
        for p, heap in ready.items():
            while free[p] and heap:
                s = heapq.heappop(heap)
                free[p] -= 1
                attempts[s] += 1
                k = attempts[s]
                first_start.setdefault(s, t)
                heapq.heappush(events, (t + steps[s][1], 0, s, k, k > steps[s][3], True))
        if not events:
            break
        t = events[0][0]

    out = {"status": "FAILED" if failed else "COMPLETED", "makespan": makespan,
           "steps": {s: [first_start[s], e] for s, e in done.items()}}
    if failed:
        out["failed"] = sorted(failed)
        gone = set(failed)
        out["cancelled"] = sorted(s for s in steps if s not in done and s not in gone)
    return out
