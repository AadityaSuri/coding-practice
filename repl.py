#!/usr/bin/env python3
"""A Python prompt with a problem's solution.py loaded (the TUI's REPL tab).

    python repl.py problems/<id>        # plain interactive use from a terminal

The TUI runs this file as a child process with --serve and talks to it over JSON lines:
request {"src": "<one line>"} -> response {"out": "<printed text>", "more": <needs more lines>}.
ctrl+c in the TUI sends SIGINT to the child, which interrupts the running statement.
"""
import code
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT_LIMIT = 20000


def namespace(pdir):
    """Names available at the prompt: the solution's own names, `sol` (the module), `examples`."""
    sys.path.insert(0, str(ROOT))
    import runner
    ns = {"__name__": "__repl__"}
    notes = []
    try:
        mod = runner._load_module(str(pdir / "solution.py"), "solution")
        ns.update({k: v for k, v in vars(mod).items() if not k.startswith("__")})
        ns["sol"] = mod
    except BaseException as e:  # noqa: BLE001
        import traceback
        notes.append("solution.py failed to load:\n" + "".join(traceback.format_exception(e)).rstrip())
    try:
        meta = runner.load_meta(pdir)
        level = runner.current_level(meta)[0]
        ns["examples"] = {lv: [c["input"] for c in runner.load_level(pdir, lv)["visible"]]
                          for lv in range(1, level + 1)}
    except Exception:  # noqa: BLE001
        ns["examples"] = {}
    import pprint
    ns["pp"] = pprint.pprint
    return ns, notes


def banner(ns):
    names = sorted(k for k, v in ns.items()
                   if k not in ("sol", "examples", "pp", "__name__") and callable(v)
                   and getattr(v, "__module__", None) == "solution")
    lines = ["solution.py is loaded: its names are in scope" + (f" ({', '.join(names[:8])}"
                                                               + (", ..." if len(names) > 8 else "") + ")"
                                                               if names else "") + ", and the module is `sol`.",
             "examples[level][i] is visible example i of a level (an input in the test format); pp() pretty-prints.",
             "The prompt restarts with a fresh namespace whenever solution.py changes."]
    return "\n".join(lines)


def serve(pdir):
    os.chdir(pdir)
    out = sys.stdout
    sys.stdout = io.StringIO()       # anything printed while loading goes into the first reply
    ns, notes = namespace(pdir)
    console = code.InteractiveConsole(ns, filename="<repl>")
    loaded = sys.stdout.getvalue()
    sys.stdout = sys.__stdout__
    first = "\n".join(x for x in [loaded.rstrip(), *notes, banner(ns)] if x)
    out.write(json.dumps({"out": first, "more": False}) + "\n")
    out.flush()
    while True:
        try:
            line = sys.stdin.readline()
        except KeyboardInterrupt:
            continue
        if not line:
            return
        try:
            req = json.loads(line)
            src = req["src"]
        except (ValueError, KeyError, TypeError):
            continue
        if req.get("reset"):                 # ctrl+c at a "..." prompt: drop the unfinished statement
            console.resetbuffer()
            out.write(json.dumps({"out": "", "more": False}) + "\n")
            out.flush()
            continue
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                more = console.push(src)
        except KeyboardInterrupt:
            console.resetbuffer()
            buf.write("KeyboardInterrupt\n")
            more = False
        except SystemExit:
            buf.write("(exit() is ignored here; esc leaves the prompt)\n")
            more = False
        text = buf.getvalue()
        if len(text) > OUTPUT_LIMIT:
            text = text[:OUTPUT_LIMIT] + f"\n... ({len(text) - OUTPUT_LIMIT} more characters)"
        out.write(json.dumps({"out": text, "more": more}) + "\n")
        out.flush()


class Repl:
    """Client side: one child process per solution.py version."""

    def __init__(self, pdir):
        self.pdir = Path(pdir).resolve()
        self.proc = None
        self.mtime = None
        self.lock = threading.Lock()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def solution_mtime(self):
        try:
            return (self.pdir / "solution.py").stat().st_mtime
        except OSError:
            return None

    def stale(self):
        return self.alive() and self.solution_mtime() != self.mtime

    def start(self):
        """(Re)start the child. Returns its banner text."""
        self.close()
        self.mtime = self.solution_mtime()
        self.proc = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve()), "--serve", str(self.pdir)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, bufsize=1, start_new_session=True)
        return self._read()["out"]

    def _read(self):
        line = self.proc.stdout.readline()
        if not line:
            return {"out": "(the Python process exited; the next line starts a new one)", "more": False}
        try:
            return json.loads(line)
        except ValueError:
            return {"out": line, "more": False}

    def send(self, src, reset=False):
        """Run one line (or drop the unfinished statement with reset=True). Returns (output, more)."""
        with self.lock:
            if not self.alive():
                self.start()
            self.proc.stdin.write(json.dumps({"src": src, "reset": reset}) + "\n")
            self.proc.stdin.flush()
            res = self._read()
            return res.get("out", ""), bool(res.get("more"))

    def interrupt(self):
        if self.alive():
            try:
                self.proc.send_signal(signal.SIGINT)
            except OSError:
                pass

    def close(self):
        if self.proc is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.terminate()
                self.proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
        self.proc = None


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--serve":
        serve(Path(sys.argv[2]).resolve())
        return
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pdir = Path(sys.argv[1]).resolve()
    os.chdir(pdir)
    ns, notes = namespace(pdir)
    code.interact(banner="\n".join([*notes, banner(ns)]), local=ns, exitmsg="")


if __name__ == "__main__":
    main()
