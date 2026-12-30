import re
from collections import OrderedDict

HEX = re.compile(r"0x[0-9a-fA-F]{1,12}")
DEC = re.compile(r"[0-9]+")
MAX_SIZE = 16


def parse_access(raw):
    """Return (is_write, addr, size), None for a line to ignore, or "BAD" for a malformed one."""
    parts = raw.split()
    if not parts or parts[0].startswith("#"):
        return None
    if len(parts) != 3 or parts[0] not in ("R", "W"):
        return "BAD"
    op, addr, size = parts
    if not HEX.fullmatch(addr) or not DEC.fullmatch(size):
        return "BAD"
    size = int(size)
    if not 1 <= size <= MAX_SIZE:
        return "BAD"
    return op == "W", int(addr[2:], 16), size


class Cache:
    def __init__(self, config):
        cfg = dict(tok.split("=", 1) for tok in config.split())
        self.sets = int(cfg["sets"])
        self.line = int(cfg["line"])
        self.ways = int(cfg.get("ways", "1"))
        self.policy = cfg.get("write")          # None, "back" or "through"
        self.store = {}                         # set index -> OrderedDict(tag -> dirty), LRU first
        self.stats = {"hits": 0, "misses": 0, "evictions": 0, "skipped": 0}
        self.mem_reads = 0
        self.mem_writes = 0

    def touch(self, block, is_write):
        idx, tag = block % self.sets, block // self.sets
        lines = self.store.get(idx)
        if lines is None:
            lines = self.store[idx] = OrderedDict()
        st = self.stats
        if tag in lines:
            st["hits"] += 1
            lines.move_to_end(tag)
            if is_write:
                if self.policy == "back":
                    lines[tag] = True
                elif self.policy == "through":
                    self.mem_writes += 1
            return
        st["misses"] += 1
        if is_write and self.policy == "through":     # no-write-allocate
            self.mem_writes += 1
            return
        if len(lines) >= self.ways:
            _, dirty = lines.popitem(last=False)
            st["evictions"] += 1
            if dirty:
                self.mem_writes += 1
        lines[tag] = is_write and self.policy == "back"
        self.mem_reads += 1

    def access(self, is_write, addr, size):
        first, last = addr // self.line, (addr + size - 1) // self.line
        for block in range(first, last + 1):
            self.touch(block, is_write)

    def report(self):
        out = dict(self.stats)
        if self.policy is not None:
            if self.policy == "back":
                self.mem_writes += sum(d for lines in self.store.values() for d in lines.values())
            out["mem_reads"] = self.mem_reads
            out["mem_writes"] = self.mem_writes
        return out


def simulate_cache(config, trace):
    cache = Cache(config)
    for raw in trace:
        acc = parse_access(raw)
        if acc is None:
            continue
        if acc == "BAD":
            cache.stats["skipped"] += 1
            continue
        cache.access(*acc)
    return cache.report()
