#!/usr/bin/env python3
"""Socratic hints from the Claude Code CLI (`claude`), at most 3 per problem.

    python hint.py problems/<id>          get the next hint for your current level

Each hint is appended to the problem's hints.md, logged in progress.json, and lowers the
problem's score (pick_next.HINT_PENALTY each). Hints escalate: 1 is a question that points
your attention, 2 names the idea or data structure, 3 outlines the approach in prose.
None of them contain code. Requires the `claude` command (Claude Code) on your PATH.
Hints use Claude Sonnet 5.5 (DEFAULT_HINT_MODEL); override with "hint_model" in .tui_settings.json.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import runner

# Model for hints, passed to `claude -p --model`. Override per machine with
# {"hint_model": "<model or alias>"} in .tui_settings.json.
DEFAULT_HINT_MODEL = "claude-sonnet-5-5"
SETTINGS = Path(__file__).resolve().parent / ".tui_settings.json"

LEVEL_GUIDE = {
    1: "Ask one or two pointed questions that direct attention to what they're missing or getting wrong. "
       "Don't name the technique or data structure.",
    2: "Name the key idea, invariant or data structure they need, and why the current approach falls short. "
       "Don't describe the algorithm step by step.",
    3: "Outline the approach in 3-6 prose steps, including the data structures and the complexity it achieves. "
       "Still no code and no pseudocode.",
}


def hint_model():
    import json
    try:
        return json.loads(SETTINGS.read_text()).get("hint_model") or DEFAULT_HINT_MODEL
    except (OSError, ValueError):
        return DEFAULT_HINT_MODEL


def claude_available():
    return shutil.which("claude") is not None


def build_context(pdir, meta, level, failure_text=""):
    pdir = Path(pdir)
    parts = [f"# Problem: {meta['title']} (currently on level {level} of {meta['levels']})"]
    if (pdir / "THEORY.md").exists():
        parts.append("## THEORY.md\n" + (pdir / "THEORY.md").read_text())
    for lv in range(1, level + 1):
        parts.append(f"## level{lv}.md\n" + (pdir / f"level{lv}.md").read_text())
    parts.append("## Their current solution.py\n```python\n" + (pdir / "solution.py").read_text() + "\n```")
    if (pdir / "clarifications.md").exists():
        parts.append("## Clarifications the interviewer gave (part of the spec)\n" + (pdir / "clarifications.md").read_text())
    if failure_text:
        parts.append("## Latest failing test\n" + failure_text)
    if (pdir / "hints.md").exists():
        parts.append("## Hints already given\n" + (pdir / "hints.md").read_text())
    return "\n\n".join(parts)


def get_hint(pdir, meta, level, n, failure_text="", timeout=240):
    """Return (ok, text). Never raises for CLI problems."""
    if not claude_available():
        return False, ("The `claude` command isn't on your PATH. Install Claude Code "
                       "(https://docs.claude.com/en/docs/claude-code) and log in, then try again.")
    instruction = (
        "You are an interviewer helping a candidate who is stuck on a multi-level coding problem. "
        f"Give hint {n} of {runner.MAX_HINTS} for level {level}. {LEVEL_GUIDE[min(n, 3)]} "
        "Never write code or pseudocode, never reveal the full solution, and don't repeat earlier hints. "
        "Base it on their actual code and the failing test if there is one. Reply with the hint only, "
        "in at most 120 words of Markdown. The problem, their code and context follow on stdin."
    )
    try:
        p = subprocess.run(["claude", "-p", "--model", hint_model(), instruction],
                           input=build_context(pdir, meta, level, failure_text),
                           capture_output=True, text=True, timeout=timeout, cwd=pdir)
    except subprocess.TimeoutExpired:
        return False, f"`claude` didn't answer within {timeout}s."
    except OSError as e:
        return False, f"couldn't run `claude`: {e}"
    text = (p.stdout or "").strip()
    if p.returncode != 0 or not text:
        err = (p.stderr or p.stdout or "no output").strip().splitlines()
        last = err[-1] if err else "no output"
        if any(w in last.lower() for w in ("authenticat", "oauth", "login", "log in", "unauthorized", "api key")):
            return False, ("Your Claude Code login has expired or is missing. In a terminal, run "
                           "`claude auth login` and finish the browser sign-in, then press h again. No hint was used.\n\n"
                           f"(claude said: {last})")
        if "model" in last.lower():
            return False, (f"`claude` couldn't use the hint model {hint_model()!r}: {last}\n\nSet another with "
                           '{"hint_model": "sonnet"} in .tui_settings.json. No hint was used.')
        return False, f"`claude` failed: {last}\n\nNo hint was used."
    return True, text


def hints_used(meta):
    rec = runner.problem_record(meta) or {}
    return len(rec.get("hints") or [])


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pdir = Path(sys.argv[1]).resolve()
    meta = runner.load_meta(pdir)
    used = hints_used(meta)
    if used >= runner.MAX_HINTS:
        sys.exit(f"You've used all {runner.MAX_HINTS} hints for this problem.")
    level, _ = runner.current_level(meta)
    print(f"Asking for hint {used + 1} of {runner.MAX_HINTS} (level {level}); it lowers this problem's score...")
    ok, text = get_hint(pdir, meta, level, used + 1)
    if not ok:
        sys.exit(text)
    runner.record_hint(meta, pdir, level, text)
    print("\n" + text + "\n\n(saved to hints.md)")


if __name__ == "__main__":
    main()
