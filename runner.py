#!/usr/bin/env python3
"""Run your solution against a problem's tests and log the result.

Usage:
    python runner.py problems/<id>              full suite (visible + hidden), logged to progress.json
    python runner.py problems/<id> --visible    visible examples only, not logged
    python runner.py problems/<id> --no-record  full suite, not logged
    python runner.py problems/<id> --bad "why"  mark the problem as broken; excluded from your stats

Standard library only. Each test runs in its own subprocess so a hang or crash
in one test can't take down the rest.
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
SHOW_LIMIT = 300  # chars of any input/output printed on failure


# --------------------------------------------------------------------------
# child mode: import a solution file, call the function on one input, print JSON
# --------------------------------------------------------------------------
def _child(solution_path, function):
    sys.setrecursionlimit(100000)
    try:
        threading.stack_size(256 * 1024 * 1024)
    except (ValueError, RuntimeError):
        pass
    payload = json.loads(sys.stdin.read())
    result = {}

    def work():
        try:
            spec = importlib.util.spec_from_file_location("solution", solution_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fn = getattr(mod, function, None)
            if fn is None:
                result["error"] = f"function '{function}' not found in {Path(solution_path).name}"
                return
            t0 = time.perf_counter()
            out = fn(*payload["args"])
            result["elapsed"] = time.perf_counter() - t0
            result["out"] = out
        except BaseException as e:  # noqa: BLE001
            result["error"] = f"{type(e).__name__}: {e}"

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
    except TypeError as e:
        sys.stdout.write(json.dumps({"error": f"return value not serializable: {e}"}))


# --------------------------------------------------------------------------
# comparison
# --------------------------------------------------------------------------
def _norm(x):
    if isinstance(x, tuple):
        return [_norm(v) for v in x]
    if isinstance(x, list):
        return [_norm(v) for v in x]
    return x


def equal(a, b, mode="exact"):
    a, b = _norm(a), _norm(b)
    if mode == "exact":
        return a == b
    if mode == "unordered":
        try:
            return sorted(a, key=json.dumps) == sorted(b, key=json.dumps)
        except TypeError:
            return False
    if mode == "float":
        return _float_eq(a, b)
    raise ValueError(f"unknown compare mode: {mode}")


def _float_eq(a, b, tol=1e-6):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tol * max(1.0, abs(b))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_float_eq(x, y, tol) for x, y in zip(a, b))
    return a == b


# --------------------------------------------------------------------------
# core: run a list of tests against a solution file
# --------------------------------------------------------------------------
def run_tests(solution_path, function, tests, limit, compare="exact"):
    """Return one dict per test: status (pass/fail/tle/error), elapsed, got, error."""
    results = []
    for test in tests:
        try:
            proc = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--child", str(solution_path), function],
                input=json.dumps({"args": test["input"]}),
                capture_output=True,
                text=True,
                timeout=limit + 1.5,
            )
        except subprocess.TimeoutExpired:
            results.append({"status": "tle", "elapsed": None, "got": None, "error": f"killed after {limit + 1.5:.1f}s"})
            continue
        try:
            res = json.loads(proc.stdout)
        except json.JSONDecodeError:
            err = (proc.stderr or "no output").strip().splitlines()
            results.append({"status": "error", "elapsed": None, "got": None, "error": err[-1] if err else "crashed"})
            continue
        if "error" in res:
            results.append({"status": "error", "elapsed": None, "got": None, "error": res["error"]})
            continue
        elapsed = res["elapsed"]
        if elapsed > limit:
            results.append({"status": "tle", "elapsed": elapsed, "got": res["out"], "error": f"{elapsed:.2f}s > {limit}s"})
        elif equal(res["out"], test["expected"], compare):
            results.append({"status": "pass", "elapsed": elapsed, "got": res["out"], "error": None})
        else:
            results.append({"status": "fail", "elapsed": elapsed, "got": res["out"], "error": None})
    return results


def load_problem(problem_dir):
    pdir = Path(problem_dir).resolve()
    meta = json.loads((pdir / "meta.json").read_text())
    visible = json.loads((pdir / "tests" / "visible.json").read_text())
    hidden = json.loads((pdir / "tests" / "hidden.json").read_text())
    return pdir, meta, visible, hidden


# --------------------------------------------------------------------------
# progress log
# --------------------------------------------------------------------------
def _load_progress():
    if PROGRESS.exists():
        return json.loads(PROGRESS.read_text())
    return {"version": 1, "problems": {}}


def _save_progress(data):
    tmp = PROGRESS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(PROGRESS)


def _now():
    return int(time.time())


def record_attempt(meta, passed, total, solved):
    data = _load_progress()
    rec = data["problems"].setdefault(
        meta["id"],
        {
            "id": meta["id"],
            "topic": meta["topic"],
            "difficulty": meta["difficulty"],
            "attempts": 0,
            "best_passed": 0,
            "total": total,
            "solved": False,
            "first_run_ts": _now(),
            "first_pass_ts": None,
            "secs_to_first_pass": None,
            "last_ts": _now(),
            "bad": False,
        },
    )
    rec["attempts"] += 1
    rec["total"] = total
    rec["best_passed"] = max(rec["best_passed"], passed)
    rec["last_ts"] = _now()
    if solved and not rec["solved"]:
        rec["solved"] = True
        rec["first_pass_ts"] = _now()
        rec["secs_to_first_pass"] = rec["first_pass_ts"] - rec["first_run_ts"]
    _save_progress(data)
    return rec


def mark_bad(meta, reason):
    data = _load_progress()
    rec = data["problems"].setdefault(
        meta["id"],
        {
            "id": meta["id"], "topic": meta["topic"], "difficulty": meta["difficulty"],
            "attempts": 0, "best_passed": 0, "total": 0, "solved": False,
            "first_run_ts": _now(), "first_pass_ts": None, "secs_to_first_pass": None,
            "last_ts": _now(), "bad": False,
        },
    )
    rec["bad"] = True
    rec["bad_reason"] = reason
    _save_progress(data)


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------
def _short(x):
    s = json.dumps(x)
    return s if len(s) <= SHOW_LIMIT else s[:SHOW_LIMIT] + f"... ({len(s)} chars)"


def _tally(results):
    ok = sum(r["status"] == "pass" for r in results)
    extra = []
    for s, label in (("tle", "TLE"), ("error", "errors")):
        n = sum(r["status"] == s for r in results)
        if n:
            extra.append(f"{label}: {n}")
    return ok, (f"   ({', '.join(extra)})" if extra else "")


def _first_failure(tests, results, label):
    for i, (t, r) in enumerate(zip(tests, results)):
        if r["status"] == "pass":
            continue
        print(f"\nfirst failure: {label} #{i + 1} [{r['status']}]")
        print(f"  input:    {_short(t['input'])}")
        if r["status"] == "error" or r["status"] == "tle":
            print(f"  detail:   {r['error']}")
        if r["status"] in ("fail", "tle") and r["got"] is not None:
            print(f"  got:      {_short(r['got'])}")
        if r["status"] == "fail":
            print(f"  expected: {_short(t['expected'])}")
        return


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "--child":
        _child(sys.argv[2], sys.argv[3])
        return

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("problem_dir")
    ap.add_argument("--visible", action="store_true", help="visible examples only; not logged")
    ap.add_argument("--no-record", action="store_true", help="don't write to progress.json")
    ap.add_argument("--bad", metavar="REASON", help="mark this problem as broken and exclude it from stats")
    args = ap.parse_args()

    pdir, meta, visible, hidden = load_problem(args.problem_dir)

    if args.bad:
        mark_bad(meta, args.bad)
        print(f"Marked {meta['id']} as bad: {args.bad}\nCommit progress.json so the picker ignores it.")
        return

    sol = pdir / "solution.py"
    limit, compare, fn = meta["time_limit_s"], meta.get("compare", "exact"), meta["function"]

    vres = run_tests(sol, fn, visible, limit, compare)
    vok, vextra = _tally(vres)
    print(f"{meta['title']}  [{meta['topic']}, difficulty {meta['difficulty']}/5]")
    print(f"visible: {vok}/{len(visible)}{vextra}")

    if args.visible:
        _first_failure(visible, vres, "visible")
        return

    hres = run_tests(sol, fn, hidden, limit, compare)
    hok, hextra = _tally(hres)
    print(f"hidden:  {hok}/{len(hidden)}{hextra}")

    if vok < len(visible):
        _first_failure(visible, vres, "visible")
    else:
        _first_failure(hidden, hres, "hidden")

    passed, total = vok + hok, len(visible) + len(hidden)
    solved = passed == total
    if solved:
        print("\nAll tests passed.")
    if not args.no_record:
        rec = record_attempt(meta, passed, total, solved)
        print(f"\nlogged: attempt {rec['attempts']}, best {rec['best_passed']}/{rec['total']}"
              f"{', solved' if rec['solved'] else ''}.  Commit and push progress.json.")


if __name__ == "__main__":
    main()
