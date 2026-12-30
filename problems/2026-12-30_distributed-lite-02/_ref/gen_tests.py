import importlib.util
import re
from pathlib import Path

_spec = importlib.util.spec_from_file_location("_raft_ref", Path(__file__).with_name("reference.py"))
_ref = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ref)

SMALL_MAX_INDEX = 10_000          # levels 1-2: p + Σ counts ≤ this
BIG = 10 ** 15
NAME = re.compile(r"[a-z0-9-]{1,12}")


def _max_lines(level):
    return 2_000 if level == 1 else 10_000 if level == 2 else 200_000


def _nat(s):
    return isinstance(s, str) and 0 < len(s) <= 16 and s.isdigit() and s.isascii()


# ----------------------------------------------------------------- validation
def valid(inp, level):
    try:
        return _valid(inp, level)
    except Exception:
        return False


def _valid(inp, level):
    if not (isinstance(inp, list) and len(inp) == 1 and isinstance(inp[0], list)):
        return False
    trace = inp[0]
    if len(trace) > _max_lines(level) or not all(isinstance(x, str) for x in trace):
        return False
    cap = SMALL_MAX_INDEX if level <= 2 else BIG
    cur, leader, peers = 0, False, set()
    for line in trace:
        tok = line.split(" ")
        op, n = tok[0], len(tok)
        nums = tok[1:]
        if op == "APPEND":
            if n != 6 or not all(_nat(x) for x in tok[1:5]):
                return False
            term, p, pt, lc = map(int, tok[1:5])
            if term < 1 or (p == 0) != (pt == 0) or pt > term or max(p, lc) > cap:
                return False
            if level == 1 and term < cur:
                return False
            total, prev = 0, max(pt, 1)
            if tok[5] != "-":
                for r in tok[5].split(","):
                    parts = r.split("x")
                    if len(parts) != 2 or not all(_nat(x) for x in parts):
                        return False
                    t, c = int(parts[0]), int(parts[1])
                    if c < 1 or t < prev or t > term:
                        return False
                    prev, total = t, total + c
            if p + total > cap:
                return False
            if leader and term == cur:
                return False
            if term > cur:
                cur, leader, peers = term, False, set()
        elif op == "RESTART" and level >= 2:
            if n != 1:
                return False
            leader, peers = False, set()
        elif op == "LEAD" and level >= 3:
            if n != 3 or not _nat(tok[1]) or int(tok[1]) <= cur or int(tok[1]) > BIG:
                return False
            names = tok[2].split(",")
            if not 1 <= len(names) <= 8 or len(set(names)) != len(names) \
                    or not all(NAME.fullmatch(x) for x in names):
                return False
            cur, leader, peers = int(tok[1]), True, set(names)
        elif op == "PROPOSE" and level >= 3:
            if n != 2 or not _nat(tok[1]) or not 1 <= int(tok[1]) <= 10 ** 9:
                return False
        elif op == "ACK" and level >= 3:
            if n < 5 or not NAME.fullmatch(tok[1]) or not _nat(tok[2]) or int(tok[2]) < 1:
                return False
            if tok[3] == "OK":
                if n != 5 or not _nat(tok[4]):
                    return False
            elif tok[3] == "REJECT":
                if n != 6 or not _nat(tok[4]) or not _nat(tok[5]):
                    return False
            else:
                return False
            if leader:
                if tok[1] not in peers:
                    return False
                if int(tok[2]) > cur:
                    cur, leader, peers = int(tok[2]), False, set()
        elif op == "COMPACT" and level >= 4:
            if n != 2 or not _nat(tok[1]):
                return False
        elif op == "INSTALL" and level >= 4:
            if n != 4 or not all(_nat(x) for x in nums):
                return False
            term, si, st = map(int, nums)
            if si < 1 or not 1 <= st <= term or si > BIG:
                return False
            if leader and term == cur:
                return False
            if term > cur:
                cur, leader, peers = term, False, set()
        else:
            return False
    return True


# ----------------------------------------------------------------- examples
VIS = {
    1: [
        ["APPEND 1 0 0 0 1x3", "APPEND 1 3 1 2 -", "APPEND 2 3 1 2 2x2", "APPEND 3 6 2 2 3x1",
         "APPEND 3 4 3 2 3x2", "APPEND 3 3 1 4 3x3"],
        ["APPEND 2 0 0 0 1x2,2x2", "APPEND 2 1 1 3 1x1", "APPEND 4 2 1 0 4x1", "APPEND 5 1 1 5 5x2"],
    ],
    2: [
        ["APPEND 3 0 0 1 1x1,3x2", "APPEND 2 1 1 0 2x5", "APPEND 3 1 1 3 3x1", "APPEND 3 3 3 3 3x2",
         "RESTART", "APPEND 3 5 3 4 -"],
    ],
    3: [
        ["APPEND 1 0 0 0 1x2", "LEAD 2 n2,n3", "PROPOSE 3", "ACK n2 2 OK 2", "ACK n3 2 REJECT 1 1",
         "ACK n3 2 OK 4", "ACK n2 1 OK 5", "ACK n2 3 OK 5", "PROPOSE 1"],
        ["APPEND 1 0 0 0 1x4", "APPEND 3 4 1 0 3x2", "LEAD 5 a,b,c,d", "PROPOSE 2", "ACK a 5 REJECT 2 3",
         "ACK b 5 REJECT 0 9", "ACK c 5 OK 8", "ACK a 5 REJECT 3 5", "ACK d 5 OK 7"],
    ],
    4: [
        ["APPEND 2 0 0 4 1x2,2x3", "COMPACT 3", "COMPACT 5", "APPEND 2 1 1 5 1x1,2x4", "APPEND 3 3 1 5 3x1",
         "INSTALL 3 8 3", "APPEND 3 9 3 9 3x1", "APPEND 3 8 3 9 3x2"],
        ["APPEND 1 0 0 0 1x4", "LEAD 2 p,q", "PROPOSE 4", "ACK p 2 OK 6", "COMPACT 5", "ACK q 2 REJECT 1 2",
         "ACK q 2 OK 5", "ACK p 2 REJECT 2 5"],
    ],
}


def visible(level):
    return [[t] for t in VIS[level]]


def edge(level):
    if level == 1:
        return [
            [["APPEND 1 0 0 0 -"]],
            [["APPEND 1 0 0 5 1x2", "APPEND 1 2 1 1 -", "APPEND 1 0 0 9 1x1"]],
            [["APPEND 1 0 0 0 1x3", "APPEND 2 1 1 3 2x1", "APPEND 2 3 1 0 -", "APPEND 2 1 1 3 2x2"]],
            [["APPEND 1 0 0 2 1x2", "APPEND 2 0 0 0 2x1", "APPEND 2 2 1 2 2x1"]],
            [["APPEND 1 0 0 1 1x2,1x3", "APPEND 1 5 1 5 -", "APPEND 3 4 2 5 3x1", "APPEND 3 3 1 0 3x3"]],
        ]
    if level == 2:
        return [
            [["RESTART", "APPEND 1 0 0 0 1x1", "RESTART"]],
            [["APPEND 5 0 0 0 5x2", "APPEND 4 0 0 0 4x9", "APPEND 5 0 0 2 5x1", "APPEND 5 2 5 9 -"]],
            [["APPEND 2 0 0 3 2x3", "RESTART", "APPEND 3 1 2 0 3x1", "APPEND 3 0 0 1 2x1,3x4"]],
            [["APPEND 2 0 0 0 1x1,2x2", "APPEND 2 0 0 2 1x1", "APPEND 1 3 1 3 -", "APPEND 2 3 2 3 -"]],
        ]
    if level == 3:
        return [
            [["PROPOSE 3", "ACK a 1 OK 0", "LEAD 1 a", "PROPOSE 2", "ACK a 1 OK 2", "ACK a 1 OK 1",
              "ACK a 1 OK 9", "ACK a 1 REJECT 0 0"]],
            [["LEAD 4 x,y,z", "PROPOSE 1000", "ACK x 4 OK 999", "ACK y 4 OK 1000",
              "ACK z 4 REJECT 7 5", "APPEND 3 0 0 0 1x1", "APPEND 6 0 0 0 1x1", "ACK x 6 OK 1"]],
            [["APPEND 1 0 0 0 1x5", "LEAD 2 a,b,c", "ACK a 2 OK 5", "ACK b 2 OK 5", "RESTART",
              "ACK a 2 OK 5", "LEAD 3 a", "PROPOSE 1", "ACK a 3 OK 6"]],
            [["APPEND 2 0 0 0 1x3,2x3", "LEAD 3 a,b", "ACK a 3 REJECT 1 2", "ACK a 3 OK 4",
              "ACK a 3 REJECT 1 1", "ACK b 3 REJECT 2 6", "ACK b 4 REJECT 2 6", "APPEND 4 6 2 0 4x1"]],
        ]
    return [
        [["COMPACT 0", "COMPACT 1", "INSTALL 1 4 1", "COMPACT 4", "APPEND 1 0 0 9 1x6"]],
        [["APPEND 2 0 0 6 1x2,2x4", "COMPACT 6", "APPEND 2 0 0 0 1x1", "APPEND 2 1 1 9 1x5",
          "APPEND 3 6 2 9 3x1", "APPEND 3 6 1 9 3x1"]],
        [["APPEND 2 0 0 2 1x2,2x4", "INSTALL 2 4 2", "INSTALL 3 5 3", "APPEND 3 5 2 0 -",
          "APPEND 3 5 3 0 3x1", "INSTALL 2 9 1"]],
        [["APPEND 1 0 0 0 1x3", "LEAD 2 a,b", "PROPOSE 2", "ACK a 2 OK 5", "COMPACT 5",
          "ACK b 2 REJECT 0 1", "ACK b 2 REJECT 2 5", "ACK a 2 REJECT 1 1", "INSTALL 3 3 1"]],
        [["APPEND 1 0 0 3 1x5", "COMPACT 2", "COMPACT 3", "APPEND 2 3 1 4 1x2,2x1", "APPEND 2 0 0 9 1x9"]],
    ]


# ----------------------------------------------------------------- the trace generator
class _LeaderLog:
    """A hypothetical other leader's log, as [term, count] runs from index 1."""

    def __init__(self, runs):
        self.runs = [list(r) for r in runs if r[1] > 0]

    def length(self):
        return sum(c for _, c in self.runs)

    def term_at(self, i):
        if i <= 0:
            return 0
        for t, c in self.runs:
            if i <= c:
                return t
            i -= c
        return None

    def cut(self, n):
        out, left = [], n
        for t, c in self.runs:
            if left <= 0:
                break
            out.append([t, min(c, left)])
            left -= c
        return _LeaderLog(out)

    def grow(self, t, c):
        if self.runs and self.runs[-1][0] == t:
            self.runs[-1][1] += c
        else:
            self.runs.append([t, c])

    def slice(self, p, k):        # entries p+1 .. p+k as runs
        out, pos = [], 0
        for t, c in self.runs:
            a, b = pos + 1, pos + c
            pos = b
            lo, hi = max(a, p + 1), min(b, p + k)
            if lo <= hi:
                out.append([t, hi - lo + 1])
        return out


def _node_log(node):
    runs = []
    if node.si > 0:
        runs.append([node.st, node.si])    # pretend the snapshot prefix all has the snapshot term
    for s, e, t in node.runs():
        if runs and runs[-1][0] == t:
            runs[-1][1] += e - s + 1
        else:
            runs.append([t, e - s + 1])
    return _LeaderLog(runs)


def _fmt_entries(runs):
    return "-" if not runs else ",".join(f"{t}x{c}" for t, c in runs)


def _trace(rng, level, nlines, cnt, chaos=0.08):
    """cnt(rng) -> a typical entry count. The reference node is stepped along so the
    generator can aim messages at the follower's real state."""
    node = _ref.Node()
    logs = {}                     # term -> _LeaderLog
    commits = {}                  # term -> that leader's commit index
    out = []
    names = ["n1", "n2", "n3", "n4", "n5", "n6", "n7", "n8"]
    top = 0                       # highest term anyone has used
    room = SMALL_MAX_INDEX // 2 if level <= 2 else 3_000_000

    def emit(line):
        out.append(line)
        node.step(line)

    def new_leader(base=None):
        nonlocal top
        top += rng.choice([1, 1, 1, 2])
        if base is not None:
            src = base
        else:
            src = logs[max(logs)] if logs and rng.random() < 0.7 else _node_log(node)
        floor = max([commits.get(t, 0) for t in logs] + [node.commit, 0])
        ln = src.length()
        keep = rng.randint(min(floor, ln), ln) if rng.random() > chaos else rng.randint(0, ln)
        lg = src.cut(keep)
        lg.grow(top, min(cnt(rng), max(1, room - keep)))
        logs[top] = lg
        commits[top] = min(floor, keep) if rng.random() > chaos else 0
        return top

    def send(t):
        lg = logs[t]
        ln = lg.length()
        if level >= 4 and rng.random() < 0.12 and ln > 0:
            si = rng.randint(1, ln)
            emit(f"INSTALL {t} {si} {lg.term_at(si)}")
            return
        x = rng.random()
        if x < 0.55:
            p = min(node.last, ln)                  # leader's guess = follower's end
        elif x < 0.75:
            p = rng.randint(0, ln)                  # delayed duplicate / retry
        else:
            p = node.last + rng.randint(-2, 3) * max(1, cnt(rng))
        p = max(0, min(p, ln))
        k = rng.randint(0, max(0, ln - p))
        if rng.random() < 0.5:
            k = min(k, 2 * cnt(rng))
        ents = lg.slice(p, k)
        pt = lg.term_at(p)
        if p > 0 and rng.random() < chaos:
            pt = rng.randint(1, max(1, min([t] + [e[0] for e in ents])))
        lc = min(commits.get(t, 0), ln)
        if rng.random() < chaos:
            lc = rng.randint(0, ln + 3)
        if level <= 2:
            lc = min(lc, SMALL_MAX_INDEX)
            if p + sum(c for _, c in ents) > SMALL_MAX_INDEX:
                return
        emit(f"APPEND {t} {p} {pt} {lc} {_fmt_entries(ents)}")

    guard = 0
    while len(out) < nlines and guard < 50 * nlines + 100:
        guard += 1
        r = rng.random()
        if node.leader:
            lg = _node_log(node)
            logs[node.term] = lg
            ln = lg.length()
            if r < 0.22:
                emit(f"PROPOSE {max(1, min(cnt(rng), room - ln))}")
                continue
            if r < 0.75:
                peer = rng.choice(sorted(node.peers))
                tm = node.term
                x = rng.random()
                if x < 0.05:
                    tm = rng.randint(1, max(1, node.term - 1))
                elif x < 0.08:
                    tm = node.term + rng.randint(1, 2)
                    top = max(top, tm)
                if rng.random() < 0.55:
                    m = rng.randint(max(0, ln - 3 * cnt(rng)), ln) if rng.random() < 0.85 \
                        else rng.randint(0, ln + 2)
                    emit(f"ACK {peer} {tm} OK {m}")
                else:
                    terms = [t for t, _ in lg.runs] or [1]
                    ct = 0 if rng.random() < 0.25 else (rng.choice(terms) if rng.random() < 0.8
                                                        else rng.randint(1, node.term + 1))
                    ci = rng.randint(0, ln + 2)
                    emit(f"ACK {peer} {tm} REJECT {ct} {ci}")
                continue
            if level >= 4 and r < 0.82:
                x = rng.randint(node.si, node.commit + 1) if rng.random() < 0.85 else rng.randint(0, ln + 1)
                emit(f"COMPACT {x}")
                continue
            if r < 0.85:
                emit("RESTART")
                continue
            others = [t for t in logs if t != node.term]
            if not others or rng.random() < 0.6:
                send(new_leader(_node_log(node)))
            else:
                send(rng.choice(others))
            continue
        # ---------------- follower
        if level >= 3 and r < 0.06:
            top = max(top, node.term) + 1
            emit(f"LEAD {top} {','.join(rng.sample(names, rng.randint(1, 6)))}")
            continue
        if level >= 2 and r < 0.09:
            emit("RESTART")
            continue
        if level >= 4 and r < 0.15:
            x = rng.randint(node.si, node.commit + 1) if rng.random() < 0.85 else rng.randint(0, node.last + 1)
            emit(f"COMPACT {x}")
            continue
        if not logs or r < 0.2:
            new_leader()
            continue
        if r < 0.4:
            t = max(logs)
            if logs[t].length() < room:
                logs[t].grow(t, cnt(rng))
            if rng.random() < 0.6:
                commits[t] = rng.randint(commits.get(t, 0), logs[t].length())
            continue
        terms = sorted(logs)
        t = rng.choice(terms) if level >= 2 and rng.random() < 0.25 else terms[-1]
        if t < node.term and level == 1:
            continue
        send(t)
    return [out]


def _small_cnt(rng):
    return rng.randint(1, 3)


def small(rng, level):
    return _trace(rng, level, rng.randint(4, 22), _small_cnt, chaos=0.2)


def medium(rng, level):
    if level <= 2:
        return _trace(rng, level, rng.randint(300, 1500), lambda r: r.randint(1, 4))
    return _trace(rng, level, rng.randint(1500, 4000), lambda r: r.randint(1, 2000))


def large(rng, level):
    if level <= 2:
        return _trace(rng, level, _max_lines(level) // 2, lambda r: r.randint(1, 3))
    return _trace(rng, level, 18_000, lambda r: r.randint(1000, 60_000))


def scaled(rng, level, n):
    if level <= 2:
        n = min(n, _max_lines(level))
        return _trace(rng, level, n, lambda r: r.randint(1, 2))
    return _trace(rng, level, n, lambda r: r.randint(1, 1000))
