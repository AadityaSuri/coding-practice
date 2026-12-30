"""Brute force written from the statement: linear ring walks, recompute every tracked owner."""


def h(s, size):
    x = 0
    for c in s:
        x = (x * 31 + ord(c)) % 4294967296
    x = (x * 2654435761) % 4294967296
    x = x ^ (x >> 15)
    return x % size


OK_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-")


def route(ring_size, replicas, commands):
    members = {}
    ring = []
    tracked = []
    tracked_set = set()
    out = []

    def rebuild():
        vs = []
        for name, w in members.items():
            for i in range(w):
                vs.append((h(name + "#" + str(i), ring_size), name, i))
        vs.sort()
        return vs

    def walk(key):
        p = h(key, ring_size)
        for i in range(len(ring)):
            if ring[i][0] >= p:
                return i
        return 0

    def owner(key):
        return ring[walk(key)][1] if ring else "NONE"

    for line in commands:
        toks = line.split()
        if len(toks) == 0 or toks[0][0] == "#":
            continue
        bad = False
        for t in toks[1:]:
            if t == "" or any(c not in OK_CHARS for c in t):
                bad = True
        if bad:
            continue
        c = toks[0]
        if c == "JOIN" and len(toks) == 3:
            w = toks[2]
            if not (w.isascii() and w.isdigit()) or not (1 <= int(w) <= 200):
                continue
            if toks[1] in members:
                out.append(-1)
                continue
            before = [owner(k) for k in tracked]
            members[toks[1]] = int(w)
            ring = rebuild()
            out.append(sum(1 for k, b in zip(tracked, before) if owner(k) != b))
        elif c == "LEAVE" and len(toks) == 2:
            if toks[1] not in members:
                out.append(-1)
                continue
            before = [owner(k) for k in tracked]
            del members[toks[1]]
            ring = rebuild()
            out.append(sum(1 for k, b in zip(tracked, before) if owner(k) != b))
        elif c == "TRACK" and len(toks) == 2:
            if toks[1] not in tracked_set:
                tracked_set.add(toks[1])
                tracked.append(toks[1])
            out.append(len(tracked))
        elif c == "OWNER" and len(toks) == 2:
            out.append(owner(toks[1]))
        elif c == "REPLICAS" and len(toks) == 2:
            res = []
            if ring:
                i = walk(toks[1])
                for _ in range(len(ring)):
                    if len(res) == replicas:
                        break
                    if ring[i][1] not in res:
                        res.append(ring[i][1])
                    i = (i + 1) % len(ring)
            out.append(res)
    return out
