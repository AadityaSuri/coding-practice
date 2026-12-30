from collections import OrderedDict


class BlockManager:
    def __init__(self, num_blocks, block_size, enable_prefix_caching=False):
        self.bs = block_size
        self.caching = bool(enable_prefix_caching)
        # free queue: front = next block handed out, back = most recently released
        self.free_q = OrderedDict.fromkeys(range(num_blocks))
        self.ref = [0] * num_blocks
        self.toks = [None] * num_blocks       # physical token contents of each block
        self.cid = [None] * num_blocks        # content id of a full block (prefix identity)
        self.cached_as = [None] * num_blocks  # content id this block is the cache entry for
        self.intern = {}                      # (parent content id, block tokens) -> content id
        self.cache = {}                       # content id -> physical block
        self.tables = {}
        self.lens = {}

    # ------------------------------------------------------------ helpers
    def _take(self):
        b, _ = self.free_q.popitem(last=False)
        c = self.cached_as[b]
        if c is not None:                     # evict: its contents are about to be overwritten
            del self.cache[c]
            self.cached_as[b] = None
        self.ref[b] = 1
        self.cid[b] = None
        return b

    def _release(self, b):
        self.ref[b] -= 1
        if self.ref[b] == 0:
            self.free_q[b] = None
            return 1
        return 0

    def _seal(self, b, parent):
        key = (parent, tuple(self.toks[b]))
        c = self.intern.get(key)
        if c is None:
            c = self.intern[key] = len(self.intern)
        self.cid[b] = c
        if c not in self.cache:
            self.cache[c] = b
            self.cached_as[b] = c

    def _parent(self, table, i):
        return self.cid[table[i - 1]] if i else -1

    # ------------------------------------------------------------ level 1
    def allocate(self, seq, tokens):
        if seq in self.tables:
            return -1
        bs, n = self.bs, len(tokens)
        m = -(-n // bs)
        hits = []
        if self.caching:
            parent = -1
            for i in range(n // bs):
                c = self.intern.get((parent, tuple(tokens[i * bs:(i + 1) * bs])))
                if c is None or c not in self.cache:
                    break
                hits.append(self.cache[c])
                parent = c
        idle_hits = sum(1 for b in hits if self.ref[b] == 0)
        fresh = m - len(hits)
        if len(self.free_q) - idle_hits < fresh:
            return -1
        table = []
        for b in hits:
            if self.ref[b] == 0:
                del self.free_q[b]
            self.ref[b] += 1
            table.append(b)
        for i in range(len(hits), m):
            b = self._take()
            self.toks[b] = tokens[i * bs:(i + 1) * bs]
            table.append(b)
            if self.caching and len(self.toks[b]) == bs:
                self._seal(b, self._parent(table, i))
        self.tables[seq] = table
        self.lens[seq] = n
        return fresh

    def append_token(self, seq, token):
        t = self.tables.get(seq)
        if t is None:
            return -1
        off = self.lens[seq] % self.bs
        if off == 0:
            if not self.free_q:
                return -1
            b = self._take()
            self.toks[b] = []
            t.append(b)
        else:
            last = t[-1]
            if self.ref[last] > 1 or self.cached_as[last] is not None:
                if not self.free_q:
                    return -1
                b = self._take()                      # copy-on-write
                self.toks[b] = self.toks[last][:off]
                self._release(last)
                t[-1] = b
            else:
                b = last
                if len(self.toks[b]) > off:           # overwrite rolled-back tail
                    del self.toks[b][off:]
                self.cid[b] = None
        self.toks[b].append(token)
        self.lens[seq] += 1
        if self.caching and len(self.toks[b]) == self.bs:
            self._seal(b, self._parent(t, len(t) - 1))
        return b

    def free(self, seq):
        t = self.tables.pop(seq, None)
        if t is None:
            return -1
        del self.lens[seq]
        return sum(self._release(b) for b in reversed(t))

    def block_table(self, seq):
        return list(self.tables.get(seq, []))

    def num_free(self):
        return len(self.free_q)

    # ------------------------------------------------------------ level 2
    def fork(self, parent, child):
        t = self.tables.get(parent)
        if t is None or child in self.tables:
            return -1
        for b in t:
            self.ref[b] += 1
        self.tables[child] = list(t)
        self.lens[child] = self.lens[parent]
        return len(t)

    # ------------------------------------------------------------ level 4
    def rollback(self, seq, k):
        t = self.tables.get(seq)
        if t is None or not 1 <= k < self.lens[seq]:
            return -1
        n = self.lens[seq] - k
        keep = -(-n // self.bs)
        dropped = t[keep:]
        del t[keep:]
        self.lens[seq] = n
        return sum(self._release(b) for b in reversed(dropped))
