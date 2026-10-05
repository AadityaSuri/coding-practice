#!/usr/bin/env python3
"""Validate a generated problem before it is committed.

Usage: python tools/validate.py problems/<id>

Exit code 0 only if every check passes. Checks:
  1. meta.json fields, problem.md, file layout, test counts, file size
  2. reference == brute on thousands of small random inputs + edge + visible
  3. reference passes the full suite through the same runner users get, with
     per-test time <= limit/4 (4x safety margin)
  4. the starter stub runs and fails (it must return wrong answers, not crash)
  5. warnings only: brute force passing every large test, or degenerate answers
"""
import copy
import importlib.util
import json
import random
import sys
import time
import zlib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import runner  # noqa: E402
from pick_next import TOPICS  # noqa: E402

CROSS_CHECK_CASES = 3000
CROSS_CHECK_SECONDS = 90
MIN_CROSS_CHECKED = 500
MAX_HIDDEN_BYTES = 6_000_000
REQUIRED_META = ["id", "title", "topic", "difficulty", "function", "time_limit_s",
                 "compare", "summary", "created", "variant_of"]

errors, warnings = [], []


def fail(msg):
    errors.append(msg)
    print(f"FAIL  {msg}")


def warn(msg):
    warnings.append(msg)
    print(f"WARN  {msg}")


def ok(msg):
    print(f"ok    {msg}")


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_layout(pdir):
    meta = None
    for rel in ["problem.md", "solution.py", "meta.json", "tests/visible.json", "tests/hidden.json",
                "_ref/reference.py", "_ref/brute.py", "_ref/gen_tests.py"]:
        if not (pdir / rel).is_file():
            fail(f"missing file: {rel}")
    if errors:
        return None
    meta = json.loads((pdir / "meta.json").read_text())
    for k in REQUIRED_META:
        if k not in meta:
            fail(f"meta.json missing '{k}'")
    if errors:
        return None
    if meta["id"] != pdir.name:
        fail(f"meta id '{meta['id']}' != folder name '{pdir.name}'")
    if meta["topic"] not in TOPICS:
        fail(f"topic '{meta['topic']}' not in pick_next.TOPICS")
    if meta["difficulty"] not in (1, 2, 3, 4, 5):
        fail("difficulty must be 1-5")
    if meta["compare"] not in ("exact", "unordered", "float"):
        fail("compare must be exact|unordered|float")
    if not (0.5 <= meta["time_limit_s"] <= 10):
        fail("time_limit_s must be between 0.5 and 10")
    md = (pdir / "problem.md").read_text()
    if md.lower().count("example") < 2:
        fail("problem.md should show at least 2 examples")
    visible = json.loads((pdir / "tests/visible.json").read_text())
    hidden = json.loads((pdir / "tests/hidden.json").read_text())
    if not 2 <= len(visible) <= 3:
        fail(f"need 2-3 visible tests, have {len(visible)}")
    if not 30 <= len(hidden) <= 70:
        fail(f"need 30-70 hidden tests, have {len(hidden)}")
    size = (pdir / "tests/hidden.json").stat().st_size
    if size > MAX_HIDDEN_BYTES:
        fail(f"hidden.json is {size / 1e6:.1f}MB (max {MAX_HIDDEN_BYTES / 1e6:.0f}MB); shrink the large cases")
    if not errors:
        ok(f"layout and meta ({len(visible)} visible, {len(hidden)} hidden, {size / 1e6:.2f}MB)")
    return meta


def cross_check(pdir, meta):
    ref = getattr(load(pdir / "_ref/reference.py"), meta["function"])
    brute = getattr(load(pdir / "_ref/brute.py"), meta["function"])
    gen = load(pdir / "_ref/gen_tests.py")
    if not hasattr(gen, "valid"):
        fail("gen_tests.py must define valid(args) -> bool that encodes the statement's constraints")
        return
    rng = random.Random(zlib.crc32(("xcheck" + meta["id"]).encode()))
    cases = [list(a) for a in gen.visible()] + [list(a) for a in gen.edge()]
    deadline = time.time() + CROSS_CHECK_SECONDS
    n = 0
    while n < CROSS_CHECK_CASES and time.time() < deadline:
        cases.append(gen.small(rng))
        n += 1
    checked = 0
    for args in cases:
        if not gen.valid(list(args)):
            fail(f"gen_tests produced an input violating valid(): {json.dumps(args)[:300]}")
            return
        a = ref(*copy.deepcopy(args))
        b = brute(*copy.deepcopy(args))
        if not runner.equal(a, b, meta["compare"]):
            fail(f"reference != brute on input {json.dumps(args)[:300]}\n      reference={a!r}\n      brute={b!r}")
            return
        checked += 1
    if checked < MIN_CROSS_CHECKED:
        fail(f"only {checked} cross-checks completed in {CROSS_CHECK_SECONDS}s (need {MIN_CROSS_CHECKED}); make small() cheaper for brute")
    else:
        ok(f"reference == brute on {checked} cases")


def reference_suite(pdir, meta, visible, hidden):
    tests = visible + hidden
    res = runner.run_tests(pdir / "_ref/reference.py", meta["function"], tests, meta["time_limit_s"], meta["compare"])
    bad = [(i, r) for i, r in enumerate(res) if r["status"] != "pass"]
    if bad:
        i, r = bad[0]
        fail(f"reference failed {len(bad)}/{len(tests)} tests through the runner; first: #{i + 1} [{r['status']}] {r['error'] or ''}")
        return
    worst = max(r["elapsed"] for r in res)
    cap = meta["time_limit_s"] / 4
    if worst > cap:
        fail(f"slowest reference test took {worst:.3f}s > limit/4 = {cap:.3f}s; raise time_limit_s or shrink large cases")
    else:
        ok(f"reference passes all {len(tests)} tests; slowest {worst:.3f}s (limit {meta['time_limit_s']}s)")


def stub_check(pdir, meta, visible, hidden):
    tests = visible + hidden
    res = runner.run_tests(pdir / "solution.py", meta["function"], tests, meta["time_limit_s"], meta["compare"])
    errs = [r for r in res if r["status"] == "error"]
    if errs:
        fail(f"starter stub raised instead of returning: {errs[0]['error']} (use `pass` as the body)")
        return
    passed = sum(r["status"] == "pass" for r in res)
    if passed == len(tests):
        fail("starter stub passes every test")
    else:
        ok(f"starter stub fails as expected ({passed}/{len(tests)} pass by accident)")


def brute_on_large(pdir, meta, hidden):
    large = [t for t in hidden if t.get("kind") == "large"]
    if not large:
        fail("no large tests in hidden.json")
        return
    res = runner.run_tests(pdir / "_ref/brute.py", meta["function"], large, meta["time_limit_s"], meta["compare"])
    passed = sum(r["status"] == "pass" for r in res)
    if passed == len(large):
        warn("brute force passes every large test; slow solutions would not be caught")
    else:
        ok(f"brute force fails {len(large) - passed}/{len(large)} large tests (tests separate slow solutions)")


def degenerate(hidden):
    counts = Counter(json.dumps(t["expected"]) for t in hidden)
    top, n = counts.most_common(1)[0]
    if n / len(hidden) > 0.85:
        warn(f"{n}/{len(hidden)} hidden tests share the same expected output ({top[:40]})")


def main():
    pdir = Path(sys.argv[1]).resolve()
    print(f"validating {pdir.name}")
    meta = check_layout(pdir)
    if meta is None:
        sys.exit(1)
    visible = json.loads((pdir / "tests/visible.json").read_text())
    hidden = json.loads((pdir / "tests/hidden.json").read_text())
    cross_check(pdir, meta)
    if not errors:
        reference_suite(pdir, meta, visible, hidden)
    if not errors:
        stub_check(pdir, meta, visible, hidden)
    if not errors:
        brute_on_large(pdir, meta, hidden)
        degenerate(hidden)
    print()
    if errors:
        print(f"VALIDATION FAILED ({len(errors)} problem(s))")
        sys.exit(1)
    print(f"VALIDATION PASSED ({len(warnings)} warning(s))")


if __name__ == "__main__":
    main()
