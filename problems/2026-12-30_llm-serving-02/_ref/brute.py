"""Naive step-by-step simulation written straight from the statement."""


def _is_int(s):
    return len(s) > 0 and all("0" <= c <= "9" for c in s)


def _read(log):
    reqs, cancels = [], []
    for order, line in enumerate(log):
        tok = line.split()
        if not tok or tok[0][0] == "#":
            continue
        if tok[0] == "ARRIVE":
            if len(tok) < 3 or not _is_int(tok[1]):
                continue
            kv, bad = {}, False
            for t in tok[3:]:
                if t.count("=") != 1:
                    bad = True
                    break
                k, v = t.split("=")
                if k not in ("prompt", "output", "prio") or k in kv or not _is_int(v):
                    bad = True
                    break
                kv[k] = int(v)
            if bad or "prompt" not in kv or "output" not in kv:
                continue
            if kv["prompt"] == 0 or kv["output"] == 0 or kv.get("prio", 5) > 9:
                continue
            reqs.append({"id": tok[2], "arr": int(tok[1]), "order": order, "P": kv["prompt"],
                         "O": kv["output"], "prio": kv.get("prio", 5), "done_prompt": 0,
                         "made": 0, "first": -1, "finish": -1, "state": "new"})
        elif tok[0] == "CANCEL" and len(tok) == 3 and _is_int(tok[1]):
            cancels.append((int(tok[1]), order, tok[2]))
    return reqs, cancels


def schedule(config, log):
    B = config["max_batch"]
    T = config.get("token_budget", 10 ** 18)
    reqs, cancels = _read(log)
    by_id = {r["id"]: r for r in reqs}
    waiting, batch = [], []
    step = 0
    while any(r["state"] in ("new", "waiting", "running") for r in reqs):
        if not waiting and not batch:
            step = max(step, min(r["arr"] for r in reqs if r["state"] == "new"))
        for r in sorted((r for r in reqs if r["arr"] == step), key=lambda r: r["order"]):
            r["state"] = "waiting"
            waiting.append(r)
        for cs, _, cid in sorted(c for c in cancels if c[0] == step):
            r = by_id.get(cid)
            if r is None or r["state"] in ("new", "done", "cancelled"):
                continue
            if r["state"] == "waiting":
                waiting.remove(r)
            else:
                batch.remove(r)
            r["state"] = "cancelled"
        left = T
        slots_used = len(batch)
        for r in batch:
            if r["first"] >= 0:
                left -= 1
                r["made"] += 1
                if r["made"] == r["O"]:
                    r["finish"] = step
                    r["state"] = "done"
        todo = [r for r in batch if r["state"] == "running" and r["first"] < 0]
        while left > 0:
            if not todo:
                if not waiting or slots_used >= B:
                    break
                best = min(waiting, key=lambda r: (r["prio"], r["arr"], r["order"]))
                waiting.remove(best)
                best["state"] = "running"
                batch.append(best)
                slots_used += 1
                todo.append(best)
            r = todo.pop(0)
            chunk = min(r["P"] - r["done_prompt"], left)
            r["done_prompt"] += chunk
            left -= chunk
            if r["done_prompt"] == r["P"]:
                r["first"] = step
                r["made"] = 1
                if r["O"] == 1:
                    r["finish"] = step
                    r["state"] = "done"
        batch = [r for r in batch if r["state"] == "running"]
        step += 1
    return {r["id"]: [r["first"], r["finish"]] for r in reqs}
