#!/usr/bin/env python3
"""Report a problem with a problem: Claude Code (the `claude` CLI) investigates and fixes it.

    python repair.py problems/<id> "example 2 in level2.md contradicts the rounding rule"

How it stays safe:
  * Claude works on a copy of the problem (plus the tooling) in a temporary workspace,
    with file tools and only the build/validate commands allowed. Your real files are never
    touched while it works.
  * It may change the spec and tests (level*.md, THEORY.md, followups.md, meta.json,
    tests/, _ref/ except starter.py, harness.py). It can never change your solution.py,
    notes, answers, hints, Q&A, snapshots, attempts or review.
  * After it finishes, this script rebuilds and validates the copy itself. Only if that
    passes are the allowed files copied back. Your progress is kept.
  * Every report is logged in the problem's REPAIRS.md and in progress.json, then pushed.

Model: Claude Opus 5.5 by default; override with {"repair_model": "..."} in .tui_settings.json.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import runner

ROOT = Path(__file__).resolve().parent
SETTINGS = ROOT / ".tui_settings.json"
DEFAULT_REPAIR_MODEL = "claude-opus-5-5"
TIMEOUT_S = 20 * 60

# what a repair may change, relative to the problem folder
ALLOWED_FILES = {"meta.json", "THEORY.md", "followups.md", "harness.py"}
ALLOWED_PREFIXES = ("level", "tests/", "_ref/")
NEVER = {"solution.py", "notes.md", "answers.md", "hints.md", "qa.md", "REVIEW.md", "REPAIRS.md", "_ref/starter.py",
         "interview.md", "clarifications.md"}
NEVER_DIRS = ("snapshots/", "attempts/", "__pycache__/")
TOOLING = ["runner.py", "pick_next.py", "autosync.py", "tools"]


def repair_model():
    try:
        return json.loads(SETTINGS.read_text()).get("repair_model") or DEFAULT_REPAIR_MODEL
    except (OSError, ValueError):
        return DEFAULT_REPAIR_MODEL


def allowed(rel):
    rel = rel.replace("\\", "/")
    if rel in NEVER or rel.startswith(NEVER_DIRS) or rel.startswith("."):
        return False
    if rel in ALLOWED_FILES:
        return True
    if rel.startswith("level") and rel.endswith(".md") and "/" not in rel:
        return True
    return rel.startswith(("tests/", "_ref/"))


def _files(d):
    return {p.relative_to(d).as_posix(): p for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def make_workspace(pdir, meta):
    ws = Path(tempfile.mkdtemp(prefix="practice-repair-"))
    for name in TOOLING:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, ws / name, ignore=shutil.ignore_patterns("__pycache__"))
        elif src.exists():
            shutil.copy2(src, ws / name)
    dest = ws / "problems" / pdir.name
    dest.mkdir(parents=True)
    for rel, p in _files(pdir).items():
        if allowed(rel) or rel in ("solution.py", "_ref/starter.py"):
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest / rel)
    # the workspace's solution.py is the starter code, so the user's code is never exposed to edits
    shutil.copy2(pdir / "_ref" / "starter.py", dest / "solution.py")
    if meta.get("callback_of") and (ROOT / "problems" / meta["callback_of"]).is_dir():
        shutil.copytree(ROOT / "problems" / meta["callback_of"], ws / "problems" / meta["callback_of"],
                        ignore=shutil.ignore_patterns("__pycache__", "snapshots", "attempts"))
    return ws, dest


INSTRUCTIONS = """You are fixing a generated coding-practice problem that its user reported as broken.
The problem lives in {rel}/ (read its level*.md, THEORY.md if present, meta.json and _ref/).
Conventions for these problems are in CONVENTIONS.md (read the sections you need).

The user's report is on stdin. Investigate whether it's a real defect in the statement, examples,
tests, reference solution or generators, or a misunderstanding.

If it is a real defect:
  - Fix it at the source with the smallest correct change. Keep the problem's intent, levels,
    interface and difficulty. Keep levels backward compatible.
  - If the statement and reference disagree, decide which is right from the problem's intent;
    usually clarify the statement rather than change behaviour.
  - Only edit files inside {rel}/: level*.md, THEORY.md, followups.md, meta.json, harness.py and
    _ref/ (reference.py, brute.py, gen_tests.py, bugs.md). Never edit solution.py or
    _ref/starter.py, and don't edit tests/ by hand.
  - Rebuild and validate by running these two commands exactly as written, one per Bash call, from the
    current directory (no cd, no &&, no pipes; anything else is blocked):
        python3 tools/build_tests.py {rel}
        python3 tools/validate.py {rel} --repair
    Repeat until validation passes.
If it is not a defect, change nothing.

End your reply with exactly one final line:
RESULT: FIXED: <one sentence on what was wrong and what you changed>
RESULT: NOT_A_BUG: <one or two sentences explaining what the statement means, without solution hints>
RESULT: FAILED: <why you couldn't fix it>"""


def run_claude(ws, rel, report, model):
    allowed_tools = ["Read", "Edit", "Write", "Glob", "Grep"]
    for py in ("python3", "python"):
        allowed_tools += [f"Bash({py} tools/build_tests.py *)", f"Bash({py} tools/validate.py *)"]
    shutil.copy2(ROOT / "CONVENTIONS.md", ws / "CONVENTIONS.md")
    cmd = ["claude", "-p", INSTRUCTIONS.format(rel=rel), "--model", model,
           "--tools", "Read,Edit,Write,Glob,Grep,Bash", "--permission-mode", "dontAsk",
           "--max-turns", "80", "--no-session-persistence", "--allowedTools", *allowed_tools]
    try:
        p = subprocess.run(cmd, input=f"User's report:\n{report}\n", capture_output=True, text=True,
                           timeout=TIMEOUT_S, cwd=ws)
    except subprocess.TimeoutExpired:
        return False, f"Claude didn't finish within {TIMEOUT_S // 60} minutes."
    except OSError as e:
        return False, f"couldn't run `claude`: {e}"
    out = (p.stdout or "").strip()
    if p.returncode != 0 and "RESULT:" not in out:
        last = ((p.stderr or out or "no output").strip().splitlines() or ["no output"])[-1]
        if any(w in last.lower() for w in ("authenticat", "oauth", "login", "unauthorized")):
            return False, "Your Claude Code login has expired. Run `claude auth login`, then report again."
        return False, f"`claude` failed: {last}"
    return True, out


def parse_result(out):
    for line in reversed(out.splitlines()):
        line = line.strip().strip("*`")
        if line.startswith("RESULT:"):
            kind, _, msg = line[len("RESULT:"):].strip().partition(":")
            return kind.strip().upper(), msg.strip()
    return "FAILED", "Claude didn't report a result."


def verify(ws, rel):
    for cmd in (["tools/build_tests.py", rel], ["tools/validate.py", rel, "--repair"]):
        p = subprocess.run([sys.executable, *cmd], cwd=ws, capture_output=True, text=True, timeout=1800)
        if p.returncode != 0:
            tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-12:])
            return False, f"{Path(cmd[0]).name} failed:\n{tail}"
    return True, ""


def apply(ws_pdir, pdir):
    """Copy allowed files back; remove allowed-area files the repair deleted. Returns changed paths."""
    new, old = _files(ws_pdir), _files(pdir)
    changed = []
    for rel, p in new.items():
        if not allowed(rel):
            continue
        if rel not in old or old[rel].read_bytes() != p.read_bytes():
            (pdir / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, pdir / rel)
            changed.append(rel)
    for rel, p in old.items():
        if allowed(rel) and rel not in new:
            p.unlink()
            changed.append(rel + " (removed)")
    return sorted(changed)


def log(meta, pdir, report, kind, msg, changed):
    data = runner.load_progress()
    rec = runner._record(data, meta)
    rec.setdefault("repairs", []).append({"ts": int(time.time()), "report": report, "result": kind,
                                          "summary": msg, "changed": changed})
    runner._save_progress(data)
    path = pdir / "REPAIRS.md"
    head = "" if path.exists() else f"# Reported issues for {meta['title']}\n"
    with path.open("a") as f:
        f.write(f"{head}\n## {time.strftime('%Y-%m-%d %H:%M')}: {kind.replace('_', ' ').lower()}\n\n"
                f"**Report:** {report}\n\n**Result:** {msg}\n"
                + (f"\n**Changed:** {', '.join(changed)}\n" if changed else ""))
    runner._autosync(meta)


def repair(pdir, report, on_status=None):
    """Returns (kind, message, changed) with kind in FIXED / NOT_A_BUG / FAILED."""
    say = on_status or (lambda s: None)
    pdir = Path(pdir).resolve()
    meta = runner.load_meta(pdir)
    if not shutil.which("claude"):
        return "FAILED", "The `claude` command (Claude Code) isn't on your PATH.", []
    rel = f"problems/{pdir.name}"
    ws, ws_pdir = make_workspace(pdir, meta)
    try:
        model = repair_model()
        say(f"Claude ({model}) is investigating in a sandbox copy; this can take several minutes...")
        ok, out = run_claude(ws, rel, report, model)
        if not ok:
            return "FAILED", out, []
        kind, msg = parse_result(out)
        if kind != "FIXED":
            log(meta, pdir, report, kind, msg, [])
            return kind, msg, []
        say("Claude says it's fixed. Rebuilding and validating the copy...")
        ok, why = verify(ws, rel)
        if not ok:
            msg = f"Claude's fix didn't pass validation, so nothing was changed.\n{why}"
            log(meta, pdir, report, "FAILED", msg.splitlines()[0], [])
            return "FAILED", msg, []
        changed = apply(ws_pdir, pdir)
        log(meta, pdir, report, "FIXED", msg, changed)
        return "FIXED", msg, changed
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    kind, msg, changed = repair(sys.argv[1], " ".join(sys.argv[2:]), on_status=print)
    print(f"\n{kind.replace('_', ' ')}: {msg}")
    if changed:
        print("changed: " + ", ".join(changed))
    if kind == "FAILED":
        print('If the problem is unusable, mark it bad: python runner.py <folder> --bad "reason"')


if __name__ == "__main__":
    main()
