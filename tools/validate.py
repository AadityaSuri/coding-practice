#!/usr/bin/env python3
"""Validate a generated problem before it is committed.

Usage: python tools/validate.py problems/<id>

Exit code 0 only if every check passes:
  1. layout: meta.json fields, level1.md..levelN.md each with an example, test files, sizes
  2. per level: reference == brute on many small random inputs + edge + visible cases
  3. reference passes every level's tests through the runner within limit/4 per test
  4. starter stub runs and fails level 1 without crashing
  5. from meta.efficiency_level on, the naive brute times out on most large tests
     (and never gives wrong answers), so efficiency genuinely matters there
Warnings (don't block): efficiency_level null; most expected outputs identical.
"""
import copy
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
from pick_next import EXTRA_TAGS, SKILLS, THEMES  # noqa: E402

CROSS_CHECK_TOTAL = 3000
CROSS_CHECK_SECONDS = 120
MIN_PER_LEVEL = 300
MAX_LEVEL_BYTES = 4_000_000
REQUIRED_META = ["id", "title", "theme", "tier", "levels", "mode", "entry", "time_limit_s",
                 "compare", "summary", "skills", "created", "variant_of"]

errors, warnings = [], []


def fail(msg):
    errors.append(msg)
    print(f"FAIL  {msg}")


def warn(msg):
    warnings.append(msg)
    print(f"WARN  {msg}")


def ok(msg):
    print(f"ok    {msg}")


def check_layout(pdir):
    if not (pdir / "meta.json").is_file():
        fail("missing meta.json")
        return None
    meta = json.loads((pdir / "meta.json").read_text())
    missing = [k for k in REQUIRED_META if k not in meta]
    if missing:
        fail(f"meta.json missing {missing}")
        return None
    if meta["id"] != pdir.name:
        fail(f"meta id '{meta['id']}' != folder '{pdir.name}'")
    if meta["theme"] not in THEMES:
        fail(f"theme '{meta['theme']}' not in pick_next.THEMES")
    if not meta["skills"] or not all(isinstance(s, str) and s == s.strip().lower() and " " not in s
                                     for s in meta["skills"]):
        fail("skills must be non-empty lowercase kebab-case tags")
    unknown = [s for s in meta["skills"] if s not in SKILLS and s not in EXTRA_TAGS]
    if unknown:
        warn(f"skills not in pick_next.SKILLS (fine for new techniques; won't be rotated): {unknown}")
    if meta["tier"] not in range(1, 6):
        fail("tier must be 1-5")
    if meta["levels"] not in range(2, 6):
        fail("levels must be 2-5")
    if meta["mode"] not in ("function", "class", "custom"):
        fail("mode must be function|class|custom")
    if meta["compare"] not in ("exact", "unordered", "float"):
        fail("compare must be exact|unordered|float")
    eff = meta.get("efficiency_level", "missing")
    if eff == "missing":
        fail("meta.json missing 'efficiency_level' (int level, or null with a reason in the final reply)")
    elif eff is not None and eff not in range(2, meta["levels"] + 1):
        fail("efficiency_level must be between 2 and levels")
    if not 0.5 <= meta["time_limit_s"] <= 10:
        fail("time_limit_s must be in [0.5, 10]")
    files = ["solution.py", "_ref/reference.py", "_ref/brute.py", "_ref/gen_tests.py"]
    files += [f"level{i}.md" for i in range(1, meta["levels"] + 1)]
    files += [f"tests/level{i}.json" for i in range(1, meta["levels"] + 1)]
    if meta["mode"] == "custom":
        files.append("harness.py")
    for rel in files:
        if not (pdir / rel).is_file():
            fail(f"missing {rel}")
    if errors:
        return None
    for i in range(1, meta["levels"] + 1):
        if "example" not in (pdir / f"level{i}.md").read_text().lower():
            fail(f"level{i}.md has no example")
        path = pdir / "tests" / f"level{i}.json"
        suite = json.loads(path.read_text())
        if not 1 <= len(suite["visible"]) <= 3:
            fail(f"level {i}: need 1-3 visible tests, have {len(suite['visible'])}")
        if not 8 <= len(suite["hidden"]) <= 40:
            fail(f"level {i}: need 8-40 hidden tests, have {len(suite['hidden'])}")
        if path.stat().st_size > MAX_LEVEL_BYTES:
            fail(f"level {i}: tests are {path.stat().st_size / 1e6:.1f}MB (max {MAX_LEVEL_BYTES / 1e6:.0f}MB)")
    if not errors:
        ok(f"layout: {meta['levels']} levels, mode={meta['mode']}, entry={meta['entry']}")
    return meta


def cross_check(pdir, meta):
    ref = runner._load_module(pdir / "_ref/reference.py", "reference")
    brute = runner._load_module(pdir / "_ref/brute.py", "brute")
    gen = runner._load_module(pdir / "_ref/gen_tests.py", "gen_tests")
    class_mode = meta["mode"] == "class"
    per_level = CROSS_CHECK_TOTAL // meta["levels"]
    budget = CROSS_CHECK_SECONDS / meta["levels"]
    for level in range(1, meta["levels"] + 1):
        rng = random.Random(zlib.crc32(f"xcheck/{meta['id']}/{level}".encode()))
        cases = list(gen.visible(level)) + list(gen.edge(level))
        deadline = time.time() + budget
        n = 0
        checked = 0
        while True:
            if checked < len(cases):
                inp = cases[checked]
            elif n < per_level and time.time() < deadline:
                inp = gen.small(rng, level)
                n += 1
            else:
                break
            if not gen.valid(copy.deepcopy(inp), level):
                fail(f"level {level}: generator produced input violating valid(): {json.dumps(inp)[:300]}")
                return
            a = runner._execute(meta, ref, copy.deepcopy(inp), pdir)
            b = runner._execute(meta, brute, copy.deepcopy(inp), pdir)
            if not runner.equal(a, b, meta["compare"], class_mode):
                fail(f"level {level}: reference != brute on {json.dumps(inp)[:400]}\n"
                     f"      reference={json.dumps(a, default=str)[:300]}\n      brute={json.dumps(b, default=str)[:300]}")
                return
            checked += 1
        if checked - len(cases) < MIN_PER_LEVEL:
            fail(f"level {level}: only {checked - len(cases)} random cross-checks finished; make small() cheaper")
            return
        ok(f"level {level}: reference == brute on {checked} cases")


def reference_suites(pdir, meta):
    worst = 0.0
    for level in range(1, meta["levels"] + 1):
        suite = runner.load_level(pdir, level)
        tests = suite["visible"] + suite["hidden"]
        res = runner.run_tests(pdir, pdir / "_ref/reference.py", meta, tests)
        bad = [(i, r) for i, r in enumerate(res) if r["status"] != "pass"]
        if bad:
            i, r = bad[0]
            fail(f"level {level}: reference fails {len(bad)}/{len(tests)} via runner; first #{i + 1} "
                 f"[{r['status']}] {r['error'] or ''}")
            return
        worst = max(worst, max(r["elapsed"] for r in res))
        if meta["mode"] != "custom":
            top, cnt = Counter(json.dumps(t["expected"], sort_keys=True) for t in suite["hidden"]).most_common(1)[0]
            if cnt / len(suite["hidden"]) > 0.6:
                warn(f"level {level}: {cnt}/{len(suite['hidden'])} hidden tests share one expected output")
    if worst > meta["time_limit_s"] / 4:
        fail(f"slowest reference test {worst:.3f}s > limit/4 ({meta['time_limit_s'] / 4:.3f}s)")
    else:
        ok(f"reference passes every level; slowest test {worst:.3f}s (limit {meta['time_limit_s']}s)")


def stub_check(pdir, meta):
    suite = runner.load_level(pdir, 1)
    tests = suite["visible"] + suite["hidden"]
    res = runner.run_tests(pdir, pdir / "solution.py", meta, tests)
    errs = [r for r in res if r["status"] == "error"]
    if errs:
        fail(f"starter stub crashes on level 1: {errs[0]['error']} (bodies should be `pass`)")
    elif all(r["status"] == "pass" for r in res):
        fail("starter stub passes level 1")
    else:
        ok("starter stub runs and fails level 1")


def brute_on_large(pdir, meta):
    """From efficiency_level on, the naive approach (brute) must time out on most large tests."""
    eff = meta.get("efficiency_level")
    if eff is None:
        warn("efficiency_level is null: no level requires an efficient approach")
        return
    for lv in range(1, meta["levels"] + 1):
        large = [t for t in runner.load_level(pdir, lv)["hidden"] if t["kind"] == "large"]
        if not large:
            fail(f"level {lv}: no large tests")
            return
        if lv < eff:
            continue
        res = runner.run_tests(pdir, pdir / "_ref/brute.py", meta, large)
        slow = sum(r["status"] == "tle" for r in res)
        wrong = [r for r in res if r["status"] in ("fail", "error")]
        if wrong:
            fail(f"level {lv}: brute gives wrong answers/errors on large tests ({wrong[0]['error'] or 'fail'})")
        elif slow * 2 < len(large):
            fail(f"level {lv}: naive brute times out on only {slow}/{len(large)} large tests; "
                 f"efficiency must matter from level {eff} (bigger large cases or a tighter limit)")
        else:
            ok(f"level {lv}: naive brute times out on {slow}/{len(large)} large tests")


def main():
    pdir = Path(sys.argv[1]).resolve()
    print(f"validating {pdir.name}")
    meta = check_layout(pdir)
    if meta is None:
        sys.exit(1)
    cross_check(pdir, meta)
    if not errors:
        reference_suites(pdir, meta)
    if not errors:
        stub_check(pdir, meta)
    if not errors:
        brute_on_large(pdir, meta)
    print()
    if errors:
        print(f"VALIDATION FAILED ({len(errors)} error(s))")
        sys.exit(1)
    print(f"VALIDATION PASSED ({len(warnings)} warning(s))")


if __name__ == "__main__":
    main()
