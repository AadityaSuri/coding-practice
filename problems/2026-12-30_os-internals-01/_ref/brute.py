HEXCH = set("0123456789abcdefABCDEF")


def simulate_cache(config, trace):
    sets, line, ways, policy = 0, 0, 1, None
    for tok in config.split():
        k, v = tok.split("=")
        if k == "sets":
            sets = int(v)
        elif k == "line":
            line = int(v)
        elif k == "ways":
            ways = int(v)
        elif k == "write":
            policy = v
    cache = [[] for _ in range(sets)]        # each set: list of [tag, dirty], LRU first
    hits = misses = evictions = skipped = reads = writes = 0

    for raw in trace:
        words = raw.split()
        if len(words) == 0 or words[0][0] == "#":
            continue
        ok = len(words) == 3 and words[0] in ("R", "W")
        if ok:
            a, s = words[1], words[2]
            ok = (a[:2] == "0x" and 1 <= len(a) - 2 <= 12 and all(c in HEXCH for c in a[2:])
                  and len(s) > 0 and all("0" <= c <= "9" for c in s) and 1 <= int(s) <= 16)
        if not ok:
            skipped += 1
            continue
        write = words[0] == "W"
        addr, size = int(words[1][2:], 16), int(words[2])
        b = addr // line
        blocks = [b]
        if (addr + size - 1) // line != b:
            blocks.append(b + 1)
        for blk in blocks:
            s = cache[blk % sets]
            tag = blk // sets
            found = -1
            for i in range(len(s)):
                if s[i][0] == tag:
                    found = i
                    break
            if found >= 0:
                hits += 1
                entry = s.pop(found)
                if write and policy == "back":
                    entry[1] = True
                if write and policy == "through":
                    writes += 1
                s.append(entry)
                continue
            misses += 1
            if write and policy == "through":
                writes += 1
                continue
            if len(s) == ways:
                old = s.pop(0)
                evictions += 1
                if old[1]:
                    writes += 1
            s.append([tag, write and policy == "back"])
            reads += 1

    res = {"hits": hits, "misses": misses, "evictions": evictions, "skipped": skipped}
    if policy:
        for s in cache:
            for tag, dirty in s:
                if dirty:
                    writes += 1
        res["mem_reads"] = reads
        res["mem_writes"] = writes
    return res
