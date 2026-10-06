# coding-practice

Systems-flavoured, multi-level coding problems (billing engines, KV stores, buffer pools, batching schedulers, log processors...) generated on a schedule: Mon/Wed/Sat, around 1pm Pacific. Each problem has 3-5 levels that extend the same single-file solution, like a progressive interview round. Theme, format and difficulty come from your history in `progress.json`; every problem is written from scratch.

## Terminal UI (recommended)

```
pip install -r requirements.txt     # once: installs textual
python practice.py
```

Everything except editing happens here; `solution.py` opens in VS Code, where this repo's `.vscode/settings.json` turns off completions, snippets, parameter hints and Copilot (syntax highlighting and error squiggles stay). Open the repo folder in VS Code for those settings to apply; `e` does that for you. If the `code` command isn't on your PATH, run "Shell Command: Install 'code' command in PATH" from VS Code's command palette.

Suggested setup: open the repo folder in VS Code and run the TUI in its integrated terminal (or "Tasks: Run Task" → "Practice TUI"). The repo's VS Code settings put the terminal panel on the **left** and the editor on the **right**, so `e` opens `solution.py` beside the TUI. VS Code only applies the panel position to folders it hasn't opened before; if your panel is still at the bottom, run "View: Move Panel Left" from the command palette once and VS Code remembers it for this folder. Drag the border between them to taste; `ctrl+b` / `cmd+b` hides the file explorer for more room.

On launch the TUI runs `git pull` in the background (it shares a lock with auto-push, and a failed rebase is aborted), then refreshes the problem list; `g` pulls again. Turn it off with `{"pull_on_start": false}` in `.tui_settings.json`.

Theme: `ctrl+p` → "Change theme" previews and switches between Textual's built-in themes (Tokyo Night by default; Catppuccin, Nord, Gruvbox, Rosé Pine, Flexoki, Dracula, Solarized, light variants...). Your choice is saved locally in `.tui_settings.json`.

Home screen: problem list (levels ●●○○, ◆ = pre-written levels) and a dashboard with your tier, progress toward the next step up, weakest themes, and when the next problem arrives. It also lists your pending topic requests and solved problems that are due for a redo (30+ days old). `enter` open · `f` filter (all / in progress / solved / new) · `n` request a topic for a future problem · `a` VS Code autocomplete on/off (regular completions only; AI suggestions are always off) · `s` show/hide the stats panel (remembered) · `D` doctor · `g` git pull · `p` commit + push your work · `r` refresh · `q` quit.

Problem screen:

| key | action |
|---|---|
| `e` | open `solution.py` in VS Code |
| `t` | run tests for your current level (plus all earlier levels), logged; new level tabs appear when you unlock them |
| `T` | run only the level whose tab you last viewed (e.g. go to the Lv1 tab, press `T`); not logged. If it fully passes a level you've already passed and the code changed, it's saved as a new snapshot version of that level. `z` and `u` also act on the viewed level, shown in the status bar |
| `i` | ask the interviewer a clarifying question (problems that deliberately leave details unspecified; free; answers become part of the spec, in the Interviewer tab) |
| `v` | run only the visible examples (not logged) |
| `E` | jump to the error: when a test raises, Run shows the traceback frames inside `solution.py` (click any `line N` to jump there). `E` opens VS Code at the innermost one and highlights it in the Solution tab |
| `r` | REPL tab: a Python prompt with your solution loaded (its functions/classes in scope, the module as `sol`, `examples[level][i]` = the visible inputs, `pp()` pretty-prints). Multi-line statements work, ↑/↓ recall history, `ctrl+c` interrupts a long-running call, and it restarts with a fresh namespace whenever `solution.py` changes. Also `python repl.py problems/<id>` |
| `x` | copy the last failing test's input into the Custom tab, to shrink it and poke at it |
| `c` / `ctrl+r` | Custom tab / run it: your output vs the reference's expected output (when the input satisfies your current level's constraints), with a diff, timing and your `print()` output. `n` loads the examples |
| `o` | open `notes.md` (a planning template) in VS Code; shown in the Notes tab |
| `ctrl+t` | timed mode: start a countdown for the whole problem (default 90 minutes, CodeSignal-style); press again to stop. Results go to the History tab |
| `a` | follow-up interview: once you've solved the problem, Claude (Sonnet 5.5) asks the design follow-ups one at a time and probes weak answers; pause with esc, resume with `a`; transcript `interview.md` is reviewed |
| `p` | commit + push your solution, notes, interview, snapshots and progress |
| `?` | every key, including ones not on the key bar |
| `z` | Perf tab: profile your solution vs the reference on growing inputs: times, ratio, peak memory, the growth slope (~1 linear, ~2 quadratic) and the intended complexity |
| `u` | coverage: highlights the lines of `solution.py` no test executes (Solution tab) |
| `h` | Q&A tab: chat with Claude (Claude Code's `claude` CLI, Claude Sonnet 5.5; override with `"qa_model"` in `.tui_settings.json`) about the problem and your solution. It sees the unlocked levels and your current `solution.py`. It never writes code, pseudocode or diagrams; it won't confirm or deny whether a technique fits or whether your code is right, it only nudges you toward the approach and toward edge cases to try; questions about the statement itself (input format, sizes, what a field or example means) get direct answers. Replies are checked for code and drawings before you see them. Saved to `qa.md` (reviewed by the next scheduled run); asking doesn't change your score |
| `f` | rate the problem (difficulty, fun, comment); also asked automatically when you finish |
| `R` | redo a solved problem from scratch: archives your work to `attempts/attemptN/`, resets `solution.py`; History compares attempts |
| `d` | in Snapshots: toggle full code / diff against the previous snapshot |
| `y` / `ctrl+c` (`cmd+c` where the terminal passes it through) | in Snapshots: copy the selected snapshot's code to the clipboard |
| `b` | report a problem with the problem: describe it, and Claude Code (Opus 5.5) investigates in a sandbox copy. A validated fix to the spec/tests is applied (your solution and progress are untouched), "not a bug" comes with an explanation, and if it can't be fixed you can mark the problem bad instead. Logged in `REPAIRS.md` |
| `D` | Doctor: checks git and GitHub access, auto-push, Claude Code login, VS Code, data files and the schedule, with a fix for anything broken (also on the home screen) |
| `\|` | tmux-style split: the current pane splits side by side and the current tab moves into the new pane on the right (the level tabs move together). Any pane can be split again, in either direction, nesting as deep as you like |
| `_` | the same, top/bottom: the current tab moves into a new pane below |
| `tab` / `shift+tab` | next / previous pane, in reading order (with one pane, tab moves focus as usual; in the REPL it indents) |
| `m` | move the current tab to the next pane; a pane left without tabs closes |
| `X` | close the current pane (its tabs go to the next pane) |
| `=` | join all panes back into one |
| `shift+←` / `shift+→` | move the current tab left / right within its pane |
| `<` / `>` | shrink / grow the current pane within its split; or drag any divider with the mouse |
| `M` | zoom the current pane to the full screen (hides the other panes and the status bar); `M` again restores, `tab` zooms the next pane |
| `←` / `→` (or `[` / `]`) | previous / next tab in the current pane, from anywhere on the screen (inside the custom-input editor the arrows move the cursor; `esc` first) |
| `↑` / `↓`, `PgUp` / `PgDn` | scroll the current tab; `esc` leaves an input box, then goes back |

The problem screen has no key bar: `?` (also clickable in the status bar) lists every key. To bring the bar back, set `{"key_bar": true}` in `.tui_settings.json`. The status bar shows your level track (`✓ Lv1 ─ ▸ Lv2 ─ ○ Lv3`; click a level to open it) and, after a run that raised, where the error happened. The pane you're working in has the highlighted tab. On the home screen, the highlighted problem's levels, results and last activity are shown under the list.

When a test fails, Run shows that test's own `print()` output (up to 60 lines; also when it timed out or crashed), and the traceback frames inside your code.

There's one pane by default. The pane layout (the split tree, which tabs are in which pane, their order and the divider positions) is saved in `.tui_settings.json` and applies to every problem.

Tabs: unlocked levels, Theory (when present), Tests (the visible test cases of every unlocked level, with input, expected output and pass/fail from your last run; click ▶ run next to an example to run just that one, or ▶ run all for a level, and the result, diff, error traceback and prints appear right under it; not logged), Interviewer (when the problem has clarifying questions), Run, Perf, Custom, REPL, Notes, Solution (your current code, read-only, with coverage highlights), Snapshots (your solution saved automatically whenever `t` passes every level it ran, or `T` fully passes an already-passed level: the first pass of each level, plus a new version of the top level whenever a later all-passing run has changed code, e.g. a rewrite after finishing. Each gets a short title from Claude Sonnet 5.5 (`"snapshot_model"` in `.tui_settings.json`), shown as "Level N: description"), History (every logged run with per-level pass counts, timed sessions, earlier attempts), Q&A, Follow-ups (with your interview transcript), Reference (the intended solution, only after you pass every level; bug-squash problems also list the planted bugs), Review (once written).

Every run shows approximate peak memory per level. Failures show a table of exactly where your output differs from the expected one (keys, indices or class-mode ops), instead of two long JSON blobs. The home dashboard has your tier, a daily streak and a 16-week activity calendar. Solved problems stay in the list; `f` filters it, and `git log -p problems/<id>/solution.py` shows how your solution changed between pushes.

## Solving from the command line

The TUI is a front end for `runner.py`; the CLI still works on its own:

```
git pull
# if the folder has THEORY.md, read it first
# read problems/<id>/level1.md, edit problems/<id>/solution.py
python runner.py problems/<id> --visible     # quick check on examples, not logged
python runner.py problems/<id>               # full tests for your current level, logged
# when it says "Level 2 unlocked", open level2.md and keep going
# when complete: python interview.py followups problems/<id>
# progress, solution, notes and snapshots are pushed automatically after each full run
```

The runner tests your current level plus every earlier level (later changes can break earlier behaviour), prints per-level pass counts and peak memory, and shows the first failing case. Your pushed `progress.json` drives what comes next, and your pushed code is what gets reviewed and reused in callbacks.

- `--only N` runs just level N (never logged). `--level N` runs levels 1..N regardless of progress; `--no-record` runs without logging (or pushing).
- `--profile` / `--coverage`: the TUI's `z` / `u` (combine with `--level N`).
- `--rate 3 4 "comment"`: rate difficulty and fun (1-5).
- `--redo`: archive a solved problem and start it again from scratch.
- `--bad "reason"` marks a broken problem; it is excluded from your stats.
- `python repair.py problems/<id> "what's wrong"`: report a problem (the TUI's `b`).
- `python doctor.py [--offline]`: setup health check (the TUI's `D`).
- `python qa.py problems/<id> "question"`: ask the Q&A chat from the command line (needs the `claude` CLI).
- `python interview.py ask problems/<id> "question"` / `python interview.py followups problems/<id>`: clarifying questions and the follow-up interview.
- `python pick_next.py --request "a rate limiter with Redis-style semantics"`: queue a topic.
- Don't open `tests/` or `_ref/` until you're done.

## Formats

- **build** (most problems): start from a stub.
- **bug-squash** (occasionally): `solution.py` is a working-looking implementation with planted bugs; the failing tests are your clues. `level1.md` is the full spec.
- **extend** (occasionally): `solution.py` is existing, slightly messy code that already passes the first levels; add the new features without breaking it.
- **callback** (every few weeks): extends one of your own solved problems, starting from your committed solution.

Every problem ends with `followups.md`: design questions (scaling, failure, concurrency) discussed in a live interview with Claude once you've solved it. About 30% of problems also leave a few details unspecified on purpose, like real interview rounds: ask the interviewer (`i`) before coding.

## Reviews, ratings, requests, Q&A, redos

- **Reviews:** after you push a fully passing solution, the next scheduled run writes `REVIEW.md` in that problem's folder: verdict, complexity per level, correctness risks, structure and naming (using your level snapshots and notes), Python idioms, Q&A questions asked, feedback on your follow-up interview and clarifying questions, and one thing to practise next.
- **Ratings:** two problems in a row rated easy (≤2) with good scores step the tier up early; two rated hard (≥4) hold it. Your comments go to the generator, which adapts the style.
- **Requests:** a queued topic overrides the picker's theme for the next generated problem (tier and format still come from the picker), then it's marked used in `requests.json`.
- **Q&A** questions don't affect your score (hints used on older problems still count against that problem's score, 0.1 each).
- **Redos** never block new problems, and your stats keep the first attempt.

## Auto-push

Whenever `progress.json` changes (a full test run, marking a problem bad, finishing a timed session), `runner.py` starts `autosync.py` in the background: it commits `progress.json` plus that problem's folder (solution, snapshots, notes, answers), rebases onto `origin/main` and pushes. It never blocks a run; one sync runs at a time and later requests are merged. If a rebase conflicts it is aborted (your commit stays local) and the failure is shown on the TUI dashboard; `p` retries. `python autosync.py --status` shows the last result. Turn it off with `PRACTICE_AUTOPUSH=0` or `{"autopush": false}` in `.tui_settings.json`.

## One problem at a time

A new problem is only generated once every earlier problem is fully solved (or marked bad: `b` in the TUI offers it when a repair fails, or `--bad` in the CLI). Until then each scheduled run sends a short nudge about the unsolved problem instead, and still writes any pending reviews. Voluntary redos don't count as unsolved. Progress is pushed automatically after each run (see Auto-push), so the next scheduled run sees it.

## Difficulty and selection

Difficulty is a global tier from 1 to 5, starting at 1. After a randomized gap of 3-5 problems, it steps up if, over that stretch, you passed at least 60% of levels within 4 days of starting each problem; two weak problems in a row step it down. For the first two months it is capped: at most tier 2 (easy-medium) until Nov 5, at most tier 3 (medium) until Dec 5. About 1 in 10 problems is a stretch one tier up (within the cap), and problems you struggled with come back as variants after a week. Efficiency matters on the upper levels of each problem: the large tests there are sized so a naive approach times out. `python pick_next.py --explain` shows the current state; the policy is documented at the top of `pick_next.py`. Generation rules are in `CONVENTIONS.md`.

`python tools/validate.py problems/<id>` re-runs the generator's checks: reference vs an independent brute-force implementation on thousands of small inputs per level, reference passes everything well inside the time limit, the starting code behaves as its format requires, and the naive approach times out where efficiency should matter.
