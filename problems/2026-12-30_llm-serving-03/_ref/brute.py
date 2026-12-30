# Naive block manager written straight from the statement: the free queue is a plain list,
# every sequence keeps its full token list, and prefix-cache keys are the whole token prefix.


class BlockManager:
    def __init__(self, num_blocks, block_size, enable_prefix_caching=False):
        self.bs = block_size
        self.caching = enable_prefix_caching
        self.free_list = list(range(num_blocks))
        self.ref = [0] * num_blocks
        self.seqs = {}          # seq -> {"table": [...], "tokens": [...]}
        self.cache = {}         # tuple(prefix tokens) -> block
        self.key_of = {}        # block -> its cache key

    def _take(self):
        b = self.free_list.pop(0)
        if b in self.key_of:
            del self.cache[self.key_of.pop(b)]
        self.ref[b] = 1
        return b

    def _release(self, b):
        self.ref[b] -= 1
        if self.ref[b] == 0:
            self.free_list.append(b)
            return 1
        return 0

    def _maybe_cache(self, b, prefix):
        if self.caching:
            key = tuple(prefix)
            if key not in self.cache:
                self.cache[key] = b
                self.key_of[b] = key

    def allocate(self, seq, tokens):
        if seq in self.seqs:
            return -1
        bs = self.bs
        m = (len(tokens) + bs - 1) // bs
        hits = []
        if self.caching:
            for i in range(len(tokens) // bs):
                key = tuple(tokens[:(i + 1) * bs])
                if key not in self.cache:
                    break
                hits.append(self.cache[key])
        need = m - len(hits)
        idle_hits = len([b for b in hits if self.ref[b] == 0])
        if len(self.free_list) - idle_hits < need:
            return -1
        table = []
        for b in hits:
            if self.ref[b] == 0:
                self.free_list.remove(b)
            self.ref[b] += 1
            table.append(b)
        for i in range(len(hits), m):
            b = self._take()
            table.append(b)
            if (i + 1) * bs <= len(tokens):
                self._maybe_cache(b, tokens[:(i + 1) * bs])
        self.seqs[seq] = {"table": table, "tokens": list(tokens)}
        return need

    def append_token(self, seq, token):
        if seq not in self.seqs:
            return -1
        s = self.seqs[seq]
        t, toks = s["table"], s["tokens"]
        if len(toks) % self.bs == 0:
            if not self.free_list:
                return -1
            b = self._take()
            t.append(b)
        else:
            last = t[-1]
            if self.ref[last] > 1 or last in self.key_of:
                if not self.free_list:
                    return -1
                b = self._take()
                self._release(last)
                t[-1] = b
            else:
                b = last
        toks.append(token)
        if len(toks) % self.bs == 0:
            self._maybe_cache(b, toks)
        return b

    def free(self, seq):
        if seq not in self.seqs:
            return -1
        t = self.seqs.pop(seq)["table"]
        n = 0
        for b in t[::-1]:
            n += self._release(b)
        return n

    def block_table(self, seq):
        if seq not in self.seqs:
            return []
        return list(self.seqs[seq]["table"])

    def num_free(self):
        return len(self.free_list)

    def fork(self, parent, child):
        if parent not in self.seqs or child in self.seqs:
            return -1
        p = self.seqs[parent]
        for b in p["table"]:
            self.ref[b] += 1
        self.seqs[child] = {"table": list(p["table"]), "tokens": list(p["tokens"])}
        return len(p["table"])

    def rollback(self, seq, k):
        if seq not in self.seqs:
            return -1
        s = self.seqs[seq]
        if k < 1 or k >= len(s["tokens"]):
            return -1
        del s["tokens"][len(s["tokens"]) - k:]
        keep = (len(s["tokens"]) + self.bs - 1) // self.bs
        dropped = s["table"][keep:]
        del s["table"][keep:]
        n = 0
        for b in dropped[::-1]:
            n += self._release(b)
        return n
