import re

ID = re.compile(r"[A-Za-z0-9_]+")
EVENT = re.compile(r"[A-Za-z0-9_-]+")
DIGITS = re.compile(r"[0-9]+")

SUB_NAMES = ["basic", "pro", "team", "plus", "sub_a", "sub_b", "sub_c", "storage", "addon", "seats",
             "support", "enterprise", "mini", "max"]
PRODUCTS = ["api", "storage_gb", "egress_gb", "sms", "seats_extra", "gpu_hours", "builds"]
USERS = ["alice", "bob", "carol", "dan", "erin", "frank", "grace", "heidi", "ivan", "judy", "u_1", "u_2"]


# ----------------------------------------------------------------- validation
def _strip_fields(line):
    return [f.strip() for f in line.split(",")]


def _clean(line, level):
    """Fields of a well-formed record; whitespace only allowed from level 4."""
    fields = _strip_fields(line)
    if level < 4 and fields != line.split(","):
        return None
    if any(re.search(r"\s", f) for f in fields):
        return None
    return fields


def valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 4 and all(isinstance(x, list) for x in inp)):
        return False
    subs, changes, products, usages = inp
    if not all(isinstance(x, str) for lst in inp for x in lst):
        return False
    if level < 2 and changes:
        return False
    if level < 3 and (products or usages):
        return False
    if max(len(subs), len(changes), len(usages)) > 50000 or len(products) > 1000:
        return False

    held = {}
    for line in subs:
        f = _clean(line, level)
        if f is None or len(f) != 3 or not ID.fullmatch(f[0]) or not ID.fullmatch(f[1]) or not DIGITS.fullmatch(f[2]):
            return False
        if int(f[2]) > 1_000_000 or f[1] in held.setdefault(f[0], set()):
            return False
        held[f[0]].add(f[1])

    per_user = {}
    for line in changes:
        f = _clean(line, level)
        if f is None or len(f) != 5 or not all(ID.fullmatch(x) for x in f[:3]):
            return False
        if not DIGITS.fullmatch(f[3]) or not DIGITS.fullmatch(f[4]):
            return False
        if int(f[3]) > 1_000_000 or not 0 <= int(f[4]) <= 30 or f[0] not in held:
            return False
        per_user.setdefault(f[0], []).append((int(f[4]), f[1], f[2]))
    for user, evs in per_user.items():
        days = [d for d, _, _ in evs]
        if len(set(days)) != len(days):
            return False
        cur = set(held[user])
        for _d, old, new in sorted(evs):
            if old not in cur or (new != old and new in cur):
                return False
            cur.discard(old)
            cur.add(new)

    tiers = {}
    for line in products:
        f = _clean(line, level)
        if f is None or len(f) != 3 or not ID.fullmatch(f[0]) or not DIGITS.fullmatch(f[2]) or int(f[2]) > 10_000:
            return False
        if f[1] != "inf" and (not DIGITS.fullmatch(f[1]) or int(f[1]) < 1):
            return False
        tiers.setdefault(f[0], []).append(f[1])
    for caps in tiers.values():
        if caps.count("inf") != 1 or len(set(caps)) != len(caps):
            return False
        if len({int(c) for c in caps if c != "inf"}) != len(caps) - 1:
            return False

    for line in usages:
        if level < 4:
            f = _clean(line, level)
            if f is None or len(f) != 3 or not ID.fullmatch(f[0]) or f[1] not in tiers:
                return False
            if not DIGITS.fullmatch(f[2]) or int(f[2]) > 1_000_000:
                return False
        else:
            f = _strip_fields(line)
            if len(f) in (3, 4) and f[0] and f[1] and f[1] in tiers and DIGITS.fullmatch(f[2]):
                if int(f[2]) > 1_000_000 or not ID.fullmatch(f[0]):
                    return False
                if len(f) == 4 and f[3] and not EVENT.fullmatch(f[3]):
                    return False
    return True


# ----------------------------------------------------------------- examples
def visible(level):
    if level == 1:
        return [
            [["alice,basic,1000", "alice,storage,250", "bob,pro,4999"], [], [], []],
            [["carol,team,0"], [], [], []],
        ]
    if level == 2:
        return [
            [["alice,basic,3000"], ["alice,basic,pro,6000,10"], [], []],
            [["dan,basic,1000", "dan,addon,500"],
             ["dan,pro,basic,1000,25", "dan,basic,pro,2000,7", "dan,addon,addon,700,30"], [], []],
            [["erin,mini,3"], ["erin,mini,mini,3,5"], [], []],
        ]
    if level == 3:
        return [
            [["alice,basic,1000"], [], ["api,inf,1", "api,1000,3", "api,5000,2", "storage,inf,10"],
             ["alice,api,700", "alice,api,700", "bob,storage,3", "alice,storage,0"]],
            [[], [], ["api,inf,1", "api,1000,3", "api,5000,2"],
             ["carl,api,1000", "dee,api,1001", "eve,api,6000"]],
        ]
    return [
        [[" alice , basic , 1000 "], [], ["api, inf, 1"],
         ["alice,api,10,evt_1", "alice,api,10,evt_1", "alice,api,-5", "alice,api,5,evt_2",
          "bob,api,abc", "alice, api ,3", "alice,storage,9", "alice,api,4,evt_2,extra", "alice,api,2,"]],
        [[], [], ["api,inf,1"], ["carl,api,x,evt_9", "carl,api,7,evt_9", "dee,api,7,evt_9"]],
    ]


# ----------------------------------------------------------------- generators
def _price(rng, hi=100_000):
    r = rng.random()
    if r < 0.1:
        return 0
    if r < 0.3:
        return rng.choice([999, 1000, 1500, 2999, 4999, 9999, 1, 3, 7, 15, 45])
    return rng.randint(1, hi)


def _subs_and_changes(rng, level, n_users, max_subs, max_changes, user_pool=None):
    users = user_pool or [f"u{i}" for i in range(n_users)]
    users = users[:n_users]
    subs, changes = [], []
    for u in users:
        names = rng.sample(SUB_NAMES, rng.randint(1, max_subs))
        held = {}
        for s in names:
            held[s] = True
            subs.append(f"{u},{s},{_price(rng)}")
        if level >= 2 and max_changes:
            k = rng.randint(0, max_changes)
            days = set(rng.sample(range(31), k))
            if k and rng.random() < 0.3:
                days.add(rng.choice([0, 30]))  # boundary days
            days = sorted(days)
            cur = list(held)
            for d in days:
                old = rng.choice(cur)
                if rng.random() < 0.3:
                    new = old
                else:
                    options = [s for s in SUB_NAMES if s not in cur]
                    new = rng.choice(options) if options else old
                cur.remove(old)
                cur.append(new)
                changes.append(f"{u},{old},{new},{_price(rng)},{d}")
    rng.shuffle(subs)
    rng.shuffle(changes)
    return subs, changes


def _products(rng, n_products, max_tiers, cap_scale):
    lines, ids = [], rng.sample(PRODUCTS, n_products)
    for pid in ids:
        k = rng.randint(1, max_tiers)
        caps = sorted(rng.sample(range(1, cap_scale + 1), k - 1))
        prices = [rng.randint(0, 50) for _ in range(k)]
        if rng.random() < 0.5:
            prices.sort(reverse=True)
        for cap, price in zip(caps + ["inf"], prices):
            lines.append(f"{pid},{cap},{price}")
    rng.shuffle(lines)
    return lines, ids


def _caps_of(products):
    caps = {}
    for line in products:
        pid, cap, _ = _strip_fields(line)
        if cap != "inf":
            caps.setdefault(pid, []).append(int(cap))
    return caps


def _units(rng, caps, max_units):
    r = rng.random()
    if caps and r < 0.35:
        c = rng.choice(caps)
        return max(0, min(max_units, c + rng.choice([-1, 0, 1])))
    if r < 0.45:
        return 0
    return rng.randint(0, max_units)


def _usages(rng, users, products, product_ids, n, max_units):
    caps = _caps_of(products)
    out = []
    for _ in range(n):
        pid = rng.choice(product_ids)
        out.append(f"{rng.choice(users)},{pid},{_units(rng, caps.get(pid, []), max_units)}")
    return out


def _pad(rng, field):
    if rng.random() < 0.5:
        return field
    ws = [" ", "  ", "\t", " \t "]
    return rng.choice(["", rng.choice(ws)]) + field + rng.choice(["", rng.choice(ws)])


def _messy_line(rng, line):
    return ",".join(_pad(rng, f) for f in line.split(","))


def _messy_usages(rng, users, products, product_ids, n, max_units):
    """Clean usages + event ids + duplicates + malformed records, all padded."""
    base = _usages(rng, users, products, product_ids, n, max_units)
    out, ids = [], []
    for line in base:
        r = rng.random()
        if r < 0.45:
            eid = f"evt_{rng.randint(0, max(3, n // 2))}"
            if eid not in ids and rng.random() < 0.3:
                # a malformed record carrying this id arrives first; it must not consume the id
                out.append(_malformed(rng, users, product_ids, [eid]).replace(",evt_x,", f",{eid},"))
            ids.append(eid)
            line = f"{line},{eid}"
        elif r < 0.5:
            line = line + ","
        elif r < 0.6 and ids:
            line = f"{line},{rng.choice(ids)}"
        out.append(line)
        if rng.random() < 0.3:
            out.append(_malformed(rng, users, product_ids, ids))
    out = [_messy_line(rng, l) for l in out]
    return out


def _malformed(rng, users, product_ids, ids):
    u, p = rng.choice(users), rng.choice(product_ids)
    eid = f",{rng.choice(ids)}" if ids and rng.random() < 0.5 else ""
    return rng.choice([
        f"{u},{p},-{rng.randint(1, 9)}{eid}",
        f"{u},{p},{rng.randint(1, 9)}.5{eid}",
        f"{u},{p},1e3{eid}",
        f"{u},{p},{eid}" if eid else f"{u},{p},",
        f"{u},{p},abc{eid}",
        f"{u},unknown_product,{rng.randint(0, 9)}{eid}",
        f",{p},{rng.randint(0, 9)}{eid}",
        f"{u},,{rng.randint(0, 9)}{eid}",
        f"{u},{p}",
        f"{u},{p},{rng.randint(0, 9)},evt_x,extra",
        f"{u}",
        "",
    ])


def _build(rng, level, n_users, max_subs, max_changes, n_products, max_tiers, cap_scale,
           n_usage, max_units, usage_only_users=0, names=None):
    subs, changes = _subs_and_changes(rng, level, n_users, max_subs, max_changes, names)
    products, usages = [], []
    if level >= 3:
        sub_users = sorted({_strip_fields(s)[0] for s in subs})
        users = sub_users + [f"x{i}" for i in range(usage_only_users)]
        products, pids = _products(rng, n_products, max_tiers, cap_scale)
        if level >= 4:
            usages = _messy_usages(rng, users, products, pids, n_usage, max_units)
        else:
            usages = _usages(rng, users, products, pids, n_usage, max_units)
    if level >= 4:
        subs = [_messy_line(rng, l) for l in subs]
        changes = [_messy_line(rng, l) for l in changes]
        products = [_messy_line(rng, l) for l in products]
    return [subs, changes, products, usages]


def edge(level):
    if level == 1:
        return [
            [["solo,basic,0"], [], [], []],
            [["a,x,1000000", "a,y,1000000", "b,x,1"], [], [], []],
            [["a,sub_1,7"], [], [], []],
            [[f"u{i},p,{i}" for i in range(50)], [], [], []],
        ]
    if level == 2:
        return [
            [["a,basic,1000"], ["a,basic,pro,2000,0"], [], []],                      # day 0
            [["a,basic,1000"], ["a,basic,pro,2000,30"], [], []],                     # day 30
            [["a,x,1"], ["a,x,x,1,1", "a,x,x,1,2", "a,x,x,1,29"], [], []],           # tiny prices, many splits
            [["a,basic,999"], ["a,pro,basic,999,20", "a,basic,pro,1999,10"], [], []],  # go and come back
            [["a,s1,100", "a,s2,200"], ["a,s1,s3,300,15", "a,s2,s1,400,16"], [], []],  # reuse an ended id
            [["a,s,3", "b,s,5"], ["b,s,s,5,15", "a,s,s,3,15"], [], []],              # same id, different users
        ]
    if level == 3:
        return [
            [[], [], ["p,inf,5"], ["u,p,0"]],                                        # zero usage, usage-only user
            [[], [], ["p,1,10", "p,inf,1"], ["u,p,1", "v,p,2"]],                     # tier boundary at 1
            [["u,s,100"], [], ["p,10,3", "p,inf,2", "q,inf,0"], ["u,p,5", "u,p,5", "u,p,1", "u,q,1000000"]],
            [[], [], ["p,1000000,10000", "p,inf,0"], ["u,p,1000000"]],              # big numbers
            [["a,s,10"], ["a,s,t,20,10"], ["p,inf,1"], ["b,p,3"]],                   # mixed with changes
        ]
    return [
        [[" a , s ,10"], ["a ,s, t ,20, 10"], [" p , inf , 1 "], [" a , p , 007 "]],  # whitespace everywhere, leading zeros
        [[], [], ["p,inf,1"], ["u,p,1,e1", "u,p,1,e1", "u,p,1,e1"]],              # triple duplicate
        [[], [], ["p,inf,1"], ["u,p,1,", "u,p,1,", "u,p,1,\t"]],                   # empty event id never dedups
        [[], [], ["p,inf,1"], ["bad,p,-1,e1", "bad,p,1.0,e1", "ok,p,1,e1", "late,p,9,e1"]],
        [[], [], ["p,inf,1"], ["", ",,", "u,p", "u,p,1,2,3", " ,p,1", "u, ,1", "u,q,1"]],  # nothing counted
        [["a,s,10"], [], ["p,inf,1"], ["a,p,1,e1", "b,p,5,e1"]],                  # dup across users
    ]


def small(rng, level):
    names = rng.sample(USERS, rng.randint(1, 4))
    return _build(rng, level, n_users=len(names), max_subs=3, max_changes=4, n_products=rng.randint(1, 3),
                  max_tiers=4, cap_scale=40, n_usage=rng.randint(0, 10), max_units=120,
                  usage_only_users=rng.randint(0, 2), names=names)


def medium(rng, level):
    return _build(rng, level, n_users=rng.randint(50, 300), max_subs=4, max_changes=8,
                  n_products=rng.randint(2, 5), max_tiers=5, cap_scale=5000, n_usage=rng.randint(200, 2000),
                  max_units=20000, usage_only_users=30)


def large(rng, level):
    return _build(rng, level, n_users=6000, max_subs=4, max_changes=6, n_products=len(PRODUCTS),
                  max_tiers=6, cap_scale=200_000, n_usage=20000 if level < 4 else 14000, max_units=1_000_000,
                  usage_only_users=1000)


def scaled(rng, level, n):
    """An input with roughly n records in total, for the complexity profiler."""
    users = max(1, n // 6)
    return _build(rng, level, n_users=users, max_subs=3, max_changes=4, n_products=min(len(PRODUCTS), 5),
                  max_tiers=5, cap_scale=50_000, n_usage=max(1, n // 2), max_units=20_000,
                  usage_only_users=max(1, users // 10))
