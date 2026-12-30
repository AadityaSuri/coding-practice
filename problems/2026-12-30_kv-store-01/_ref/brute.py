def _replay(log, upto):
    """Recover from scratch, applying only transactions whose COMMIT LSN <= upto."""
    snapshot, ckpt_lsn = {}, 0
    current, current_lsn = None, 0
    for line in log:
        parts = line.split()
        if parts[1] == "CKPT_BEGIN":
            current, current_lsn = {}, int(parts[0])
        elif parts[1] == "SNAP":
            current[parts[2]] = parts[3]
        elif parts[1] == "CKPT_END":
            snapshot, ckpt_lsn = current, current_lsn

    state = dict(snapshot)
    begun = set()
    ops = {}
    for line in log:
        parts = line.split()
        lsn, kind = int(parts[0]), parts[1]
        if kind == "BEGIN":
            begun.add(parts[2])
            ops[parts[2]] = []
        elif kind in ("PUT", "DEL"):
            if parts[2] in begun:
                ops[parts[2]].append(parts[1:])
        elif kind == "COMMIT":
            t = parts[2]
            if t in begun and ckpt_lsn < lsn <= upto:
                for op in ops[t]:
                    if op[0] == "PUT":
                        state[op[2]] = op[3]
                    elif op[2] in state:
                        del state[op[2]]
    return state


def recover(log, queries):
    answers = []
    for q in queries:
        parts = q.split()
        st = _replay(log, int(parts[-1]))
        if parts[0] == "SIZE":
            answers.append(len(st))
        else:
            answers.append(st.get(parts[1]))
    return {"state": _replay(log, float("inf")), "answers": answers}
