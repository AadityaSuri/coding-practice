#!/usr/bin/env python3
"""Run your solution against a problem's tests, level by level, and log progress.

Usage:
    python runner.py problems/<id>              test up to your current level (cumulative), log it
    python runner.py problems/<id> --level 2    test levels 1..2 regardless of progress
    python runner.py problems/<id> --only 1     test just level 1 (never logged)
    python runner.py problems/<id> --visible    only the visible examples, not logged
    python runner.py problems/<id> --no-record  don't write progress.json
    python runner.py problems/<id> --bad "why"  mark the problem as broken (excluded from stats)
    python runner.py problems/<id> --profile    time yours vs the reference on growing inputs
    python runner.py problems/<id> --coverage   lines of solution.py no test executes
    python runner.py problems/<id> --rate 3 4 "comment"   rate difficulty and fun (1-5)
    python runner.py problems/<id> --redo       archive a solved problem and start over

Your "current level" is the first level you haven't passed. Running it also re-runs
every earlier level, since later changes can break earlier behaviour. Passing all
tests up to the current level unlocks the next one: open levelN.md then.

The TUI (practice.py) uses the same functions. Standard library only. Each test runs
in its own subprocess, so a hang or crash in one test can't take down the rest.
Anything your solution prints is captured and shown with failures.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROGRESS = ROOT / "progress.json"
SHOW_LIMIT = 400
STDOUT_LIMIT = 4000


# --------------------------------------------------------------------------
# child: import a solution, execute one input, print JSON
# --------------------------------------------------------------------------
def _load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(path).parent))
    spec.loader.exec_module(mod)
    return mod


class _PrintCapture(io.StringIO):
    """Captures print() output; also copies it to a file so it survives the process being killed (timeouts)."""

    def __init__(self, path=None):
        super().__init__()
        self.fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600) if path else None
        self.copied = 0

    def write(self, s):
        if self.fd is not None and self.copied < STDOUT_LIMIT:
            chunk = s[:STDOUT_LIMIT - self.copied]
            os.write(self.fd, chunk.encode("utf-8", "replace"))
            self.copied += len(chunk)
        return super().write(s)


def _solution_frames(e, tb, solution_path):
    """The traceback frames inside the solution file, outermost first: [{line, func, code}]."""
    target = Path(solution_path).resolve()

    def same(f):
        try:
            return f and Path(f).resolve() == target
        except OSError:
            return False
    frames = [{"line": fr.lineno, "func": fr.name, "code": (fr.line or "").strip()}
              for fr in tb if same(fr.filename)]
    if isinstance(e, SyntaxError) and same(e.filename) and e.lineno:
        frames.append({"line": e.lineno, "func": "<module>", "code": (e.text or "").strip()})
    if len(frames) > 12:                     # deep recursion: keep both ends
        frames = frames[:3] + [{"skipped": len(frames) - 10}] + frames[-7:]
    return frames


def format_trace(trace):
    out = []
    for fr in trace:
        if "skipped" in fr:
            out.append(f"... {fr['skipped']} more frames ...")
        else:
            out.append(f"line {fr['line']} in {fr['func']}: {fr['code']}")
    return out


def _execute(meta, mod, test_input, problem_dir):
    mode = meta.get("mode", "function")
    if mode == "function":
        fn = getattr(mod, meta["entry"], None)
        if fn is None:
            raise LookupError(f"function '{meta['entry']}' not found in solution.py")
        return fn(*test_input)
    if mode == "class":
        cls = getattr(mod, meta["entry"], None)
        if cls is None:
            raise LookupError(f"class '{meta['entry']}' not found in solution.py")
        ops = test_input
        start = 0
        if ops and ops[0][0] == "__init__":
            obj = cls(*ops[0][1:])
            start = 1
        else:
            obj = cls()
        out = [None] * start
        for i in range(start, len(ops)):
            name, *args = ops[i]
            method = getattr(obj, name, None)
            if method is None:
                raise LookupError(f"op #{i}: method '{name}' not found on {meta['entry']}")
            out.append(method(*args))
        return out
    if mode == "custom":
        harness = _load_module(Path(problem_dir) / "harness.py", "harness")
        return harness.run(mod, test_input)
    raise ValueError(f"unknown mode {mode}")


def _peak_rss_kb():
    try:
        import resource
    except ImportError:  # Windows
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak // 1024 if sys.platform == "darwin" else peak  # macOS reports bytes, Linux KB


def _child(problem_dir, solution_path, coverage=False):
    sys.setrecursionlimit(100000)
    try:
        threading.stack_size(256 * 1024 * 1024)
    except (ValueError, RuntimeError):
        pass
    meta = json.loads((Path(problem_dir) / "meta.json").read_text())
    test_input = json.loads(sys.stdin.read())
    real_stdout = sys.stdout
    captured = _PrintCapture(os.environ.get("PRACTICE_PRINTS"))
    result = {}
    lines = set()
    target = str(Path(solution_path).resolve())

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != target:
            return None  # don't trace other files' frames line by line
        if event == "line":
            lines.add(frame.f_lineno)
        return tracer

    base_kb = _peak_rss_kb()

    def work():
        if coverage:
            sys.settrace(tracer)
        try:
            with contextlib.redirect_stdout(captured):
                mod = _load_module(solution_path, "solution")
                t0 = time.perf_counter()
                out = _execute(meta, mod, test_input, problem_dir)
                result["elapsed"] = time.perf_counter() - t0
            result["out"] = out
        except BaseException as e:  # noqa: BLE001
            import traceback
            tb = traceback.extract_tb(e.__traceback__)
            where = ""
            for fr in reversed(tb):
                if Path(fr.filename).name == Path(solution_path).name:
                    where = f" (line {fr.lineno})"
                    break
            result["error"] = f"{type(e).__name__}: {e}{where}"
            result["trace"] = _solution_frames(e, tb, solution_path)
        finally:
            if coverage:
                sys.settrace(None)

    t = threading.Thread(target=work)
    t.start()
    t.join()
    peak_kb = _peak_rss_kb()
    if base_kb is not None and peak_kb is not None:
        result["mem_kb"] = max(0, peak_kb - base_kb)
    if coverage:
        result["lines"] = sorted(lines)
    text = captured.getvalue()
    if text:
        result["stdout"] = text if len(text) <= STDOUT_LIMIT else text[:STDOUT_LIMIT] + "\n... (truncated)"

    def default(o):
        if isinstance(o, (set, frozenset)):
            return sorted(o)
        if isinstance(o, tuple):
            return list(o)
        raise TypeError(f"not JSON serializable: {type(o).__name__}")

    try:
        real_stdout.write(json.dumps(result, default=default))
    except (TypeError, ValueError) as e:
        real_stdout.write(json.dumps({"error": f"return value not JSON-serializable: {e}",
                                      "stdout": result.get("stdout", "")}))


# --------------------------------------------------------------------------
# comparison
# --------------------------------------------------------------------------
def _norm(x):
    if isinstance(x, (list, tuple)):
        return [_norm(v) for v in x]
    if isinstance(x, dict):
        return {str(k): _norm(v) for k, v in x.items()}
    return x


def _float_eq(a, b, tol=1e-6):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tol * max(1.0, abs(b))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_float_eq(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_float_eq(a[k], b[k], tol) for k in a)
    return a == b


def _one_equal(a, b, mode):
    if mode == "exact":
        return a == b
    if mode == "unordered":
        if not (isinstance(a, list) and isinstance(b, list)):
            return a == b
        return sorted(a, key=json.dumps) == sorted(b, key=json.dumps)
    if mode == "float":
        return _float_eq(a, b)
    raise ValueError(f"unknown compare mode {mode}")


def equal(a, b, mode="exact", class_mode=False):
    a, b = _norm(a), _norm(b)
    if class_mode:
        if not (isinstance(a, list) and isinstance(b, list)) or len(a) != len(b):
            return False
        return all(_one_equal(x, y, mode) for x, y in zip(a, b))
    return _one_equal(a, b, mode)


def first_op_mismatch(meta, got, expected):
    """Class mode: index of the first differing op output (or the shorter length)."""
    n = min(len(got), len(expected))
    for i in range(n):
        if not equal(got[i], expected[i], meta.get("compare", "exact")):
            return i
    return n


# --------------------------------------------------------------------------
# running
# --------------------------------------------------------------------------
def run_one(problem_dir, solution_path, meta, test_input, limit=None, coverage=False):
    """Execute one input in a subprocess.

    Returns {"out"|"error", "elapsed", "stdout", "mem_kb", "timeout", ["lines" with coverage]}.
    mem_kb is the approximate peak memory your code added (process max RSS growth).
    """
    limit = meta["time_limit_s"] if limit is None else limit
    import tempfile
    fd, prints = tempfile.mkstemp(prefix="practice-prints-")
    os.close(fd)
    try:
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--child-cov" if coverage else "--child",
             str(problem_dir), str(solution_path)],
            input=json.dumps(test_input), capture_output=True, text=True, timeout=limit + 2,
            env={**os.environ, "PRACTICE_PRINTS": prints},
        )
    except subprocess.TimeoutExpired:
        res = {"error": f"killed after {limit + 2:.0f}s", "timeout": True, "elapsed": None}
        text = Path(prints).read_text(errors="replace")
        if text:
            res["stdout"] = text + ("\n... (truncated)" if len(text) >= STDOUT_LIMIT else "")
        return res
    finally:
        try:
            os.unlink(prints)
        except OSError:
            pass
    try:
        res = json.loads(proc.stdout)
    except json.JSONDecodeError:
        err = (proc.stderr or "no output").strip().splitlines()
        return {"error": err[-1] if err else "crashed", "elapsed": None}
    res.setdefault("elapsed", None)
    if res["elapsed"] is not None and res["elapsed"] > limit:
        res["timeout"] = True
    return res


def run_tests(problem_dir, solution_path, meta, tests, on_result=None):
    """One dict per test: status (pass/fail/tle/error), elapsed, got, error, stdout."""
    class_mode = meta.get("mode") == "class"
    results = []
    for test in tests:
        res = run_one(problem_dir, solution_path, meta, test["input"])
        base = {"elapsed": res.get("elapsed"), "got": res.get("out"), "stdout": res.get("stdout", ""),
                "trace": res.get("trace") or [],
                "mem_kb": res.get("mem_kb")}
        mem_limit = meta.get("memory_limit_mb")
        if mem_limit and res.get("mem_kb") is not None and res["mem_kb"] > mem_limit * 1024 and "error" not in res:
            r = {**base, "status": "mle", "error": f"~{res['mem_kb'] / 1024:.0f} MB > {mem_limit} MB memory limit"}
        elif res.get("timeout"):
            r = {**base, "status": "tle",
                 "error": res.get("error") or f"{res['elapsed']:.2f}s > {meta['time_limit_s']}s"}
        elif "error" in res:
            r = {**base, "status": "error", "error": res["error"]}
        elif equal(res["out"], test["expected"], meta.get("compare", "exact"), class_mode):
            r = {**base, "status": "pass", "error": None}
        else:
            r = {**base, "status": "fail", "error": None}
        results.append(r)
        if on_result:
            on_result(r)
    return results


def load_meta(pdir):
    return json.loads((Path(pdir) / "meta.json").read_text())


def load_level(pdir, level):
    return json.loads((Path(pdir) / "tests" / f"level{level}.json").read_text())


def evaluate(pdir, meta, target, visible_only=False, on_level=None, on_result=None, only=None):
    """Run levels 1..target (or just level `only`). Returns {"levels", "consecutive", "first_fail"}.

    Each level entry: {"level", "ok", "visible_status": [...], "parts": [{"label", "passed", "total", ...}]}.
    consecutive = highest L such that levels 1..L all pass (meaningless with `only`).
    on_level(level_entry) fires per level.
    """
    pdir = Path(pdir).resolve()
    sol = pdir / "solution.py"
    out = {"levels": [], "consecutive": 0, "first_fail": None}
    chain_ok = True
    for lvl in ([only] if only else range(1, target + 1)):
        suite = load_level(pdir, lvl)
        parts = [("visible", suite["visible"])] + ([] if visible_only else [("hidden", suite["hidden"])])
        entry = {"level": lvl, "ok": True, "parts": []}
        for label, tests in parts:
            res = run_tests(pdir, sol, meta, tests, on_result)
            mems = [r["mem_kb"] for r in res if r.get("mem_kb") is not None]
            part = {"label": label, "passed": sum(r["status"] == "pass" for r in res), "total": len(tests),
                    "tle": sum(r["status"] == "tle" for r in res), "error": sum(r["status"] == "error" for r in res),
                    "mle": sum(r["status"] == "mle" for r in res), "mem_kb_max": max(mems) if mems else None}
            entry["parts"].append(part)
            if label == "visible":
                entry["visible_status"] = [r["status"] for r in res]
            if part["passed"] < part["total"]:
                entry["ok"] = False
                if out["first_fail"] is None:
                    i = next(i for i, r in enumerate(res) if r["status"] != "pass")
                    out["first_fail"] = (lvl, label, i, tests[i], res[i])
        chain_ok = chain_ok and entry["ok"]
        if chain_ok:
            out["consecutive"] = lvl
        out["levels"].append(entry)
        if on_level:
            on_level(entry)
    return out


def format_mem(kb):
    if kb is None:
        return "n/a"
    return f"{kb / 1024:.1f} MB" if kb >= 1024 else "<1 MB"


def format_level(entry):
    bits = []
    for p in entry["parts"]:
        extra = [f"{p.get(k, 0)} {k}" for k in ("tle", "error", "mle") if p.get(k)]
        bits.append(f"{p['label']} {p['passed']}/{p['total']}" + (f" ({', '.join(extra)})" if extra else ""))
    mems = [p.get("mem_kb_max") for p in entry["parts"] if p.get("mem_kb_max") is not None]
    m = format_mem(max(mems)) if mems else None
    mem = f"   peak mem {'' if m.startswith('<') else '~'}{m}" if m else ""
    return f"level {entry['level']}: " + "   ".join(bits) + mem


# --------------------------------------------------------------------------
# progress
# --------------------------------------------------------------------------
def load_progress():
    if PROGRESS.exists():
        return json.loads(PROGRESS.read_text())
    return {"version": 2, "problems": {}}


def _save_progress(data):
    tmp = PROGRESS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(PROGRESS)


def _autosync(meta):
    """Commit + push progress.json and the problem's folder in the background (see autosync.py)."""
    try:
        import autosync
        return autosync.trigger([ROOT / "problems" / meta["id"]])
    except Exception:  # noqa: BLE001  - syncing must never break a test run
        return False


def _record(data, meta):
    now = int(time.time())
    return data["problems"].setdefault(meta["id"], {
        "id": meta["id"], "theme": meta["theme"], "tier": meta["tier"],
        "format": meta.get("format", "build"), "prefilled": meta.get("prefilled_levels", 0),
        "levels_total": meta["levels"], "levels_passed": 0, "attempts": 0,
        "first_run_ts": now, "last_ts": now, "level_pass_ts": {},
        "secs_to_full_pass": None, "bad": False,
    })


def problem_record(meta):
    return load_progress()["problems"].get(meta["id"])


def current_level(meta):
    """First level not yet passed. Levels given as already-working code (extend/callback) count as passed."""
    rec = problem_record(meta)
    passed = max(rec["levels_passed"] if rec else 0, meta.get("prefilled_levels", 0))
    return min(passed + 1, meta["levels"]), passed


MAX_RUNS_KEPT = 200


def record_run(meta, consecutive, pdir=None, result=None):
    """Log one full run: attempts, level passes, run history, and per-level solution snapshots.

    Snapshots: when a run passes a level for the first time, solution.py is copied to
    snapshots/level<N>.py so you can see how the design evolved (more versions per level can be
    saved on request: save_snapshot). Returns the updated record.
    """
    data = load_progress()
    rec = _record(data, meta)
    rec["attempts"] += 1
    now = int(time.time())
    rec["last_ts"] = now
    newly = []
    if consecutive > rec["levels_passed"]:
        for lvl in range(rec["levels_passed"] + 1, consecutive + 1):
            rec["level_pass_ts"].setdefault(str(lvl), now)
            newly.append(lvl)
        rec["levels_passed"] = consecutive
        if consecutive == meta["levels"] and rec["secs_to_full_pass"] is None:
            rec["secs_to_full_pass"] = now - rec["first_run_ts"]
    run = {"ts": now, "attempt": rec["attempts"], "consecutive": consecutive}
    if result is not None:
        run["levels"] = [[sum(p["passed"] for p in e["parts"]), sum(p["total"] for p in e["parts"])]
                         for e in result["levels"]]
    rec.setdefault("runs", []).append(run)
    rec["runs"] = rec["runs"][-MAX_RUNS_KEPT:]
    _save_progress(data)
    if pdir is not None and newly:
        snap_dir = Path(pdir) / "snapshots"
        snap_dir.mkdir(exist_ok=True)
        code = (Path(pdir) / "solution.py").read_text()
        for lvl in newly:
            if lvl > meta.get("prefilled_levels", 0) and not (snap_dir / f"level{lvl}.py").exists():
                (snap_dir / f"level{lvl}.py").write_text(code)
    _autosync(meta)
    return rec


SNAP_INDEX = "index.json"


def list_snapshots(pdir, meta=None):
    """Every saved snapshot, ordered by level then version:
    [{"path", "name", "level", "version", "label", "ts", "kind"}]. Version 1 of a level is
    snapshots/level<N>.py (saved automatically on the first pass); later versions are
    level<N>-<k>.py, saved on request (TUI S / runner --snapshot)."""
    import re
    d = Path(pdir) / "snapshots"
    if not d.is_dir():
        return []
    try:
        index = json.loads((d / SNAP_INDEX).read_text())
    except (OSError, ValueError):
        index = {}
    pass_ts = ((problem_record(meta) or {}).get("level_pass_ts") or {}) if meta else {}
    out = []
    for p in d.glob("level*.py"):
        m = re.fullmatch(r"level(\d+)(?:-(\d+))?\.py", p.name)
        if not m:
            continue
        lvl, ver = int(m.group(1)), int(m.group(2) or 1)
        info = index.get(p.name, {})
        out.append({"path": p, "name": p.name, "level": lvl, "version": ver, "label": info.get("label", ""),
                    "ts": info.get("ts") or (pass_ts.get(str(lvl)) if ver == 1 else None) or int(p.stat().st_mtime),
                    "kind": info.get("kind", "first pass" if ver == 1 else "saved")})
    return sorted(out, key=lambda x: (x["level"], x["version"]))


def save_snapshot(meta, pdir, level, label=""):
    """Save solution.py as another version of `level`'s snapshot. Returns (name or None, message)."""
    pdir = Path(pdir)
    d = pdir / "snapshots"
    d.mkdir(exist_ok=True)
    code = (pdir / "solution.py").read_text()
    same_level = [s for s in list_snapshots(pdir, meta) if s["level"] == level]
    for s in same_level:
        if s["path"].read_text() == code:
            return None, f"identical to level {level} v{s['version']}" + (f" ({s['label']})" if s["label"] else "")
    ver = max([s["version"] for s in same_level], default=0) + 1
    name = f"level{level}.py" if ver == 1 else f"level{level}-{ver}.py"
    (d / name).write_text(code)
    try:
        index = json.loads((d / SNAP_INDEX).read_text())
    except (OSError, ValueError):
        index = {}
    index[name] = {"level": level, "ts": int(time.time()), "label": label.strip(), "kind": "saved"}
    (d / SNAP_INDEX).write_text(json.dumps(index, indent=2) + "\n")
    _autosync(meta)
    return name, f"saved as level {level} v{ver}" + (f" ({label.strip()})" if label.strip() else "")


def snapshot_current(meta, pdir, label="", on_level=None):
    """Verify which levels the current solution passes (a full, unlogged run) and save it as a new
    snapshot version of the highest one. Returns (name or None, message)."""
    cur, passed = current_level(meta)
    target = meta["levels"] if passed >= meta["levels"] else cur
    result = evaluate(pdir, meta, target, on_level=on_level)
    level = result["consecutive"]
    if level < 1:
        return None, "it doesn't pass level 1 yet, so there's nothing to snapshot"
    return save_snapshot(meta, pdir, level, label)


def record_timed_session(meta, session):
    """Append a finished timed-mode session {start, minutes, end, levels_at_start, levels_at_end}."""
    data = load_progress()
    rec = _record(data, meta)
    rec.setdefault("timed_sessions", []).append(session)
    _save_progress(data)
    _autosync(meta)
    return rec


def record_rating(meta, difficulty, fun, comment=""):
    data = load_progress()
    rec = _record(data, meta)
    rec["rating"] = {"difficulty": int(difficulty), "fun": int(fun), "comment": comment.strip(),
                     "ts": int(time.time())}
    _save_progress(data)
    _autosync(meta)
    return rec


ATTEMPT_FILES = ("solution.py", "notes.md", "answers.md", "hints.md", "qa.md", "REVIEW.md", "interview.md",
                 "clarifications.md")


def start_redo(meta, pdir):
    """Archive a solved problem's work to attempts/attemptN/ and reset it to its starting code."""
    import shutil
    pdir = Path(pdir)
    data = load_progress()
    rec = data["problems"].get(meta["id"])
    if not rec or rec["levels_passed"] < meta["levels"]:
        raise ValueError("only fully solved problems can be redone")
    prev = rec.setdefault("previous_attempts", [])
    n = len(prev) + 1
    dest = pdir / "attempts" / f"attempt{n}"
    dest.mkdir(parents=True, exist_ok=True)
    for name in ATTEMPT_FILES:
        if (pdir / name).exists():
            shutil.move(str(pdir / name), str(dest / name))
    if (pdir / "snapshots").is_dir():
        shutil.move(str(pdir / "snapshots"), str(dest / "snapshots"))
    shutil.copy(pdir / "_ref" / "starter.py", pdir / "solution.py")
    summary = {k: rec.get(k) for k in ("levels_passed", "levels_total", "attempts", "first_run_ts", "level_pass_ts",
                                        "secs_to_full_pass", "runs", "hints", "qa", "rating", "timed_sessions",
                                        "prefilled")}
    summary["attempt"] = n
    prev.append(summary)
    rec.setdefault("first_attempt", summary)
    now = int(time.time())
    rec.update(levels_passed=0, attempts=0, first_run_ts=now, last_ts=now, level_pass_ts={}, secs_to_full_pass=None,
               runs=[], hints=[], qa=[], timed_sessions=[], redo=n + 1)
    rec.pop("rating", None)
    _save_progress(data)
    _autosync(meta)
    return n


def mark_bad(meta, reason):
    data = load_progress()
    rec = _record(data, meta)
    rec["bad"], rec["bad_reason"] = True, reason
    _save_progress(data)
    _autosync(meta)


# --------------------------------------------------------------------------
# analysis: coverage and complexity profiling
# --------------------------------------------------------------------------
def executable_lines(source):
    """Line numbers that hold executable code (from the compiled code objects)."""
    import dis
    lines = set()
    stack = [compile(source, "solution.py", "exec")]
    while stack:
        code = stack.pop()
        for _, ln in dis.findlinestarts(code):
            if ln:
                lines.add(ln)
        stack.extend(c for c in code.co_consts if hasattr(c, "co_code"))
    return lines


def coverage(pdir, meta, target, on_test=None):
    """Which lines of solution.py the tests for levels 1..target execute.

    Uses visible, edge, small and medium tests (large ones are too slow under tracing).
    Returns {"executable", "executed", "missed", "pct", "tests", "errors"}.
    """
    pdir = Path(pdir).resolve()
    sol = pdir / "solution.py"
    src = sol.read_text()
    try:
        execable = executable_lines(src)
    except SyntaxError as e:
        return {"error": f"solution.py doesn't compile: {e}"}
    executed, n, errors = set(), 0, 0
    limit = max(10, meta["time_limit_s"] * 10)
    for lvl in range(1, target + 1):
        suite = load_level(pdir, lvl)
        for t in suite["visible"] + [t for t in suite["hidden"] if t.get("kind") != "large"]:
            res = run_one(pdir, sol, meta, t["input"], limit=limit, coverage=True)
            executed |= set(res.get("lines", []))
            n += 1
            errors += "error" in res
            if on_test:
                on_test(n)
    missed = sorted(execable - executed)
    pct = 100.0 * len(execable & executed) / max(1, len(execable))
    return {"executable": sorted(execable), "executed": sorted(executed), "missed": missed, "pct": pct,
            "tests": n, "errors": errors}


def format_ranges(nums):
    out, start, prev = [], None, None
    for x in nums:
        if start is None:
            start = prev = x
        elif x == prev + 1:
            prev = x
        else:
            out.append(f"{start}-{prev}" if start != prev else f"{start}")
            start = prev = x
    if start is not None:
        out.append(f"{start}-{prev}" if start != prev else f"{start}")
    return ", ".join(out)


def _slope(points):
    """Least-squares slope of log(t) against log(n), ignoring timings below the noise floor."""
    import math
    pts = [(math.log(n), math.log(t)) for n, t in points if t is not None and t >= 0.004 and n > 0]
    if len(pts) < 2:
        return None
    mx = sum(x for x, _ in pts) / len(pts)
    my = sum(y for _, y in pts) / len(pts)
    den = sum((x - mx) ** 2 for x, _ in pts)
    return sum((x - mx) * (y - my) for x, y in pts) / den if den else None


def classify_slope(k):
    if k is None:
        return "too fast to measure (all runs under a few ms)"
    if k < 0.35:
        return "flat: O(1) or O(log n) in this range"
    if k < 1.3:
        return "about linear: O(n) or O(n log n)"
    if k < 1.75:
        return f"between linear and quadratic (~n^{k:.1f})"
    if k < 2.4:
        return "about quadratic: O(n^2)"
    return f"worse than quadratic (~n^{k:.1f})"


def profile(pdir, meta, level, on_point=None, max_seconds=15):
    """Time your solution and the reference on inputs of growing size (gen_tests.scaled)."""
    pdir = Path(pdir).resolve()
    gen = _load_module(pdir / "_ref" / "gen_tests.py", "gen_tests_profile")
    if not hasattr(gen, "scaled"):
        return {"error": "this problem's generator has no scaled(); profiling isn't available"}
    import random
    max_n = int(meta.get("profile_max_n") or 10000)
    sizes = sorted({max(1, max_n // d) for d in (128, 64, 32, 16, 8, 4, 2, 1)})
    rng = random.Random(f"profile/{meta['id']}/{level}")
    points, mine_dead = [], False
    for n in sizes:
        inp = gen.scaled(rng, level, n)
        best = {}
        for who, path in (("ref", pdir / "_ref" / "reference.py"), ("mine", pdir / "solution.py")):
            if who == "mine" and mine_dead:
                best[who] = {"skipped": True}
                continue
            runs = []
            for _ in range(2):
                r = run_one(pdir, path, meta, inp, limit=max_seconds)
                runs.append(r)
                if "error" in r or (r.get("elapsed") or 0) > 0.1:
                    break
            ok_runs = [r for r in runs if "error" not in r and not r.get("timeout")]
            best[who] = min(ok_runs, key=lambda r: r["elapsed"]) if ok_runs else runs[-1]
        mine, ref = best["mine"], best["ref"]
        point = {"n": n, "ref_t": ref.get("elapsed"), "ref_mem": ref.get("mem_kb")}
        if mine.get("skipped"):
            point["status"] = "skipped (previous size timed out)"
        elif mine.get("timeout"):
            point["status"] = f"over {max_seconds}s"
            mine_dead = True
        elif "error" in mine:
            point["status"] = "error: " + mine["error"]
            mine_dead = True
        else:
            point["t"], point["mem"] = mine["elapsed"], mine.get("mem_kb")
            point["status"] = "ok" if "out" in ref and equal(mine["out"], ref["out"], meta.get("compare", "exact"),
                                                            meta.get("mode") == "class") else "wrong answer"
        points.append(point)
        if on_point:
            on_point(point)
    k_mine = _slope([(p["n"], p.get("t")) for p in points])
    k_ref = _slope([(p["n"], p.get("ref_t")) for p in points])
    common = [p for p in points if p.get("t") and p.get("ref_t")]
    ratio = common[-1]["t"] / common[-1]["ref_t"] if common else None
    verdict = classify_slope(k_mine)
    timed_out = next((p["n"] for p in points if p["status"].startswith("over")), None)
    measured = sum(1 for p in points if p.get("t") is not None and p["t"] >= 0.004)
    if timed_out:
        verdict = (f"{classify_slope(k_mine)} over the sizes that finished; exceeded {max_seconds}s at n={timed_out}"
                   if k_mine is not None else f"too slow to fit: exceeded {max_seconds}s at n={timed_out}")
    elif k_mine is not None and measured < 3:
        verdict += " (rough: few measurable sizes)"
    return {"level": level, "points": points, "slope": k_mine, "ref_slope": k_ref,
            "verdict": verdict, "ref_verdict": classify_slope(k_ref), "ratio": ratio,
            "ratio_n": common[-1]["n"] if common else None,
            "intended": (meta.get("complexity") or {}).get(str(level))}


def format_profile(res):
    if "error" in res:
        return [res["error"]]
    lines = [f"level {res['level']}: {'n':>9} {'yours':>10} {'reference':>10} {'mem':>9}  status"]
    for p in res["points"]:
        t = f"{p['t'] * 1000:.1f} ms" if p.get("t") is not None else "-"
        rt = f"{p['ref_t'] * 1000:.1f} ms" if p.get("ref_t") is not None else "-"
        lines.append(f"{'':9}{p['n']:>9} {t:>10} {rt:>10} {format_mem(p.get('mem')):>9}  {p['status']}")
    k = res["slope"]
    lines.append(f"yours:     {res['verdict']}" + (f" (slope {k:.2f})" if k is not None else ""))
    rk = res["ref_slope"]
    lines.append(f"reference: {res['ref_verdict']}" + (f" (slope {rk:.2f})" if rk is not None else ""))
    if res.get("intended"):
        lines.append(f"intended:  {res['intended']}")
    if res.get("ratio"):
        lines.append(f"at n={res['ratio_n']} yours takes {res['ratio']:.1f}x the reference's time")
    return lines


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------
def short(x, limit=SHOW_LIMIT):
    s = json.dumps(x)
    return s if len(s) <= limit else s[:limit] + f"... ({len(s)} chars)"


def format_failure(meta, level, label, idx, test, r):
    lines = [f"first failure: level {level} {label} #{idx + 1} [{r['status']}]"]
    if r["error"]:
        lines.append(f"  detail:   {r['error']}")
    if r.get("trace"):
        lines.append("  traceback (solution.py, innermost last):")
        lines += ["    " + ln for ln in format_trace(r["trace"])]
    if meta.get("mode") == "class" and r["status"] == "fail" and isinstance(r["got"], list):
        ops, exp, got = test["input"], test["expected"], r["got"]
        bad = first_op_mismatch(meta, got, exp)
        lo = max(0, bad - 5)
        lines.append(f"  ops {lo}..{bad} (of {len(ops)}):")
        for i in range(lo, min(bad + 1, len(ops))):
            mark = ">>" if i == bad else "  "
            lines.append(f"   {mark} {i}: {short(ops[i])} -> {short(got[i]) if i < len(got) else '<missing>'}")
        if bad < len(exp):
            lines.append(f"  expected at op {bad}: {short(exp[bad])}")
        else:
            lines.append(f"  output length {len(got)} != expected {len(exp)}")
    else:
        lines.append(f"  input:    {short(test['input'])}")
        if r["status"] in ("fail", "tle") and r["got"] is not None:
            lines.append(f"  got:      {short(r['got'])}")
        if r["status"] == "fail":
            lines.append(f"  expected: {short(test['expected'])}")
    if r.get("stdout"):
        lines.append("  your prints:")
        printed = r["stdout"].rstrip().splitlines()
        lines += ["    " + ln for ln in printed[:40]]
        if len(printed) > 40:
            lines.append(f"    ... {len(printed) - 40} more lines")
    return "\n".join(lines)


def after_run_messages(meta, rec, consecutive, target, problem_path):
    try:
        import autosync
        auto = autosync.enabled()
    except Exception:  # noqa: BLE001
        auto = False
    rel = Path(problem_path).resolve().relative_to(ROOT).as_posix()
    manual = f"git add {rel} progress.json && git commit -m 'solve {meta['id']}' && git push"
    if rec["levels_passed"] == meta["levels"]:
        msgs = ["Problem complete."]
        if (Path(problem_path) / "followups.md").exists():
            msgs.append("Design follow-ups: press a in the TUI for a short live interview on them (reviewed with your "
                        "code), or python interview.py followups <folder>.")
        msgs.append("Your solution and progress are being pushed in the background, so the next scheduled run can "
                    "review it." if auto else f"Commit your work so it can be reviewed and reused:\n  {manual}")
        return msgs
    msgs = []
    if consecutive == target and target < meta["levels"]:
        msgs.append(f"Level {target + 1} unlocked: open level{target + 1}.md")
    msgs.append(f"logged: attempt {rec['attempts']}, levels passed {rec['levels_passed']}/{meta['levels']}. "
                + ("Pushed automatically in the background." if auto else "Commit and push progress.json and your solution."))
    return msgs


def main():
    if len(sys.argv) >= 4 and sys.argv[1] in ("--child", "--child-cov"):
        _child(sys.argv[2], sys.argv[3], coverage=sys.argv[1] == "--child-cov")
        return

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("problem_dir")
    ap.add_argument("--level", type=int)
    ap.add_argument("--only", type=int, metavar="N", help="run just level N's tests (never logged)")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--no-record", action="store_true")
    ap.add_argument("--bad", metavar="REASON")
    ap.add_argument("--profile", action="store_true", help="time your solution vs the reference on growing inputs")
    ap.add_argument("--coverage", action="store_true", help="show lines of solution.py the tests never run")
    ap.add_argument("--rate", nargs="+", metavar=("DIFFICULTY", "FUN"),
                    help="rate the problem: difficulty 1-5, fun 1-5, optional comment")
    ap.add_argument("--redo", action="store_true", help="archive a solved problem and start it again from scratch")
    ap.add_argument("--snapshot", nargs="?", const="", metavar="LABEL",
                    help="save solution.py as another snapshot version of the highest level it passes")
    args = ap.parse_args()

    pdir = Path(args.problem_dir).resolve()
    meta = load_meta(pdir)

    if args.bad:
        mark_bad(meta, args.bad)
        print(f"Marked {meta['id']} as bad.")
        return
    if args.rate:
        if len(args.rate) < 2 or not all(x.isdigit() and 1 <= int(x) <= 5 for x in args.rate[:2]):
            sys.exit("usage: --rate DIFFICULTY FUN [comment...]  (both 1-5)")
        record_rating(meta, args.rate[0], args.rate[1], " ".join(args.rate[2:]))
        print("Thanks, rating saved.")
        return
    if args.snapshot is not None:
        print("checking which levels this solution passes (not logged)...")
        name, msg = snapshot_current(meta, pdir, args.snapshot)
        print(("Snapshot " if name else "Not saved: ") + msg + (f"  ->  snapshots/{name}" if name else ""))
        return
    if args.redo:
        n = start_redo(meta, pdir)
        print(f"Archived attempt {n} to attempts/attempt{n}/ and reset solution.py. Good luck on attempt {n + 1}.")
        return
    if args.profile or args.coverage:
        cur, _ = current_level(meta)
        lvl = args.level or cur
        if args.profile:
            print(f"profiling level {lvl} (inputs up to n={meta.get('profile_max_n', 10000)})...")
            res = profile(pdir, meta, lvl)
            print("\n".join(format_profile(res)))
        if args.coverage:
            res = coverage(pdir, meta, lvl)
            if "error" in res:
                sys.exit(res["error"])
            print(f"coverage over {res['tests']} tests (levels 1..{lvl}): {res['pct']:.0f}% of lines executed")
            if res["missed"]:
                print("never executed: lines " + format_ranges(res["missed"]))
        return

    cur, passed_before = current_level(meta)
    target = args.level or cur
    if not 1 <= target <= meta["levels"]:
        sys.exit(f"level must be 1..{meta['levels']}")

    if args.only:
        if not 1 <= args.only <= meta["levels"]:
            sys.exit(f"level must be 1..{meta['levels']}")
        print(f"{meta['title']}: level {args.only} only (not logged)")
        res = evaluate(pdir, meta, args.only, args.visible, only=args.only,
                       on_level=lambda e: print("  " + format_level(e)))
        if res["first_fail"]:
            print("\n" + format_failure(meta, *res["first_fail"]))
        return

    fmt = meta.get("format", "build")
    print(f"{meta['title']}  [{meta['theme']}, tier {meta['tier']}/5, {fmt}]  "
          f"testing levels 1..{target} of {meta['levels']}")
    if (pdir / "THEORY.md").exists() and passed_before <= meta.get("prefilled_levels", 0):
        print("  (this problem has a THEORY.md: read it before starting)")

    result = evaluate(pdir, meta, target, args.visible, on_level=lambda e: print("  " + format_level(e)))
    if result["first_fail"]:
        print("\n" + format_failure(meta, *result["first_fail"]))
    if args.visible:
        return
    if result["consecutive"] == target:
        print(f"\nLevels 1..{target} pass.")
    if args.no_record:
        return
    rec = record_run(meta, result["consecutive"], pdir, result)
    print("\n".join(after_run_messages(meta, rec, result["consecutive"], target, pdir)))


if __name__ == "__main__":
    main()
