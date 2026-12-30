import re

ID = re.compile(r"[A-Za-z0-9_]+")
NUM = re.compile(r"0|[1-9][0-9]*")
MAX_DAY, MAX_STEPS, MAX_GOAL = 3650, 100_000, 1_000_000
KINDS = {1: ("TOTAL", "DAY", "BEST"), 2: ("TOTAL", "DAY", "BEST", "STREAK"),
         3: ("TOTAL", "DAY", "BEST", "STREAK", "RANK")}
NAMES = ["ana", "ben", "cleo", "dev", "maya", "leo", "kai", "sam", "zoe", "u_7"]


def _limit(level):
    return 50_000 if level >= 3 else 10_000


def _num(s, hi):
    return isinstance(s, str) and NUM.fullmatch(s) is not None and int(s) <= hi


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 3 and all(isinstance(x, list) for x in inp)):
        return False
    readings, goals, queries = inp
    if not all(isinstance(s, str) for lst in inp for s in lst):
        return False
    lim = _limit(level)
    if len(readings) > lim or len(goals) > lim or len(queries) > lim:
        return False
    if level < 2 and goals:
        return False
    for line in readings:
        f = line.split(",")
        if len(f) != 3 or not ID.fullmatch(f[0]) or not _num(f[1], MAX_DAY) or not _num(f[2], MAX_STEPS):
            return False
    seen = set()
    for line in goals:
        f = line.split(",")
        if len(f) != 2 or not ID.fullmatch(f[0]) or not _num(f[1], MAX_GOAL) or int(f[1]) < 1:
            return False
        if f[0] in seen:
            return False
        seen.add(f[0])
    for q in queries:
        p = q.split(" ")
        if not p or p[0] not in KINDS[min(level, 3)]:
            return False
        want = 3 if p[0] in ("DAY", "RANK") else 2
        if len(p) != want or not ID.fullmatch(p[1]):
            return False
        if want == 3 and not _num(p[2], MAX_DAY):
            return False
    return True


# ----------------------------------------------------------------- examples
def visible(level):
    if level == 1:
        return [
            [["maya,3,4000", "leo,3,7500", "maya,3,2500", "maya,5,6500", "leo,4,100"], [],
             ["TOTAL maya", "DAY maya 3", "BEST maya", "BEST leo", "TOTAL sam", "BEST sam", "DAY leo 5"]],
            [["kai,0,0"], [], ["BEST kai", "TOTAL kai"]],
        ]
    if level == 2:
        return [[["ana,1,8000", "ana,2,3000", "ana,2,5500", "ana,3,9000",
                  "ana,5,12000", "ana,6,10000", "ben,2,20000"],
                 ["ana,8000", "cleo,5000"],
                 ["STREAK ana", "STREAK cleo", "STREAK ben", "DAY ana 2"]]]
    return [[["ana,7,9000", "ben,7,12000", "cleo,7,9000", "dev,7,0",
              "ana,8,3000", "ben,8,1000", "ben,8,2500"],
             [],
             ["RANK ben 7", "RANK ana 7", "RANK cleo 7", "RANK dev 7",
              "RANK ana 8", "RANK ben 8", "RANK cleo 8", "RANK zed 7"]]]


def edge(level):
    if level == 1:
        return [
            [[], [], ["TOTAL ana", "BEST ana", "DAY ana 0"]],
            [["ana,0,0", "ana,3650,0", "ana,7,0"], [], ["BEST ana", "TOTAL ana", "DAY ana 3650"]],
            [["ana,9,5", "ana,2,5", "ana,5,5", "ana,2,0"], [], ["BEST ana", "DAY ana 2"]],
            [["ana,3650,100000"] * 40 + ["ana,0,100000"], [], ["TOTAL ana", "DAY ana 3650", "BEST ana"]],
            [["Ana,1,10", "ana,2,20"], [], ["TOTAL Ana", "TOTAL ana", "BEST Ana", "BEST ana"]],
            [["ana,4,10", "ben,4,30", "ana,6,5", "ana,6,5"], [], ["BEST ana", "BEST ben", "DAY ben 6", "TOTAL ben"]],
        ]
    if level == 2:
        return [
            [["ana,0,500", "ana,1,499", "ana,1,1", "ana,2,499"], ["ana,500"], ["STREAK ana"]],
            [[], ["ana,1"], ["STREAK ana", "STREAK ben", "BEST ana"]],
            [["ana,3648,9", "ana,3649,9", "ana,3650,9", "ana,0,9"], ["ana,9"], ["STREAK ana"]],
            [["ana,10,5", "ana,12,5", "ana,14,5"], ["ana,5"], ["STREAK ana"]],
            [["ana,%d,1000" % d for d in range(20, 60)], ["ana,1000", "ben,1"], ["STREAK ana", "STREAK ben"]],
            [["ana,1,0", "ana,2,0"], ["ana,1"], ["STREAK ana", "BEST ana", "TOTAL ana"]],
        ]
    return [
        [["a,5,100", "b,5,100", "c,5,100"], [], ["RANK a 5", "RANK b 5", "RANK c 5"]],
        [["a,5,0", "b,5,1"], [], ["RANK a 5", "RANK b 5", "RANK a 6", "RANK c 5"]],
        [["solo,0,0"], [], ["RANK solo 0", "RANK solo 3650"]],
        [["a,1,50", "b,2,90", "b,1,10", "b,1,45"], [], ["RANK a 1", "RANK b 1", "RANK a 2", "RANK b 2"]],
        [["a,3,10", "b,3,20", "c,3,20", "d,3,30", "e,3,10"], ["a,5"],
         ["RANK a 3", "RANK b 3", "RANK c 3", "RANK d 3", "RANK e 3", "STREAK a"]],
        [["x%d,9,%d" % (i, i // 2) for i in range(30)], [], ["RANK x%d 9" % i for i in range(30)]],
    ]


# ----------------------------------------------------------------- random
def _build(rng, level, users, n_read, n_goal, n_query, days, steps, goal_pick, unknown=0.1):
    readings = ["%s,%d,%d" % (rng.choice(users), rng.choice(days), steps()) for _ in range(n_read)]
    goals = []
    if level >= 2:
        for u in rng.sample(users, min(n_goal, len(users))):
            goals.append("%s,%d" % (u, goal_pick()))
    kinds = KINDS[level]
    queries = []
    for _ in range(n_query):
        k = rng.choice(kinds)
        u = rng.choice(users) if rng.random() > unknown else "nobody_%d" % rng.randrange(3)
        if k in ("DAY", "RANK"):
            queries.append("%s %s %d" % (k, u, rng.choice(days) if rng.random() < 0.9 else rng.randrange(MAX_DAY + 1)))
        else:
            queries.append("%s %s" % (k, u))
    return [readings, goals, queries]


def small(rng, level):
    users = rng.sample(NAMES, rng.randint(1, 5))
    base = rng.randrange(MAX_DAY - 10)
    days = [base + i for i in range(rng.randint(1, 8))] + ([0] if rng.random() < 0.2 else [])
    vals = [0, 1, 5, 10, 20, 50]
    return _build(rng, level, users, rng.randint(0, 25), rng.randint(0, len(users)), rng.randint(1, 15),
                  days, lambda: rng.choice(vals), lambda: rng.choice([1, 5, 10, 20, 30, 60]))


def medium(rng, level):
    users = ["u%d" % i for i in range(rng.randint(20, 200))]
    start = rng.randrange(100)
    days = list(range(start, start + rng.randint(5, 60)))
    return _build(rng, level, users, rng.randint(300, 2000), len(users) // 2, rng.randint(300, 2000),
                  days, lambda: rng.choice([0, rng.randint(0, 12000), 500 * rng.randint(0, 20)]),
                  lambda: rng.randint(1, 15000))


def _big(rng, level, n, n_days):
    users = ["u%d" % i for i in range(max(1, n // n_days))]
    start = rng.randrange(MAX_DAY - n_days)
    days = list(range(start, start + n_days))
    readings = []
    for d in days:
        for u in users:
            readings.append("%s,%d,%d" % (u, d, rng.randint(0, 20000)))
    readings = readings[:n]
    rng.shuffle(readings)
    goals = ["%s,%d" % (u, rng.randint(1, 15000)) for u in users] if level >= 2 else []
    kinds = KINDS[level]
    queries = []
    for _ in range(n):
        k = "RANK" if level >= 3 and rng.random() < 0.8 else rng.choice(kinds)
        u = rng.choice(users)
        if k in ("DAY", "RANK"):
            queries.append("%s %s %d" % (k, u, rng.choice(days)))
        else:
            queries.append("%s %s" % (k, u))
    return [readings, goals, queries]


def large(rng, level):
    if level < 3:
        return _big(rng, level, 3000, rng.choice([5, 30]))
    return _big(rng, level, 40_000, rng.choice([2, 4]))


def scaled(rng, level, n):
    return _big(rng, level, max(4, min(n, _limit(level))), 4)
