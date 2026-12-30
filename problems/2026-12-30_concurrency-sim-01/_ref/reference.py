import heapq

ENGINES = {"KERNEL": 0, "H2D": 1, "D2H": 2}
ENGINE_NAMES = ("compute", "h2d", "d2h")


def _fields(tokens):
    return dict(t.split("=", 1) for t in tokens)


def _parse(trace):
    calls = []
    for line in trace:
        tok = line.split()
        if not tok or tok[0].startswith("#"):
            continue
        cmd = tok[0]
        if cmd in ENGINES:
            f = _fields(tok[2:])
            if cmd == "KERNEL":
                dur = int(f["dur"])
            else:
                b, bw = int(f["bytes"]), int(f["bw"])
                dur = -(-b // bw)
            calls.append(("OP", tok[1], int(f["stream"]), ENGINES[cmd], dur))
        elif cmd == "HOST":
            calls.append(("HOST", int(tok[1])))
        elif cmd in ("RECORD", "WAIT"):
            calls.append((cmd, tok[1], int(_fields(tok[2:])["stream"])))
        elif cmd == "SYNC":
            calls.append(("SYNC", int(_fields(tok[1:])["stream"])))
        elif cmd == "EVSYNC":
            calls.append(("EVSYNC", tok[1]))
        elif cmd == "DEVSYNC":
            calls.append(("DEVSYNC",))
        elif cmd == "CREATE_STREAM":
            f = _fields(tok[1:])
            calls.append(("CREATE", int(f["stream"]), f["flags"] == "nonblocking"))
    return calls


class Device:
    def __init__(self):
        self.engine = []        # -1 marker, else engine index
        self.dur = []
        self.pending = []       # unfinished dependencies
        self.children = []
        self.ready = []
        self.start = []
        self.end = []
        self.done = []
        self.queues = [[], [], []]          # (ready, seq) heaps per engine
        self.busy_until = [None, None, None]
        self.running = []       # (end, engine, seq)
        self.outstanding = 0

    def add(self, engine, dur, deps, now):
        i = len(self.engine)
        self.engine.append(engine)
        self.dur.append(dur)
        self.children.append([])
        self.ready.append(None)
        self.start.append(None)
        self.end.append(None)
        self.done.append(False)
        self.outstanding += 1
        n = 0
        for d in set(deps):
            if d is not None and not self.done[d]:
                self.children[d].append(i)
                n += 1
        self.pending.append(n)
        if n == 0:
            self._become_ready(i, now)
        return i

    def _become_ready(self, i, now):
        stack = [i]
        while stack:
            j = stack.pop()
            self.ready[j] = now
            if self.engine[j] < 0:          # marker: completes instantly
                self.start[j] = self.end[j] = now
                self.done[j] = True
                self.outstanding -= 1
                for c in self.children[j]:
                    self.pending[c] -= 1
                    if self.pending[c] == 0:
                        stack.append(c)
            else:
                heapq.heappush(self.queues[self.engine[j]], (now, j))

    def complete_until(self, now):
        while self.running and self.running[0][0] == now:
            _, e, j = heapq.heappop(self.running)
            self.busy_until[e] = None
            self.done[j] = True
            self.outstanding -= 1
            for c in self.children[j]:
                self.pending[c] -= 1
                if self.pending[c] == 0:
                    self._become_ready(c, now)

    def dispatch(self, now):
        for e in range(3):
            if self.busy_until[e] is None and self.queues[e]:
                _, j = heapq.heappop(self.queues[e])
                self.start[j] = now
                self.end[j] = now + self.dur[j]
                self.busy_until[e] = self.end[j]
                heapq.heappush(self.running, (self.end[j], e, j))


def simulate(trace):
    calls = _parse(trace)
    dev = Device()
    last = {}               # stream -> last item
    record = {}             # event -> latest record item
    nonblocking = set()
    dirty = set()           # blocking streams with items since the last default-stream item
    names = []
    h, pc, now = 0, 0, 0
    blocked = None          # ("item", i) or ("all",)

    def satisfied(cond):
        if cond[0] == "all":
            return dev.outstanding == 0
        return cond[1] is None or dev.done[cond[1]]

    def enqueue(stream, engine, dur, extra=None):
        deps = [last.get(stream), extra]
        if stream == 0:
            deps.extend(last[s] for s in dirty)
            dirty.clear()
        elif stream not in nonblocking:
            deps.append(last.get(0))
            dirty.add(stream)
        i = dev.add(engine, dur, deps, now)
        last[stream] = i
        return i

    while True:
        dev.complete_until(now)
        if blocked is not None and satisfied(blocked):
            blocked = None
            h = now
        while blocked is None and pc < len(calls) and h == now:
            c = calls[pc]
            pc += 1
            kind = c[0]
            if kind == "OP":
                names.append((c[1], enqueue(c[2], c[3], c[4])))
            elif kind == "HOST":
                h += c[1]
            elif kind == "RECORD":
                record[c[1]] = enqueue(c[2], -1, 0)
            elif kind == "WAIT":
                enqueue(c[2], -1, 0, record.get(c[1]))
            elif kind == "CREATE":
                if c[2]:
                    nonblocking.add(c[1])
            else:
                if kind == "SYNC":
                    cond = ("item", last.get(c[1]))
                elif kind == "EVSYNC":
                    cond = ("item", record.get(c[1]))
                else:
                    cond = ("all",)
                if not satisfied(cond):
                    blocked = cond
        dev.dispatch(now)
        nxt = []
        if dev.running:
            nxt.append(dev.running[0][0])
        if blocked is None and pc < len(calls):
            nxt.append(h)
        if not nxt:
            break
        now = min(nxt)

    ops, busy, makespan = {}, [0, 0, 0], 0
    for name, i in names:
        ops[name] = [dev.start[i], dev.end[i]]
        busy[dev.engine[i]] += dev.dur[i]
        makespan = max(makespan, dev.end[i])
    return {"ops": ops, "makespan": makespan,
            "busy": dict(zip(ENGINE_NAMES, busy)), "host": h}
