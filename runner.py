#!/usr/bin/env python3
"""Run your solution against a problem's tests, level by level, and log progress.

Usage:
    python runner.py problems/<id>              test up to your current level (cumulative), log it
    python runner.py problems/<id> --level 2    test levels 1..2 regardless of progress
    python runner.py problems/<id> --visible    only the visible examples, not logged
    python runner.py problems/<id> --no-record  don't write progress.json
    python runner.py problems/<id> --bad "why"  mark the problem as broken (excluded from stats)

Your "current level" is the first level you haven't passed. Running it also re-runs
every earlier level, since later changes can break earlier behaviour. Passing all
tests up to the current level unlocks the next one: open levelN.md then.

Standard library only. Each test runs in its own subprocess, so a hang or crash in
one test can't take down the rest.
"""
import argparse
import importlib.util
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROGRESS = ROOT / "progress.json"
SHOW_LIMIT = 400


# --------------------------------------------------------------------------
# child: import the solution, execute one test, print JSON
# --------------------------------------------------------------------------
def _load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(path).parent))
    spec.loader.exec_module(mod)
    return mod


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


def _child(problem_dir, solution_path):
    sys.setrecursionlimit(100000)
    try:
        threading.stack_size(256 * 1024 * 1024)
    except (ValueError, RuntimeError):
        pass
    meta = json.loads((Path(problem_dir) / "meta.json").read_text())
    test_input = json.loads(sys.stdin.read())
    result = {}

    def work():
        try:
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

    t = threading.Thread(target=work)
    t.start()
    t.join()

    def default(o):
        if isinstance(o, (set, frozenset)):
            return sorted(o)
        if isinstance(o, tuple):
            return list(o)
        raise TypeError(f"not JSON serializable: {type(o).__name__}")

    try:
        sys.stdout.write(json.dumps(result, default=default))
    except (TypeError, ValueError) as e:
        sys.stdout.write(json.dumps({"error": f"return value not JSON-serializable: {e}"}))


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


# --------------------------------------------------------------------------
# core
# --------------------------------------------------------------------------
def run_tests(problem_dir, solution_path, meta, tests):
    """One dict per test: status (pass/fail/tle/error), elapsed, got, error."""
    limit = meta["time_limit_s"]
    class_mode = meta.get("mode") == "class"
    results = []
    for test in tests:
        try:
            proc = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--child", str(problem_dir), str(solution_path)],
                input=json.dumps(test["input"]), capture_output=True, text=True, timeout=limit + 2,
            )
        except subprocess.TimeoutExpired:
            results.append({"status": "tle", "elapsed": None, "got": None, "error": f"killed after {limit + 2:.0f}s"})
            continue
        try:
            res = json.loads(proc.stdout)
        except json.JSONDecodeError:
            err = (proc.stderr or "no output").strip().splitlines()
            results.append({"status": "error", "elapsed": None, "got": None, "error": err[-1] if err else "crashed"})
            continue
        if "error" in res:
            results.append({"status": "error", "elapsed": None, "got": None, "error": res["error"]})
        elif res["elapsed"] > limit:
            results.append({"status": "tle", "elapsed": res["elapsed"], "got": res["out"],
                            "error": f"{res['elapsed']:.2f}s > {limit}s"})
        elif equal(res["out"], test["expected"], meta.get("compare", "exact"), class_mode):
            results.append({"status": "pass", "elapsed": res["elapsed"], "got": res["out"], "error": None})
        else:
            results.append({"status": "fail", "elapsed": res["elapsed"], "got": res["out"], "error": None})
    return results


def load_level(pdir, level):
    return json.loads((pdir / "tests" / f"level{level}.json").read_text())


# --------------------------------------------------------------------------
# progress
# --------------------------------------------------------------------------
def _load_progress():
    if PROGRESS.exists():
        return json.loads(PROGRESS.read_text())
    return {"version": 2, "problems": {}}


def _save_progress(data):
    tmp = PROGRESS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(PROGRESS)


def _record(data, meta):
    now = int(time.time())
    return data["problems"].setdefault(meta["id"], {
        "id": meta["id"], "theme": meta["theme"], "tier": meta["tier"],
        "format": meta.get("format", "build"), "prefilled": meta.get("prefilled_levels", 0),
        "levels_total": meta["levels"], "levels_passed": 0, "attempts": 0,
        "first_run_ts": now, "last_ts": now, "level_pass_ts": {},
        "secs_to_full_pass": None, "bad": False,
    })


def current_level(meta):
    """First level not yet passed. Levels given as already-working code (extend/callback) count as passed."""
    rec = _load_progress()["problems"].get(meta["id"])
    passed = max(rec["levels_passed"] if rec else 0, meta.get("prefilled_levels", 0))
    return min(passed + 1, meta["levels"]), passed


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------
def _short(x):
    s = json.dumps(x)
    return s if len(s) <= SHOW_LIMIT else s[:SHOW_LIMIT] + f"... ({len(s)} chars)"


def _show_failure(meta, level, label, idx, test, r):
    print(f"\nfirst failure: level {level} {label} #{idx + 1} [{r['status']}]")
    if r["error"]:
        print(f"  detail:   {r['error']}")
    if meta.get("mode") == "class" and r["status"] == "fail" and isinstance(r["got"], list):
        ops, exp, got = test["input"], test["expected"], r["got"]
        bad = next((i for i in range(min(len(exp), len(got))) if not equal(got[i], exp[i], meta.get("compare", "exact"))),
                   min(len(exp), len(got)))
        lo = max(0, bad - 5)
        print(f"  ops {lo}..{bad} (of {len(ops)}):")
        for i in range(lo, min(bad + 1, len(ops))):
            mark = ">>" if i == bad else "  "
            print(f"   {mark} {i}: {_short(ops[i])} -> {_short(got[i]) if i < len(got) else '<missing>'}")
        if bad < len(exp):
            print(f"  expected at op {bad}: {_short(exp[bad])}")
        else:
            print(f"  output length {len(got)} != expected {len(exp)}")
        return
    print(f"  input:    {_short(test['input'])}")
    if r["status"] in ("fail", "tle") and r["got"] is not None:
        print(f"  got:      {_short(r['got'])}")
    if r["status"] == "fail":
        print(f"  expected: {_short(test['expected'])}")


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "--child":
        _child(sys.argv[2], sys.argv[3])
        return

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("problem_dir")
    ap.add_argument("--level", type=int)
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--no-record", action="store_true")
    ap.add_argument("--bad", metavar="REASON")
    args = ap.parse_args()

    pdir = Path(args.problem_dir).resolve()
    meta = json.loads((pdir / "meta.json").read_text())

    if args.bad:
        data = _load_progress()
        rec = _record(data, meta)
        rec["bad"], rec["bad_reason"] = True, args.bad
        _save_progress(data)
        print(f"Marked {meta['id']} as bad. Commit and push progress.json.")
        return

    cur, passed_before = current_level(meta)
    target = args.level or cur
    if not 1 <= target <= meta["levels"]:
        sys.exit(f"level must be 1..{meta['levels']}")

    fmt = meta.get("format", "build")
    print(f"{meta['title']}  [{meta['theme']}, tier {meta['tier']}/5, {fmt}]  "
          f"testing levels 1..{target} of {meta['levels']}")
    if (pdir / "THEORY.md").exists() and passed_before <= meta.get("prefilled_levels", 0):
        print("  (this problem has a THEORY.md: read it before starting)")
    sol = pdir / "solution.py"
    first_fail = None
    consecutive = 0          # highest L such that levels 1..L all pass
    chain_ok = True
    for lvl in range(1, target + 1):
        suite = load_level(pdir, lvl)
        parts = [("visible", suite["visible"])] + ([] if args.visible else [("hidden", suite["hidden"])])
        line = []
        level_ok = True
        for label, tests in parts:
            res = run_tests(pdir, sol, meta, tests)
            ok = sum(r["status"] == "pass" for r in res)
            extra = [f"{sum(r['status'] == s for r in res)} {s}" for s in ("tle", "error")
                     if any(r["status"] == s for r in res)]
            line.append(f"{label} {ok}/{len(tests)}" + (f" ({', '.join(extra)})" if extra else ""))
            if ok < len(tests):
                level_ok = False
                if first_fail is None:
                    i = next(i for i, r in enumerate(res) if r["status"] != "pass")
                    first_fail = (lvl, label, i, tests[i], res[i])
        chain_ok = chain_ok and level_ok
        if chain_ok:
            consecutive = lvl
        print(f"  level {lvl}: " + "   ".join(line))

    if first_fail:
        _show_failure(meta, *first_fail)

    if args.visible:
        return

    if consecutive == target:
        print(f"\nLevels 1..{target} pass.")
    if args.no_record:
        return

    data = _load_progress()
    rec = _record(data, meta)
    rec["attempts"] += 1
    now = int(time.time())
    rec["last_ts"] = now
    if consecutive > rec["levels_passed"]:
        for lvl in range(rec["levels_passed"] + 1, consecutive + 1):
            rec["level_pass_ts"].setdefault(str(lvl), now)
        rec["levels_passed"] = consecutive
        if consecutive == meta["levels"] and rec["secs_to_full_pass"] is None:
            rec["secs_to_full_pass"] = now - rec["first_run_ts"]
    _save_progress(data)

    rel = Path(args.problem_dir).as_posix().rstrip("/")
    if rec["levels_passed"] == meta["levels"]:
        print("Problem complete.")
        if (pdir / "followups.md").exists():
            print("Design follow-ups: see followups.md; write your answers in answers.md (reviewed with your code).")
        print(f"Commit your work so it can be reviewed and reused:\n  git add {rel} progress.json && "
              f"git commit -m 'solve {meta['id']}' && git push")
    else:
        if consecutive == target and target < meta["levels"]:
            print(f"Level {target + 1} unlocked: open level{target + 1}.md")
        print(f"logged: attempt {rec['attempts']}, levels passed {rec['levels_passed']}/{meta['levels']}. "
              f"Commit and push progress.json (and your solution.py).")


if __name__ == "__main__":
    main()
