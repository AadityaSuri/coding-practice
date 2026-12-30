import re

TOKEN = re.compile(r"[A-Za-z0-9_.:-]+")
DIGITS = re.compile(r"[0-9]+")
MAX_RING = 1 << 32
MAX_CMDS, MAX_LIVE_WEIGHT, MAX_MEMBERSHIP, MAX_TRACKED = 100_000, 20_000, 300, 50_000
PRINTABLE = re.compile(r"[\x20-\x7e\t]*")


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp)
    except Exception:
        return False


def _int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _valid(inp):
    if not (isinstance(inp, list) and len(inp) == 3):
        return False
    size, r, cmds = inp
    if not (_int(size) and 1 <= size <= MAX_RING and _int(r) and 1 <= r <= 5):
        return False
    if not isinstance(cmds, list) or len(cmds) > MAX_CMDS:
        return False
    live, membership, tracked = {}, 0, set()
    for line in cmds:
        if not isinstance(line, str) or len(line) > 200 or not PRINTABLE.fullmatch(line):
            return False
        p = line.split()
        if not p or p[0].startswith("#") or not all(TOKEN.fullmatch(a) for a in p[1:]):
            continue
        cmd, args = p[0], p[1:]
        if cmd == "JOIN" and len(args) == 2 and DIGITS.fullmatch(args[1]) and 1 <= int(args[1]) <= 200:
            membership += 1
            if args[0] not in live:
                live[args[0]] = int(args[1])
        elif cmd == "LEAVE" and len(args) == 1:
            membership += 1
            live.pop(args[0], None)
        elif cmd == "TRACK" and len(args) == 1:
            tracked.add(args[0])
        else:
            continue
        if membership > MAX_MEMBERSHIP or len(tracked) > MAX_TRACKED or sum_live(live) > MAX_LIVE_WEIGHT:
            return False
    return True


def sum_live(live):
    return sum(live.values())


# ----------------------------------------------------------------- examples
EX1 = [1000, 2, [
    "JOIN cache-a 3",
    "TRACK user:42",
    "TRACK img:cat.png",
    "TRACK cart:1",
    "JOIN cache-b 3",
    "OWNER user:42",
    "# cache-c comes up after its warm-up",
    "JOIN cache-c 3",
    "OWNER user:42",
    "REPLICAS img:cat.png",
    "REPLICAS cart:1",
    "JOIN cache-d 0",
    "OWNER",
    "LEAVE cache-c",
    "OWNER user:42",
]]
EX2 = [64, 3, [
    "OWNER job:7",
    "REPLICAS job:7",
    "TRACK job:7",
    "TRACK job:7",
    "LEAVE ghost",
    "JOIN solo 1",
    "JOIN solo 2",
    "REPLICAS job:7",
]]


def visible(level):
    return [EX1, EX2] if level == 1 else []


def edge(level):
    if level == 1:
        return [
            [1000, 2, ["  JOIN   cache-a 3", "\tTRACK user:42\t", "OWNER  user:42", "", "   ",
                       "REPLICAS\tuser:42"]],
            [1000, 2, ["JOIN a 2", "join b 2", "JOIN b 201", "JOIN b -3", "JOIN b two", "JOIN b 2 extra",
                       "OWNER k", "  # JOIN c 5", "REPLICAS k", "JOIN b 002", "REPLICAS k"]],
            [MAX_RING, 1, ["JOIN n1 200", "JOIN n2 1", "TRACK k1", "TRACK k2", "TRACK k1",
                           "OWNER k1", "OWNER k2", "LEAVE n1", "OWNER k1", "LEAVE n2", "OWNER k1",
                           "REPLICAS k1"]],
            [1, 5, ["JOIN a 1", "JOIN b 1", "TRACK q", "OWNER q", "REPLICAS q", "JOIN c 2", "REPLICAS q"]],
            [997, 2, ["TRACK  t%d" % i for i in range(20)] + ["JOIN s1 5", "JOIN s2 5", "JOIN s3 5"]
             + ["OWNER\tt%d" % i for i in range(20)]],
            [500, 3, ["JOIN a$ 3", "JOIN a 3", "OWNER k!", "TRACK k", "LEAVE a b", "LEAVE", "LEAVE a"]],
        ]
    if level == 2:
        return [
            [2, 2, ["JOIN zed 3", "JOIN amy 3", "TRACK k0", "TRACK k1", "TRACK k2",
                    "OWNER k0", "OWNER k1", "OWNER k2", "REPLICAS k0", "REPLICAS k1"]],
            [3, 1, ["TRACK %s" % k for k in "abcdefgh"] + ["JOIN n1 2", "JOIN n2 2", "JOIN n3 2",
                                                         "LEAVE n1", "LEAVE n2", "LEAVE n3"]],
            [1, 3, ["JOIN b 2", "JOIN a 1", "JOIN c 3", "OWNER k", "REPLICAS k", "LEAVE a", "OWNER k"]],
            [10, 2, ["TRACK key%d" % i for i in range(30)] + ["JOIN p 1", "JOIN q 1", "JOIN r 1",
                                                             "LEAVE p", "JOIN p 1", "LEAVE r"]],
            [7, 2, ["JOIN m 4", "JOIN n 4"] + ["OWNER k%d" % i for i in range(14)]
             + ["REPLICAS k%d" % i for i in range(7)]],
            [16, 1, ["TRACK w%d" % i for i in range(40)] + ["JOIN x 6", "JOIN y 6", "LEAVE x", "LEAVE y"]],
        ]
    if level == 3:
        return [
            [1000, 3, ["JOIN cache-a 3", "JOIN cache-b 3", "JOIN cache-c 3"]
             + ["REPLICAS k%d" % i for i in range(20)]],
            [1000, 2, ["JOIN a 4", "LEAVE a", "JOIN a 4", "OWNER k", "LEAVE a", "LEAVE a", "OWNER k"]],
            [500, 5, ["JOIN a 3", "JOIN b 3", "REPLICAS k1", "REPLICAS k2", "JOIN c 1", "REPLICAS k1"]],
            [100, 4, ["JOIN a 5", "JOIN b 5", "JOIN c 5", "JOIN d 5"] + ["REPLICAS r%d" % i for i in range(15)]
             + ["LEAVE b", "LEAVE d"] + ["REPLICAS r%d" % i for i in range(15)]],
            [300, 2, ["TRACK k%d" % i for i in range(25)] + ["JOIN a 3", "JOIN b 3", "LEAVE a", "JOIN a 3",
                                                            "LEAVE b", "JOIN b 3", "LEAVE a", "LEAVE b"]],
            [50, 3, ["JOIN x 2", "LEAVE x", "LEAVE x", "JOIN y 2", "JOIN x 2", "REPLICAS z", "LEAVE y",
                     "REPLICAS z", "JOIN x 1"]],
        ]
    return [
        [MAX_RING, 3, ["JOIN n%d 200" % i for i in range(20)]
         + ["OWNER key%d" % i for i in range(3000)]],
        [MAX_RING, 2, ["TRACK key%d" % i for i in range(500)]
         + ["JOIN n%d 50" % i for i in range(10)] + ["LEAVE n%d" % i for i in range(10)]],
    ]


# ----------------------------------------------------------------- random
NODES = ["cache-a", "cache-b", "cache-c", "cache-d", "edge-1", "edge-2", "z", "a", "b9", "gpu-0"]
KEYS = ["user:%d" % i for i in range(40)] + ["img:%d.png" % i for i in range(20)] + ["sess:%x" % i for i in range(20)]


def _mess(rng, line, p):
    if rng.random() >= p:
        return line
    toks = line.split(" ")
    seps = [rng.choice(["  ", "\t", " \t ", "   "]) for _ in toks[1:]]
    out = toks[0]
    for s, t in zip(seps, toks[1:]):
        out += s + t
    return rng.choice(["", " ", "\t", "  "]) + out + rng.choice(["", " ", "\t"])


JUNK = ["", "   ", "# rebalance window", "OWNER", "JOIN x", "JOIN y 0", "JOIN y 999", "LEAVE a b",
        "owner user:1", "PING cache-a", "TRACK bad|key", "JOIN q -1", "REPLICAS"]


def _gen(rng, size, r, n_cmds, nodes, wmax, keys, mix, mess=0.0, junk=0.0, max_member=MAX_MEMBERSHIP,
         live_cap=MAX_LIVE_WEIGHT):
    cmds, live, membership, tracked = {}, 0, 0, set()
    live = {}
    out = []
    kinds = list(mix)
    weights = [mix[k] for k in kinds]
    for _ in range(n_cmds):
        if junk and rng.random() < junk:
            out.append(rng.choice(JUNK))
            continue
        k = rng.choices(kinds, weights)[0]
        if k in ("JOIN", "LEAVE") and membership >= max_member:
            k = "OWNER"
        if k == "JOIN":
            n = rng.choice(nodes)
            w = rng.randint(1, wmax)
            if n not in live and sum(live.values()) + w > live_cap:
                k = "OWNER"
            else:
                membership += 1
                if n not in live:
                    live[n] = w
                line = "JOIN %s %d" % (n, w)
        if k == "LEAVE":
            if live and rng.random() < 0.85:
                n = rng.choice(sorted(live))
            else:
                n = rng.choice(nodes)
            live.pop(n, None)
            membership += 1
            line = "LEAVE %s" % n
        if k == "TRACK":
            key = rng.choice(keys)
            if len(tracked) >= MAX_TRACKED and key not in tracked:
                k = "OWNER"
            else:
                tracked.add(key)
                line = "TRACK %s" % key
        if k in ("OWNER", "REPLICAS"):
            line = "%s %s" % (k, rng.choice(keys))
        out.append(_mess(rng, line, mess))
    return [size, r, out]


MIX = {"JOIN": 3, "LEAVE": 2, "TRACK": 3, "OWNER": 3, "REPLICAS": 3}


def small(rng, level):
    nodes = rng.sample(NODES, rng.randint(1, 6))
    keys = rng.sample(KEYS, rng.randint(1, 25))
    n = rng.randint(1, 30)
    if level == 1:
        size = rng.choice([1000, 4096, 10 ** 6, MAX_RING])
        return _gen(rng, size, rng.randint(1, 3), n, nodes, 4, keys, MIX, mess=0.4, junk=0.15)
    if level == 2:
        size = rng.randint(1, 24)
        return _gen(rng, size, rng.randint(1, 3), n, nodes, 5, keys, MIX, mess=0.05, junk=0.03)
    size = rng.choice([rng.randint(20, 300), 1000, MAX_RING])
    mix = {"JOIN": 4, "LEAVE": 4, "TRACK": 2, "OWNER": 2, "REPLICAS": 4}
    return _gen(rng, size, rng.randint(1, 5), n, nodes, rng.choice([2, 4, 8]), keys, mix,
                mess=0.05 if level >= 3 else 0.0, junk=0.03)


def _keys(n):
    return ["obj:%d" % i for i in range(n)]


def medium(rng, level):
    nodes = ["node-%d" % i for i in range(rng.randint(3, 30))]
    keys = _keys(rng.randint(50, 2000))
    n = rng.randint(300, 3000)
    if level == 1:
        return _gen(rng, rng.choice([10 ** 6, MAX_RING]), rng.randint(1, 3), n, nodes, 20, keys, MIX,
                    mess=0.3, junk=0.05)
    if level == 2:
        return _gen(rng, rng.randint(5, 200), rng.randint(1, 3), n, nodes, 10, keys, MIX, mess=0.02, junk=0.01)
    return _gen(rng, rng.choice([rng.randint(100, 5000), MAX_RING]), rng.randint(2, 5), n, nodes[:8], 12,
                keys, {"JOIN": 4, "LEAVE": 4, "TRACK": 3, "OWNER": 3, "REPLICAS": 5}, mess=0.02, junk=0.01)


def _big(rng, level, n_cmds):
    n_nodes = 110
    nodes = ["shard-%03d" % i for i in range(n_nodes)]
    keys = _keys(max(10, min(MAX_TRACKED, n_cmds // 2)))
    cmds = []
    setup = min(90, max(2, n_cmds // 100))
    for i in range(setup):
        cmds.append("JOIN %s %d" % (nodes[i], rng.randint(120, 200)))
    rest = _gen(rng, MAX_RING, 3, max(0, n_cmds - setup), nodes, 200, keys,
                {"JOIN": 0.15, "LEAVE": 0.15, "TRACK": 35, "OWNER": 35, "REPLICAS": 30},
                mess=0.02, junk=0.002, max_member=MAX_MEMBERSHIP - setup, live_cap=MAX_LIVE_WEIGHT - 200 * setup)
    # rest may JOIN nodes already joined in setup; recompute nothing here, valid() checks the caps
    return [MAX_RING, rng.randint(2, 4), cmds + rest[2]]


def large(rng, level):
    if level < 4:
        nodes = ["node-%d" % i for i in range(20)]
        return _gen(rng, rng.choice([rng.randint(50, 5000), MAX_RING]), rng.randint(1, 4), 6000, nodes, 60,
                    _keys(3000), MIX if level < 3 else {"JOIN": 4, "LEAVE": 4, "TRACK": 3, "OWNER": 3,
                                                         "REPLICAS": 5},
                    mess=0.05, junk=0.01, live_cap=1500)
    return _big(rng, level, 40_000)


def scaled(rng, level, n):
    return _big(rng, level, max(1, n))
