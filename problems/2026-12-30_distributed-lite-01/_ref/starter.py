"""Shard router for the blob-cache tier: consistent hashing with virtual nodes."""
import re
from bisect import bisect_left, bisect_right

TOKEN_RE = re.compile(r"[A-Za-z0-9_.:-]+")
MAX_WEIGHT = 200
U32 = 0xFFFFFFFF


def ring_hash(text, ring_size):
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) & U32
    h = (h * 2654435761) & U32
    h ^= h >> 15
    return h % ring_size


class ShardRouter:
    def __init__(self, ring_size, replicas):
        self.ring_size = ring_size
        self.replica_count = replicas
        self.ring = []            # sorted vnode entries
        self.members = {}         # node -> its vnode entries
        self.tracked = set()
        self.tracked_positions = []
        self._unsorted = []

    # ---- tracked keys -------------------------------------------------
    def _sync_tracked(self):
        if self._unsorted:
            self.tracked_positions = sorted(self.tracked_positions + self._unsorted)
            self._unsorted = []

    def _keys_between(self, lo, hi):
        """Tracked keys whose position p satisfies lo < p <= hi."""
        tp = self.tracked_positions
        return bisect_right(tp, hi) - bisect_right(tp, lo)

    def _keys_owned(self, vnodes):
        total = 0
        for v in vnodes:
            idx = bisect_left(self.ring, v)
            pos = v[0]
            if idx == 0:
                total += self._keys_between(-1, pos)
            elif self.ring[idx - 1][0] != pos:
                total += self._keys_between(self.ring[idx - 1][0], pos)
        return total

    # ---- membership ---------------------------------------------------
    def join(self, node, weight):
        if node in self.members:
            return -1
        vnodes = [(ring_hash(f"{node}#{i}", self.ring_size), i, node) for i in range(weight)]
        vnodes.sort()
        self.members[node] = vnodes
        self.ring = sorted(self.ring + vnodes)
        self._sync_tracked()
        return self._keys_owned(vnodes)

    def leave(self, node):
        if node not in self.members:
            return -1
        self._sync_tracked()
        moved = self._keys_owned(self.members[node])
        self.ring = [v for v in self.ring if v[2] != node]
        return moved

    def track(self, key):
        if key not in self.tracked:
            self.tracked.add(key)
            self._unsorted.append(ring_hash(key, self.ring_size))
        return len(self.tracked)

    # ---- lookups ------------------------------------------------------
    def _locate(self, key):
        pos = ring_hash(key, self.ring_size)
        for i, v in enumerate(self.ring):
            if v[0] >= pos:
                return i
        return 0

    def owner(self, key):
        if not self.ring:
            return "NONE"
        return self.ring[self._locate(key)][2]

    def replicas(self, key):
        if not self.ring:
            return []
        want = min(self.replica_count, len(self.members))
        chosen = []
        i = self._locate(key)
        for _ in range(len(self.ring)):
            if len(chosen) == want:
                break
            node = self.ring[i][2]
            if not chosen or chosen[-1] != node:
                chosen.append(node)
            i = (i + 1) % len(self.ring)
        return chosen


def route(ring_size, replicas, commands):
    router = ShardRouter(ring_size, replicas)
    out = []
    for raw in commands:
        parts = raw.strip().split(" ")
        if not parts[0] or parts[0].startswith("#"):
            continue
        cmd, args = parts[0], parts[1:]
        if any(not TOKEN_RE.fullmatch(a) for a in args):
            continue
        if cmd == "JOIN" and len(args) == 2:
            if args[1].isdigit() and 1 <= int(args[1]) <= MAX_WEIGHT:
                out.append(router.join(args[0], int(args[1])))
        elif cmd == "LEAVE" and len(args) == 1:
            out.append(router.leave(args[0]))
        elif cmd == "TRACK" and len(args) == 1:
            out.append(router.track(args[0]))
        elif cmd == "OWNER" and len(args) == 1:
            out.append(router.owner(args[0]))
        elif cmd == "REPLICAS" and len(args) == 1:
            out.append(router.replicas(args[0]))
    return out
