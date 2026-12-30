"""Reference: Raft log module replay. The log is stored as term runs (terms never decrease
along a Raft log), so every lookup is a binary search and every message costs
O(runs in the message × log R) regardless of how many entries it carries."""
from bisect import bisect_left, bisect_right


class Node:
    def __init__(self):
        self.term = 0
        self.leader = False
        self.peers = {}            # name -> [next_index, match_index]
        self.si = 0                # snapshot index (0 = the empty-log sentinel)
        self.st = 0                # term of the entry at si
        self.starts = []           # run k covers starts[k] .. starts[k+1]-1 (or .. last)
        self.terms = []            # strictly increasing
        self.last = 0
        self.commit = 0

    # ------------------------------------------------------------ log lookups
    def _end(self, k):
        return self.starts[k + 1] - 1 if k + 1 < len(self.starts) else self.last

    def term_at(self, i):          # si <= i <= last
        if i == self.si:
            return self.st
        return self.terms[bisect_right(self.starts, i) - 1]

    def run_end(self, i):          # last index holding the same term as index i
        if i == self.si:
            if self.terms and self.terms[0] == self.st:
                return self._end(0)
            return self.si
        return self._end(bisect_right(self.starts, i) - 1)

    def _run_of(self, t):
        k = bisect_left(self.terms, t)
        return k if k < len(self.terms) and self.terms[k] == t else None

    def first_of(self, t):
        if self.st == t:
            return self.si
        k = self._run_of(t)
        return None if k is None else self.starts[k]

    def last_of(self, t):
        k = self._run_of(t)
        if k is not None:
            return self._end(k)
        return self.si if self.st == t else None

    # ------------------------------------------------------------ log edits
    def truncate(self, f):         # drop every entry >= f (f > si)
        k = bisect_left(self.starts, f)
        del self.starts[k:]
        del self.terms[k:]
        self.last = f - 1

    def append(self, t, c):
        if c <= 0:
            return
        if not self.terms or self.terms[-1] != t:
            self.starts.append(self.last + 1)
            self.terms.append(t)
        self.last += c

    def compact(self, x):          # si < x <= last
        self.st = self.term_at(x)
        k = bisect_right(self.starts, x) - 1
        if k >= 0 and self._end(k) == x:
            del self.starts[:k + 1]
            del self.terms[:k + 1]
        elif k >= 0:
            del self.starts[:k]
            del self.terms[:k]
            self.starts[0] = x + 1
        self.si = x

    def _see_term(self, term):
        if term > self.term:
            self.term = term
            self.leader = False
            self.peers = {}

    # ------------------------------------------------------------ messages
    def on_append(self, term, p, pt, lc, entries):
        if term < self.term:
            return f"REJECT {self.term} 0 0"
        self._see_term(term)
        if p > self.last:
            return f"REJECT {self.term} 0 {self.last + 1}"
        if p >= self.si and self.term_at(p) != pt:
            ct = self.term_at(p)
            return f"REJECT {self.term} {ct} {self.first_of(ct)}"
        last_new = p + sum(c for _, c in entries)
        conflict, pos = None, p + 1
        for t, c in entries:
            a, b = pos, pos + c - 1
            pos = b + 1
            if a > self.last:
                break
            lo, hi = max(a, self.si), min(b, self.last)
            if lo > hi:
                continue
            if self.term_at(lo) != t:
                conflict = lo
                break
            e = self.run_end(lo)
            if e < hi:
                conflict = e + 1
                break
        if conflict is not None:
            if conflict <= self.commit:
                return f"FATAL {conflict}"
            self.truncate(conflict)
        start, pos = self.last + 1, p + 1
        for t, c in entries:
            a, b = pos, pos + c - 1
            pos = b + 1
            if b >= start:
                self.append(t, b - max(a, start) + 1)
        if lc > self.commit:
            self.commit = max(self.commit, min(lc, last_new))
        return f"OK {self.term} {last_new}"

    def on_install(self, term, si, st):
        if term < self.term:
            return f"REJECT {self.term} 0 0"
        self._see_term(term)
        if si <= self.commit:
            return f"OK {self.term} {self.commit}"
        if si <= self.last and self.term_at(si) == st:
            self.compact(si)
        else:
            self.starts, self.terms, self.last = [], [], si
            self.si, self.st = si, st
        self.commit = si
        return f"OK {self.term} {si}"

    def on_ack(self, peer, t, rest):
        if not self.leader:
            return "NOT_LEADER"
        if t > self.term:
            self._see_term(t)
            return f"STEPDOWN {t}"
        if t < self.term:
            return "STALE"
        pr = self.peers[peer]
        if rest[0] == "OK":
            m = int(rest[1])
            if m > self.last:
                return "STALE"
            pr[1] = max(pr[1], m)
            pr[0] = max(pr[0], m + 1)
            marks = sorted([self.last] + [q[1] for q in self.peers.values()], reverse=True)
            n = marks[(len(marks)) // 2]
            if n > self.commit and self.term_at(n) == self.term:
                self.commit = n
            return f"COMMIT {self.commit}"
        ct, ci = int(rest[1]), int(rest[2])
        nxt = ci
        if ct != 0:
            j = self.last_of(ct)
            if j is not None:
                nxt = j + 1
        nxt = min(max(nxt, pr[1] + 1), self.last + 1)
        if nxt - 1 < self.si:
            pr[0] = self.si + 1
            return f"SNAPSHOT {peer} {self.si} {self.st}"
        pr[0] = nxt
        return f"RETRY {peer} {nxt - 1} {self.term_at(nxt - 1)}"

    def step(self, line):
        tok = line.split()
        op = tok[0]
        if op == "APPEND":
            ents = [] if tok[5] == "-" else [tuple(map(int, r.split("x"))) for r in tok[5].split(",")]
            return self.on_append(int(tok[1]), int(tok[2]), int(tok[3]), int(tok[4]), ents)
        if op == "RESTART":
            self.leader, self.peers, self.commit = False, {}, self.si
            return f"RESTARTED {self.term} {self.last}"
        if op == "LEAD":
            self.term, self.leader = int(tok[1]), True
            self.peers = {name: [self.last + 1, 0] for name in tok[2].split(",")}
            return f"LEADER {self.term} {self.last}"
        if op == "PROPOSE":
            if not self.leader:
                return "NOT_LEADER"
            self.append(self.term, int(tok[1]))
            return f"INDEX {self.last}"
        if op == "ACK":
            return self.on_ack(tok[1], int(tok[2]), tok[3:])
        if op == "COMPACT":
            x = int(tok[1])
            if x <= self.si or x > self.commit:
                return "NOOP"
            self.compact(x)
            return f"COMPACTED {x} {self.st}"
        if op == "INSTALL":
            return self.on_install(int(tok[1]), int(tok[2]), int(tok[3]))
        raise ValueError(op)

    def runs(self):
        return [[s, self._end(k), t] for k, (s, t) in enumerate(zip(self.starts, self.terms))]


def replay(trace):
    node = Node()
    replies = [node.step(line) for line in trace]
    return {"replies": replies, "term": node.term, "commit": node.commit, "log": node.runs()}
