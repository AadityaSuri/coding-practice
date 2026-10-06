#!/usr/bin/env python3
"""Check everything the practice setup depends on, and say how to fix what's broken.

    python doctor.py            all checks (contacts GitHub; takes a few seconds)
    python doctor.py --offline  skip the network checks

The TUI runs the same checks with D.
"""
import datetime
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OK, WARN, FAIL = "ok", "warn", "fail"


def _run(cmd, timeout=30):
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"
    except OSError as e:
        return 127, str(e)


def check_python():
    v = sys.version_info
    if v < (3, 9):
        return FAIL, "Python", f"{platform.python_version()} is too old", "install Python 3.9 or newer"
    return OK, "Python", platform.python_version(), ""


def check_textual():
    try:
        import textual
        return OK, "Textual (TUI)", textual.__version__, ""
    except ImportError:
        return FAIL, "Textual (TUI)", "not installed", "pip install -r requirements.txt"


def check_git_state():
    if not shutil.which("git"):
        return [(FAIL, "git", "not on PATH", "install git")]
    out = []
    code, url = _run(["git", "remote", "get-url", "origin"])
    out.append((OK, "git remote", url, "") if code == 0 else
               (FAIL, "git remote", "no 'origin' remote", "git remote add origin <your repo URL>"))
    _, branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    if branch != "main":
        out.append((WARN, "git branch", f"on '{branch}', not main", "git checkout main"))
    gitdir = ROOT / ".git"
    if (gitdir / "rebase-merge").is_dir() or (gitdir / "rebase-apply").is_dir():
        out.append((FAIL, "git state", "a rebase is in progress", "git rebase --abort (or finish it)"))
    elif (gitdir / "MERGE_HEAD").exists():
        out.append((FAIL, "git state", "a merge is in progress", "git merge --abort (or finish it)"))
    else:
        _, status = _run(["git", "status", "--porcelain"])
        n = len([ln for ln in status.splitlines() if ln.strip()])
        out.append((OK, "git state", "clean" if n == 0 else f"{n} uncommitted change(s) (auto-push commits them)", ""))
    return out


def check_remote():
    out = []
    code, msg = _run(["git", "ls-remote", "--heads", "origin", "main"], timeout=25)
    if code != 0:
        out.append((FAIL, "GitHub read", msg.splitlines()[-1] if msg else "failed",
                    "check your network and GitHub credentials (git fetch origin)"))
        return out
    out.append((OK, "GitHub read", "can fetch", ""))
    code, msg = _run(["git", "push", "--dry-run", "origin", "main"], timeout=40)
    if code == 0:
        out.append((OK, "GitHub push", "push access works", ""))
    elif "rejected" in msg or "non-fast-forward" in msg or "fetch first" in msg:
        out.append((WARN, "GitHub push", "behind origin/main (push would be rejected until you pull)",
                    "press g in the TUI, or git pull --rebase"))
    else:
        out.append((FAIL, "GitHub push", msg.splitlines()[-1] if msg else "failed",
                    "check GitHub credentials for this repo (try: git push)"))
    _run(["git", "fetch", "-q", "origin", "main"], timeout=30)
    code, counts = _run(["git", "rev-list", "--left-right", "--count", "origin/main...HEAD"])
    if code == 0 and counts:
        behind, ahead = (int(x) for x in counts.split())
        if behind or ahead:
            out.append((WARN if behind else OK, "sync", f"{behind} commit(s) behind, {ahead} ahead of GitHub",
                        "press g in the TUI to pull" if behind else ""))
        else:
            out.append((OK, "sync", "up to date with GitHub", ""))
    return out


def check_autosync():
    try:
        import autosync
    except Exception as e:  # noqa: BLE001
        return [(FAIL, "auto-push", f"autosync.py won't import: {e}", "git pull to restore it")]
    out = []
    if not autosync.enabled():
        out.append((WARN, "auto-push", "turned off", 'remove "autopush": false from .tui_settings.json '
                                                     "or unset PRACTICE_AUTOPUSH"))
    st = autosync.last_status()
    if st is None:
        out.append((OK, "last sync", "none yet", ""))
    else:
        when = datetime.datetime.fromtimestamp(st["ts"]).strftime("%a %b %d %H:%M")
        out.append((OK, "last sync", f"{when}: {st['msg']}", "") if st["ok"] else
                   (FAIL, "last sync", f"{when}: {st['msg'][:120]}", "press p in the TUI to retry; "
                                                                     "python autosync.py --status for details"))
    if autosync.LOCK.exists():
        age = datetime.datetime.now().timestamp() - autosync.LOCK.stat().st_mtime
        if age > autosync.STALE_LOCK_S:
            out.append((WARN, "sync lock", f"stale lock ({age / 60:.0f} min old)", "it clears itself on the next sync"))
    return out


def check_claude():
    exe = shutil.which("claude")
    if not exe:
        return [(WARN, "Claude Code CLI", "not on PATH (needed for Q&A, the interviewer and problem repair)",
                 "install Claude Code: https://code.claude.com/docs")]
    out = []
    _, ver = _run(["claude", "--version"], timeout=20)
    out.append((OK, "Claude Code CLI", ver.splitlines()[0] if ver else exe, ""))
    code, msg = _run(["claude", "auth", "status", "--text"], timeout=20)
    if code == 0:
        out.append((OK, "Claude login", (msg.splitlines()[0] if msg else "logged in")[:100], ""))
    else:
        out.append((FAIL, "Claude login", "not logged in or session expired", "run: claude auth login"))
    try:
        import qa
        out.append((OK, "Q&A model", qa.model(), ""))
        import repair
        out.append((OK, "repair model", repair.repair_model(), ""))
        import interview
        out.append((OK, "interviewer model", interview.model(), ""))
    except Exception:  # noqa: BLE001
        pass
    return out


def check_editor():
    out = []
    if os.environ.get("PRACTICE_EDITOR"):
        out.append((OK, "editor", f"PRACTICE_EDITOR={os.environ['PRACTICE_EDITOR']}", ""))
    elif shutil.which("code"):
        out.append((OK, "VS Code", "`code` command available", ""))
    elif platform.system() == "Darwin" and Path("/Applications/Visual Studio Code.app").exists():
        out.append((WARN, "VS Code", "installed, but the `code` command isn't on PATH (the TUI falls back to `open`)",
                    "VS Code → Command Palette → Shell Command: Install 'code' command in PATH"))
    else:
        out.append((FAIL, "VS Code", "`code` command not found", "install VS Code and its `code` shell command, "
                                                               "or set PRACTICE_EDITOR"))
    settings = ROOT / ".vscode" / "settings.json"
    out.append((OK, "no-autocomplete settings", ".vscode/settings.json present", "") if settings.exists() else
               (WARN, "no-autocomplete settings", ".vscode/settings.json missing", "git pull to restore it"))
    return out


def check_data():
    out = []
    for name in ("progress.json", "requests.json"):
        p = ROOT / name
        if not p.exists():
            out.append((OK, name, "not created yet", ""))
            continue
        try:
            json.loads(p.read_text())
            out.append((OK, name, "valid JSON", ""))
        except json.JSONDecodeError as e:
            out.append((FAIL, name, f"invalid JSON: {e}", f"fix or restore it: git checkout -- {name}"))
    bad = []
    for d in sorted((ROOT / "problems").glob("*/")):
        try:
            json.loads((d / "meta.json").read_text())
        except (OSError, json.JSONDecodeError):
            bad.append(d.name)
    n = len(list((ROOT / "problems").glob("*/meta.json")))
    out.append((OK, "problems", f"{n} problem(s)", "") if not bad else
               (FAIL, "problems", f"unreadable meta.json in {', '.join(bad)}", "git pull, or report the problem"))
    return out


def check_schedule():
    try:
        import pick_next
        progress = json.loads((ROOT / "progress.json").read_text()).get("problems", {}) \
            if (ROOT / "progress.json").exists() else {}
        pend = pick_next.pending_problems(pick_next.load_metas(), progress)
    except Exception as e:  # noqa: BLE001
        return [(WARN, "next problem", f"couldn't evaluate: {e}", "")]
    now = datetime.datetime.now()
    nxt = None
    for add in range(8):
        day = now.date() + datetime.timedelta(days=add)
        at = datetime.datetime.combine(day, datetime.time(*pick_next.SCHEDULE_TIME))
        if day.weekday() in pick_next.SCHEDULE_DAYS and day.isoformat() not in pick_next.SKIPPED_DATES and at > now:
            nxt = at
            break
    when = f"{nxt:%a %b %d %H:%M}" if nxt else "unknown"
    if pend:
        m = pend[0][0]
        return [(WARN, "next problem", f"on hold until '{m['title']}' is solved (next run {when} sends a nudge)",
                 "solve it; if the problem itself is broken, report it with b in the TUI")]
    return [(OK, "next problem", f"next scheduled run {when}", "")]


def run_checks(offline=False, on_result=None):
    groups = [
        ("Environment", lambda: [check_python(), check_textual()]),
        ("Repository", check_git_state),
        ("GitHub", (lambda: [(WARN, "GitHub", "skipped (--offline)", "")]) if offline else check_remote),
        ("Auto-push", check_autosync),
        ("Claude Code", check_claude),
        ("Editor", check_editor),
        ("Data", check_data),
        ("Schedule", check_schedule),
    ]
    results = []
    for name, fn in groups:
        try:
            rows = fn()
        except Exception as e:  # noqa: BLE001
            rows = [(FAIL, name, f"check crashed: {e!r}", "")]
        results.append((name, rows))
        if on_result:
            on_result(name, rows)
    return results


def main():
    offline = "--offline" in sys.argv
    icon = {OK: "✓", WARN: "!", FAIL: "✗"}
    worst = OK

    def show(group, rows):
        nonlocal worst
        print(group)
        for level, title, detail, fix in rows:
            print(f"  {icon[level]} {title}: {detail}")
            if fix and level != OK:
                print(f"      fix: {fix}")
            if level == FAIL or (level == WARN and worst == OK):
                worst = level
    run_checks(offline, on_result=show)
    print({OK: "\nAll good.", WARN: "\nWorking, with warnings.", FAIL: "\nSomething needs fixing (see ✗ above)."}[worst])
    sys.exit(1 if worst == FAIL else 0)


if __name__ == "__main__":
    main()
