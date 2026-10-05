#!/usr/bin/env python3
"""Two interviewer conversations, run through the Claude Code CLI (`claude -p`), Claude Sonnet 5.5.

1. Clarifying questions (problems with meta.clarify = true). Some details are left
   unspecified on purpose, as in real interview rounds. Ask about them; the answers
   become part of your spec. Asking is free.

       python interview.py ask problems/<id> "are change days inclusive?"

   The authoritative answers live in _ref/clarifications.json; the interviewer only
   reveals the ones your question is actually about. Transcript: clarifications.md.

2. Follow-up interview (after you solve a problem). The interviewer asks the questions
   in followups.md one at a time, pushes on weak or vague answers, then wraps up.
   Transcript: interview.md, reviewed by the next scheduled run.

       python interview.py followups problems/<id>

Model: Claude Sonnet 5.5; override with {"interview_model": "..."} in .tui_settings.json.
"""
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import runner

ROOT = Path(__file__).resolve().parent
SETTINGS = ROOT / ".tui_settings.json"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_PROBES_PER_QUESTION = 2
TIMEOUT_S = 240


def model():
    try:
        return json.loads(SETTINGS.read_text()).get("interview_model") or DEFAULT_MODEL
    except (OSError, ValueError):
        return DEFAULT_MODEL


def available():
    return shutil.which("claude") is not None


def _claude(instruction, context):
    """Run claude -p with no tools. Returns (ok, text)."""
    if not available():
        return False, "The `claude` command (Claude Code) isn't on your PATH."
    try:
        p = subprocess.run(["claude", "-p", "--model", model(), "--tools", "", "--no-session-persistence",
                            instruction], input=context, capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return False, f"`claude` didn't answer within {TIMEOUT_S}s."
    except OSError as e:
        return False, f"couldn't run `claude`: {e}"
    text = (p.stdout or "").strip()
    if p.returncode != 0 or not text:
        last = ((p.stderr or p.stdout or "no output").strip().splitlines() or ["no output"])[-1]
        if any(w in last.lower() for w in ("authenticat", "oauth", "login", "unauthorized", "api key")):
            return False, "Your Claude Code login has expired. Run `claude auth login`, then try again."
        if "model" in last.lower():
            return False, (f"`claude` couldn't use the model {model()!r}: {last}. "
                           'Set another with {"interview_model": "sonnet"} in .tui_settings.json.')
        return False, f"`claude` failed: {last}"
    return True, text


# --------------------------------------------------------------------------
# 1. clarifying questions
# --------------------------------------------------------------------------
def load_points(pdir):
    try:
        return json.loads((Path(pdir) / "_ref" / "clarifications.json").read_text()).get("points", [])
    except (OSError, ValueError):
        return []


def _statement(pdir, meta, level):
    pdir = Path(pdir)
    parts = [f"# {meta['title']} (candidate is on level {level} of {meta['levels']})"]
    if (pdir / "THEORY.md").exists():
        parts.append("## THEORY.md\n" + (pdir / "THEORY.md").read_text())
    for lv in range(1, level + 1):
        parts.append(f"## level{lv}.md\n" + (pdir / f"level{lv}.md").read_text())
    return "\n\n".join(parts)


ASK_INSTRUCTION = """You are the interviewer in a practical coding round. The candidate is asking a clarifying
question about the problem below (stdin). Some details were deliberately left out of the statement;
their authoritative answers are listed under HIDDEN POINTS.

Rules:
- If the question is about a hidden point, answer it precisely using exactly that point's answer
  (you may rephrase, never change the rule). Only reveal the points the question is actually about.
- If the statement already answers it, say so briefly and point to where (level and section).
- If it's about something neither the statement nor the hidden points cover, say the tests don't
  depend on it, so any reasonable choice is fine as long as they state it.
- Never give hints about algorithms, data structures, complexity or code. If asked, decline politely
  like an interviewer would ("that's up to you").
- Be brief: 1-3 sentences, plain prose, like talking to a candidate.

End with exactly one final line listing the hidden point ids your answer revealed:
COVERS: <comma-separated ids, or none>"""


def ask(pdir, meta, level, question):
    """Ask the interviewer. Returns (ok, answer, covered_ids)."""
    pdir = Path(pdir)
    points = [p for p in load_points(pdir) if p.get("level", 1) <= level]
    context = (_statement(pdir, meta, level) + "\n\n## HIDDEN POINTS\n" +
               ("\n".join(f"- {p['id']} (level {p.get('level', 1)}, {p.get('topic', '')}): {p['answer']}"
                          for p in points) or "(none for the levels unlocked so far)") +
               ("\n\n## Earlier questions and answers\n" + (pdir / "clarifications.md").read_text()
                if (pdir / "clarifications.md").exists() else "") +
               f"\n\n## Candidate's question\n{question.strip()}\n")
    ok, out = _claude(ASK_INSTRUCTION, context)
    if not ok:
        return False, out, []
    lines = out.strip().splitlines()
    covered, body = [], lines
    if lines and lines[-1].strip().upper().startswith("COVERS:"):
        ids = lines[-1].split(":", 1)[1]
        valid = {p["id"] for p in points}
        covered = [x.strip() for x in ids.split(",") if x.strip() in valid]
        body = lines[:-1]
    answer = "\n".join(body).strip()
    record_question(meta, pdir, level, question, answer, covered)
    return True, answer, covered


def record_question(meta, pdir, level, question, answer, covered):
    data = runner.load_progress()
    rec = runner._record(data, meta)
    rec.setdefault("questions", []).append({"level": level, "ts": int(time.time()), "covers": covered})
    runner._save_progress(data)
    path = Path(pdir) / "clarifications.md"
    head = "" if path.exists() else (f"# Clarifying questions: {meta['title']}\n\n"
                                     "Answers here are part of the spec.\n")
    with path.open("a") as f:
        f.write(f"{head}\n**You (level {level}):** {question.strip()}\n\n**Interviewer:** {answer}\n")
    runner._autosync(meta)


def clarified(meta, pdir):
    """(ids revealed so far, total points in unlocked levels)."""
    rec = runner.problem_record(meta) or {}
    seen = {i for q in rec.get("questions", []) for i in q.get("covers", [])}
    level, passed = runner.current_level(meta)
    upto = meta["levels"] if passed >= meta["levels"] else level
    pts = [p for p in load_points(pdir) if p.get("level", 1) <= upto]
    return seen & {p["id"] for p in pts}, len(pts)


# --------------------------------------------------------------------------
# 2. follow-up interview
# --------------------------------------------------------------------------
def followup_questions(pdir):
    path = Path(pdir) / "followups.md"
    if not path.exists():
        return []
    return [re.sub(r"^\d+\.\s*", "", ln.strip()) for ln in path.read_text().splitlines()
            if re.match(r"^\d+\.\s", ln.strip())]


FOLLOWUP_INSTRUCTION = """You are a senior engineer running the design follow-up part of an interview, after the
candidate solved a coding problem. stdin has the problem, their solution, the follow-up questions,
and the conversation so far.

Run the interview like a real one:
- Ask the follow-up questions in order, one at a time. You may rephrase them conversationally.
- After each answer, decide: if it's vague, hand-wavy, misses a key failure mode or trade-off, or
  you'd naturally dig deeper, ask ONE pointed probing question (at most {probes} probes per
  question). Otherwise briefly acknowledge (one short sentence, no praise inflation) and move on.
- Don't lecture or give away the ideal answer while the interview is running.
- When every question has been covered, give a short wrap-up: 3-5 bullets on what was strong and
  what an interviewer would want to see more of, then stop.
- Keep each message short (under 120 words), plain conversational prose.

End every message with exactly one final line:
STATE: Q<n>   (the question number you're currently on; use the same number when probing)
or, for the wrap-up:
STATE: DONE"""


def transcript_path(pdir):
    return Path(pdir) / "interview.md"


def load_transcript(pdir):
    """[(role, text)] from interview.md; role is 'interviewer' or 'you'."""
    path = transcript_path(pdir)
    if not path.exists():
        return []
    turns, role, buf = [], None, []
    for line in path.read_text().splitlines():
        m = re.match(r"^\*\*(Interviewer|You):\*\*\s?(.*)$", line)
        if m:
            if role:
                turns.append((role, "\n".join(buf).strip()))
            role, buf = ("interviewer" if m.group(1) == "Interviewer" else "you"), [m.group(2)]
        elif role:
            buf.append(line)
    if role:
        turns.append((role, "\n".join(buf).strip()))
    return turns


def is_done(pdir):
    return transcript_path(pdir).exists() and "<!-- interview complete -->" in transcript_path(pdir).read_text()


def _append(pdir, meta, role, text, done=False):
    path = transcript_path(pdir)
    if not path.exists():
        path.write_text(f"# Follow-up interview: {meta['title']}\n\n"
                        f"Model: {model()}. Reviewed by the next scheduled run.\n")
    with path.open("a") as f:
        f.write(f"\n**{'Interviewer' if role == 'interviewer' else 'You'}:** {text.strip()}\n")
        if done:
            f.write("\n<!-- interview complete -->\n")


def next_interviewer_turn(pdir, meta, answer=None):
    """Append the candidate's answer (if any), get the interviewer's next message.

    Returns (ok, message, done)."""
    pdir = Path(pdir)
    qs = followup_questions(pdir)
    if not qs:
        return False, "This problem has no follow-up questions.", True
    if answer is not None:
        _append(pdir, meta, "you", answer)
    turns = load_transcript(pdir)
    interviewer_turns = sum(1 for r, _ in turns if r == "interviewer")
    force_done = interviewer_turns >= len(qs) * (MAX_PROBES_PER_QUESTION + 1) + 1
    context = "\n\n".join([
        f"# Problem: {meta['title']}",
        "\n\n".join((pdir / f"level{lv}.md").read_text() for lv in range(1, meta["levels"] + 1)),
        "## Their solution.py\n```python\n" + (pdir / "solution.py").read_text() + "\n```",
        "## Follow-up questions\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(qs, 1)),
        "## Conversation so far\n" + ("\n\n".join(f"{'Interviewer' if r == 'interviewer' else 'Candidate'}: {t}"
                                                  for r, t in turns) or "(not started: ask question 1)"),
        "(You've run out of time: give the wrap-up now.)" if force_done else "",
    ])
    ok, out = _claude(FOLLOWUP_INSTRUCTION.format(probes=MAX_PROBES_PER_QUESTION), context)
    if not ok:
        return False, out, False
    lines = out.strip().splitlines()
    done = force_done
    if lines and lines[-1].strip().upper().startswith("STATE:"):
        done = done or "DONE" in lines[-1].upper()
        lines = lines[:-1]
    msg = "\n".join(lines).strip()
    _append(pdir, meta, "interviewer", msg, done=done)
    if done:
        data = runner.load_progress()
        rec = runner._record(data, meta)
        rec["interview"] = {"done": True, "ts": int(time.time()), "turns": len(load_transcript(pdir))}
        runner._save_progress(data)
        runner._autosync(meta)
    return True, msg, done


def restart(pdir):
    path = transcript_path(pdir)
    if path.exists():
        n = 1
        while (Path(pdir) / f"interview.{n}.md").exists():
            n += 1
        path.rename(Path(pdir) / f"interview.{n}.md")


# --------------------------------------------------------------------------
def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "ask":
        pdir = Path(sys.argv[2]).resolve()
        meta = runner.load_meta(pdir)
        level = runner.current_level(meta)[0]
        ok, ans, _ = ask(pdir, meta, level, " ".join(sys.argv[3:]))
        if not ok:
            sys.exit(ans)
        print(ans)
        return
    if len(sys.argv) == 3 and sys.argv[1] == "followups":
        pdir = Path(sys.argv[2]).resolve()
        meta = runner.load_meta(pdir)
        if is_done(pdir):
            print("Interview already complete (interview.md).")
            return
        answer = None
        while True:
            ok, msg, done = next_interviewer_turn(pdir, meta, answer)
            if not ok:
                sys.exit(msg)
            print(f"\nInterviewer: {msg}\n")
            if done:
                print("(saved to interview.md)")
                return
            answer = input("You (blank line to pause): ").strip()
            if not answer:
                print("Paused; run the same command to continue.")
                return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
