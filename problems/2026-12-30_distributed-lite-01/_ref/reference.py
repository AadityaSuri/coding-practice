"""Reference: consistent-hash shard router with vnodes, replica walks and move counts."""
import re
from bisect import bisect_left, bisect_right

NAME = re.compile(r"[A-Za-z0-9_.:-]+")
DIGITS = re.compile(r"[0-9]+")
MASK = (1 << 32) - 1


def ring_hash(s, ring_size):
    h = 0
    for c in s:
        h = (h * 31 + ord(c)) & MASK
    h = (h * 2654435761) & MASK
    h ^= h >> 15
    return h % ring_size


class Router:
    def __init__(self, ring_size, replicas):
        self.size = ring_size
        self.r = replicas
        self.ring = []          # sorted (pos, node, idx)
        self.members = {}       # node -> list of its vnode tuples
        self.tracked = set()
        self.tpos = []          # sorted positions of tracked keys
        self.pending = []

    def _flush(self):
        if self.pending:
            self.tpos = sorted(self.tpos + self.pending)
            self.pending = []

    def _count(self, a, b):
        """tracked keys with a < pos <= b"""
        return bisect_right(self.tpos, b) - bisect_right(self.tpos, a)

    def _owned_by(self, vnodes):
        """number of tracked keys whose primary is one of these vnodes (all in self.ring)"""
        ring, total = self.ring, 0
        for v in vnodes:
            j = bisect_left(ring, v)
            pos = v[0]
            if j > 0:
                if ring[j - 1][0] == pos:
                    continue
                total += self._count(ring[j - 1][0], pos)
            else:
                total += self._count(-1, pos) + self._count(ring[-1][0], self.size)
        return total

    def join(self, node, weight):
        if node in self.members:
            return -1
        vn = sorted((ring_hash("%s#%d" % (node, i), self.size), node, i) for i in range(weight))
        self.members[node] = vn
        self.ring = sorted(self.ring + vn)
        self._flush()
        return self._owned_by(vn)

    def leave(self, node):
        if node not in self.members:
            return -1
        vn = self.members.pop(node)
        self._flush()
        moved = self._owned_by(vn)
        self.ring = [v for v in self.ring if v[1] != node]
        return moved

    def track(self, key):
        if key not in self.tracked:
            self.tracked.add(key)
            self.pending.append(ring_hash(key, self.size))
        return len(self.tracked)

    def _start(self, key):
        j = bisect_left(self.ring, (ring_hash(key, self.size),))
        return 0 if j == len(self.ring) else j

    def owner(self, key):
        if not self.ring:
            return "NONE"
        return self.ring[self._start(key)][1]

    def replicas(self, key):
        ring = self.ring
        if not ring:
            return []
        out, seen = [], set()
        j = self._start(key)
        want = min(self.r, len(self.members))
        n = len(ring)
        while len(out) < want:
            node = ring[j][1]
            if node not in seen:
                seen.add(node)
                out.append(node)
            j += 1
            if j == n:
                j = 0
        return out


def route(ring_size, replicas, commands):
    rt = Router(ring_size, replicas)
    out = []
    for line in commands:
        p = line.split()
        if not p or p[0].startswith("#"):
            continue
        cmd, args = p[0], p[1:]
        if not all(NAME.fullmatch(a) for a in args):
            continue
        if cmd == "JOIN" and len(args) == 2:
            if DIGITS.fullmatch(args[1]) and 1 <= int(args[1]) <= 200:
                out.append(rt.join(args[0], int(args[1])))
        elif cmd == "LEAVE" and len(args) == 1:
            out.append(rt.leave(args[0]))
        elif cmd == "TRACK" and len(args) == 1:
            out.append(rt.track(args[0]))
        elif cmd == "OWNER" and len(args) == 1:
            out.append(rt.owner(args[0]))
        elif cmd == "REPLICAS" and len(args) == 1:
            out.append(rt.replicas(args[0]))
    return out
