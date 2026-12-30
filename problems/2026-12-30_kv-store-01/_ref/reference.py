from bisect import bisect_right


def recover(log: list[str], queries: list[str]) -> dict:
    recs = [line.split(" ") for line in log]

    # Latest complete checkpoint: its snapshot and the LSN of its CKPT_BEGIN.
    start, snap = 0, {}
    building, building_at = None, 0
    for p in recs:
        kind = p[1]
        if kind == "CKPT_BEGIN":
            building, building_at = {}, int(p[0])
        elif kind == "SNAP":
            building[p[2]] = p[3]
        elif kind == "CKPT_END":
            start, snap = building_at, building

    state = dict(snap)
    # Per-key version history: parallel lists of commit LSNs and values (None = absent).
    v_lsn = {k: [start] for k in state}
    v_val = {k: [v] for k, v in state.items()}
    size_lsn, size_val = [start], [len(state)]

    pending = {}  # txn -> {key: value or None}, only txns whose BEGIN is in the log
    for p in recs:
        kind = p[1]
        if kind == "BEGIN":
            pending[p[2]] = {}
        elif kind == "PUT":
            if p[2] in pending:
                pending[p[2]][p[3]] = p[4]
        elif kind == "DEL":
            if p[2] in pending:
                pending[p[2]][p[3]] = None
        elif kind == "ABORT":
            pending.pop(p[2], None)
        elif kind == "COMMIT":
            writes = pending.pop(p[2], None)
            lsn = int(p[0])
            if writes is None or lsn < start:
                continue  # already reflected in the snapshot
            for key, val in writes.items():
                if val is None:
                    state.pop(key, None)
                else:
                    state[key] = val
                v_lsn.setdefault(key, []).append(lsn)
                v_val.setdefault(key, []).append(val)
            size_lsn.append(lsn)
            size_val.append(len(state))

    answers = []
    for q in queries:
        p = q.split(" ")
        n = int(p[-1])
        if p[0] == "SIZE":
            answers.append(size_val[bisect_right(size_lsn, n) - 1])
        else:
            lsns = v_lsn.get(p[1])
            i = bisect_right(lsns, n) - 1 if lsns else -1
            answers.append(v_val[p[1]][i] if i >= 0 else None)
    return {"state": state, "answers": answers}
