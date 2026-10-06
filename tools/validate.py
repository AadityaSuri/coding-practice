#!/usr/bin/env python3
"""Validate a generated problem before it is committed.

Usage: python tools/validate.py problems/<id> [--repair]

--repair validates an existing problem (used by repair.py): the starting-code checks run on
_ref/starter.py instead of solution.py, which the user may have edited.

Exit code 0 only if every check passes:
  1. layout: meta.json fields, level1.md..levelN.md each with an example, test files, sizes
  2. per level: reference == brute on many small random inputs + edge + visible cases
  3. reference passes every level's tests through the runner within limit/4 per test
  4. starting solution.py behaves as its format requires: build stub fails level 1 cleanly;
     bug-squash passes level-1 examples but fails in every level; extend/callback code passes
     the prefilled levels and fails the next one
  6. TUI support: gen_tests.valid() returns False (never raises) on malformed custom input;
     gen_tests.scaled(rng, level, n) produces valid inputs and the reference handles profile_max_n
  also: single-file size cap, followups.md, THEORY.md (+ diagrams) when meta.theory, starter copy in _ref/,
        complexity per level, profile_max_n, optional memory_limit_mb
  5. from meta.efficiency_level on, the naive brute times out on most large tests
     (and never gives wrong answers), so efficiency genuinely matters there
Warnings (don't block): efficiency_level null; most expected outputs identical.
"""
import copy
import json
import re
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
REQUIRED_META = ["id", "title", "theme", "tier", "levels", "format", "prefilled_levels", "theory", "mode", "entry",
                 "time_limit_s", "compare", "summary", "skills", "created", "variant_of", "efficiency_level",
                 "profile_max_n", "complexity"]
FORMATS = ("build", "bug-squash", "extend", "callback")
MAX_LINES, WARN_LINES = 450, 320   # single-file scope: non-blank lines in reference.py / solution.py

errors, warnings = [], []
REPAIR = "--repair" in sys.argv   # validating an existing problem: check _ref/starter.py, not the user's solution.py


def fail(msg):
    errors.append(msg)
    print(f"FAIL  {msg}")


def warn(msg):
    warnings.append(msg)
    print(f"WARN  {msg}")


def ok(msg):
    print(f"ok    {msg}")


def check_clarifications(pdir, meta):
    """meta.clarify: 2-4 deliberately unspecified points with authoritative answers in _ref/clarifications.json."""
    path = pdir / "_ref" / "clarifications.json"
    try:
        points = json.loads(path.read_text())["points"]
    except (OSError, ValueError, KeyError, TypeError):
        fail("meta.clarify is true but _ref/clarifications.json is missing or not {\"points\": [...]}")
        return
    if not 2 <= len(points) <= 4:
        fail(f"clarifications.json needs 2-4 points, has {len(points)}")
    ids = set()
    for pt in points:
        if not all(isinstance(pt.get(k), str) and pt[k].strip() for k in ("id", "topic", "answer")) \
                or pt.get("level") not in range(1, meta["levels"] + 1):
            fail(f"clarification point needs id, topic, answer (strings) and a valid level: {pt}")
            return
        if pt["id"] in ids:
            fail(f"duplicate clarification id {pt['id']}")
        ids.add(pt["id"])
    for lv in sorted({pt["level"] for pt in points}):
        if "interviewer" not in (pdir / f"level{lv}.md").read_text().lower():
            fail(f"level{lv}.md has unspecified points but doesn't tell the user to ask the interviewer")
    if not errors:
        ok(f"{len(points)} clarification points")


def check_theory_diagrams(text):
    """THEORY.md needs >= 2 text diagrams that fit a terminal and keep their alignment."""
    import unicodedata
    blocks, cur, inside = [], [], False
    for line in text.splitlines():
        stripped = line.strip()
        if not inside and stripped.startswith("```text"):
            inside, cur = True, []
        elif inside and stripped.startswith("```"):
            inside = False
            blocks.append(cur)
        elif inside:
            cur.append(line)
    if len(blocks) < 2:
        fail(f"THEORY.md needs at least 2 ```text diagrams, found {len(blocks)}")
        return
    for i, block in enumerate(blocks, 1):
        for line in block:
            wide = [ch for ch in line if unicodedata.east_asian_width(ch) in ("W", "F")]
            if wide:
                fail(f"THEORY.md diagram {i} uses double-width characters {wide[:3]} that break alignment")
                return
            if len(line) > 90:
                fail(f"THEORY.md diagram {i} has a line of {len(line)} columns (max 90)")
                return
    ok(f"THEORY.md has {len(blocks)} diagrams")


LATEX_CMD = re.compile(r"\\(frac|sum|prod|log|le|ge|leq|geq|neq|times|cdot|lceil|rceil|lfloor|rfloor|"
                       r"infty|alpha|beta|lambda|mu|sigma|sqrt|in|mathbb|mathrm|text|left|right|ldots|dots|to)\b")
INLINE_MATH = re.compile(r"(?<![\w$])\$[^$\n]*[\\^_{}][^$\n]*\$(?!\d)")


def check_no_latex(pdir):
    """Statements are read in a terminal, which can't render LaTeX: math must be written in Unicode."""
    found = []
    for path in sorted(pdir.glob("*.md")):
        if path.name in ("REVIEW.md", "REPAIRS.md", "notes.md", "hints.md", "qa.md", "interview.md", "clarifications.md"):
            continue
        inside = False
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if line.strip().startswith("```"):
                inside = not inside
                continue
            if inside:
                continue
            prose = re.sub(r"`[^`]*`", "", line)          # inline code may legitimately contain $ or \\
            if "$$" in prose or LATEX_CMD.search(prose) or INLINE_MATH.search(prose):
                found.append(f"{path.name}:{n}: {line.strip()[:70]}")
    if found:
        fail("LaTeX math in the statement (the TUI shows it as raw source; write math in Unicode: "
             "≤ ≥ × · ² Σ ⌈x⌉, O(n log n)):\n    " + "\n    ".join(found[:5]))
    else:
        ok("no LaTeX in the markdown")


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
    if not isinstance(meta.get("complexity"), dict) or \
            sorted(meta["complexity"]) != [str(i) for i in range(1, meta["levels"] + 1)]:
        fail('complexity must map every level ("1".."N") to the intended time complexity, e.g. "O(n log n)"')
    if not isinstance(meta.get("profile_max_n"), int) or meta["profile_max_n"] < 64:
        fail("profile_max_n must be an int >= 64 (the largest n the profiler feeds gen_tests.scaled)")
    if meta.get("memory_limit_mb") is not None and not (isinstance(meta["memory_limit_mb"], int)
                                                         and meta["memory_limit_mb"] >= 64):
        fail("memory_limit_mb, if set, must be an int >= 64")
    if not 0.5 <= meta["time_limit_s"] <= 10:
        fail("time_limit_s must be in [0.5, 10]")
    fmt = meta["format"]
    pre = meta["prefilled_levels"]
    if fmt not in FORMATS:
        fail(f"format must be one of {FORMATS}")
    if fmt in ("extend", "callback"):
        if not 1 <= pre < meta["levels"]:
            fail("extend/callback need 1 <= prefilled_levels < levels")
    elif pre != 0:
        fail("prefilled_levels must be 0 for build/bug-squash")
    if fmt == "callback" and not (meta.get("callback_of") and (pdir.parent / meta["callback_of"]).is_dir()):
        fail("callback needs callback_of naming an existing problem folder")
    if not isinstance(meta["theory"], bool):
        fail("theory must be true/false")
    files = ["solution.py", "followups.md", "_ref/reference.py", "_ref/brute.py", "_ref/gen_tests.py",
             "_ref/starter.py"]
    if meta["theory"]:
        files.append("THEORY.md")
    if fmt == "bug-squash":
        files.append("_ref/bugs.md")
    files += [f"level{i}.md" for i in range(1, meta["levels"] + 1)]
    files += [f"tests/level{i}.json" for i in range(1, meta["levels"] + 1)]
    if meta["mode"] == "custom":
        files.append("harness.py")
    for rel in files:
        if not (pdir / rel).is_file():
            fail(f"missing {rel}")
    if errors:
        return None
    if meta["theory"] is False and (pdir / "THEORY.md").exists():
        fail("THEORY.md exists but meta.theory is false")
    if not REPAIR and (pdir / "solution.py").read_text() != (pdir / "_ref/starter.py").read_text():
        fail("_ref/starter.py must be an exact copy of the starting solution.py")
    for rel in ("_ref/reference.py", "_ref/starter.py" if REPAIR else "solution.py"):
        n = sum(1 for line in (pdir / rel).read_text().splitlines() if line.strip())
        if n > MAX_LINES:
            fail(f"{rel} has {n} non-blank lines (max {MAX_LINES}); the whole solution must fit comfortably in one file")
        elif n > WARN_LINES:
            warn(f"{rel} has {n} non-blank lines; consider trimming scope")
    check_no_latex(pdir)
    if meta["theory"]:
        check_theory_diagrams((pdir / "THEORY.md").read_text())
    if meta.get("clarify"):
        check_clarifications(pdir, meta)
    fu = (pdir / "followups.md").read_text()
    nq = sum(1 for line in fu.splitlines() if line.strip()[:2] in {f"{k}." for k in range(1, 10)})
    if not 2 <= nq <= 4:
        fail(f"followups.md needs 2-4 numbered questions, found {nq}")
    for i in range(1, meta["levels"] + 1):
        if fmt == "bug-squash" and i > 1:
            continue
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
    fmt, pre = meta["format"], meta["prefilled_levels"]
    sol = pdir / ("_ref/starter.py" if REPAIR else "solution.py")

    def level_results(lv):
        suite = runner.load_level(pdir, lv)
        return suite, runner.run_tests(pdir, sol, meta, suite["visible"] + suite["hidden"])

    if fmt == "build":
        _, res = level_results(1)
        errs = [r for r in res if r["status"] == "error"]
        if errs:
            fail(f"starter stub crashes on level 1: {errs[0]['error']} (bodies should be `pass`)")
        elif all(r["status"] == "pass" for r in res):
            fail("starter stub passes level 1")
        else:
            ok("starter stub runs and fails level 1")
    elif fmt == "bug-squash":
        suite, res = level_results(1)
        nvis = len(suite["visible"])
        if not all(r["status"] == "pass" for r in res[:nvis]):
            fail("buggy solution.py must pass level 1's visible examples (it should look like it works)")
        for lv in range(1, meta["levels"] + 1):
            _, res = level_results(lv) if lv > 1 else (suite, res)
            if all(r["status"] == "pass" for r in res):
                fail(f"buggy solution.py passes every level-{lv} test; each level must expose at least one bug")
                return
        ok("buggy solution passes the level-1 examples and fails somewhere in every level")
    else:
        for lv in range(1, pre + 1):
            _, res = level_results(lv)
            bad = [r for r in res if r["status"] != "pass"]
            if bad:
                fail(f"starting code must already pass level {lv} ({len(bad)} failures; first: {bad[0]['error'] or bad[0]['status']})")
                return
        _, res = level_results(pre + 1)
        if all(r["status"] == "pass" for r in res):
            fail(f"starting code already passes level {pre + 1}")
        else:
            ok(f"starting code passes levels 1..{pre} and fails level {pre + 1}")


def check_tui_support(pdir, meta):
    """Custom input and the profiler call gen_tests directly with user-made inputs."""
    gen = runner._load_module(pdir / "_ref/gen_tests.py", "gen_tests_tui_check")
    junk = [None, [], {}, "x", 42, [[]], [None], [[], [], [], [], [], []], [{"a": 1}]]
    for level in range(1, meta["levels"] + 1):
        for j in junk:
            try:
                v = gen.valid(j, level)
            except Exception as e:  # noqa: BLE001
                fail(f"gen_tests.valid({j!r}, {level}) raised {type(e).__name__}; it must return False for "
                     f"malformed input (users type custom inputs in the TUI)")
                return
            if v is True:
                warn(f"gen_tests.valid({j!r}, {level}) returned True; double-check it rejects malformed input")
    if not hasattr(gen, "scaled"):
        fail("gen_tests.py must define scaled(rng, level, n) for the complexity profiler")
        return
    import random
    rng = random.Random(1)
    for level in range(1, meta["levels"] + 1):
        for n in (16, 128, min(1024, meta["profile_max_n"])):
            inp = gen.scaled(rng, level, n)
            if not gen.valid(json.loads(json.dumps(inp)), level):
                fail(f"gen_tests.scaled(rng, {level}, {n}) produced an input that valid() rejects")
                return
    top = meta.get("efficiency_level") or meta["levels"]
    big = gen.scaled(rng, top, meta["profile_max_n"])
    r = runner.run_one(pdir, pdir / "_ref/reference.py", meta, big, limit=30)
    if "error" in r:
        fail(f"reference fails on scaled(level {top}, n={meta['profile_max_n']}): {r['error']}")
    elif r["elapsed"] > 5:
        fail(f"reference takes {r['elapsed']:.1f}s at profile_max_n; lower profile_max_n so profiling stays quick")
    else:
        ok(f"custom-input validation is robust; scaled() works up to n={meta['profile_max_n']} "
           f"(reference {r['elapsed'] * 1000:.0f} ms at level {top})")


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
    pdir = Path([a for a in sys.argv[1:] if not a.startswith("--")][0]).resolve()
    print(f"validating {pdir.name}" + (" (repair mode: checks the starter code, not your solution)" if REPAIR else ""))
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
    if not errors:
        check_tui_support(pdir, meta)
    print()
    if errors:
        print(f"VALIDATION FAILED ({len(errors)} error(s))")
        sys.exit(1)
    print(f"VALIDATION PASSED ({len(warnings)} warning(s))")


if __name__ == "__main__":
    main()
