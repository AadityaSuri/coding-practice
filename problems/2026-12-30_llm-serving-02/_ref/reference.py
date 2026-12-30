import heapq

DIGITS = set("0123456789")
DEFAULT_PRIO = 5


def _num(s):
    """ASCII decimal integer, or None."""
    if s and all(c in DIGITS for c in s):
        return int(s)
    return None


def _parse_arrive(parts):
    if len(parts) < 3:
        return None
    step = _num(parts[1])
    if step is None:
        return None
    fields = {}
    for tok in parts[3:]:
        kv = tok.split("=")
        if len(kv) != 2 or kv[0] not in ("prompt", "output", "prio") or kv[0] in fields:
            return None
        val = _num(kv[1])
        if val is None:
            return None
        fields[kv[0]] = val
    if fields.get("prompt", 0) < 1 or fields.get("output", 0) < 1:
        return None
    prio = fields.get("prio", DEFAULT_PRIO)
    if prio > 9:
        return None
    return step, parts[2], fields["prompt"], fields["output"], prio


def parse(log):
    arrivals, cancels = [], []          # (step, line index, ...)
    for idx, raw in enumerate(log):
        parts = raw.split()
        if not parts or parts[0].startswith("#"):
            continue
        if parts[0] == "ARRIVE":
            rec = _parse_arrive(parts)
            if rec is not None:
                arrivals.append((rec[0], idx) + rec[1:])
        elif parts[0] == "CANCEL" and len(parts) == 3:
            step = _num(parts[1])
            if step is not None:
                cancels.append((step, idx, parts[2]))
    arrivals.sort()
    cancels.sort()
    return arrivals, cancels


WAITING, RUNNING, DONE, CANCELLED = 1, 2, 3, 4


def schedule(config, log):
    max_batch = config["max_batch"]
    budget_cap = config.get("token_budget", float("inf"))
    arrivals, cancels = parse(log)
    n = len(arrivals)
    rid = [a[2] for a in arrivals]
    arr_step = [a[0] for a in arrivals]
    prompt_left = [a[3] for a in arrivals]
    out_len = [a[4] for a in arrivals]
    prio = [a[5] for a in arrivals]
    emitted = [0] * n
    first = [-1] * n
    finish = [-1] * n
    state = [0] * n
    index_of = {r: i for i, r in enumerate(rid)}

    waiting = []          # heap of (prio, arrival step, line order) -> lazily pruned
    live_waiting = 0
    running = []          # request indices in admission order
    ai = ci = 0
    s = 0
    while True:
        if not running and not live_waiting:
            if ai == n:
                break
            s = max(s, arr_step[ai])
        while ai < n and arr_step[ai] == s:
            heapq.heappush(waiting, (prio[ai], ai))   # ai already orders by (step, line)
            state[ai] = WAITING
            live_waiting += 1
            ai += 1
        while ci < len(cancels) and cancels[ci][0] < s:
            ci += 1                                   # only skipped while idle: nothing to cancel
        while ci < len(cancels) and cancels[ci][0] == s:
            i = index_of.get(cancels[ci][2])
            ci += 1
            if i is None or state[i] in (0, DONE, CANCELLED):
                continue
            if state[i] == WAITING:
                live_waiting -= 1
            else:
                running.remove(i)
            state[i] = CANCELLED

        budget = budget_cap
        occupied = len(running)          # requests finishing this step still use their slot now
        keep = []
        for i in running:                            # decodes first
            if first[i] >= 0:
                budget -= 1
                emitted[i] += 1
                if emitted[i] == out_len[i]:
                    finish[i] = s
                    state[i] = DONE
                    continue
            keep.append(i)
        running = keep

        def prefill(i):
            nonlocal budget
            take = min(prompt_left[i], budget)
            prompt_left[i] -= take
            budget -= take
            if prompt_left[i] == 0:
                first[i] = s
                emitted[i] = 1
                if out_len[i] == 1:
                    finish[i] = s
                    state[i] = DONE
                    return False
            return True

        keep = []
        for i in running:                            # in-progress prefill next
            if first[i] < 0 and budget > 0 and not prefill(i):
                continue
            keep.append(i)
        running = keep
        while live_waiting and occupied < max_batch and budget > 0:
            _, i = heapq.heappop(waiting)
            if state[i] != WAITING:
                continue
            live_waiting -= 1
            occupied += 1
            state[i] = RUNNING
            if prefill(i):
                running.append(i)
        s += 1
    return {rid[i]: [first[i], finish[i]] for i in range(n)}
