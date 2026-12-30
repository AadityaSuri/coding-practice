"""Naive replay: the log is a Python list with one slot per entry (slot 0 = the snapshot
entry), every check walks entries one by one, every lookup scans the list."""


def replay(trace):
    st = {"term": 0, "leader": False, "peers": {}, "si": 0, "commit": 0}
    log = [0]                                   # log[i - si] = term of entry i

    def last():
        return st["si"] + len(log) - 1

    def term_at(i):
        return log[i - st["si"]]

    def see(term):
        if term > st["term"]:
            st["term"], st["leader"], st["peers"] = term, False, {}

    replies = []
    for line in trace:
        tok = line.split()
        op = tok[0]
        cur = st["term"]
        if op == "APPEND":
            term, p, pt, lc = map(int, tok[1:5])
            flat = []
            if tok[5] != "-":
                for r in tok[5].split(","):
                    t, c = map(int, r.split("x"))
                    flat.extend([t] * c)
            if term < cur:
                replies.append(f"REJECT {cur} 0 0")
                continue
            see(term)
            cur = st["term"]
            if p > last():
                replies.append(f"REJECT {cur} 0 {last() + 1}")
                continue
            if p >= st["si"] and term_at(p) != pt:
                ct = term_at(p)
                ci = next(i for i in range(st["si"], last() + 1) if term_at(i) == ct)
                replies.append(f"REJECT {cur} {ct} {ci}")
                continue
            conflict = None
            for k, t in enumerate(flat):
                i = p + 1 + k
                if i > last():
                    break
                if i < st["si"]:
                    continue
                if term_at(i) != t:
                    conflict = i
                    break
            if conflict is not None and conflict <= st["commit"]:
                replies.append(f"FATAL {conflict}")
                continue
            if conflict is not None:
                del log[conflict - st["si"]:]
            for k, t in enumerate(flat):
                i = p + 1 + k
                if i == last() + 1:
                    log.append(t)
            last_new = p + len(flat)
            if lc > st["commit"]:
                st["commit"] = max(st["commit"], min(lc, last_new))
            replies.append(f"OK {cur} {last_new}")
        elif op == "RESTART":
            st["leader"], st["peers"], st["commit"] = False, {}, st["si"]
            replies.append(f"RESTARTED {cur} {last()}")
        elif op == "LEAD":
            st["term"], st["leader"] = int(tok[1]), True
            st["peers"] = {n: {"next": last() + 1, "match": 0} for n in tok[2].split(",")}
            replies.append(f"LEADER {st['term']} {last()}")
        elif op == "PROPOSE":
            if not st["leader"]:
                replies.append("NOT_LEADER")
                continue
            for _ in range(int(tok[1])):
                log.append(cur)
            replies.append(f"INDEX {last()}")
        elif op == "ACK":
            peer, t = tok[1], int(tok[2])
            if not st["leader"]:
                replies.append("NOT_LEADER")
                continue
            if t > cur:
                see(t)
                replies.append(f"STEPDOWN {t}")
                continue
            if t < cur:
                replies.append("STALE")
                continue
            pr = st["peers"][peer]
            if tok[3] == "OK":
                m = int(tok[4])
                if m > last():
                    replies.append("STALE")
                    continue
                pr["match"] = max(pr["match"], m)
                pr["next"] = max(pr["next"], m + 1)
                size = len(st["peers"]) + 1
                best = st["commit"]
                for n in range(st["commit"] + 1, last() + 1):
                    votes = 1 + sum(1 for q in st["peers"].values() if q["match"] >= n)
                    if votes * 2 > size and term_at(n) == cur:
                        best = n
                st["commit"] = best
                replies.append(f"COMMIT {best}")
            else:
                ct, ci = int(tok[4]), int(tok[5])
                nxt = ci
                if ct != 0:
                    for j in range(last(), st["si"] - 1, -1):
                        if term_at(j) == ct:
                            nxt = j + 1
                            break
                nxt = max(nxt, pr["match"] + 1)
                nxt = min(nxt, last() + 1)
                if nxt - 1 < st["si"]:
                    pr["next"] = st["si"] + 1
                    replies.append(f"SNAPSHOT {peer} {st['si']} {log[0]}")
                else:
                    pr["next"] = nxt
                    replies.append(f"RETRY {peer} {nxt - 1} {term_at(nxt - 1)}")
        elif op == "COMPACT":
            x = int(tok[1])
            if x <= st["si"] or x > st["commit"]:
                replies.append("NOOP")
                continue
            log = log[x - st["si"]:]
            st["si"] = x
            replies.append(f"COMPACTED {x} {log[0]}")
        elif op == "INSTALL":
            term, si, sterm = map(int, tok[1:4])
            if term < cur:
                replies.append(f"REJECT {cur} 0 0")
                continue
            see(term)
            cur = st["term"]
            if si <= st["commit"]:
                replies.append(f"OK {cur} {st['commit']}")
                continue
            if si <= last() and term_at(si) == sterm:
                log = log[si - st["si"]:]
            else:
                log = [sterm]
            st["si"], st["commit"] = si, si
            replies.append(f"OK {cur} {si}")

    runs = []
    for k in range(1, len(log)):
        i = st["si"] + k
        if runs and runs[-1][2] == log[k]:
            runs[-1][1] = i
        else:
            runs.append([i, i, log[k]])
    return {"replies": replies, "term": st["term"], "commit": st["commit"], "log": runs}
