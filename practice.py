#!/usr/bin/env python3
"""Terminal UI for the coding-practice repo.

    pip install -r requirements.txt
    python practice.py

Everything except editing lives here: browse problems, read levels / theory /
follow-ups / reviews, run tests (logged exactly like runner.py), try custom inputs,
and sync with GitHub. Editing happens in VS Code: `e` opens solution.py there
(this repo's .vscode/settings.json turns completions off).

Set PRACTICE_EDITOR to use a different editor command, e.g. PRACTICE_EDITOR="code -n".
"""
import datetime
import json
import os
import platform
import shlex
import shutil
import subprocess
import time
from pathlib import Path

from rich.markup import escape
from rich.syntax import Syntax
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (Button, DataTable, Footer, Header, Input, Label, Markdown, RichLog, Static,
                             Tab, TabbedContent, TabPane, TextArea)

import pick_next
import runner

ROOT = Path(__file__).resolve().parent
PROBLEMS = ROOT / "problems"

# Keep in sync with the scheduled task (local time): Mon/Wed/Sat at 12:53.
SCHEDULE_DAYS = pick_next.SCHEDULE_DAYS   # Monday=0 ... Sunday=6
SCHEDULE_TIME = (12, 53)
SKIPPED_DATES = {"2026-10-05"}     # one-off skips


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def list_problems():
    out = []
    if PROBLEMS.exists():
        for d in sorted(PROBLEMS.iterdir(), reverse=True):
            if (d / "meta.json").is_file():
                try:
                    out.append((d, json.loads((d / "meta.json").read_text())))
                except json.JSONDecodeError:
                    pass
    return out


def level_dots(meta, rec):
    passed = rec["levels_passed"] if rec else 0
    pre = meta.get("prefilled_levels", 0)
    dots = []
    for lv in range(1, meta["levels"] + 1):
        if lv <= pre:
            dots.append("◆")
        elif lv <= passed:
            dots.append("●")
        else:
            dots.append("○")
    return "".join(dots)


def status_of(meta, rec):
    if rec and rec.get("bad"):
        return "bad"
    if not rec:
        return "new"
    if rec["levels_passed"] >= meta["levels"]:
        return "done"
    return f"L{runner.current_level(meta)[0]}"


def next_scheduled(now=None):
    now = now or datetime.datetime.now()
    for add in range(0, 8):
        day = now.date() + datetime.timedelta(days=add)
        if day.weekday() in SCHEDULE_DAYS and day.isoformat() not in SKIPPED_DATES:
            at = datetime.datetime.combine(day, datetime.time(*SCHEDULE_TIME))
            if at > now:
                return at
    return None


def format_args(inp):
    """Pretty JSON with one top-level element per line (args list or ops list)."""
    if isinstance(inp, list) and inp:
        return "[\n" + ",\n".join("  " + json.dumps(x) for x in inp) + "\n]"
    return json.dumps(inp, indent=2)


def pretty(x, limit=3000):
    s = json.dumps(x, indent=2, default=str)
    return s if len(s) <= limit else s[:limit] + f"\n... ({len(s)} chars)"


def open_in_editor(path):
    """Open the repo folder + file in VS Code (so workspace settings apply). Returns error text or None."""
    path = Path(path)
    devnull = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    custom = os.environ.get("PRACTICE_EDITOR")
    try:
        if custom:
            subprocess.Popen(shlex.split(custom) + [str(path)], **devnull)
        elif shutil.which("code"):
            subprocess.Popen(["code", str(ROOT), "-g", str(path)], **devnull)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", "-a", "Visual Studio Code", str(ROOT), str(path)], **devnull)
        else:
            return ("VS Code's `code` command isn't on PATH. In VS Code run "
                    "'Shell Command: Install code command in PATH', or set PRACTICE_EDITOR.")
    except OSError as e:
        return f"couldn't start editor: {e}"
    return None


def ensure_answers(pdir):
    ans = pdir / "answers.md"
    if not ans.exists():
        qs = []
        fu = pdir / "followups.md"
        if fu.exists():
            for line in fu.read_text().splitlines():
                s = line.strip()
                if s[:2] in {f"{k}." for k in range(1, 10)}:
                    qs.append(s)
        body = "# Answers\n\n" + "".join(f"## {q}\n\n\n" for q in qs)
        ans.write_text(body)
    return ans


def git(*args, timeout=120):
    try:
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def load_gen(pdir):
    return runner._load_module(pdir / "_ref" / "gen_tests.py", "gen_tests_tui")


# --------------------------------------------------------------------------
# modals
# --------------------------------------------------------------------------
class LogModal(ModalScreen):
    BINDINGS = [Binding("escape,q,enter", "dismiss", "Close")]

    def __init__(self, title, lines):
        super().__init__()
        self.title_text, self.lines = title, lines

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Label(f"[b]{escape(self.title_text)}[/b]")
            log = RichLog(wrap=True, markup=False, id="modal-log")
            yield log
            yield Label("[dim]esc to close[/dim]")

    def on_mount(self):
        log = self.query_one("#modal-log", RichLog)
        for line in self.lines:
            log.write(line)


class ReasonModal(ModalScreen):
    BINDINGS = [Binding("escape", "dismiss", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Label("Why is this problem broken? (it will be excluded from your stats)")
            yield Input(placeholder="e.g. level 3 statement contradicts example 2", id="reason")
            yield Label("[dim]enter to confirm, esc to cancel[/dim]")

    def on_input_submitted(self, event):
        self.dismiss(event.value.strip() or None)


# --------------------------------------------------------------------------
# home
# --------------------------------------------------------------------------
class HomeScreen(Screen):
    BINDINGS = [
        Binding("enter", "open", "Open"),
        Binding("g", "pull", "Pull new problems"),
        Binding("p", "push", "Push progress"),
        Binding("f", "filter", "Filter"),
        Binding("r", "refresh", "Refresh"),
        Binding("q", "app.quit", "Quit"),
    ]
    FILTERS = ["all", "in progress", "solved", "new"]

    def __init__(self):
        super().__init__()
        self.filter_idx = 0

    def action_filter(self):
        self.filter_idx = (self.filter_idx + 1) % len(self.FILTERS)
        self.action_refresh()
        self.notify(f"Showing: {self.FILTERS[self.filter_idx]}")

    def keep(self, status):
        f = self.FILTERS[self.filter_idx]
        return (f == "all" or (f == "solved" and status == "done") or (f == "new" and status == "new")
                or (f == "in progress" and status not in ("done", "new", "bad")))

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal():
            yield DataTable(id="problems", cursor_type="row", zebra_stripes=True)
            with VerticalScroll(id="dash-wrap"):
                yield Static(id="dash")
        yield Footer()

    def on_mount(self):
        table = self.query_one("#problems", DataTable)
        table.add_columns("", "Title", "Theme", "Tier", "Format", "Levels", "Status", "Notes")
        self.action_refresh()
        table.focus()

    def on_screen_resume(self):
        self.action_refresh()

    def action_refresh(self):
        table = self.query_one("#problems", DataTable)
        keep = table.cursor_row
        table.clear()
        progress = runner.load_progress()["problems"]
        for pdir, meta in list_problems():
            rec = progress.get(meta["id"])
            notes = []
            if (pdir / "THEORY.md").exists():
                notes.append("theory")
            if (pdir / "REVIEW.md").exists():
                notes.append("review")
            if (pdir / "answers.md").exists():
                notes.append("answers")
            st = status_of(meta, rec)
            if not self.keep(st):
                continue
            mark = {"new": "[b green]•[/]", "done": "[green]✓[/]", "bad": "[red]✗[/]"}.get(st, "[yellow]…[/]")
            table.add_row(Text.from_markup(mark), meta["title"], meta["theme"], str(meta["tier"]),
                          meta.get("format", "build"), level_dots(meta, rec), st, ", ".join(notes),
                          key=meta["id"])
        self.sub_title = f"showing: {self.FILTERS[self.filter_idx]}  (f to change)"
        if table.row_count:
            table.move_cursor(row=min(keep or 0, table.row_count - 1))
        self.query_one("#dash", Static).update(self.dashboard(progress))

    def dashboard(self, progress):
        now = int(time.time())
        records = [r for r in progress.values() if not r.get("bad") and r["attempts"] >= 1]
        tier, since, gap, log = pick_next.tier_state(records, now)
        cap = pick_next.tier_cap(pick_next.today())
        problems = list_problems()
        done = sum(1 for _, m in problems if progress.get(m["id"], {}).get("levels_passed", 0) >= m["levels"])
        started = sum(1 for _, m in problems if m["id"] in progress)
        levels_done = sum(max(0, r["levels_passed"] - r.get("prefilled", 0)) for r in records)
        attempts = sum(r["attempts"] for r in records)
        nxt = next_scheduled()
        lines = [
            "[b]Progress[/b]",
            f"  tier [b]{tier}[/b]/5" + (f"  (capped at {cap} for now)" if cap < 5 else ""),
            f"  {since}/{gap} problems toward the next step-up check",
            f"  problems: {len(problems)} available, {started} started, {done} complete",
            f"  levels passed: {levels_done}   full test runs: {attempts}",
            "",
            "[b]Next problem[/b]",
        ]
        pend = pick_next.pending_problems(dict((m["id"], m) for _, m in problems), progress)
        if pick_next.REQUIRE_SOLVED_BEFORE_NEW and pend:
            m, r = pend[0]
            lines.append(f"  [yellow]on hold[/yellow] until you solve [b]{escape(m['title'])}[/b]")
            lines.append(f"  (or mark it bad with b). Next check: {nxt:%a %b %d, %H:%M}" if nxt else "")
        else:
            lines.append(f"  {nxt:%a %b %d, %H:%M}" if nxt else "  (schedule unknown)")
        weights, stats = pick_next.theme_weights(records, now, set())
        seen = sorted(((m, t, n) for t, (n, m) in stats.items() if n), key=lambda x: x[0])
        if seen:
            lines += ["", "[b]Themes by score[/b] (weakest first)"]
            lines += [f"  {t:20s} {m:.2f}  ({n} problem{'s' if n > 1 else ''})" for m, t, n in seen[:8]]
        if log:
            lines += ["", "[b]Tier history[/b]"] + [f"  {escape(x)}" for x in log[-5:]]
        return "\n".join(lines)

    def selected_dir(self):
        table = self.query_one("#problems", DataTable)
        if not table.row_count:
            return None
        key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        return PROBLEMS / key

    def on_data_table_row_selected(self, event):
        self.app.push_screen(ProblemScreen(PROBLEMS / event.row_key.value))

    def action_open(self):
        d = self.selected_dir()
        if d:
            self.app.push_screen(ProblemScreen(d))

    def action_pull(self):
        self.app.git_pull()

    def action_push(self):
        self.app.git_push()


# --------------------------------------------------------------------------
# problem
# --------------------------------------------------------------------------
class ProblemScreen(Screen):
    BINDINGS = [
        Binding("escape", "back", "Back", priority=True),
        Binding("e", "edit", "Edit solution (VS Code)"),
        Binding("t", "test", "Run tests"),
        Binding("v", "visible", "Examples only"),
        Binding("ctrl+r", "custom", "Run custom input", priority=True),
        Binding("c", "goto_custom", "Custom input"),
        Binding("n", "next_example", "Load example", show=False),
        Binding("a", "answers", "Edit answers"),
        Binding("p", "push", "Push"),
        Binding("b", "bad", "Mark bad", show=False),
        Binding("left_square_bracket", "tab(-1)", "Prev tab", show=False),
        Binding("right_square_bracket", "tab(1)", "Next tab", show=False),
    ]

    def __init__(self, pdir):
        super().__init__()
        self.pdir = Path(pdir).resolve()
        self.meta = runner.load_meta(self.pdir)
        self.shown_levels = 0
        self.busy = False
        self.example_idx = 0

    # ---- layout
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(id="status")
        with TabbedContent(id="tabs"):
            for lv in range(1, self.unlocked() + 1):
                yield self.level_pane(lv)
            if (self.pdir / "THEORY.md").exists():
                with TabPane("Theory", id="theory"):
                    yield VerticalScroll(Markdown(self.read("THEORY.md")))
            with TabPane("Run", id="run"):
                yield RichLog(id="run-log", wrap=True, markup=True)
            with TabPane("Custom input", id="custom"):
                with Vertical(id="custom-box"):
                    yield Static(id="custom-help")
                    yield TextArea(self.initial_custom(), id="custom-input", soft_wrap=True,
                                   show_line_numbers=True, tab_behavior="indent")
                    with Horizontal(id="custom-buttons"):
                        yield Button("Run  (ctrl+r)", id="run-custom", variant="primary")
                        yield Button("Load example  (n)", id="load-example")
                    yield RichLog(id="custom-log", wrap=True, markup=True)
            if (self.pdir / "followups.md").exists():
                with TabPane("Follow-ups", id="followups"):
                    yield VerticalScroll(Markdown(self.followups_text(), id="followups-md"))
            with TabPane("Solution", id="solution"):
                yield VerticalScroll(Static(id="solution-code"))
            if self.complete():
                yield self.reference_pane()
            if (self.pdir / "REVIEW.md").exists():
                with TabPane("Review", id="review"):
                    yield VerticalScroll(Markdown(self.read("REVIEW.md")))
        yield Footer()

    def complete(self):
        return runner.current_level(self.meta)[1] >= self.meta["levels"]

    def code_view(self, path, title=None):
        if not path.exists():
            return Text(f"{path.name} not found")
        return Syntax(path.read_text(), "python", line_numbers=True, word_wrap=False,
                      theme="monokai", indent_guides=True)

    def reference_pane(self):
        parts = [Static("[dim]Unlocked because you passed every level. This is the intended approach, "
                        "not the only correct one.[/dim]"),
                 Static(self.code_view(self.pdir / "_ref" / "reference.py"))]
        if (self.pdir / "_ref" / "bugs.md").exists():
            parts.append(Markdown(self.read("_ref/bugs.md")))
        return TabPane("Reference", VerticalScroll(*parts), id="reference")

    def refresh_solution(self):
        self.query_one("#solution-code", Static).update(self.code_view(self.pdir / "solution.py"))

    def on_tabbed_content_tab_activated(self, event):
        if event.pane is not None and event.pane.id == "solution":
            self.refresh_solution()

    def level_pane(self, lv):
        name = f"Level {lv}"
        if lv <= self.meta.get("prefilled_levels", 0):
            name += " (existing)"
        self.shown_levels = max(self.shown_levels, lv)
        return TabPane(name, VerticalScroll(Markdown(self.read(f"level{lv}.md"))), id=f"level-{lv}")

    def on_mount(self):
        self.update_status()
        self.refresh_solution()
        cur, _ = runner.current_level(self.meta)
        self.query_one("#tabs", TabbedContent).active = f"level-{min(cur, self.unlocked())}"
        self.query_one("#custom-help", Static).update(
            "Edit the input as JSON (" + ("an args list" if self.meta.get("mode") == "function" else
                                          "a list of [method, args...] ops" if self.meta.get("mode") == "class"
                                          else "the harness input") +
            "). Expected output is shown only if the input satisfies the constraints of your current level. "
            "Esc leaves the editor so shortcut keys work again.")
        if (self.pdir / "THEORY.md").exists() and runner.current_level(self.meta)[1] <= self.meta.get("prefilled_levels", 0):
            self.notify("This problem has a THEORY.md. Read the Theory tab first.", timeout=6)

    # ---- data
    def read(self, rel):
        p = self.pdir / rel
        return p.read_text() if p.exists() else f"*{rel} not found*"

    def followups_text(self):
        text = self.read("followups.md")
        ans = self.pdir / "answers.md"
        if ans.exists():
            text += "\n\n---\n\n" + ans.read_text()
        return text

    def unlocked(self):
        cur, passed = runner.current_level(self.meta)
        return self.meta["levels"] if passed >= self.meta["levels"] else cur

    def update_status(self):
        rec = runner.problem_record(self.meta)
        cur, passed = runner.current_level(self.meta)
        m = self.meta
        bits = [f"[b]{escape(m['title'])}[/b]", f"{m['theme']}", f"tier {m['tier']}", m.get("format", "build"),
                f"levels {level_dots(m, rec)}"]
        if passed >= m["levels"]:
            bits.append("[green]complete[/green]")
        else:
            bits.append(f"current level [b]{cur}[/b]")
        if rec:
            bits.append(f"{rec['attempts']} runs")
        if (self.pdir / "THEORY.md").exists():
            bits.append("[yellow]has theory[/yellow]")
        self.query_one("#status", Static).update("  ·  ".join(bits) + f"\n[dim]{self.pdir.relative_to(ROOT)}/solution.py[/dim]")

    def custom_path(self):
        return self.pdir / ".custom_input.json"

    def examples(self):
        out = []
        for lv in range(1, self.unlocked() + 1):
            try:
                out += [t["input"] for t in runner.load_level(self.pdir, lv)["visible"]]
            except (OSError, json.JSONDecodeError):
                pass
        return out

    def initial_custom(self):
        if self.custom_path().exists():
            return self.custom_path().read_text()
        ex = self.examples()
        return format_args(ex[0]) if ex else "[]"

    # ---- actions
    def action_back(self):
        focused = self.focused
        if isinstance(focused, (TextArea, Input)):
            self.set_focus(None)
            return
        self.app.pop_screen()

    def action_tab(self, step):
        tabs = self.query_one("#tabs", TabbedContent)
        prefix = "--content-tab-"
        ids = [t.id[len(prefix):] for t in tabs.query(Tab) if t.id and t.id.startswith(prefix)]
        if tabs.active in ids:
            tabs.active = ids[(ids.index(tabs.active) + step) % len(ids)]

    def action_edit(self):
        err = open_in_editor(self.pdir / "solution.py")
        self.notify(err or "Opened solution.py in VS Code. Save, then press t here.", severity="error" if err else "information")

    def action_answers(self):
        ans = ensure_answers(self.pdir)
        err = open_in_editor(ans)
        self.notify(err or "Opened answers.md. It's committed with your solution and reviewed.",
                    severity="error" if err else "information")

    def action_goto_custom(self):
        self.query_one("#tabs", TabbedContent).active = "custom"
        self.query_one("#custom-input", TextArea).focus()

    def action_next_example(self):
        ex = self.examples()
        if not ex:
            return
        self.example_idx = (self.example_idx + 1) % len(ex)
        self.query_one("#custom-input", TextArea).load_text(format_args(ex[self.example_idx]))
        self.notify(f"Loaded example {self.example_idx + 1} of {len(ex)}")

    def action_push(self):
        self.app.git_push()

    def action_bad(self):
        def done(reason):
            if reason:
                runner.mark_bad(self.meta, reason)
                self.notify("Marked as bad. Push to make it stick.")
                self.update_status()
        self.app.push_screen(ReasonModal(), done)

    def on_button_pressed(self, event):
        if event.button.id == "run-custom":
            self.action_custom()
        elif event.button.id == "load-example":
            self.action_next_example()

    def action_test(self):
        self.start_tests(visible_only=False)

    def action_visible(self):
        self.start_tests(visible_only=True)

    # ---- test runs
    def start_tests(self, visible_only):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        self.busy = True
        self.query_one("#tabs", TabbedContent).active = "run"
        log = self.query_one("#run-log", RichLog)
        log.clear()
        cur, passed = runner.current_level(self.meta)
        log.write(f"[b]{'Examples only' if visible_only else 'Full run'}[/b]: levels 1..{cur} "
                  f"(time limit {self.meta['time_limit_s']}s per test)")
        self.run_tests_worker(cur, visible_only, log)

    @work(thread=True, exclusive=True, group="tests")
    def run_tests_worker(self, target, visible_only, log):
        write = lambda s: self.app.call_from_thread(log.write, s)  # noqa: E731
        try:
            def on_level(entry):
                colour = "green" if entry["ok"] else "red"
                write(f"  [{colour}]{escape(runner.format_level(entry))}[/{colour}]")
            result = runner.evaluate(self.pdir, self.meta, target, visible_only, on_level=on_level)
            if result["first_fail"]:
                write("")
                write(escape(runner.format_failure(self.meta, *result["first_fail"])))
            if visible_only:
                write("\n[dim]Examples only: not logged.[/dim]")
                return
            if result["consecutive"] == target:
                write(f"\n[green b]Levels 1..{target} pass.[/green b]")
            rec = runner.record_run(self.meta, result["consecutive"])
            for msg in runner.after_run_messages(self.meta, rec, result["consecutive"], target, self.pdir):
                write(escape(msg))
            self.app.call_from_thread(self.after_record)
        except Exception as e:  # noqa: BLE001
            write(f"[red]runner error: {escape(repr(e))}[/red]")
        finally:
            self.busy = False

    def after_record(self):
        self.update_status()
        tabs = self.query_one("#tabs", TabbedContent)
        if self.complete() and not self.query("#reference"):
            tabs.add_pane(self.reference_pane(), after="solution")
            self.notify("Problem complete: the Reference tab is now available.", timeout=6)
        new_top = self.unlocked()
        for lv in range(self.shown_levels + 1, new_top + 1):
            tabs.add_pane(self.level_pane(lv), after=f"level-{lv - 1}")
            self.notify(f"Level {lv} unlocked. It's in the Level {lv} tab.", timeout=6)

    # ---- custom input
    def action_custom(self):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        text = self.query_one("#custom-input", TextArea).text
        log = self.query_one("#custom-log", RichLog)
        log.clear()
        try:
            inp = json.loads(text)
        except json.JSONDecodeError as e:
            log.write(f"[red]Not valid JSON:[/red] {escape(str(e))}")
            return
        try:
            self.custom_path().write_text(text)
        except OSError:
            pass
        self.busy = True
        self.query_one("#tabs", TabbedContent).active = "custom"
        log.write("[dim]running...[/dim]")
        self.run_custom_worker(inp, log, self.unlocked())

    @work(thread=True, exclusive=True, group="tests")
    def run_custom_worker(self, inp, log, level):
        lines = []
        try:
            valid, why = False, ""
            try:
                valid = bool(load_gen(self.pdir).valid(json.loads(json.dumps(inp)), level))
                if not valid:
                    why = f"input doesn't satisfy the constraints/format for level {level}"
            except Exception as e:  # noqa: BLE001
                why = f"input doesn't match the expected format ({type(e).__name__}: {e})"
            mine = runner.run_one(self.pdir, self.pdir / "solution.py", self.meta, inp)
            expected = None
            if valid:
                ref = runner.run_one(self.pdir, self.pdir / "_ref" / "reference.py", self.meta, inp)
                if "error" in ref:
                    why = f"reference couldn't run this input: {ref['error']}"
                    valid = False
                else:
                    expected = ref["out"]
            lines += self.describe_custom(mine, expected, valid, why)
        except Exception as e:  # noqa: BLE001
            lines.append(f"[red]error: {escape(repr(e))}[/red]")
        finally:
            def show():
                log.clear()
                for ln in lines:
                    log.write(ln)
                self.busy = False
            self.app.call_from_thread(show)

    def describe_custom(self, mine, expected, valid, why):
        lines = []
        limit = self.meta["time_limit_s"]
        t = mine.get("elapsed")
        timing = f"{t * 1000:.1f} ms" if t is not None else "n/a"
        if mine.get("timeout"):
            lines.append(f"[red b]Time limit exceeded[/red b] ({escape(mine.get('error') or '')}, limit {limit}s)")
        elif "error" in mine:
            lines.append(f"[red b]Runtime error[/red b]: {escape(mine['error'])}")
        if "out" in mine and valid:
            class_mode = self.meta.get("mode") == "class"
            ok = runner.equal(mine["out"], expected, self.meta.get("compare", "exact"), class_mode)
            verdict = "[green b]Matches expected[/green b]" if ok else "[red b]Differs from expected[/red b]"
            if not mine.get("timeout"):
                lines.append(f"{verdict}   ({timing})")
            if not ok and class_mode and isinstance(mine["out"], list) and isinstance(expected, list):
                i = runner.first_op_mismatch(self.meta, mine["out"], expected)
                lines.append(f"first difference at op {i}")
        if not valid:
            lines.append(f"[yellow]No expected output[/yellow]: {escape(why)}" +
                         (f"   ({timing})" if "out" in mine else ""))
        if "out" in mine:
            lines += ["", "[b]Your output[/b]", escape(pretty(mine["out"]))]
        if valid:
            lines += ["", "[b]Expected[/b]", escape(pretty(expected))]
        if mine.get("stdout"):
            lines += ["", "[b]Your prints[/b]", escape(mine["stdout"].rstrip())]
        return lines


# --------------------------------------------------------------------------
# app
# --------------------------------------------------------------------------
class PracticeApp(App):
    TITLE = "coding-practice"
    CSS = """
    #problems { width: 2fr; }
    #dash-wrap { width: 1fr; min-width: 44; border-left: solid $primary-darken-2; padding: 0 1; }
    #status { padding: 0 1; height: auto; background: $boost; }
    #tabs { height: 1fr; }
    #tabs > ContentSwitcher { height: 1fr; }
    TabPane { height: 1fr; }
    #custom-box { height: 1fr; }
    #custom-help { padding: 0 1; color: $text-muted; width: 100%; height: auto; }
    #custom-input { height: 12; }
    #custom-buttons { height: auto; }
    #custom-buttons Button { margin: 0 1 0 0; }
    #custom-log { height: 1fr; border: round $primary-darken-2; }
    #run-log { height: 1fr; }
    #modal { width: 90; height: auto; max-height: 80%; padding: 1 2; background: $panel; border: thick $primary; }
    #modal-log { height: auto; max-height: 30; }
    ModalScreen { align: center middle; }
    TabPane VerticalScroll { padding: 0 1; }
    """

    def on_mount(self):
        self.push_screen(HomeScreen())

    @work(thread=True, exclusive=True, group="git")
    def git_pull(self):
        self.call_from_thread(self.notify, "Pulling...")
        code, out = git("pull", "--rebase", "--autostash", "origin", "main")
        self.call_from_thread(self.git_done, "git pull", code, out)

    @work(thread=True, exclusive=True, group="git")
    def git_push(self):
        self.call_from_thread(self.notify, "Committing and pushing...")
        lines = []
        code, out = git("add", "-A", "problems", "progress.json")
        lines.append(out)
        staged, _ = git("diff", "--cached", "--quiet")
        if staged != 0:
            code, out = git("commit", "-m", f"practice: progress {datetime.date.today():%Y-%m-%d}")
            lines.append(out)
        else:
            lines.append("nothing new to commit")
        code, out = git("pull", "--rebase", "--autostash", "origin", "main")
        lines.append(out)
        if code == 0:
            code, out = git("push", "origin", "main")
            lines.append(out)
        self.call_from_thread(self.git_done, "git push", code, "\n".join(x for x in lines if x))

    def git_done(self, what, code, out):
        if code == 0:
            self.notify(f"{what}: done")
        else:
            self.push_screen(LogModal(f"{what} failed", out.splitlines()))
        screen = self.screen
        if isinstance(screen, HomeScreen):
            screen.action_refresh()


if __name__ == "__main__":
    PracticeApp().run()
