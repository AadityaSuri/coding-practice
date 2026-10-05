#!/usr/bin/env python3
"""Commit and push your progress in the background.

runner.py starts this automatically (detached) every time it writes progress.json:
after a full test run, after marking a problem bad, and after a timed session. It
commits progress.json plus the problem's folder (solution.py, snapshots, notes,
answers), pulls with rebase, and pushes.

    python autosync.py [problems/<id> ...]     sync now (what runner.py runs)
    python autosync.py --status                show the last sync result

Turn it off with PRACTICE_AUTOPUSH=0 in your environment, or
{"autopush": false} in .tui_settings.json.

Safety: one sync at a time (a lock file in .git/); syncs requested while one is
running are merged into a single follow-up. If the rebase hits a conflict it is
aborted, so the repo is never left mid-rebase; the result goes to the log.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GIT_DIR = ROOT / ".git"
LOCK = GIT_DIR / "practice-sync.lock"
PENDING = GIT_DIR / "practice-sync.pending"
LOG = GIT_DIR / "practice-sync.log"
SETTINGS = ROOT / ".tui_settings.json"
STALE_LOCK_S = 300


def enabled():
    if os.environ.get("PRACTICE_AUTOPUSH", "1").strip().lower() in ("0", "false", "no", "off"):
        return False
    try:
        return json.loads(SETTINGS.read_text()).get("autopush", True) is not False
    except (OSError, json.JSONDecodeError):
        return True


def trigger(paths=()):
    """Start a detached background sync. Never raises, never blocks."""
    if not enabled() or not GIT_DIR.is_dir():
        return False
    try:
        rel = [str(Path(p).resolve().relative_to(ROOT)) for p in paths]
    except ValueError:
        rel = []
    try:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *rel], cwd=ROOT,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except OSError:
        return False


def git(*args, timeout=120):
    try:
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def log(ok, msg):
    if len(msg) > 500:
        msg = msg[:160] + " ... " + msg[-300:]
    entry = {"ts": int(time.time()), "ok": ok, "msg": msg}
    try:
        with LOG.open("a") as f:
            f.write(json.dumps(entry) + "\n")
        lines = LOG.read_text().splitlines()
        if len(lines) > 200:
            LOG.write_text("\n".join(lines[-200:]) + "\n")
    except OSError:
        pass


def last_status():
    try:
        return json.loads(LOG.read_text().splitlines()[-1])
    except (OSError, IndexError, json.JSONDecodeError):
        return None


def acquire():
    try:
        if LOCK.exists() and time.time() - LOCK.stat().st_mtime > STALE_LOCK_S:
            LOCK.unlink()
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except FileExistsError:
        return False


def release():
    try:
        LOCK.unlink()
    except OSError:
        pass


def with_lock(fn, wait=30):
    """Run fn() holding the sync lock (waits for a running sync). Returns (ok, msg)."""
    deadline = time.time() + wait
    while not acquire():
        if time.time() > deadline:
            return False, "another sync is still running; try again shortly"
        time.sleep(0.5)
    try:
        return fn()
    finally:
        release()


def pull():
    """git pull --rebase; on failure abort the rebase so the repo is never left mid-rebase."""
    code, out = git("pull", "--rebase", "--autostash", "origin", "main")
    if code:
        git("rebase", "--abort")
        return False, f"pull failed (rebase aborted): {out}"
    return True, out


def sync_once(paths):
    targets = ["progress.json"] + [p for p in paths if (ROOT / p).exists()]
    code, out = git("add", "-A", "--", *targets)
    if code:
        return False, f"git add failed: {out}"
    staged, _ = git("diff", "--cached", "--quiet")
    committed = False
    if staged != 0:
        what = ", ".join(Path(p).name for p in paths) or "progress"
        code, out = git("commit", "-m", f"practice: {what} ({time.strftime('%Y-%m-%d %H:%M')})")
        if code:
            return False, f"git commit failed: {out}"
        committed = True
    code, out = git("pull", "--rebase", "--autostash", "origin", "main")
    if code:
        git("rebase", "--abort")
        return False, f"pull failed (rebase aborted, your commit is kept locally): {out}"
    ahead_code, ahead = git("rev-list", "--count", "@{u}..HEAD")
    if ahead_code == 0 and ahead.strip() == "0":
        return True, "up to date" if not committed else "committed, nothing to push"
    code, out = git("push", "origin", "main")
    if code:
        return False, f"push failed (commit kept locally): {out}"
    return True, "pushed"


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--status":
        s = last_status()
        if not s:
            print("no syncs yet")
        else:
            print(f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(s['ts']))}  "
                  f"{'ok' if s['ok'] else 'FAILED'}: {s['msg']}")
        return
    paths = sys.argv[1:]
    if not acquire():
        # another sync is running: leave a note so it does one more pass with our paths
        try:
            with PENDING.open("a") as f:
                f.write("\n".join(paths) + "\n")
        except OSError:
            pass
        return
    try:
        for _ in range(5):
            ok, msg = sync_once(paths)
            log(ok, msg)
            if not PENDING.exists():
                break
            try:
                paths = sorted({p for p in PENDING.read_text().split("\n") if p.strip()} | set(paths))
                PENDING.unlink()
            except OSError:
                break
    finally:
        release()


if __name__ == "__main__":
    main()
