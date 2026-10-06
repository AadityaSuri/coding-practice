#!/usr/bin/env python3
"""Terminal UI for the coding-practice repo.

    pip install -r requirements.txt
    python practice.py

Everything except editing lives here: browse problems, read levels / theory /
follow-ups / reviews, run tests (logged exactly like runner.py), try custom inputs,
time yourself, take notes, look back at your solution snapshots and run history,
and sync with GitHub. Editing happens in VS Code: `e` opens solution.py there
(this repo's .vscode/settings.json turns completions off).

Set PRACTICE_EDITOR to use a different editor command, e.g. PRACTICE_EDITOR="code -n".
"""
import datetime
import difflib
import json
import os
import platform
import shlex
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path

from rich.console import Group
from rich.markdown import Markdown as Markdown_
from rich.markup import escape
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from textual import work
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.theme import Theme
from textual.widgets import (Button, DataTable, Header, Input, Label, Markdown, OptionList, RichLog,
                             Static, Tab, TabbedContent, TabPane, Tabs, TextArea)

import autosync
import doctor
import interview
import repair
import panes
import pick_next
import qa
import repl
import runner

ROOT = Path(__file__).resolve().parent
PROBLEMS = ROOT / "problems"

# Keep in sync with the scheduled task (local time).
SCHEDULE_DAYS = pick_next.SCHEDULE_DAYS   # Monday=0 ... Sunday=6
SCHEDULE_TIME = pick_next.SCHEDULE_TIME
SKIPPED_DATES = pick_next.SKIPPED_DATES
DEFAULT_TIMED_MINUTES = 90
REDO_AFTER_DAYS = 30                      # solved problems older than this are suggested for a redo

# --------------------------------------------------------------------------
# palette: derived from the active Textual theme (ctrl+p -> "Change theme")
# --------------------------------------------------------------------------
DEFAULT_THEME = "tokyo-night"
SETTINGS = ROOT / ".tui_settings.json"

# semantic colours, filled in by apply_palette()
C1 = C2 = HI = OK = WARN = BAD = FG = DIM = FAINT = BG = "#888888"

# pygments style per theme for code views (fallbacks by dark/light)
CODE_THEMES = {
    "dracula": "dracula", "monokai": "monokai", "nord": "nord", "gruvbox": "gruvbox-dark",
    "solarized-dark": "solarized-dark", "solarized-light": "solarized-light", "atom-one-dark": "one-dark",
    "tokyo-night": "one-dark", "catppuccin-mocha": "one-dark", "catppuccin-macchiato": "one-dark",
    "catppuccin-frappe": "one-dark", "rose-pine": "one-dark", "rose-pine-moon": "one-dark", "flexoki": "one-dark",
    "textual-dark": "one-dark", "catppuccin-latte": "default", "rose-pine-dawn": "default",
    "atom-one-light": "default", "textual-light": "default",
}
CODE_THEME, CODE_BG = "one-dark", None


def _rgb(c):
    c = c.lstrip("#")[:6]
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Blend colour a toward b by t (0..1)."""
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(_rgb(a), _rgb(b)))


def apply_palette(app):
    global C1, C2, HI, OK, WARN, BAD, FG, DIM, FAINT, BG, CODE_THEME, CODE_BG
    v = app.get_css_variables()

    def col(name, fallback):
        x = v.get(name) or fallback
        return x[:7] if x.startswith("#") else fallback
    BG, FG = col("background", "#1a1b26"), col("foreground", "#c0caf5")
    C1, C2, HI = col("primary", "#7aa2f7"), col("secondary", "#bb9af7"), col("accent", "#ff9e64")
    OK, WARN, BAD = col("success", "#9ece6a"), col("warning", "#e0af68"), col("error", "#f7768e")
    DIM, FAINT = mix(FG, BG, 0.45), mix(FG, BG, 0.82)
    dark = app.current_theme.dark
    CODE_THEME = CODE_THEMES.get(app.theme, "one-dark" if dark else "default")
    CODE_BG = col("surface", BG)


def load_settings():
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def save_settings(**kw):
    data = {**load_settings(), **kw}
    try:
        SETTINGS.write_text(json.dumps(data, indent=2))
    except OSError:
        pass


FONT = {  # 3-row block font for the banner
    "C": ["█▀▀", "█  ", "▀▀▀"], "O": ["█▀█", "█ █", "▀▀▀"], "D": ["█▀▄", "█ █", "▀▀ "],
    "I": ["█", "█", "▀"], "N": ["█▄ █", "█ ▀█", "▀  ▀"], "G": ["█▀▀ ", "█ ▀█", "▀▀▀▀"],
    "P": ["█▀█", "█▀▀", "▀  "], "R": ["█▀█", "█▀▄", "▀ ▀"], "A": ["█▀█", "█▀█", "▀ ▀"],
    "T": ["▀█▀", " █ ", " ▀ "], "E": ["█▀▀", "█▀▀", "▀▀▀"], " ": ["  ", "  ", "  "],
    "/": ["  ▄▀", " ▄▀ ", "▀   "],
}


LAYOUT_VERSION = 3


def load_layout(width=120):
    """Saved pane tree (see panes.py). One pane by default; | and _ split panes, tmux-style."""
    lay = load_settings().get("layout") or {}
    if lay.get("v") != LAYOUT_VERSION:       # layouts from older split views are dropped
        lay = {}
    return {"v": LAYOUT_VERSION, "tree": lay.get("tree")}


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def lerp(stops, t):
    t = min(max(t, 0.0), 1.0) * (len(stops) - 1)
    i = min(int(t), len(stops) - 2)
    a, b = _hex(stops[i]), _hex(stops[i + 1])
    f = t - i
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * f) for x, y in zip(a, b))


def gradient(s, stops, style=""):
    out = Text()
    n = max(1, len(s) - 1)
    for i, ch in enumerate(s):
        out.append(ch, style=f"{style} {lerp(stops, i / n)}".strip())
    return out


def banner(width_hint=0):
    word = "CODING / PRACTICE"
    rows = ["  ".join(FONT[ch][r] for ch in word) for r in range(3)]
    width = max(len(r) for r in rows)
    out = Text()
    for r in rows:
        out.append_text(gradient(r.ljust(width), [C1, C2], "bold"))
        out.append("\n")
    out.append(Text("─" * width, style=FAINT))
    out.append("\n")
    out.append_text(Text("  multi-level systems problems  ·  ctrl+p → change theme", style=f"italic {DIM}"))
    return out


def h(title):
    return f"[b {C1}]▌[/][b {C2}]{title.upper()}[/]"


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


def level_name(pdir, lv):
    """The level's own name from its heading ("# Level 2 of 4 — Mid-month plan changes"), or ""."""
    try:
        with open(Path(pdir) / f"level{lv}.md") as f:
            head = f.readline().lstrip("# ").strip()
    except OSError:
        return ""
    for dash in (" — ", " - ", ": "):
        if dash in head:
            name = head.rsplit(dash, 1)[1].strip()
            return "" if name.lower().startswith("level ") else name
    return ""


def ago(ts):
    d = int(time.time() - ts)
    if d < 90:
        return "just now"
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if d >= n:
            return f"{d // n}{unit} ago"
    return "just now"


def level_dots(meta, rec):
    passed = rec["levels_passed"] if rec else 0
    pre = meta.get("prefilled_levels", 0)
    out = []
    for lv in range(1, meta["levels"] + 1):
        if lv <= pre:
            out.append(f"[{C2}]◆[/]")
        elif lv <= passed:
            out.append(f"[{OK}]●[/]")
        else:
            out.append(f"[{DIM}]○[/]")
    return "".join(out)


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


def short(x, limit=120):
    if isinstance(x, str) and x.startswith("<") and x.endswith(">"):
        return x
    s = json.dumps(x, default=str)
    return s if len(s) <= limit else s[:limit] + "…"


def to_clipboard(app, text):
    """Copy text to the system clipboard (pbcopy / clip / wl-copy / xclip), plus the terminal's
    OSC 52 clipboard as a fallback. Returns True if a system tool took it."""
    try:
        app.copy_to_clipboard(text)
    except Exception:  # noqa: BLE001
        pass
    for cmd in (["pbcopy"], ["clip"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-ib"]):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text, text=True, timeout=5, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def open_in_editor(path, line=None):
    """Open the repo folder + file in VS Code (so workspace settings apply), optionally at a line.
    Returns error text or None."""
    path = Path(path)
    target = f"{path}:{line}" if line else str(path)
    devnull = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    custom = os.environ.get("PRACTICE_EDITOR")
    try:
        if custom:
            subprocess.Popen(shlex.split(custom) + [str(path)], **devnull)
        elif shutil.which("code"):
            subprocess.Popen(["code", str(ROOT), "-g", target], **devnull)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", "-a", "Visual Studio Code", str(ROOT), str(path)], **devnull)
        else:
            return ("VS Code's `code` command isn't on PATH. In VS Code run "
                    "'Shell Command: Install code command in PATH', or set PRACTICE_EDITOR.")
    except OSError as e:
        return f"couldn't start editor: {e}"
    return None


NOTES_TEMPLATE = """# Notes

## Approach


## Data structures and complexity


## Edge cases to handle


## What I'd do differently
"""


def ensure_notes(pdir):
    notes = pdir / "notes.md"
    if not notes.exists():
        notes.write_text(NOTES_TEMPLATE)
    return notes


# --------------------------------------------------------------------------
# VS Code settings: completions toggle (AI always off)
# --------------------------------------------------------------------------
VSCODE_SETTINGS = ROOT / ".vscode" / "settings.json"
AI_OFF = {
    "editor.inlineSuggest.enabled": False,
    "github.copilot.enable": {"*": False},
    "github.copilot.editor.enableAutoCompletions": False,
    "github.copilot.nextEditSuggestions.enabled": False,
    "chat.disableAIFeatures": True,
    "editor.inlayHints.enabled": "off",
    "editor.codeLens": False,
    "editor.lightbulb.enabled": "off",
    "python.analysis.inlayHints.functionReturnTypes": False,
    "python.analysis.inlayHints.variableTypes": False,
    "python.analysis.inlayHints.callArgumentNames": "off",
    "files.exclude": {"**/__pycache__": True, "**/.custom_input.json": True},
}
# Window layout for this repo: the panel (where the integrated terminal running the TUI lives) on the left,
# editors (solution.py) on the right. VS Code applies panel position to workspaces it hasn't seen yet;
# for one it has, run "View: Move Panel Left" once and it is remembered.
LAYOUT = {
    "workbench.panel.defaultLocation": "left",
    "workbench.panel.opensMaximized": "never",
    "terminal.integrated.defaultLocation": "view",
}
COMPLETIONS = {
    False: {
        "editor.quickSuggestions": {"other": "off", "comments": "off", "strings": "off"},
        "editor.suggestOnTriggerCharacters": False,
        "editor.wordBasedSuggestions": "off",
        "editor.snippetSuggestions": "none",
        "editor.acceptSuggestionOnEnter": "off",
        "editor.acceptSuggestionOnCommitCharacter": False,
        "editor.tabCompletion": "off",
        "editor.parameterHints.enabled": False,
        "editor.suggest.showWords": False,
        "editor.suggest.showSnippets": False,
        "python.analysis.autoImportCompletions": False,
        "python.analysis.completeFunctionParens": False,
    },
    True: {
        "editor.quickSuggestions": {"other": "on", "comments": "off", "strings": "off"},
        "editor.suggestOnTriggerCharacters": True,
        "editor.wordBasedSuggestions": "matchingDocuments",
        "editor.snippetSuggestions": "inline",
        "editor.acceptSuggestionOnEnter": "on",
        "editor.acceptSuggestionOnCommitCharacter": True,
        "editor.tabCompletion": "off",
        "editor.parameterHints.enabled": True,
        "editor.suggest.showWords": True,
        "editor.suggest.showSnippets": True,
        "python.analysis.autoImportCompletions": True,
        "python.analysis.completeFunctionParens": False,
    },
}


def completions_enabled():
    try:
        text = "\n".join(ln for ln in VSCODE_SETTINGS.read_text().splitlines() if not ln.strip().startswith("//"))
        return json.loads(text).get("editor.suggestOnTriggerCharacters") is True
    except (OSError, ValueError):
        return False


def set_completions(on):
    header = ("// Managed by practice.py (home screen: a toggles completions).\n"
              "// Regular completions are " + ("ON" if on else "OFF") + ". AI features (Copilot, inline/next-edit "
              "suggestions, chat) are always off.\n"
              "// Layout: terminal panel on the left, editor on the right (if the panel is elsewhere, run\n"
              "// \"View: Move Panel Left\" once; VS Code remembers it for this folder).\n")
    VSCODE_SETTINGS.parent.mkdir(exist_ok=True)
    VSCODE_SETTINGS.write_text(header + json.dumps({**COMPLETIONS[on], **AI_OFF, **LAYOUT}, indent=2) + "\n")
    autosync.trigger([VSCODE_SETTINGS])


def git(*args, timeout=120):
    try:
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def load_gen(pdir):
    return runner._load_module(pdir / "_ref" / "gen_tests.py", "gen_tests_tui")


def code_view(code, lexer="python", highlight=None):
    return Syntax(code, lexer, line_numbers=lexer == "python", word_wrap=True, theme=CODE_THEME,
                  indent_guides=lexer == "python", background_color=CODE_BG, highlight_lines=set(highlight or ()))


# --------------------------------------------------------------------------
# diffs
# --------------------------------------------------------------------------
MISSING, ABSENT = "<missing>", "<not expected>"


def diff_entries(got, exp, mode="exact", path="", out=None, limit=25, label=None):
    """Where got and expected differ: list of (where, expected, got), at most `limit`."""
    if out is None:
        out = []
    if len(out) >= limit:
        return out
    where = label(path) if label else (path or "(whole output)")
    if isinstance(got, dict) and isinstance(exp, dict):
        for k in sorted(set(got) | set(exp), key=str):
            p = f"{path}.{k}" if path else str(k)
            if k not in got:
                out.append((p, exp[k], MISSING))
            elif k not in exp:
                out.append((p, ABSENT, got[k]))
            else:
                diff_entries(got[k], exp[k], mode, p, out, limit)
            if len(out) >= limit:
                break
    elif isinstance(got, list) and isinstance(exp, list) and mode == "unordered" and not path and label is None:
        g, e = Counter(json.dumps(x, sort_keys=True) for x in got), Counter(json.dumps(x, sort_keys=True) for x in exp)
        for item in (e - g).elements():
            out.append(("missing item", json.loads(item), MISSING))
        for item in (g - e).elements():
            out.append(("unexpected item", ABSENT, json.loads(item)))
    elif isinstance(got, list) and isinstance(exp, list):
        for i in range(max(len(got), len(exp))):
            p = f"{path}[{i}]"
            if i >= len(got):
                out.append((label(p) if label and not path else p, exp[i], MISSING))
            elif i >= len(exp):
                out.append((label(p) if label and not path else p, ABSENT, got[i]))
            elif not runner.equal(got[i], exp[i], mode):
                if label and not path:
                    sub = diff_entries(got[i], exp[i], mode, "", [], limit - len(out))
                    out += [(label(p) + ("" if w == "(whole output)" else f" {w}"), ev, gv) for w, ev, gv in sub]
                else:
                    diff_entries(got[i], exp[i], mode, p, out, limit)
            if len(out) >= limit:
                break
    elif not runner.equal(got, exp, mode):
        out.append((where, exp, got))
    return out


def diff_table(got, exp, meta, ops=None, limit=25):
    mode = meta.get("compare", "exact")
    label = None
    if ops is not None:
        def label(p):
            try:
                i = int(p.strip("[]"))
                return f"op {i} · {ops[i][0]}"
            except (ValueError, IndexError, TypeError):
                return p
    got, exp = runner._norm(got), runner._norm(exp)
    if type(got) is not type(exp):
        entries = [("(whole output)", exp, got)]
    else:
        entries = diff_entries(got, exp, mode, limit=limit, label=label)
    if not entries:
        return Text("outputs differ only in a way the diff can't show (e.g. element order)", style=DIM)
    t = Table(title=f"{len(entries)}{'+' if len(entries) >= limit else ''} difference(s)", title_style=f"b {HI}",
              border_style=C2, header_style=f"b {C2}", show_lines=False, expand=False)
    t.add_column("where", style=FG, no_wrap=True)
    t.add_column("expected", style=C2, overflow="fold", max_width=60)
    t.add_column("got", style=C1, overflow="fold", max_width=60)
    for where, ev, gv in entries:
        t.add_row(escape(str(where)), escape(short(ev)), escape(short(gv)))
    return t


# --------------------------------------------------------------------------
# activity
# --------------------------------------------------------------------------
def activity_by_day(progress):
    counts = Counter()
    for r in progress.values():
        runs = r.get("runs") or []
        stamps = [x["ts"] for x in runs] or [t for t in {r.get("first_run_ts"), r.get("last_ts")} if t]
        for ts in stamps:
            counts[datetime.date.fromtimestamp(ts)] += 1
    return counts


def streaks(counts, today):
    d = today if counts.get(today) else today - datetime.timedelta(days=1)
    cur = 0
    while counts.get(d):
        cur += 1
        d -= datetime.timedelta(days=1)
    best = run = 0
    prev = None
    for day in sorted(k for k, v in counts.items() if v):
        run = run + 1 if prev and (day - prev).days == 1 else 1
        best = max(best, run)
        prev = day
    return cur, best


def heatmap(counts, today, weeks=16):
    start = today - datetime.timedelta(days=today.weekday()) - datetime.timedelta(weeks=weeks - 1)
    rows = []
    for wd in range(7):
        cells = []
        for w in range(weeks):
            d = start + datetime.timedelta(weeks=w, days=wd)
            if d > today:
                cells.append("  ")
                continue
            n = counts.get(d, 0)
            colour = FAINT if n == 0 else C2 if n == 1 else C1 if n <= 3 else HI
            mark = "◆" if d == today else "■"
            cells.append(f"[{colour}]{mark}[/] ")
        rows.append(f"  [{DIM}]{'MTWTFSS'[wd]}[/] " + "".join(cells))
    rows.append(f"    [{DIM}]less[/] [{FAINT}]■[/] [{C2}]■[/] [{C1}]■[/] [{HI}]■[/] [{DIM}]more   ◆ today[/]")
    return rows


# --------------------------------------------------------------------------
# modals
# --------------------------------------------------------------------------
KEY_NAMES = {"escape": "esc", "ctrl+r": "^r", "ctrl+t": "^t", "question_mark": "?", "enter": "enter",
             "left": "←", "right": "→", "up": "↑", "down": "↓", "pageup": "PgUp", "pagedown": "PgDn",
             "left_square_bracket": "[", "right_square_bracket": "]",
             "vertical_line": "|", "less_than_sign": "<", "greater_than_sign": ">", "underscore": "_",
             "equals_sign": "=", "shift+tab": "shift+tab",
             "shift+left": "shift+←", "shift+right": "shift+→"}


def trace_lines(trace, indent="  "):
    """Traceback frames inside solution.py as clickable lines (innermost last)."""
    out = [f"{indent}[{DIM}]traceback in solution.py (click a line; E jumps to the last):[/]"]
    for fr in trace:
        if "skipped" in fr:
            out.append(f"{indent}  [{DIM}]... {fr['skipped']} more frames (recursion) ...[/]")
            continue
        out.append(f"{indent}  [@click=screen.goto_line({int(fr['line'])})][b {C2} underline]line {fr['line']}[/][/]"
                   f" [{DIM}]in {escape(fr['func'])}[/]  {escape(fr['code'])}")
    return out


def innermost_line(trace):
    lines = [fr["line"] for fr in trace or [] if "line" in fr]
    return lines[-1] if lines else None


def key_name(key):
    return KEY_NAMES.get(key.split(",")[0], key.split(",")[0])


class KeyBar(Static):
    """Every shown key of the screen, wrapped onto as many lines as needed (unlike Footer, never truncates).

    Keys are clickable. `keys` filters which bindings appear (by action name)."""

    DEFAULT_CSS = """
    KeyBar { height: auto; padding: 0 1; background: $panel; link-style: none; link-style-hover: bold reverse; }
    """

    auto_links = False   # keys keep their colour; clicking still works

    def __init__(self, hide=(), **kw):
        super().__init__(**kw)
        self.hide = set(hide)

    def on_mount(self):
        self.refresh_keys()

    def refresh_keys(self):
        self.items = []
        groups = getattr(self.screen, "KEY_GROUPS", None)
        by_action = {b.action: b for b in self.screen.BINDINGS}
        if not groups:
            groups = [("", [(b.action, b.description) for b in self.screen.BINDINGS if b.show])]
        for gi, (group, entries) in enumerate(groups):
            first = True
            for act, label in entries:
                b = by_action.get(act)
                if b is None or act in self.hide:
                    continue
                action = act if act.startswith("app.") else f"screen.{act}"
                key = key_name(b.key)
                n, markup = len(key) + 1 + len(label), \
                    f"[@click={action}][b {C2}]{escape(key)}[/] {escape(label)}[/]"
                if first and group:              # the group's label sticks to its first key
                    n += len(group) + 1
                    n += 2
                    markup = f"[b {BG} on {DIM}] {group.upper()} [/] " + markup
                self.items.append((n, markup, first and gi > 0))
                first = False
        self.pack()

    def on_resize(self, event):
        self.pack()

    def pack(self):
        """Greedy line packing so an item is never split across lines."""
        if not getattr(self, "items", None):
            return
        width = max(20, (self.size.width or self.app.size.width) - 2)
        sep, gsep = f" [{FAINT}]·[/] ", f"  [{FAINT}]│[/]  "
        lines, cur, cur_len = [], "", 0
        for n, markup, new_group in self.items:
            joiner, jlen = (gsep, 5) if new_group else (sep, 3)
            if cur and cur_len + jlen + n > width:
                lines.append(cur)
                cur, cur_len = "", 0
            if cur:
                cur += joiner
                cur_len += jlen
            cur += markup
            cur_len += n
        if cur:
            lines.append(cur)
        self.update("\n".join(lines))


class HelpModal(ModalScreen):
    BINDINGS = [Binding("escape,q,question_mark", "dismiss", "Close")]

    def __init__(self, screen):
        super().__init__()
        self.target = screen

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Label(f"[b {C1}]All keys[/]  [{DIM}]esc to close[/]")
            yield RichLog(wrap=True, markup=True, id="modal-log")

    def on_mount(self):
        log = self.query_one("#modal-log", RichLog)
        seen = set()
        for b in self.target.BINDINGS:
            label = b.description or b.action
            if (b.key, label) in seen or not label:
                continue
            seen.add((b.key, label))
            log.write(f"  [b {C2}]{escape(key_name(b.key)):>8}[/]  {escape(label)}")


class LogModal(ModalScreen):
    BINDINGS = [Binding("escape,q,enter", "dismiss", "Close")]

    def __init__(self, title, lines):
        super().__init__()
        self.title_text, self.lines = title, lines

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Label(f"[b {C1}]{escape(self.title_text)}[/]")
            yield RichLog(wrap=True, markup=True, id="modal-log")
            yield Label(f"[{DIM}]esc to close[/]")

    def on_mount(self):
        log = self.query_one("#modal-log", RichLog)
        for line in self.lines:
            log.write(line)


class DoctorModal(ModalScreen):
    BINDINGS = [Binding("escape,q", "dismiss", "Close")]

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Label(f"[b {C1}]Doctor[/]  [{DIM}]checking your setup...[/]", id="doctor-title")
            yield RichLog(wrap=True, markup=True, id="modal-log")
            yield Label(f"[{DIM}]esc to close[/]")

    def on_mount(self):
        self.run_checks()

    @work(thread=True)
    def run_checks(self):
        log = self.query_one("#modal-log", RichLog)
        icons = {doctor.OK: f"[{OK}]✓[/]", doctor.WARN: f"[{WARN}]![/]", doctor.FAIL: f"[{BAD}]✗[/]"}
        worst = []

        def show(group, rows):
            lines = [f"[b {C2}]{group}[/]"]
            for level, title, detail, fix in rows:
                worst.append(level)
                lines.append(f"  {icons[level]} {escape(title)}: {escape(str(detail))}")
                if fix and level != doctor.OK:
                    lines.append(f"      [{DIM}]fix:[/] {escape(fix)}")
            for ln in lines:
                self.app.call_from_thread(log.write, ln)
        doctor.run_checks(on_result=show)
        verdict = (f"[b {BAD}]Something needs fixing (✗ above).[/]" if doctor.FAIL in worst else
                   f"[b {WARN}]Working, with warnings.[/]" if doctor.WARN in worst else f"[b {OK}]All good.[/]")
        self.app.call_from_thread(self.query_one("#doctor-title", Label).update, f"[b {C1}]Doctor[/]  {verdict}")


class ReplInput(Input):
    """The REPL's input line: up/down walk the history, ctrl+c interrupts (or drops an unfinished statement)."""
    BINDINGS = [Binding("up", "history(-1)", "Previous", show=False),
                Binding("down", "history(1)", "Next", show=False),
                Binding("ctrl+c", "interrupt", "Interrupt", show=False),
                Binding("tab", "indent", "Indent", show=False)]

    def action_indent(self):
        self.insert_text_at_cursor("    ")

    def action_history(self, step):
        self.screen.repl_history_step(step)

    def action_interrupt(self):
        self.screen.repl_interrupt()


class StatusBar(Static):
    """Static whose clickable bits keep their own colours (no link styling): status bar, Tests tab."""
    auto_links = False


class SnapBox(Horizontal):
    """Snapshot list beside the code; stacked above it when the pane is narrow (e.g. in split view)."""

    def on_resize(self, event):
        self.set_class(event.size.width < 90, "-narrow")


class Divider(Static):
    """Draggable splitter between two children of a split (│ beside, ━ below)."""
    ALLOW_SELECT = False
    DEFAULT_CSS = """
    Divider { width: 1; height: 1fr; background: $panel; color: $text-muted; }
    Divider.-h { width: 1fr; height: 1; }
    Divider:hover, Divider.-dragging { background: $primary; color: $background; }
    """

    def __init__(self, split_path, index, horizontal=False, **kw):
        super().__init__(classes="-h" if horizontal else "", **kw)
        self.split_path, self.index = split_path, index
        self.dragging = False

    def render(self):
        if self.has_class("-h"):
            return "━" * max(1, self.size.width)
        return "\n".join("┃" for _ in range(max(1, self.size.height)))

    def on_mouse_down(self, event):
        self.dragging = True
        self.add_class("-dragging")
        self.capture_mouse()
        event.stop()

    def on_mouse_move(self, event):
        if not self.dragging:
            return
        region = self.parent.region
        if self.has_class("-h"):
            frac = (event.screen_y - region.y) / max(1, region.height)
        else:
            frac = (event.screen_x - region.x) / max(1, region.width)
        self.screen.drag_boundary(self.split_path, self.index, frac)

    def on_mouse_up(self, event):
        if self.dragging:
            self.dragging = False
            self.remove_class("-dragging")
            self.release_mouse()
            self.screen.save_tree(self.screen.pane_tree)


class ConfirmModal(ModalScreen):
    BINDINGS = [Binding("escape,n", "dismiss(False)", "No"), Binding("y", "dismiss(True)", "Yes")]

    def __init__(self, text):
        super().__init__()
        self.text = text

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Static(self.text)
            with Horizontal(id="confirm-buttons"):
                yield Button("Yes  y", id="yes", variant="primary")
                yield Button("No  n", id="no")

    def on_button_pressed(self, event):
        self.dismiss(event.button.id == "yes")


class RatingModal(ModalScreen):
    BINDINGS = [Binding("escape", "dismiss", "Skip")]

    def __init__(self, title):
        super().__init__()
        self.title_text = title

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Static(f"[b]Rate [{C1}]{escape(self.title_text)}[/][/]  (it tunes difficulty and what gets "
                         f"generated next)")
            yield Label("Difficulty 1-5 (1 = too easy, 3 = about right, 5 = too hard)")
            yield Input(placeholder="3", id="difficulty", max_length=1)
            yield Label("Fun 1-5")
            yield Input(placeholder="4", id="fun", max_length=1)
            yield Label("Comment (optional): what to do more or less of")
            yield Input(placeholder="e.g. too much parsing, loved the state-over-time part", id="comment")
            yield Label(f"[{DIM}]enter on the last field to save, esc to skip[/]")

    def on_input_submitted(self, event):
        ids = ["difficulty", "fun", "comment"]
        i = ids.index(event.input.id)
        if i < 2:
            self.query_one(f"#{ids[i + 1]}", Input).focus()
            return
        d, f = self.query_one("#difficulty", Input).value.strip(), self.query_one("#fun", Input).value.strip()
        if not (d.isdigit() and f.isdigit() and 1 <= int(d) <= 5 and 1 <= int(f) <= 5):
            self.notify("Difficulty and fun must be numbers from 1 to 5.", severity="error")
            return
        self.dismiss((int(d), int(f), event.value.strip()))


class InputModal(ModalScreen):
    BINDINGS = [Binding("escape", "dismiss", "Cancel")]

    def __init__(self, prompt, placeholder="", value="", allow_empty=False):
        super().__init__()
        self.prompt, self.placeholder, self.value = prompt, placeholder, value
        self.allow_empty = allow_empty

    def compose(self) -> ComposeResult:
        with Vertical(id="modal"):
            yield Label(self.prompt)
            yield Input(value=self.value, placeholder=self.placeholder, id="modal-input")
            yield Label(f"[{DIM}]enter to confirm, esc to cancel[/]")

    def on_input_submitted(self, event):
        self.dismiss(event.value.strip() or ("" if self.allow_empty else None))


# --------------------------------------------------------------------------
# home
# --------------------------------------------------------------------------
class HomeScreen(Screen):
    BINDINGS = [
        Binding("enter", "open", "Open"),
        Binding("f", "filter", "Filter"),
        Binding("g", "pull", "Pull new problems"),
        Binding("p", "push", "Push progress"),
        Binding("n", "request", "Request a topic"),
        Binding("D", "app.doctor", "Doctor"),
        Binding("a", "toggle_completions", "Autocomplete on/off"),
        Binding("s", "toggle_dash", "Stats panel"),
        Binding("r", "refresh", "Refresh"),
        Binding("question_mark", "help", "All keys"),
        Binding("q", "app.quit", "Quit"),
    ]
    FILTERS = ["all", "in progress", "solved", "new"]

    def __init__(self):
        super().__init__()
        self.filter_idx = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(banner(), id="banner")
        with Horizontal(id="home-body"):
            with Vertical(id="home-left"):
                yield DataTable(id="problems", cursor_type="row", zebra_stripes=True)
                with VerticalScroll(id="detail-wrap"):
                    yield Static(id="detail")
            with VerticalScroll(id="dash-wrap"):
                yield Static(id="dash")
        yield KeyBar(id="keybar")

    def on_mount(self):
        table = self.query_one("#problems", DataTable)
        table.add_columns("", "Title", "Theme", "Tier", "Format", "Levels", "Status", "Extras")
        self.query_one("#dash-wrap").display = load_settings().get("show_stats", True)
        self.action_refresh()
        table.focus()

    def on_screen_resume(self):
        self.action_refresh()

    def refresh_theme(self):
        self.query_one("#banner", Static).update(banner())
        self.query_one(KeyBar).refresh_keys()
        self.action_refresh()

    def action_help(self):
        self.app.push_screen(HelpModal(self))

    def action_filter(self):
        self.filter_idx = (self.filter_idx + 1) % len(self.FILTERS)
        self.action_refresh()
        self.notify(f"Showing: {self.FILTERS[self.filter_idx]}")

    def keep(self, status):
        f = self.FILTERS[self.filter_idx]
        return (f == "all" or (f == "solved" and status == "done") or (f == "new" and status == "new")
                or (f == "in progress" and status not in ("done", "new", "bad")))

    def action_refresh(self):
        table = self.query_one("#problems", DataTable)
        keep = table.cursor_row
        table.clear()
        progress = runner.load_progress()["problems"]
        for pdir, meta in list_problems():
            rec = progress.get(meta["id"])
            st = status_of(meta, rec)
            if not self.keep(st):
                continue
            extras = [name for name, f in (("theory", "THEORY.md"), ("notes", "notes.md"), ("interview", "interview.md"),
                                           ("q&a", "qa.md"), ("review", "REVIEW.md")) if (pdir / f).exists()]
            if rec and rec.get("redo"):
                extras.insert(0, f"attempt {rec['redo']}")
            mark = {"new": f"[b {HI}]★[/]", "done": f"[b {OK}]✓[/]", "bad": f"[{BAD}]✗[/]"}.get(st, f"[{C1}]▶[/]")
            st_text = {"new": f"[{HI}]new[/]", "done": f"[{OK}]solved[/]", "bad": f"[{BAD}]bad[/]"}.get(
                st, f"[{C1}]{st}[/]")
            table.add_row(Text.from_markup(mark), Text(meta["title"], style=f"b {FG}"),
                          Text(meta["theme"], style=C2), Text(str(meta["tier"]), style=HI),
                          Text(meta.get("format", "build"), style=C2), Text.from_markup(level_dots(meta, rec)),
                          Text.from_markup(st_text), Text(", ".join(extras), style=DIM), key=meta["id"])
        self.sub_title = f"showing: {self.FILTERS[self.filter_idx]}  ·  f to change"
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
        bar = "".join(f"[{HI}]█[/]" if i < tier else f"[{FAINT}]█[/]" for i in range(5))
        lines = [
            h("Progress"),
            f"  tier {bar} [b {HI}]{tier}[/]/5" + (f"  [{DIM}](capped at {cap} for now)[/]" if cap < 5 else ""),
            f"  [{DIM}]next step-up check:[/] {since}/{gap} problems",
            f"  [{C2}]{done}[/] solved · [{C1}]{started - done}[/] in progress · {len(problems)} total",
            f"  [{C2}]{levels_done}[/] levels passed · [{C2}]{attempts}[/] test runs",
            self.sync_line(),
            f"  [{DIM}]autocomplete[/] " + (f"[{OK}]on[/]" if completions_enabled() else f"[{C2}]off[/]")
            + f" [{DIM}](a) · AI off[/]",
            "",
            h("Next problem"),
        ]
        nxt = next_scheduled()
        pend = pick_next.pending_problems({m["id"]: m for _, m in problems}, progress)
        if pick_next.REQUIRE_SOLVED_BEFORE_NEW and pend:
            m, _ = pend[0]
            lines.append(f"  [{WARN}]on hold[/] until you solve [b]{escape(m['title'])}[/]")
            if nxt:
                lines.append(f"  [{DIM}]next check {nxt:%a %b %d, %H:%M}[/]")
            lines.append(f"  [{DIM}](broken? open it and press b)[/]")
        else:
            lines.append(f"  [{OK}]{nxt:%a %b %d, %H:%M}[/]" if nxt else "  (schedule unknown)")
        counts = activity_by_day(progress)
        today = datetime.date.today()
        cur, best = streaks(counts, today)
        flame = f"[{WARN}]🔥[/]" if cur >= 3 else ""
        lines += ["", h("Streak"),
                  f"  [b {WARN}]{cur}[/] day{'s' if cur != 1 else ''} {flame}  [{DIM}]· best {best}[/]", ""]
        lines += heatmap(counts, today)
        reqs = pick_next.pending_requests()
        if reqs:
            lines += ["", h("Your requests") + f" [{DIM}](used by the next new problem)[/]"]
            lines += [f"  [{C2}]•[/] {escape(r['text'])}" for r in reqs[:4]]
        due = []
        for _, m in problems:
            r = progress.get(m["id"])
            if r and not r.get("redo") and not r.get("bad") and r["levels_passed"] >= m["levels"]:
                solved_at = max((r.get("level_pass_ts") or {}).values(), default=r["first_run_ts"])
                if now - solved_at >= REDO_AFTER_DAYS * 86400:
                    due.append(m["title"])
        if due:
            lines += ["", h("Due for a redo") + f" [{DIM}](open it, then R)[/]"]
            lines += [f"  [{C2}]↻[/] {escape(t)}" for t in due[:3]]
        weights, stats = pick_next.theme_weights(records, now, set())
        seen = sorted(((m, t, n) for t, (n, m) in stats.items() if n), key=lambda x: x[0])
        if seen:
            lines += ["", h("Themes") + f" [{DIM}](weakest first)[/]"]
            lines += [f"  [{C2}]{t:20s}[/] {m:.2f} [{DIM}]({n})[/]" for m, t, n in seen[:6]]
        if log:
            lines += ["", h("Tier history")] + [f"  [{DIM}]{escape(x)}[/]" for x in log[-4:]]
        return "\n".join(lines)

    def sync_line(self):
        if not autosync.enabled():
            return f"  [{DIM}]auto-push off · p to push[/]"
        st = autosync.last_status()
        if not st:
            return f"  [{DIM}]auto-push on · nothing synced yet[/]"
        when = datetime.datetime.fromtimestamp(st["ts"]).strftime("%a %H:%M")
        if st["ok"]:
            return f"  [{OK}]✓ synced[/] [{DIM}]{when} ({escape(st['msg'])})[/]"
        return (f"  [b {BAD}]✗ last sync failed[/] [{DIM}]{when}: {escape(st['msg'][:90])}[/]\n"
                f"  [{DIM}]press p to retry; details: python autosync.py --status[/]")

    def selected_dir(self):
        table = self.query_one("#problems", DataTable)
        if not table.row_count:
            return None
        return PROBLEMS / table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value

    def on_data_table_row_selected(self, event):
        self.app.push_screen(ProblemScreen(PROBLEMS / event.row_key.value))

    def on_data_table_row_highlighted(self, event):
        if event.row_key is not None and event.row_key.value:
            self.show_detail(PROBLEMS / event.row_key.value)

    def show_detail(self, pdir):
        """The highlighted problem: its levels with names and results, recent activity, what's next."""
        try:
            meta = runner.load_meta(pdir)
        except (OSError, ValueError):
            return
        rec = runner.problem_record(meta)
        st = status_of(meta, rec)
        cur, passed = runner.current_level(meta)
        last = (rec or {}).get("runs", [])
        last_levels = last[-1]["levels"] if last else []
        pass_ts = (rec or {}).get("level_pass_ts") or {}
        lines = [f"[b {C1}]{escape(meta['title'])}[/]",
                 f"[{C2}]{meta['theme']}[/] [{FAINT}]·[/] [{HI}]tier {meta['tier']}[/] [{FAINT}]·[/] "
                 f"[{C2}]{meta.get('format', 'build')}[/] [{FAINT}]·[/] [{DIM}]{meta['levels']} levels, "
                 f"{meta['time_limit_s']}s per test[/]", ""]
        pre = meta.get("prefilled_levels", 0)
        for lv in range(1, meta["levels"] + 1):
            name = level_name(pdir, lv)
            if lv <= max(passed, pre):
                when = pass_ts.get(str(lv))
                icon = f"[{OK}]{'◆' if lv <= pre else '✓'}[/]"
                info = "pre-written" if lv <= pre else (f"passed {datetime.datetime.fromtimestamp(when):%b %d}"
                                                        if when else "passed")
            elif lv == cur and st != "new":
                icon = f"[b {HI}]▸[/]"
                got = last_levels[lv - 1] if len(last_levels) >= lv else None
                info = f"in progress · last run {got[0]}/{got[1]} tests" if got else "in progress"
            else:
                icon, info = f"[{DIM}]○[/]", ("next" if lv == cur else "locked")
            lines.append(f"  {icon} [b]Lv{lv}[/]  {escape(name) if name and lv <= max(cur, passed) else ''}"
                         f"  [{DIM}]{info}[/]")
        lines.append("")
        facts = []
        if rec:
            facts.append(f"{rec['attempts']} runs")
            facts.append(f"last run {ago(rec.get('last_ts') or rec['first_run_ts'])}")
            if rec.get("qa"):
                facts.append(f"{len(rec['qa'])} Q&A question{'s' if len(rec['qa']) != 1 else ''}")
            if rec.get("rating"):
                facts.append(f"rated {rec['rating'].get('difficulty', '?')}/5 difficulty")
        else:
            facts.append("not started")
        lines.append(f"[{DIM}]{' · '.join(facts)}[/]")
        extras = [name for name, f in (("Theory", "THEORY.md"), ("clarifying questions", None),
                                       ("Review", "REVIEW.md")) if (f and (pdir / f).exists())
                  or (f is None and meta.get("clarify"))]
        if extras:
            lines.append(f"[{DIM}]has:[/] " + ", ".join(f"[{C2}]{x}[/]" for x in extras))
        action = {"new": "start it", "done": "review it, or R inside to redo it"}.get(st, f"continue Lv{cur}")
        lines += ["", f"[b {C2}]enter[/] [{DIM}]to {action}[/]"]
        self.query_one("#detail", Static).update("\n".join(lines))

    def action_open(self):
        d = self.selected_dir()
        if d:
            self.app.push_screen(ProblemScreen(d))

    def action_pull(self):
        self.app.git_pull()

    def action_toggle_dash(self):
        dash = self.query_one("#dash-wrap")
        dash.display = not dash.display
        save_settings(show_stats=dash.display)

    def action_toggle_completions(self):
        on = not completions_enabled()
        set_completions(on)
        self.notify(f"VS Code autocomplete {'ON' if on else 'OFF'} for this repo (AI suggestions stay off). "
                    "VS Code applies it immediately.", timeout=5)
        self.action_refresh()

    def action_request(self):
        def done(text):
            if text:
                pick_next.add_request(text)
                self.notify("Queued. The next generated problem will be built around it.")
                self.action_refresh()
        self.app.push_screen(InputModal(
            "What should a future problem be about? (a system, a technique, a company's style...)",
            "e.g. a rate limiter with Redis-style semantics"), done)

    def action_push(self):
        self.app.git_push()


# --------------------------------------------------------------------------
# problem
# --------------------------------------------------------------------------
class ProblemScreen(Screen):
    BINDINGS = [
        Binding("escape", "back", "Back", priority=True),
        Binding("e", "edit", "Edit (VS Code)"),
        Binding("t", "test", "Test"),
        Binding("T", "test_level", "Test viewed level"),
        Binding("v", "visible", "Examples"),
        Binding("x", "copy_fail", "Copy failing case"),
        Binding("c", "goto_custom", "Custom"),
        Binding("ctrl+r", "custom", "Run custom", priority=True),
        Binding("i", "ask", "Ask interviewer"),
        Binding("z", "profile", "Profile"),
        Binding("u", "coverage", "Coverage"),
        Binding("h", "focus_qa", "Q&A chat"),
        Binding("o", "notes", "Notes"),
        Binding("ctrl+t", "timer", "Timed mode", priority=True),
        Binding("a", "interview", "Follow-up interview"),
        Binding("f", "rate", "Rate"),
        Binding("b", "report", "Report a problem"),
        Binding("R", "redo", "Redo"),
        Binding("p", "push", "Push"),
        Binding("D", "app.doctor", "Doctor"),
        Binding("question_mark", "help", "All keys"),
        Binding("E", "jump_error", "Jump to error"),
        Binding("r", "focus_repl", "REPL"),
        Binding("vertical_line", "split_v", "Split the current pane side by side (current tab moves right)"),
        Binding("underscore", "split_h", "Split the current pane top/bottom (current tab moves down)"),
        Binding("tab", "next_pane", "Next pane"),
        Binding("shift+tab", "prev_pane", "Previous pane", show=False),
        Binding("m", "move_tab", "Move the current tab to the next pane"),
        Binding("X", "close_pane", "Close pane (its tabs go to the next pane)"),
        Binding("equals_sign", "join", "Join all panes into one"),
        Binding("M", "maximize", "Maximize pane"),
        Binding("shift+left", "reorder(-1)", "Move tab left", show=False, priority=True),
        Binding("shift+right", "reorder(1)", "Move tab right", show=False, priority=True),
        Binding("less_than_sign", "resize(-5)", "Shrink the current pane", show=False),
        Binding("greater_than_sign", "resize(5)", "Grow the current pane", show=False),
        Binding("n", "next_example", "Load example (Custom tab)", show=False),
        Binding("d", "toggle_diff", "Snapshot diff (Snapshots tab)", show=False),
        Binding("y,ctrl+c,super+c", "copy_snapshot", "Copy the selected snapshot (Snapshots tab)", show=False),
        Binding("left_square_bracket", "tab(-1)", "Prev tab", show=False),
        Binding("right_square_bracket", "tab(1)", "Next tab", show=False),
        # priority so they keep working after clicking into a pane; skipped inside text inputs
        Binding("left", "tab_keys(-1)", "Prev tab", show=False, priority=True),
        Binding("right", "tab_keys(1)", "Next tab", show=False, priority=True),
        # when the tab bar has focus, up/down/page keys scroll the active tab's content
        Binding("down", "scroll_pane(3)", "Scroll", show=False),
        Binding("up", "scroll_pane(-3)", "Scroll", show=False),
        Binding("pagedown", "scroll_pane(20)", "Scroll a page", show=False),
        Binding("pageup", "scroll_pane(-20)", "Scroll a page", show=False),
    ]

    KEY_GROUPS = [
        ("run", [("test", "test"), ("test_level", "this level"), ("visible", "examples"), ("custom", "run custom"),
                 ("copy_fail", "copy fail")]),
        ("debug", [("jump_error", "error"), ("focus_repl", "repl"), ("goto_custom", "custom"), ("profile", "profile"),
                   ("coverage", "coverage")]),
        ("help", [("focus_qa", "q&a"), ("ask", "ask"), ("interview", "interview")]),
        ("pane", [("split_v", "split right"), ("split_h", "split down"), ("next_pane", "next"),
                  ("move_tab", "move tab"), ("close_pane", "close"), ("join", "join all"), ("maximize", "zoom")]),
        ("", [("edit", "edit"), ("notes", "notes"), ("timer", "timer"), ("push", "push"), ("rate", "rate"),
              ("redo", "redo"), ("report", "report"), ("app.doctor", "doctor"), ("help", "keys")]),
    ]

    def __init__(self, pdir):
        super().__init__()
        self.pdir = Path(pdir).resolve()
        self.meta = runner.load_meta(self.pdir)
        self.shown_levels = 0
        self.busy = False
        self.example_idx = 0
        self.last_fail = None
        self.snap_diff = False
        self.snap_selected = None
        self.cov = None            # last coverage result and the source it was computed on
        self.asked_rating = False
        self.sel_level = None      # level tab last viewed; T, z and u act on it
        self.visible_status = {}   # level -> [status of each visible example] from the last run
        self.example_results = {}  # (level, i) -> result of running that example alone (Tests tab ▶)
        self.examples_running = set()
        self.pane_layout = load_layout(self.app.size.width)
        self.logs = {"run": [], "perf": [], "custom": [], "repl": [], "qa": []}   # replayed when panes are rebuilt
        self.active = {}           # pane (leaf) id -> its active tab
        self.focus_pane = 0        # leaf id of the pane in use
        self.pane_tree = panes.single([])
        self.node_widgets = {}     # tree path -> widget
        self.custom_text = None
        self.error_at = None       # {"line", "source"}: where the last run's error was raised in solution.py
        self.pane_maxed = False
        self.repl = repl.Repl(self.pdir)
        self.repl_history, self.repl_hist_idx = [], 0
        self.repl_more = False
        self.repl_busy = False
        self.qa_busy = False
        self.titles_tried = set()   # snapshot names already sent for a title this session
        self.titling = self.titling_again = False
        self.stale_logs = set()
        self.load_qa_log()    # logs written while hidden, re-wrapped when shown

    # ---- layout
    def available(self):
        """Pane ids that exist for this problem, in natural order ("levels" stands for every level tab)."""
        ids = ["levels"]
        if (self.pdir / "THEORY.md").exists():
            ids.append("theory")
        ids.append("tests")
        if self.meta.get("clarify"):
            ids.append("interviewer")
        ids += ["qa", "run", "perf", "custom", "repl", "notes", "solution", "snapshots", "history"]
        if (self.pdir / "followups.md").exists():
            ids.append("followups")
        if self.complete():
            ids.append("reference")
        if (self.pdir / "REVIEW.md").exists():
            ids.append("review")
        return ids

    def expand(self, ids):
        out = []
        for x in ids:
            out += [f"level-{lv}" for lv in range(1, self.unlocked() + 1)] if x == "levels" else [x]
        return out

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield StatusBar(id="status")
        self.pane_tree = panes.normalize(self.pane_layout.get("tree"), self.available())
        if panes.find_leaf(self.pane_tree, self.focus_pane) is None:
            self.focus_pane = panes.leaves(self.pane_tree)[0][1]["id"]
        self.node_widgets = {}
        with Container(id="panes"):
            yield from self.compose_node(self.pane_tree, ())
        if load_settings().get("key_bar"):       # off by default; ? lists every key
            yield KeyBar(hide=() if self.meta.get("clarify") else ("ask",), id="keybar")

    def compose_node(self, node, path):
        if panes.is_leaf(node):
            tc = TabbedContent(id=f"pane-{node['id']}", classes="side")
            self.node_widgets[path] = tc
            with tc:
                for pid in self.expand(node["tabs"]):
                    yield self.build_pane(pid)
            return
        box = Container(classes=f"split -{node['dir']}")
        self.node_widgets[path] = box
        with box:
            for i, child in enumerate(node["children"]):
                if i:
                    yield Divider(path, i, horizontal=node["dir"] == "col")
                yield from self.compose_node(child, path + (i,))

    def apply_sizes(self):
        """Size every split's children from the tree's weights (fr units), without rebuilding."""
        def walk(node, path):
            if panes.is_leaf(node):
                return
            for i, (child, size) in enumerate(zip(node["children"], node["sizes"])):
                w = self.node_widgets.get(path + (i,))
                if w is not None:
                    if node["dir"] == "row":
                        w.styles.width, w.styles.height = f"{max(size, 0.1):.2f}fr", "1fr"
                    else:
                        w.styles.width, w.styles.height = "1fr", f"{max(size, 0.1):.2f}fr"
                walk(child, path + (i,))
        walk(self.pane_tree, ())

    def build_pane(self, pid):
        if pid.startswith("level-"):
            return self.level_pane(int(pid.split("-")[1]))
        if pid == "theory":
            return TabPane("Theory", VerticalScroll(Markdown(self.read("THEORY.md"))), id="theory")
        if pid == "tests":
            return TabPane("Tests", VerticalScroll(StatusBar(id="tests-view")), id="tests")
        if pid == "interviewer":
            return TabPane("Interviewer", VerticalScroll(Markdown(id="clarify-md")), id="interviewer")
        if pid == "run":
            return TabPane("Run", RichLog(id="run-log", wrap=True, markup=True, min_width=30), id="run")
        if pid == "perf":
            return TabPane("Perf", RichLog(id="perf-log", wrap=False, markup=True), id="perf")
        if pid == "custom":
            return TabPane("Custom", Vertical(
                Static(id="custom-help"),
                TextArea(self.initial_custom(), id="custom-input", soft_wrap=True, show_line_numbers=True,
                         tab_behavior="indent"),
                Horizontal(Button("▶ Run  ctrl+r", id="run-custom", variant="primary"),
                           Button("Load example  n", id="load-example"), id="custom-buttons"),
                RichLog(id="custom-log", wrap=True, markup=True, min_width=30), id="custom-box"), id="custom")
        if pid == "repl":
            return TabPane("REPL", Vertical(
                RichLog(id="repl-log", wrap=True, markup=True, min_width=30),
                Horizontal(Label(">>>", id="repl-prompt"),
                           ReplInput(placeholder="Python with your solution loaded · ↑↓ history · ctrl+c interrupt · esc leave",
                                     id="repl-input"), id="repl-line"),
                id="repl-box"), id="repl")
        if pid == "notes":
            return TabPane("Notes", VerticalScroll(Markdown(id="notes-md")), id="notes")
        if pid == "solution":
            return TabPane("Solution", VerticalScroll(Static(id="coverage-summary"),
                                                      Static(id="solution-code", classes="code"),
                                                      classes="codescroll"), id="solution")
        if pid == "snapshots":
            return TabPane("Snapshots", SnapBox(OptionList(id="snap-list"),
                                                   VerticalScroll(Static(id="snap-code", classes="code"),
                                                                  id="snap-view", classes="codescroll"),
                                                   id="snap-box"), id="snapshots")
        if pid == "history":
            return TabPane("History", VerticalScroll(DataTable(id="history-table", zebra_stripes=True,
                                                               cursor_type="row"), Static(id="timed-summary")),
                           id="history")
        if pid == "followups":
            return TabPane("Follow-ups", VerticalScroll(Markdown(self.followups_text(), id="followups-md")),
                           id="followups")
        if pid == "qa":
            return TabPane("Q&A", Vertical(
                RichLog(id="qa-log", wrap=True, markup=True, min_width=30),
                Static(id="qa-status"),
                Input(placeholder="Ask about the problem or your approach (h focuses, enter sends, esc leaves)",
                      id="qa-input"),
                id="qa-box"), id="qa")
        if pid == "reference":
            return self.reference_pane()
        if pid == "review":
            return TabPane("Review", VerticalScroll(Markdown(self.read("REVIEW.md"))), id="review")
        raise KeyError(pid)

    # ---- tab helpers (panes)
    def tabbeds(self):
        return list(self.query("TabbedContent.side"))

    def leaf_id(self, tc):
        return int(tc.id.split("-", 1)[1])

    def tabbed_of(self, pid):
        for tc in self.tabbeds():
            if tc.query(f"TabPane#{pid}"):
                return tc
        return None

    def current_tabbed(self):
        """The pane the user is working in: the one holding focus, else the last one used."""
        node = self.focused
        while node is not None:
            if isinstance(node, TabbedContent) and "side" in node.classes:
                return node
            node = node.parent
        tcs = {self.leaf_id(tc): tc for tc in self.tabbeds()}
        return tcs.get(self.focus_pane) or (self.tabbeds() or [None])[0]

    def show_tab(self, pid, focus=True):
        tc = self.tabbed_of(pid)
        if tc is None:
            return False
        if focus:
            tc.query_one(Tabs).focus()
        tc.active = pid
        self.focus_pane = self.leaf_id(tc)
        if self.pane_maxed:
            self.apply_maximize()
        return True

    def active_pid(self):
        tc = self.current_tabbed()
        return tc.active if tc else None

    # ---- buffered logs (survive pane rebuilds)
    def log_clear(self, name):
        self.logs[name] = []
        if self.query(f"#{name}-log"):
            self.query_one(f"#{name}-log", RichLog).clear()

    def log_write(self, name, item):
        self.logs[name].append(item)
        if self.query(f"#{name}-log"):
            log = self.query_one(f"#{name}-log", RichLog)
            if log.size.width:
                log.write(item, expand=name == "qa")
            elif name not in self.stale_logs:    # hidden tab: wrapping now would use a bogus width
                self.stale_logs.add(name)
                self.call_after_refresh(self.replay_logs, {name})

    def log_from_thread(self, name):
        return lambda item: self.app.call_from_thread(self.log_write, name, item)

    # ---- layout changes
    def save_tree(self, tree):
        self.pane_tree = tree
        self.pane_layout["tree"] = tree
        save_settings(layout=self.pane_layout)
        self.call_after_refresh(self.replay_logs)   # re-wrap logs at the new widths

    async def relayout(self):
        """Rebuild both panes from the layout, keeping logs, custom input and the active tabs."""
        if self.query("#custom-input"):
            self.custom_text = self.query_one("#custom-input", TextArea).text
        for tc in self.tabbeds():
            self.active[self.leaf_id(tc)] = tc.active
        await self.recompose()
        self.populate()

    def populate(self):
        """Fill every pane after (re)composition."""
        self.update_status()
        self.refresh_tests()
        if self.meta.get("clarify"):
            self.refresh_clarify()
        self.refresh_solution()
        self.refresh_notes()
        self.refresh_snapshots()
        self.refresh_history()
        mode = self.meta.get("mode")
        self.query_one("#custom-help", Static).update(
            f"[{C2}]Custom input[/] as JSON (" + ("an args list" if mode == "function" else
                                                  "a list of [method, args...] ops" if mode == "class"
                                                  else "the harness input") +
            f"). [{DIM}]n loads the visible examples (also listed in the Tests tab). Expected output is shown "
            f"only if the input satisfies the constraints of your current level. Esc leaves the editor so "
            f"shortcut keys work again.[/]")
        self.call_after_refresh(self.replay_logs)   # after layout, so lines wrap at the pane's real width
        self.apply_sizes()
        for tc in self.tabbeds():
            want = self.active.get(self.leaf_id(tc))
            if want and tc.query(f"TabPane#{want}"):
                tc.active = want
            elif self.sel_level and tc.query(f"TabPane#level-{self.sel_level}"):
                tc.active = f"level-{self.sel_level}"     # the active tab moved away: back to the level
        self.update_repl_prompt()
        if self.pane_maxed:
            self.apply_maximize()

    def replay_logs(self, names=None):
        for name, items in self.logs.items():
            if names is not None and name not in names:
                continue
            if self.query(f"#{name}-log"):
                log = self.query_one(f"#{name}-log", RichLog)
                if not log.size.width:          # still hidden: redo when its tab is shown
                    self.stale_logs.add(name)
                    continue
                self.stale_logs.discard(name)
                log.clear()
                for it in items:
                    log.write(it, expand=name == "qa")   # chat text fills the pane width

    def drag_boundary(self, split_path, index, frac):
        self.pane_tree = panes.set_boundary(self.pane_tree, split_path, index, frac)
        self.apply_sizes()

    def group_of(self, pid):
        return "levels" if pid and pid.startswith("level-") else pid

    async def action_split(self, direction):
        """tmux-style: split the current pane, moving the current tab into the new pane (beside or below)."""
        pid = self.active_pid()
        tc = self.current_tabbed()
        if not pid or tc is None:
            return
        tree, new = panes.split(self.pane_tree, self.leaf_id(tc), direction, self.group_of(pid))
        if new is None:
            self.notify("This pane has only this tab. Splitting moves the current tab into the new pane, "
                        "so the pane needs at least two.", timeout=5)
            return
        self.save_tree(tree)
        self.focus_pane = new
        await self.relayout()
        self.show_tab(pid)

    async def action_split_v(self):
        await self.action_split("row")

    async def action_split_h(self):
        await self.action_split("col")

    async def action_move_tab(self):
        """Send the current tab to the next pane (reading order); a pane left empty closes."""
        pid, tc = self.active_pid(), self.current_tabbed()
        if not pid or len(self.tabbeds()) < 2:
            self.notify("Only one pane: | or _ splits it.")
            return
        target = panes.neighbour(self.pane_tree, self.leaf_id(tc), 1)
        self.save_tree(panes.move_tab(self.pane_tree, self.group_of(pid), target, self.available()))
        await self.relayout()
        self.show_tab(pid)

    async def action_close_pane(self):
        tc = self.current_tabbed()
        if tc is None or len(self.tabbeds()) < 2:
            self.notify("Only one pane.")
            return
        pid = tc.active
        self.save_tree(panes.close_pane(self.pane_tree, self.leaf_id(tc), self.available()))
        await self.relayout()
        if pid:
            self.show_tab(pid)

    async def action_join(self):
        if len(self.tabbeds()) < 2:
            self.notify("Nothing to join: there's one pane.")
            return
        pid = self.active_pid()
        self.save_tree(panes.join(self.pane_tree, self.available()))
        await self.relayout()
        if pid:
            self.show_tab(pid)

    async def action_reorder(self, step):
        if isinstance(self.focused, (TextArea, Input)):
            raise SkipAction()
        pid = self.active_pid()
        if not pid:
            return
        tree = panes.reorder(self.pane_tree, self.group_of(pid), step)
        if tree == self.pane_tree:
            return
        self.save_tree(tree)
        await self.relayout()
        self.show_tab(pid)

    def action_next_pane(self):
        self.action_cycle_pane(1)

    def action_prev_pane(self):
        self.action_cycle_pane(-1)

    def action_cycle_pane(self, step):
        tcs = {self.leaf_id(tc): tc for tc in self.tabbeds()}
        if len(tcs) < 2:
            raise SkipAction()                   # one pane: tab keeps its usual focus-next meaning
        cur = self.current_tabbed()
        other = tcs[panes.neighbour(self.pane_tree, self.leaf_id(cur), step)]
        self.focus_pane = self.leaf_id(other)
        if self.pane_maxed:
            self.apply_maximize()
        other.query_one(Tabs).focus()

    def action_view_level(self, lv):
        self.show_tab(f"level-{int(lv)}")

    # ---- errors
    def set_error(self, trace):
        line = innermost_line(trace)
        if line is None:
            self.error_at = None
        else:
            try:
                src = (self.pdir / "solution.py").read_text()
            except OSError:
                src = ""
            self.error_at = {"line": line, "source": src}
        if self.query("#solution-code"):
            self.refresh_solution()
        self.update_status()

    def action_goto_line(self, line):
        line = int(line)
        err = open_in_editor(self.pdir / "solution.py", line)
        try:
            src = (self.pdir / "solution.py").read_text()
        except OSError:
            src = ""
        self.error_at = {"line": line, "source": src}
        self.update_status()
        self.show_tab("solution", focus=False)
        self.refresh_solution()
        self.call_after_refresh(self.scroll_solution_to, line)
        self.notify(err or f"Opened solution.py at line {line} in VS Code.", severity="error" if err else "information",
                    timeout=3)

    def action_jump_error(self):
        if self.error_at:
            self.action_goto_line(self.error_at["line"])
        else:
            self.notify("No error with a traceback in your last run.")

    def scroll_solution_to(self, line):
        """Scroll the Solution tab so `line` is near the top (accounting for wrapped lines)."""
        if not self.query("#solution-code"):
            return
        code = self.query_one("#solution-code", Static)
        scroller = code.parent
        src = (self.pdir / "solution.py").read_text().splitlines()
        avail = max(10, code.size.width - len(str(len(src))) - 3)
        rows = sum(max(1, -(-len(ln.expandtabs(4)) // avail)) for ln in src[:max(0, line - 4)])
        scroller.scroll_to(y=code.region.y - scroller.region.y + scroller.scroll_y + rows, animate=False)

    # ---- maximize
    def action_maximize(self):
        self.pane_maxed = not self.pane_maxed
        self.apply_maximize()
        if self.pane_maxed:
            self.notify("Pane maximized: M restores" + (", tab switches pane" if len(self.tabbeds()) > 1 else ""),
                        timeout=3)

    def apply_maximize(self):
        """Show only the current pane (and the splits containing it), or everything again."""
        cur = panes.find_leaf(self.pane_tree, self.focus_pane) or ()
        for path, w in self.node_widgets.items():
            w.display = not self.pane_maxed or path == cur[:len(path)]
        for d in self.query(Divider):
            d.display = not self.pane_maxed
        self.query_one("#status").display = not self.pane_maxed
        self.call_after_refresh(self.replay_logs)

    # ---- REPL
    def action_focus_repl(self):
        self.show_tab("repl", focus=False)
        self.query_one("#repl-input", ReplInput).focus()
        if not self.repl.alive() and not self.repl_busy:
            self.repl_run(None)

    def on_input_submitted(self, event):
        if event.input.id == "qa-input":
            self.on_input_submitted_qa(event)
            return
        if event.input.id != "repl-input":
            return
        if self.repl_busy:
            self.notify("Still running: ctrl+c interrupts.")
            return
        src = event.value
        event.input.value = ""
        if src.strip():
            self.repl_history.append(src)
        self.repl_hist_idx = len(self.repl_history)
        self.log_write("repl", f"[{C2}]{'...' if self.repl_more else '>>>'}[/] " + escape(src))
        self.repl_run(src)

    def repl_history_step(self, step):
        if not self.repl_history:
            return
        self.repl_hist_idx = max(0, min(len(self.repl_history), self.repl_hist_idx + step))
        inp = self.query_one("#repl-input", ReplInput)
        inp.value = self.repl_history[self.repl_hist_idx] if self.repl_hist_idx < len(self.repl_history) else ""
        inp.cursor_position = len(inp.value)

    def repl_interrupt(self):
        if self.repl_busy:
            self.repl.interrupt()
        elif self.repl_more:
            self.query_one("#repl-input", ReplInput).value = ""
            self.log_write("repl", f"[{DIM}]KeyboardInterrupt[/]")
            self.repl_run(None, reset=True)
        else:
            self.query_one("#repl-input", ReplInput).value = ""

    def repl_output(self, text):
        import re
        lines = []
        for ln in escape(text.rstrip("\n")).split("\n"):
            # make File "...solution.py", line N clickable
            ln = re.sub(r'File "[^"]*/solution\.py"', 'File "solution.py"', ln)
            ln = re.sub(r'(File "solution\.py", line )(\d+)',
                        lambda m: f"{m.group(1)}[@click=screen.goto_line({m.group(2)})][b {C2} underline]"
                                  f"{m.group(2)}[/][/]", ln)
            if ln.startswith(("Traceback", "  File")) or re.match(r"^\w+(Error|Exception|Interrupt)\b", ln):
                ln = f"[{BAD}]{ln}[/]" if not ln.startswith("  File") else ln
            lines.append(ln)
        return "\n".join(lines)

    @work(thread=True, exclusive=True, group="repl")
    def repl_run(self, src, reset=False):
        write = self.log_from_thread("repl")
        self.repl_busy = True
        try:
            if src is None and not reset:
                write(f"[{DIM}]{escape(self.repl.start())}[/]")
                more = False
            else:
                if self.repl.stale():
                    banner = self.repl.start()
                    write(f"[{WARN}]solution.py changed: restarted with a fresh namespace.[/]")
                    if "failed to load" in banner:
                        write(self.repl_output(banner))
                    self.repl_more = False
                    if reset:
                        return
                out, more = self.repl.send(src or "", reset=reset)
                if out:
                    write(self.repl_output(out))
            self.repl_more = more
            self.app.call_from_thread(self.update_repl_prompt)
        except Exception as e:  # noqa: BLE001
            write(f"[{BAD}]REPL error: {escape(repr(e))}[/]")
        finally:
            self.repl_busy = False

    def update_repl_prompt(self):
        if self.query("#repl-prompt"):
            self.query_one("#repl-prompt", Label).update("..." if self.repl_more else ">>>")

    def on_unmount(self):
        self.repl.close()

    def action_resize(self, delta):
        tc = self.current_tabbed()
        if tc is None or len(self.tabbeds()) < 2:
            return
        self.pane_tree = panes.resize(self.pane_tree, self.leaf_id(tc), delta)
        self.apply_sizes()
        self.save_tree(self.pane_tree)

    def level_pane(self, lv):
        name = f"Lv{lv}" + ("·pre" if lv <= self.meta.get("prefilled_levels", 0) else "")
        self.shown_levels = max(self.shown_levels, lv)
        return TabPane(name, VerticalScroll(Markdown(self.read(f"level{lv}.md"))), id=f"level-{lv}")

    def reference_pane(self):
        parts = [Static(f"[{DIM}]Unlocked because you passed every level. This is the intended approach, "
                        "not the only correct one.[/]"),
                 Static(code_view((self.pdir / "_ref" / "reference.py").read_text()), classes="code")]
        if (self.pdir / "_ref" / "bugs.md").exists():
            parts.append(Markdown(self.read("_ref/bugs.md")))
        return TabPane("Reference", VerticalScroll(*parts, classes="codescroll"), id="reference")

    def on_mount(self):
        self.sel_level = self.unlocked()
        cur, _ = runner.current_level(self.meta)
        self.populate()
        self.show_tab(f"level-{min(cur, self.unlocked())}", focus=False)
        self.set_interval(1, self.tick)
        self.title_snapshots()                     # backfill titles for older snapshots
        if (self.pdir / "THEORY.md").exists() and runner.current_level(self.meta)[1] <= self.meta.get("prefilled_levels", 0):
            self.notify("This problem has a THEORY.md. Read the Theory tab first.", timeout=6)

    # ---- data
    def read(self, rel):
        p = self.pdir / rel
        return p.read_text() if p.exists() else f"*{rel} not found*"

    def followups_text(self):
        text = self.read("followups.md")
        tr = interview.transcript_path(self.pdir)
        if tr.exists():
            text += "\n\n---\n\n" + tr.read_text().replace("<!-- interview complete -->", "*Interview complete.*")
        elif (self.pdir / "answers.md").exists():
            text += "\n\n---\n\n" + (self.pdir / "answers.md").read_text()
        else:
            text += ("\n\n---\n\n*Once you've solved the problem, press **a** for a short live interview on these "
                     "questions. The transcript is reviewed by the next scheduled run.*")
        return text

    def complete(self):
        return runner.current_level(self.meta)[1] >= self.meta["levels"]

    def unlocked(self):
        cur, passed = runner.current_level(self.meta)
        return self.meta["levels"] if passed >= self.meta["levels"] else cur

    def custom_path(self):
        return self.pdir / ".custom_input.json"

    def timer_path(self):
        return self.pdir / ".timer.json"

    def examples(self):
        out = []
        for lv in range(1, self.unlocked() + 1):
            try:
                out += [t["input"] for t in runner.load_level(self.pdir, lv)["visible"]]
            except (OSError, json.JSONDecodeError):
                pass
        return out

    def initial_custom(self):
        if self.custom_text is not None:
            return self.custom_text
        if self.custom_path().exists():
            return self.custom_path().read_text()
        ex = self.examples()
        return format_args(ex[0]) if ex else "[]"

    # ---- refreshers
    def refresh_theme(self):
        for bar in self.query(KeyBar):
            bar.refresh_keys()
        self.refresh_tests()
        self.update_status()
        self.refresh_solution()
        self.refresh_snapshots()
        self.refresh_history()

    def update_status(self):
        rec = runner.problem_record(self.meta)
        cur, passed = runner.current_level(self.meta)
        m = self.meta
        sep = f" [{C2}]·[/] "
        bits = [f"[b {C1}]{escape(m['title'])}[/]", f"[{C2}]{m['theme']}[/]", f"[{HI}]tier {m['tier']}[/]",
                f"[{C2}]{m.get('format', 'build')}[/]"]
        if passed >= m["levels"]:
            bits.append(f"[b {OK}]✓ complete[/]")
        if rec:
            bits.append(f"[{DIM}]{rec['attempts']} runs[/]")
            if rec.get("qa"):
                bits.append(f"[{DIM}]{len(rec['qa'])} Q&A[/]")
            if rec.get("redo"):
                bits.append(f"[{C2}]attempt {rec['redo']}[/]")
        if (self.pdir / "THEORY.md").exists():
            bits.append(f"[{WARN}]theory[/]")
        timer = self.timer_text()
        pre = m.get("prefilled_levels", 0)
        steps = []
        for lv in range(1, m["levels"] + 1):
            if lv <= max(passed, pre):
                icon, style = ("◆" if lv <= pre else "✓"), OK
            elif lv == cur:
                icon, style = "▸", f"b {HI}"
            else:
                icon, style = "○", DIM
            label = f"{icon} Lv{lv}"
            if lv == self.sel_level:
                label = f"[u]{label}[/u]"
            steps.append(f"[@click=screen.view_level({lv})][{style}]{label}[/][/]" if lv <= self.unlocked()
                         else f"[{style}]{label}[/]")
        line2 = f" [{FAINT}]─[/] ".join(steps)
        if not self.query(KeyBar):
            line2 += f"    [@click=screen.help][b {C2}]?[/] [{DIM}]keys[/][/]"
        if self.sel_level:
            line2 += f"    [{DIM}]viewing Lv{self.sel_level}: T z u act on it[/]"
        if self.error_at:
            line2 += f"    [@click=screen.jump_error][{BAD}]✗ error at line {self.error_at['line']}[/] [{DIM}](E)[/][/]"
        if self.meta.get("clarify"):
            seen, total = interview.clarified(self.meta, self.pdir)
            line2 += f"    [{WARN}]has unspecified details: ask the interviewer (i)[/] [{DIM}]{len(seen)} clarified[/]"
        if timer:
            line2 += "    " + timer
        self.query_one("#status", Static).update(sep.join(bits) + "\n" + line2)

    def refresh_solution(self):
        p = self.pdir / "solution.py"
        src = p.read_text() if p.exists() else ""
        summary = self.query_one("#coverage-summary", Static)
        missed = None
        err = self.error_at
        if err and err["source"] == src:
            summary.update(f"[b {BAD}]✗ line {err['line']}[/] raised the error in your last run (highlighted). "
                           f"[{DIM}]u shows coverage instead.[/]")
            self.query_one("#solution-code", Static).update(code_view(src, highlight=[err["line"]]))
            return
        if self.cov and "error" not in self.cov:
            if self.cov["source"] == src:
                missed = self.cov["missed"]
                summary.update(
                    f"[b {C2}]coverage[/] {self.cov['pct']:.0f}% of lines ran across {self.cov['tests']} tests "
                    f"(levels 1..{self.cov['level']}, large tests excluded)" +
                    (f"  ·  [{WARN}]never executed (highlighted): {runner.format_ranges(missed)}[/]" if missed
                     else f"  ·  [{OK}]every line executed[/]"))
            else:
                summary.update(f"[{DIM}]solution.py changed since the last coverage run; press u to rerun[/]")
        else:
            summary.update(f"[{DIM}]press u to highlight lines no test executes[/]")
        self.query_one("#solution-code", Static).update(code_view(src, highlight=missed) if p.exists()
                                                         else "no solution.py")

    def refresh_notes(self):
        p = self.pdir / "notes.md"
        text = p.read_text() if p.exists() else "*No notes yet. Press **o** to open notes.md in VS Code.*"
        self.query_one("#notes-md", Markdown).update(text)

    def snapshots(self):
        return runner.list_snapshots(self.pdir, self.meta)

    def refresh_snapshots(self):
        ol = self.query_one("#snap-list", OptionList)
        ol.clear_options()
        snaps = self.snapshots()
        multi = {s["level"] for s in snaps if s["version"] > 1}
        for snap in snaps:
            when = datetime.datetime.fromtimestamp(snap["ts"]).strftime("%b %d %H:%M") if snap["ts"] else ""
            ver = f" v{snap['version']}" if snap["level"] in multi else ""
            if snap["label"]:
                label = f": {escape(snap['label'])}"
            elif snap["name"] not in self.titles_tried and qa.available():
                label = f" [{DIM}](titling...)[/]"
            else:
                label = ""
            ol.add_option(f"[b]Level {snap['level']}{ver}[/]{label}\n  [{DIM}]{when}[/]")
        if snaps:
            idx = len(snaps) - 1
            self.snap_selected = idx
            self.show_snapshot(idx)

            def select_latest():
                ol.highlighted = idx
            self.call_after_refresh(select_latest)
        else:
            self.query_one("#snap-code", Static).update(
                f"[{DIM}]No snapshots yet. Each time you pass a level for the first time, your solution.py is "
                f"saved here, and again whenever t passes everything with changed code, so you can see how the "
                f"design changed level by level. Claude gives each one a short title.[/]")

    def show_snapshot(self, idx):
        snaps = self.snapshots()
        if not snaps or idx is None or idx >= len(snaps):
            return
        self.snap_selected = idx
        cur = snaps[idx]["path"].read_text()
        view = self.query_one("#snap-code", Static)
        if self.snap_diff and idx > 0:
            prev = snaps[idx - 1]["path"].read_text()
            diff = "\n".join(difflib.unified_diff(prev.splitlines(), cur.splitlines(), lineterm="",
                                                  fromfile=snaps[idx - 1]["name"], tofile=snaps[idx]["name"]))
            view.update(code_view(diff or "(no changes)", "diff"))
        else:
            view.update(code_view(cur))

    def on_option_list_option_highlighted(self, event):
        if event.option_list.id == "snap-list":
            self.show_snapshot(event.option_index)

    def refresh_history(self):
        table = self.query_one("#history-table", DataTable)
        table.clear(columns=True)
        levels = self.meta["levels"]
        table.add_columns("#", "when", *[f"L{i}" for i in range(1, levels + 1)], "passed through")
        rec = runner.problem_record(self.meta) or {}
        for run in reversed(rec.get("runs", [])):
            cells = []
            for i in range(levels):
                if i < len(run.get("levels", [])):
                    ok, tot = run["levels"][i]
                    cells.append(Text(f"{ok}/{tot}", style=OK if ok == tot else C1))
                else:
                    cells.append(Text("·", style=DIM))
            when = datetime.datetime.fromtimestamp(run["ts"]).strftime("%a %b %d %H:%M")
            through = run.get("consecutive", 0)
            table.add_row(Text(str(run.get("attempt", "")), style=DIM), when, *cells,
                          Text(f"level {through}" if through else "—", style=HI if through else DIM))
        sessions = rec.get("timed_sessions", [])
        lines = []
        prev = rec.get("previous_attempts") or []
        if prev:
            lines += [h("Attempts")]
            for a in prev:
                took = a.get("secs_to_full_pass")
                took_s = f"{took / 3600:.1f} h" if took else "?"
                lines.append(f"  attempt {a['attempt']}: solved in [{HI}]{took_s}[/] (wall clock)  ·  "
                             f"{a.get('attempts', 0)} test runs  ·  {len(a.get('qa') or [])} Q&A questions")
            lines.append(f"  attempt {rec.get('redo')}: in progress  ·  {rec.get('attempts', 0)} test runs so far")
            lines.append("")
        if not rec.get("runs"):
            lines.append(f"[{DIM}]No logged runs yet. Full test runs (t) appear here.[/]")
        if sessions:
            lines += ["", h("Timed sessions")]
            for s in reversed(sessions):
                start = datetime.datetime.fromtimestamp(s["start"]).strftime("%a %b %d %H:%M")
                used = (s["end"] - s["start"]) // 60
                lines.append(f"  {start}  [{HI}]{s['minutes']} min[/]  ·  used {used} min  ·  "
                             f"levels [{OK}]{s['levels_at_start']} → {s['levels_at_end']}[/] of {levels}")
        self.query_one("#timed-summary", Static).update("\n".join(lines))

    def on_tabbed_content_tab_activated(self, event):
        pid = event.pane.id if event.pane is not None else None
        tc = event.tabbed_content
        user_side = True
        if "side" in tc.classes:
            leaf = self.leaf_id(tc)
            self.active[leaf] = pid
            # panes being rebuilt also announce their first tab; only the pane in use moves the focus
            focused_in = self.focused is not None and tc in self.focused.ancestors_with_self
            if focused_in:
                self.focus_pane = leaf
            user_side = focused_in or leaf == self.focus_pane
        if pid and pid.startswith("level-") and user_side:
            self.sel_level = int(pid.split("-")[1])
            self.update_status()
        if pid in self.stale_logs:
            self.call_after_refresh(self.replay_logs, {pid})
        if pid == "solution":
            self.refresh_solution()
        elif pid == "notes":
            self.refresh_notes()
        elif pid == "followups":
            self.query_one("#followups-md", Markdown).update(self.followups_text())

    # ---- actions
    def action_back(self):
        if isinstance(self.focused, (TextArea, Input)):
            self.set_focus(None)
            return
        self.app.pop_screen()

    def action_scroll_pane(self, dy):
        tabs = self.current_tabbed()
        try:
            pane = tabs.get_pane(tabs.active)
        except Exception:  # noqa: BLE001
            return
        for w in pane.query("*"):
            if w.display and (w.allow_vertical_scroll or isinstance(w, RichLog)):
                w.scroll_relative(y=dy, animate=False)
                return

    def action_tab_keys(self, step):
        if isinstance(self.focused, (TextArea, Input)):
            raise SkipAction()  # let the editor move its cursor
        self.action_tab(step)

    def action_tab(self, step):
        tabs = self.current_tabbed()
        prefix = "--content-tab-"
        ids = [t.id[len(prefix):] for t in tabs.query(Tab) if t.id and t.id.startswith(prefix)]
        if tabs.active in ids:
            # focus the tab bar first: a focused widget inside the old pane would pull it back
            tabs.query_one(Tabs).focus()
            tabs.active = ids[(ids.index(tabs.active) + step) % len(ids)]

    def action_edit(self):
        err = open_in_editor(self.pdir / "solution.py")
        self.notify(err or "Opened solution.py in VS Code. Save, then press t here.",
                    severity="error" if err else "information")

    def action_help(self):
        self.app.push_screen(HelpModal(self))

    def action_interview(self):
        if not interview.followup_questions(self.pdir):
            self.notify("This problem has no follow-up questions.")
            return
        if not self.complete():
            self.notify("The follow-up interview opens once you've passed every level.")
            return
        if not interview.available():
            self.notify("The interview needs the `claude` command (Claude Code). Press D to check your setup.",
                        severity="error", timeout=6)
            return
        self.app.push_screen(InterviewScreen(self.pdir))

    # ---- clarifying questions
    def refresh_clarify(self):
        if not self.query("#clarify-md"):
            return
        seen, _ = interview.clarified(self.meta, self.pdir)
        intro = ("**This problem leaves some details unspecified on purpose**, as real interview rounds do. "
                 "Ask the interviewer about anything ambiguous before coding (press **i**). Asking is free and "
                 "expected; the answers below are part of the spec and the tests depend on them.\n\n"
                 f"Details clarified so far: **{len(seen)}**\n\n---\n")
        path = self.pdir / "clarifications.md"
        self.query_one("#clarify-md", Markdown).update(intro + (path.read_text() if path.exists() else
                                                                "*No questions yet.*"))

    def action_ask(self):
        if not self.meta.get("clarify"):
            self.notify("This problem is fully specified: everything you need is in the level files.")
            return
        if not interview.available():
            self.notify("The interviewer needs the `claude` command (Claude Code). Press D to check your setup.",
                        severity="error", timeout=6)
            return
        level = self.unlocked()

        def got(q):
            if not q:
                return
            self.notify("Asking the interviewer...", timeout=3)
            self.ask_worker(level, q)
        self.app.push_screen(InputModal("Ask the interviewer a clarifying question (free, and expected):",
                                        "e.g. are changes on the same day applied in input order?"), got)

    @work(thread=True, exclusive=True, group="ask")
    def ask_worker(self, level, q):
        ok, ans, covered = interview.ask(self.pdir, self.meta, level, q)
        self.app.call_from_thread(self.ask_done, ok, ans)

    def ask_done(self, ok, ans):
        if not ok:
            self.app.push_screen(LogModal("Couldn't reach the interviewer", [escape(ans)]))
            return
        self.refresh_clarify()
        self.update_status()
        self.show_tab("interviewer")

    # ---- visible tests
    def refresh_tests(self):
        from rich.console import Group
        parts = [Text.from_markup(f"[{DIM}]The visible test cases are the examples in each level's statement. "
                                  f"Click [/][b {OK}]▶ run[/][{DIM}] to run one (not logged), or v for all of them; "
                                  f"in the Custom tab, n loads them so you can edit and run them.[/]\n")]
        icon = {"pass": f"[{OK}]✓ pass[/]", "fail": f"[{BAD}]✗ fail[/]", "error": f"[{BAD}]✗ error[/]",
                "tle": f"[{BAD}]✗ too slow[/]", "mle": f"[{BAD}]✗ memory[/]"}
        for lv in range(1, self.unlocked() + 1):
            try:
                cases = runner.load_level(self.pdir, lv)["visible"]
            except (OSError, ValueError):
                continue
            parts.append(Text.from_markup(f"[b {C1}]Level {lv}[/]  [{DIM}]{len(cases)} visible case(s)[/]   "
                                          f"[@click=screen.run_example({lv},-1)][b {OK}]▶ run all[/][/]"))
            statuses = self.visible_status.get(lv, [])
            for i, case in enumerate(cases):
                key = (lv, i)
                if key in self.examples_running:
                    st = f"[{WARN}]… running[/]"
                else:
                    st = (icon.get(statuses[i], "") if i < len(statuses) and statuses[i] else f"[{DIM}]not run yet[/]")
                parts.append(Text.from_markup(f"\n  [@click=screen.run_example({lv},{i})][b {OK}]▶ run[/][/]  "
                                              f"[b]Example {i + 1}[/]   {st}"))
                parts.append(Text.from_markup(f"  [{DIM}]input[/]"))
                parts.append(code_view(format_args(case["input"]), "json"))
                parts.append(Text.from_markup(f"  [{DIM}]expected[/]"))
                parts.append(code_view(pretty(case["expected"]), "json"))
                res = self.example_results.get(key)
                if res and key not in self.examples_running:
                    parts += self.example_result_parts(case, res)
            parts.append(Text(""))
        self.query_one("#tests-view", Static).update(Group(*parts))

    def example_result_parts(self, case, r):
        """What a single-example run produced, shown under that example."""
        out = []
        t = r.get("elapsed")
        timing = f"  [{DIM}]{t * 1000:.1f} ms[/]" if t is not None else ""
        if r["status"] == "pass":
            out.append(Text.from_markup(f"  [{OK}]✓ your output matches[/]{timing}"))
        elif r["status"] == "fail":
            class_mode = self.meta.get("mode") == "class"
            out.append(Text.from_markup(f"  [{BAD}]✗ your output differs[/]{timing}"))
            out.append(diff_table(r["got"], case["expected"], self.meta, ops=case["input"] if class_mode else None))
        else:
            out.append(Text.from_markup(f"  [{BAD}]✗ {escape(r['status'])}:[/] {escape(r.get('error') or '')}"))
            out += [Text.from_markup(x) for x in trace_lines(r.get("trace") or [])]
        if r.get("stdout"):
            printed = r["stdout"].rstrip().splitlines()
            out.append(Text.from_markup(f"  [{C2}]your prints[/]"))
            out += [Text("    " + ln) for ln in printed[:40]]
            if len(printed) > 40:
                out.append(Text.from_markup(f"    [{DIM}]... {len(printed) - 40} more lines[/]"))
        return out

    def action_run_example(self, lv, i):
        """Run one visible example (i >= 0) or all of a level's examples (i = -1), shown in the Tests tab."""
        if self.busy:
            self.notify("A run is already in progress.")
            return
        lv, i = int(lv), int(i)
        try:
            cases = runner.load_level(self.pdir, lv)["visible"]
        except (OSError, ValueError):
            return
        idxs = list(range(len(cases))) if i < 0 else [i]
        self.busy = True
        self.examples_running = {(lv, k) for k in idxs}
        self.refresh_tests()
        self.example_worker(lv, idxs, cases)

    @work(thread=True, exclusive=True, group="tests")
    def example_worker(self, lv, idxs, cases):
        trace = None
        try:
            for k in idxs:
                r = runner.run_tests(self.pdir, self.pdir / "solution.py", self.meta, [cases[k]])[0]
                self.example_results[(lv, k)] = r
                st = self.visible_status.setdefault(lv, [])
                st += [None] * (len(cases) - len(st))
                st[k] = r["status"]
                trace = trace or r.get("trace")

                def done(k=k):
                    self.examples_running.discard((lv, k))
                    self.refresh_tests()
                self.app.call_from_thread(done)
        except Exception as e:  # noqa: BLE001
            self.app.call_from_thread(self.notify, f"run failed: {e!r}", severity="error")
        finally:
            def finish():
                self.examples_running = set()
                self.busy = False
                self.refresh_tests()
                if trace:
                    self.set_error(trace)
            self.app.call_from_thread(finish)

    def action_notes(self):
        err = open_in_editor(ensure_notes(self.pdir))
        self.show_tab("notes")
        self.refresh_notes()
        self.notify(err or "Opened notes.md in VS Code. The Notes tab refreshes when you open it.",
                    severity="error" if err else "information")

    def action_goto_custom(self):
        self.show_tab("custom")
        self.query_one("#custom-input", TextArea).focus()

    def action_next_example(self):
        ex = self.examples()
        if not ex:
            return
        self.example_idx = (self.example_idx + 1) % len(ex)
        self.query_one("#custom-input", TextArea).load_text(format_args(ex[self.example_idx]))
        self.notify(f"Loaded example {self.example_idx + 1} of {len(ex)}")

    def action_copy_fail(self):
        if not self.last_fail:
            self.notify("No failing case yet. Run the tests first (t or v).")
            return
        level, label, idx, test, _ = self.last_fail
        self.query_one("#custom-input", TextArea).load_text(format_args(test["input"]))
        self.show_tab("custom")
        self.query_one("#custom-input", TextArea).focus()
        self.notify(f"Copied level {level} {label} #{idx + 1} into Custom. Shrink it, then ctrl+r.")

    def action_copy_snapshot(self):
        if self.active_pid() != "snapshots":
            if self.get_selected_text():            # elsewhere ctrl+c keeps copying selected text
                self.action_copy_text()
            return
        snaps = self.snapshots()
        idx = self.snap_selected
        if not snaps or idx is None or idx >= len(snaps):
            self.notify("No snapshot selected.")
            return
        snap = snaps[idx]
        to_clipboard(self.app, snap["path"].read_text())
        title = f"Level {snap['level']}" + (f" v{snap['version']}" if snap["version"] > 1 else "") + \
            (f": {snap['label']}" if snap["label"] else "")
        self.notify(f"Copied {title} to the clipboard.", timeout=3)

    def action_toggle_diff(self):
        if self.active_pid() != "snapshots":
            return
        self.snap_diff = not self.snap_diff
        self.show_snapshot(self.snap_selected)
        self.notify("Snapshot view: diff vs the previous snapshot" if self.snap_diff else "Snapshot view: full code")

    def title_snapshots(self):
        """Give untitled snapshots a short Claude-written title ("Level N: <description>"), in the background."""
        if self.titling:
            self.titling_again = True             # picked up when the current pass finishes
            return
        self.titling = True
        self.title_worker()

    @work(thread=True, group="titles")
    def title_worker(self):
        try:
            while True:
                self.titling_again = False
                if not qa.available():
                    return
                snaps = runner.list_snapshots(self.pdir, self.meta)
                for i, snap in enumerate(snaps):
                    if snap["label"] or snap["name"] in self.titles_tried:
                        continue
                    prev = snaps[i - 1]["path"].read_text() if i > 0 else None
                    title = qa.snapshot_title(snap["level"], snap["path"].read_text(), prev, self.meta["title"])
                    self.titles_tried.add(snap["name"])
                    if title:
                        runner.set_snapshot_label(self.meta, self.pdir, snap["name"], title)
                    self.app.call_from_thread(self.refresh_snapshots)
                if not self.titling_again:
                    return
        except Exception as e:  # noqa: BLE001
            self.app.call_from_thread(self.notify, f"couldn't title snapshots: {e!r}", severity="warning")
        finally:
            self.titling = False

    def action_push(self):
        self.app.git_push()

    def action_bad(self, reason=None):
        def done(r):
            if r:
                runner.mark_bad(self.meta, r)
                self.notify("Marked as bad: excluded from your stats, and it no longer blocks new problems.")
                self.update_status()
        if reason:
            done(reason)
            return
        self.app.push_screen(InputModal("Why is this problem unusable? (it will be excluded from your stats)",
                                        "e.g. level 3 can't be solved as stated"), done)

    def action_report(self):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        if not qa.available():
            self.notify("Reporting needs the `claude` command (Claude Code). Press D to check your setup.",
                        severity="error", timeout=6)
            return

        def got(text):
            if not text:
                return
            self.busy = True
            self.notify(f"Claude ({repair.repair_model()}) is looking into it in a sandbox copy. This can take "
                        f"a few minutes; your files aren't touched unless a validated fix comes back.", timeout=10)
            self.repair_worker(text)
        self.app.push_screen(InputModal(
            "What's wrong with this problem? Be specific: which level, example or test, and what you expected.",
            "e.g. level 2 example 3 says 4, but by the rounding rule it should be 3"), got)

    @work(thread=True, exclusive=True, group="tests")
    def repair_worker(self, text):
        try:
            kind, msg, changed = repair.repair(self.pdir, text)
        except Exception as e:  # noqa: BLE001
            kind, msg, changed = "FAILED", f"repair crashed: {e!r}", []
        finally:
            self.busy = False
        self.app.call_from_thread(self.repair_done, text, kind, msg, changed)

    def repair_done(self, report, kind, msg, changed):
        if kind == "FIXED":
            self.app.pop_screen()
            self.app.push_screen(ProblemScreen(self.pdir))
            self.app.push_screen(LogModal("Fixed", [
                escape(msg), "", f"[{DIM}]changed:[/] {escape(', '.join(changed))}",
                f"[{DIM}]Your solution and progress are unchanged; rerun the tests (t). Logged in REPAIRS.md.[/]"]))
        elif kind == "NOT_A_BUG":
            self.app.push_screen(LogModal("Not a bug, according to Claude", [
                escape(msg), "", f"[{DIM}]Nothing was changed. If you still think it's wrong, report it again with "
                                 f"more detail (b).[/]"]))
        else:
            def maybe_bad(yes):
                if yes:
                    self.action_bad(reason=f"repair failed: {report}")
            self.app.push_screen(ConfirmModal(
                f"[b {BAD}]Couldn't fix it.[/]\n\n{escape(msg)}\n\nNothing was changed. Mark this problem as bad "
                f"instead? That excludes it from your stats and unblocks new problems."), maybe_bad)

    def on_button_pressed(self, event):
        if event.button.id == "run-custom":
            self.action_custom()
        elif event.button.id == "load-example":
            self.action_next_example()

    def action_test(self):
        self.start_tests(visible_only=False)

    def action_visible(self):
        self.start_tests(visible_only=True)

    def action_test_level(self):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        lv = self.sel_level or self.unlocked()
        self.busy = True
        self.show_tab("run")
        self.log_clear("run")
        self.log_write("run", f"[b {C1}]▶ Level {lv} only[/]  [{DIM}](not logged; limit "
                              f"{self.meta['time_limit_s']}s per test)[/]")
        self.run_tests_worker(lv, False, only=lv)

    # ---- timed mode
    def load_timer(self):
        try:
            return json.loads(self.timer_path().read_text())
        except (OSError, json.JSONDecodeError):
            return None

    def timer_text(self):
        t = self.load_timer()
        if not t:
            return ""
        left = int(t["start"] + t["minutes"] * 60 - time.time())
        if left <= 0:
            return f"[b {BAD}]⏱ time's up[/]"
        colour = C2 if left > 900 else HI if left > 300 else BAD
        return f"[b {colour}]⏱ {left // 60:02d}:{left % 60:02d}[/] [{DIM}]timed mode · ctrl+t to stop[/]"

    def action_timer(self):
        if self.load_timer():
            self.finish_timer(stopped=True)
            return

        def start(value):
            if value is None:
                return
            try:
                minutes = int(value)
                assert 5 <= minutes <= 300
            except (ValueError, AssertionError):
                self.notify("Enter minutes between 5 and 300.", severity="error")
                return
            _, passed = runner.current_level(self.meta)
            self.timer_path().write_text(json.dumps({"start": int(time.time()), "minutes": minutes,
                                                     "levels_at_start": passed}))
            self.notify(f"Timed mode: {minutes} minutes, starting now. The clock keeps running if you close the TUI.",
                        timeout=6)
            self.update_status()
        self.app.push_screen(InputModal(
            f"[b {HI}]Timed mode[/]: minutes for the whole problem (a CodeSignal-style OA is 70-90)",
            value=str(DEFAULT_TIMED_MINUTES)), start)

    def finish_timer(self, stopped=False):
        t = self.load_timer()
        if not t:
            return
        deadline = t["start"] + t["minutes"] * 60
        end = min(int(time.time()), deadline)
        rec = runner.problem_record(self.meta) or {}
        ts = rec.get("level_pass_ts") or {}
        pre = self.meta.get("prefilled_levels", 0)
        at_end = max(pre, max([int(k) for k, v in ts.items() if v <= deadline] + [0]))
        session = {"start": t["start"], "minutes": t["minutes"], "end": end,
                   "levels_at_start": t["levels_at_start"], "levels_at_end": at_end, "stopped_early": stopped}
        runner.record_timed_session(self.meta, session)
        try:
            self.timer_path().unlink()
        except OSError:
            pass
        used = (end - t["start"]) // 60
        title = "Timed session stopped" if stopped else ("Finished in time" if at_end >= self.meta["levels"] else "Time's up")
        self.app.bell()
        self.app.push_screen(LogModal(title, [
            f"Used [b {HI}]{used}[/] of {t['minutes']} minutes.",
            f"Levels passed: [b {OK}]{t['levels_at_start']} → {at_end}[/] of {self.meta['levels']}.",
            f"[{DIM}]Saved to this problem's History tab.[/]"]))
        self.update_status()
        self.refresh_history()

    def tick(self):
        t = self.load_timer()
        if not t:
            return
        if time.time() >= t["start"] + t["minutes"] * 60 or self.complete():
            self.finish_timer()
        else:
            self.update_status()

    # ---- test runs
    def start_tests(self, visible_only):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        self.busy = True
        self.show_tab("run")
        self.log_clear("run")
        cur, _ = runner.current_level(self.meta)
        self.log_write("run", f"[b {C1}]▶ {'Examples only' if visible_only else 'Full run'}[/]  levels 1..{cur}  "
                  f"[{DIM}](limit {self.meta['time_limit_s']}s per test)[/]")
        self.run_tests_worker(cur, visible_only)

    @work(thread=True, exclusive=True, group="tests")
    def run_tests_worker(self, target, visible_only, only=None):
        write = self.log_from_thread("run")
        try:
            def on_level(entry):
                colour, icon = (OK, "✓") if entry["ok"] else (C1, "✗")
                write(f"  [{colour}]{icon} {escape(runner.format_level(entry))}[/]")
            result = runner.evaluate(self.pdir, self.meta, target, visible_only, on_level=on_level, only=only)
            self.last_fail = result["first_fail"]
            trace = result["first_fail"][4].get("trace") if result["first_fail"] else None
            self.app.call_from_thread(self.set_error, trace)
            for e in result["levels"]:
                if "visible_status" in e:
                    self.visible_status[e["level"]] = e["visible_status"]
                    self.example_results = {k: v for k, v in self.example_results.items() if k[0] != e["level"]}
            self.app.call_from_thread(self.refresh_tests)
            if result["first_fail"]:
                write("")
                for part in self.failure_renderables(result["first_fail"]):
                    write(part)
            if only:
                ok = all(e["ok"] for e in result["levels"])
                write(f"\n[b {OK}]✓ Level {only} passes[/]" if ok else "")
                passed = (runner.problem_record(self.meta) or {}).get("levels_passed", 0)
                if ok and only <= passed and only > self.meta.get("prefilled_levels", 0):
                    name, msg = runner.save_snapshot(self.meta, self.pdir, only)
                    if name:
                        write(f"[{OK}]Snapshot {escape(msg)}[/] [{DIM}](Snapshots tab)[/]")

                        def saved():
                            self.refresh_snapshots()
                            self.title_snapshots()
                        self.app.call_from_thread(saved)
                    else:
                        write(f"[{DIM}]No new snapshot: this code is {escape(msg)}.[/]")
                elif ok:
                    write(f"[{DIM}]Press t to log the pass (that also saves its snapshot).[/]")
                write(f"[{DIM}]Single-level run: not logged. t runs the full, logged suite.[/]")
                return
            if visible_only:
                write(f"\n[{DIM}]Examples only: not logged.[/]")
                return
            if result["consecutive"] == target:
                write(f"\n[b {OK}]✓ Levels 1..{target} pass[/]")
            rec = runner.record_run(self.meta, result["consecutive"], self.pdir, result)
            for msg in runner.after_run_messages(self.meta, rec, result["consecutive"], target, self.pdir):
                write(escape(msg))
            self.app.call_from_thread(self.after_record)
        except Exception as e:  # noqa: BLE001
            write(f"[{BAD}]runner error: {escape(repr(e))}[/]")
        finally:
            self.busy = False

    def failure_renderables(self, ff):
        level, label, idx, test, r = ff
        out = [f"[b {C1}]✗ first failure[/]  level {level} {label} #{idx + 1}  [{WARN}]{r['status']}[/]"]
        if r["error"]:
            out.append(f"  [{WARN}]{escape(r['error'])}[/]")
        if r.get("trace"):
            out += trace_lines(r["trace"])
        class_mode = self.meta.get("mode") == "class"
        if class_mode and isinstance(r["got"], list):
            ops, exp, got = test["input"], test["expected"], r["got"]
            bad = runner.first_op_mismatch(self.meta, got, exp)
            lo = max(0, bad - 4)
            out.append(f"  [{DIM}]ops {lo}..{bad} of {len(ops)}:[/]")
            for i in range(lo, min(bad + 1, len(ops))):
                mark = f"[{C1}]»[/]" if i == bad else " "
                res = escape(runner.short(got[i], 80)) if i < len(got) else "<missing>"
                out.append(f"   {mark} {i}: {escape(runner.short(ops[i], 100))} [{DIM}]→[/] {res}")
        else:
            out.append(f"  [{DIM}]input:[/] {escape(runner.short(test['input'], 300))}")
        if r["status"] == "fail":
            out.append(diff_table(r["got"], test["expected"], self.meta, ops=test["input"] if class_mode else None))
        elif r["status"] == "tle" and r["got"] is not None:
            out.append(f"  [{DIM}]returned (too slowly):[/] {escape(runner.short(r['got'], 200))}")
        if r.get("stdout"):
            printed = r["stdout"].rstrip().splitlines()
            out.append(f"  [{C2}]your prints[/] [{DIM}](this test only)[/]")
            out += [f"    {escape(ln)}" for ln in printed[:60]]
            if len(printed) > 60:
                out.append(f"    [{DIM}]... {len(printed) - 60} more lines (use the Custom tab to see them all)[/]")
        out.append(f"[{DIM}]press [b {C2}]x[/] to copy this input into Custom[/]")
        return out

    def after_record(self):
        self.update_status()
        self.refresh_history()
        self.refresh_snapshots()
        self.title_snapshots()
        new = []
        if self.complete() and not self.query("#reference"):
            new.append("Problem complete: the Reference tab is now available.")
        for lv in range(self.shown_levels + 1, self.unlocked() + 1):
            new.append(f"Level {lv} unlocked: see the Lv{lv} tab.")
        if new:
            self.relayout_then(None)
            for msg in new:
                self.notify(msg, timeout=6)
        rec = runner.problem_record(self.meta) or {}
        if self.complete() and not rec.get("rating") and not self.asked_rating:
            self.asked_rating = True
            self.action_rate()

    @work(exclusive=True, group="layout")
    async def relayout_then(self, pid):
        await self.relayout()
        if pid:
            self.show_tab(pid)

    # ---- rating, redo, profiling, coverage
    def action_rate(self):
        def done(result):
            if result:
                runner.record_rating(self.meta, *result)
                self.notify("Thanks. Your rating feeds the next problems.")
            if (self.complete() and interview.followup_questions(self.pdir) and not interview.is_done(self.pdir)
                    and interview.available()):
                def go(yes):
                    if yes:
                        self.app.push_screen(InterviewScreen(self.pdir))
                self.app.push_screen(ConfirmModal(
                    "[b]Start the follow-up interview now?[/]\n\nA short live conversation on the design follow-ups "
                    "(about 10 minutes). You can pause anytime with esc and continue later with a."), go)
        self.app.push_screen(RatingModal(self.meta["title"]), done)

    def action_redo(self):
        if not self.complete():
            self.notify("Redo is for problems you've fully solved.")
            return
        n = len((runner.problem_record(self.meta) or {}).get("previous_attempts") or []) + 1

        def done(yes):
            if not yes:
                return
            runner.start_redo(self.meta, self.pdir)
            self.app.pop_screen()
            self.app.push_screen(ProblemScreen(self.pdir))
            self.app.notify(f"Attempt {n} archived to attempts/attempt{n}/. Starting fresh from the starter code.")
        self.app.push_screen(ConfirmModal(
            f"[b]Redo from scratch?[/]\n\nYour solution, snapshots, notes, interview, Q&A and review move to "
            f"[{C2}]attempts/attempt{n}/[/] and solution.py goes back to the starter code. Your stats keep the first "
            f"attempt; the new one is tracked separately so you can compare."), done)

    # ---- Q&A chat
    def qa_intro(self):
        return (f"[{DIM}]Chat with Claude ({escape(qa.model())}) about the problem and your solution. It sees the "
                f"unlocked levels and your current solution.py. It never writes code, pseudocode or diagrams; it "
                f"won't confirm or deny whether an idea fits or whether your code is right, only nudge; questions "
                f"about the statement itself (inputs, sizes, meanings) get straight answers. Saved to qa.md.[/]")

    def load_qa_log(self):
        """Fill the Q&A log from qa.md (once per screen)."""
        self.logs["qa"] = [self.qa_intro()]
        for role, text in qa.load_turns(self.pdir):
            self.logs["qa"].append(self.qa_line(role, text))

    def qa_line(self, role, text):
        if role == "you":
            return f"\n[b {C2}]You[/]  {escape(text)}"
        return Group(Text.from_markup(f"\n[b {C1}]Claude[/]"), Markdown_(text))

    def action_focus_qa(self):
        self.show_tab("qa", focus=False)
        self.query_one("#qa-input", Input).focus()

    def on_input_submitted_qa(self, event):
        question = event.value.strip()
        if not question:
            return
        if self.qa_busy:
            self.notify("Claude is still answering the last question.")
            return
        if not qa.available():
            self.notify("Q&A needs the `claude` command (Claude Code) on your PATH.", severity="error", timeout=6)
            return
        event.input.value = ""
        self.log_write("qa", self.qa_line("you", question))
        self.qa_busy = True
        self.query_one("#qa-status", Static).update(f"[{WARN}]Claude is thinking...[/]")
        self.qa_worker(question)

    @work(thread=True, exclusive=True, group="qa")
    def qa_worker(self, question):
        try:
            ok, text = qa.ask(self.pdir, self.meta, question)
        except Exception as e:  # noqa: BLE001
            ok, text = False, repr(e)

        def show():
            self.qa_busy = False
            if self.query("#qa-status"):
                self.query_one("#qa-status", Static).update("")
            if ok:
                self.log_write("qa", self.qa_line("claude", text))
            else:
                self.log_write("qa", f"[{BAD}]Couldn't ask Claude:[/] {escape(text)}")
            self.update_status()
        self.app.call_from_thread(show)

    def action_profile(self):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        level = self.sel_level or runner.current_level(self.meta)[0]
        self.busy = True
        self.show_tab("perf")
        self.log_clear("perf")
        def log(x): self.log_write("perf", x)
        intended = (self.meta.get("complexity") or {}).get(str(level))
        log(f"[b {C1}]Profiling level {level}[/]  [{DIM}]your solution vs the reference on growing inputs "
                  f"(up to n={self.meta.get('profile_max_n', 10000)}; each size capped at 15s)[/]")
        if intended:
            log(f"[{DIM}]intended:[/] {escape(intended)}")
        log(f"\n  {'n':>8}  {'yours':>11}  {'reference':>11}  {'ratio':>7}  {'your mem':>9}  status")
        self.profile_worker(level)

    @work(thread=True, exclusive=True, group="tests")
    def profile_worker(self, level):
        write = self.log_from_thread("perf")
        try:
            def on_point(p):
                t = f"{p['t'] * 1000:.1f} ms" if p.get("t") is not None else "-"
                rt = f"{p['ref_t'] * 1000:.1f} ms" if p.get("ref_t") is not None else "-"
                ratio = f"{p['t'] / p['ref_t']:.1f}x" if p.get("t") and p.get("ref_t") else "-"
                colour = OK if p["status"] == "ok" else BAD
                write(f"  {p['n']:>8}  {t:>11}  {rt:>11}  {ratio:>7}  {runner.format_mem(p.get('mem')):>9}  "
                      f"[{colour}]{escape(p['status'])}[/]")
            res = runner.profile(self.pdir, self.meta, level, on_point=on_point)
            if "error" in res:
                write(f"[{WARN}]{escape(res['error'])}[/]")
                return
            k, rk = res["slope"], res["ref_slope"]
            write("")
            write(f"[b]yours:[/]     {escape(res['verdict'])}" + (f" [{DIM}](slope {k:.2f})[/]" if k is not None else ""))
            write(f"[b]reference:[/] {escape(res['ref_verdict'])}" + (f" [{DIM}](slope {rk:.2f})[/]" if rk is not None else ""))
            if res.get("ratio"):
                colour = OK if res["ratio"] < 3 else WARN if res["ratio"] < 10 else BAD
                write(f"at n={res['ratio_n']} yours takes [{colour}]{res['ratio']:.1f}x[/] the reference's time")
            write(f"\n[{DIM}]slope = how time grows with n on a log-log scale: ~1 linear, ~2 quadratic. "
                  f"Constant factors show up in the ratio, not the slope.[/]")
        except Exception as e:  # noqa: BLE001
            write(f"[{BAD}]profiler error: {escape(repr(e))}[/]")
        finally:
            self.busy = False

    def action_coverage(self):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        self.busy = True
        level = self.sel_level or self.unlocked()
        self.notify(f"Measuring coverage over levels 1..{level} (the viewed level; large tests excluded)...", timeout=4)
        self.coverage_worker(level)

    @work(thread=True, exclusive=True, group="tests")
    def coverage_worker(self, level):
        try:
            src = (self.pdir / "solution.py").read_text()
            res = runner.coverage(self.pdir, self.meta, level)
            res.update(source=src, level=level)
            self.cov = res
            self.app.call_from_thread(self.show_coverage)
        except Exception as e:  # noqa: BLE001
            self.app.call_from_thread(self.notify, f"coverage failed: {e!r}", severity="error")
        finally:
            self.busy = False

    def show_coverage(self):
        self.error_at = None
        self.update_status()
        if "error" in self.cov:
            self.notify(self.cov["error"], severity="error")
            return
        self.show_tab("solution")
        self.refresh_solution()

    # ---- custom input
    def action_custom(self):
        if self.busy:
            self.notify("A run is already in progress.")
            return
        text = self.query_one("#custom-input", TextArea).text
        self.log_clear("custom")
        try:
            inp = json.loads(text)
        except json.JSONDecodeError as e:
            self.log_write("custom", f"[{BAD}]Not valid JSON:[/] {escape(str(e))}")
            return
        try:
            self.custom_path().write_text(text)
        except OSError:
            pass
        self.busy = True
        self.show_tab("custom", focus=False)
        self.log_write("custom", f"[{DIM}]running...[/]")
        self.run_custom_worker(inp, self.unlocked())

    @work(thread=True, exclusive=True, group="tests")
    def run_custom_worker(self, inp, level):
        parts = []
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
                    why, valid = f"reference couldn't run this input: {ref['error']}", False
                else:
                    expected = ref["out"]
            parts = self.describe_custom(inp, mine, expected, valid, why)
        except Exception as e:  # noqa: BLE001
            parts = [f"[{BAD}]error: {escape(repr(e))}[/]"]
        finally:
            def show():
                self.log_clear("custom")
                for p in parts:
                    self.log_write("custom", p)
                self.busy = False
            self.app.call_from_thread(show)

    def describe_custom(self, inp, mine, expected, valid, why):
        out = []
        t = mine.get("elapsed")
        timing = f"[{DIM}]{t * 1000:.1f} ms[/]" if t is not None else ""
        class_mode = self.meta.get("mode") == "class"
        if mine.get("timeout"):
            out.append(f"[b {BAD}]⏱ Time limit exceeded[/] {escape(mine.get('error') or '')} "
                       f"[{DIM}](limit {self.meta['time_limit_s']}s)[/]")
        elif "error" in mine:
            out.append(f"[b {BAD}]✗ Runtime error[/] {escape(mine['error'])}")
            if mine.get("trace"):
                out += trace_lines(mine["trace"], indent="")
        if "out" in mine and valid and not mine.get("timeout"):
            ok = runner.equal(mine["out"], expected, self.meta.get("compare", "exact"), class_mode)
            out.append((f"[b {OK}]✓ Matches expected[/]" if ok else f"[b {C1}]✗ Differs from expected[/]")
                       + f"   {timing}")
            if not ok:
                out.append(diff_table(mine["out"], expected, self.meta, ops=inp if class_mode else None))
        if not valid:
            out.append(f"[{WARN}]No expected output:[/] {escape(why)}   {timing}")
        if "out" in mine:
            out += ["", f"[b {C2}]Your output[/]", escape(pretty(mine["out"]))]
        if valid:
            out += ["", f"[b {C2}]Expected[/]", escape(pretty(expected))]
        if mine.get("stdout"):
            out += ["", f"[b {C2}]Your prints[/]", escape(mine["stdout"].rstrip())]
        return out


# --------------------------------------------------------------------------
# app
# --------------------------------------------------------------------------
class InterviewScreen(Screen):
    """Live follow-up interview with Claude (Sonnet 5.5). Transcript: interview.md."""
    BINDINGS = [
        Binding("escape", "back", "Pause & back", priority=True),
        Binding("ctrl+n", "restart", "Start over", priority=True),
        Binding("question_mark", "help", "All keys", show=False),
    ]

    def __init__(self, pdir):
        super().__init__()
        self.pdir = Path(pdir).resolve()
        self.meta = runner.load_meta(self.pdir)
        self.waiting = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(id="iv-title")
        yield RichLog(id="iv-log", wrap=True, markup=True)
        yield Input(placeholder="Your answer (enter to send)", id="iv-input")
        yield KeyBar(id="keybar")

    def on_mount(self):
        self.query_one("#iv-title", Static).update(
            f"[b {C1}]Follow-up interview[/] · {escape(self.meta['title'])}  [{DIM}]{interview.model()} · "
            f"{len(interview.followup_questions(self.pdir))} questions · answer like you would out loud; "
            f"the transcript is reviewed by the next scheduled run[/]")
        log = self.query_one("#iv-log", RichLog)
        for role, text in interview.load_transcript(self.pdir):
            self.show(role, text)
        if interview.is_done(self.pdir):
            self.finish()
        elif not interview.load_transcript(self.pdir) or interview.load_transcript(self.pdir)[-1][0] == "you":
            self.ask_next(None)
        else:
            self.query_one("#iv-input", Input).focus()
        log.scroll_end(animate=False)

    def show(self, role, text):
        log = self.query_one("#iv-log", RichLog)
        who = f"[b {C1}]Interviewer[/]" if role == "interviewer" else f"[b {C2}]You[/]"
        log.write(Text.from_markup(f"\n{who}"))
        log.write(escape(text))

    def ask_next(self, answer):
        self.waiting = True
        inp = self.query_one("#iv-input", Input)
        inp.disabled = True
        inp.placeholder = "Interviewer is thinking..."
        self.turn_worker(answer)

    @work(thread=True, exclusive=True, group="interview")
    def turn_worker(self, answer):
        ok, msg, done = interview.next_interviewer_turn(self.pdir, self.meta, answer)
        self.app.call_from_thread(self.turn_done, ok, msg, done)

    def turn_done(self, ok, msg, done):
        self.waiting = False
        inp = self.query_one("#iv-input", Input)
        if not ok:
            inp.disabled = False
            inp.placeholder = "Your answer (enter to send)"
            self.app.push_screen(LogModal("Couldn't reach the interviewer", [escape(msg)]))
            return
        self.show("interviewer", msg)
        if done:
            self.finish()
        else:
            inp.disabled = False
            inp.placeholder = "Your answer (enter to send)"
            inp.focus()

    def finish(self):
        inp = self.query_one("#iv-input", Input)
        inp.disabled = True
        inp.placeholder = "Interview complete. Saved to interview.md; esc to go back."
        self.query_one("#iv-log", RichLog).write(Text.from_markup(
            f"\n[b {OK}]Interview complete.[/] [{DIM}]Saved to interview.md and pushed; the next scheduled run "
            f"reviews it with your code. ctrl+n starts over.[/]"))

    def on_input_submitted(self, event):
        text = event.value.strip()
        if not text or self.waiting:
            return
        event.input.value = ""
        self.show("you", text)
        self.ask_next(text)

    def action_back(self):
        self.app.pop_screen()

    def action_help(self):
        self.app.push_screen(HelpModal(self))

    def action_restart(self):
        if self.waiting:
            return

        def done(yes):
            if yes:
                interview.restart(self.pdir)
                self.app.pop_screen()
                self.app.push_screen(InterviewScreen(self.pdir))
        self.app.push_screen(ConfirmModal("[b]Start the interview over?[/]\n\nThe current transcript is kept as "
                                          "interview.N.md; only the new one is reviewed."), done)

    def refresh_theme(self):
        self.query_one(KeyBar).refresh_keys()


class PracticeApp(App):
    TITLE = "CODING // PRACTICE"
    CSS = """
    Screen { background: $background; }
    Header { background: $panel; color: $secondary; text-style: bold; }
    #iv-title { height: auto; padding: 0 1; background: $panel; }
    #iv-log { height: 1fr; border: round $primary; background: $background; padding: 0 1; }
    #iv-input { margin: 0 0 1 0; }
    #banner { height: auto; padding: 1 2 0 2; background: $surface; }
    #home-body { height: 1fr; }
    #home-left { width: 2fr; }
    #problems { height: auto; max-height: 60%; background: $background; }
    #detail-wrap { height: 1fr; margin-top: 1; padding: 1 2; border-top: tall $panel; background: $background; }
    #dash-wrap { width: 1fr; min-width: 52; border-left: tall $primary; padding: 0 1; background: $surface; }
    DataTable > .datatable--header { background: $panel; color: $secondary; text-style: bold; }
    DataTable > .datatable--even-row { background: $surface; }
    DataTable > .datatable--cursor { background: $primary 60%; text-style: bold; }
    #status { padding: 0 1; height: auto; background: $panel; border-bottom: tall $primary;
              link-style: none; link-style-hover: bold reverse; }
    #panes { height: 1fr; }
    .split { width: 1fr; height: 1fr; }
    .split.-row { layout: horizontal; }
    .split.-col { layout: vertical; }
    TabbedContent.side { height: 1fr; width: 1fr; }
    TabbedContent.side Underline > .underline--bar { color: $text-muted 40%; background: $panel; }
    TabbedContent.side:focus-within Underline > .underline--bar { color: $accent; }
    TabbedContent.side Tab.-active { color: $text-muted; }
    TabbedContent.side:focus-within Tab.-active { color: $text; text-style: bold; }
    TabbedContent.side > ContentSwitcher { height: 1fr; }
    TabPane { height: 1fr; }
    Tabs { background: $surface; }
    TabPane VerticalScroll { padding: 0 1; }
    Markdown { background: $background; }
    #custom-box { height: 1fr; }
    #custom-help { padding: 0 1; width: 100%; height: auto; }
    #custom-input { height: 12; border: round $secondary; }
    #custom-input:focus { border: round $accent; }
    #custom-buttons { height: auto; }
    #custom-buttons Button { margin: 0 1 0 0; }
    #custom-log, #run-log { height: 1fr; border: round $primary; background: $background; }
    #snap-list { width: 36; border: round $secondary; }
    #snap-view { border: round $primary; }
    #snap-box.-narrow { layout: vertical; }
    #snap-box.-narrow #snap-list { width: 100%; height: auto; max-height: 9; }
    #history-table { height: auto; max-height: 30; }
    #timed-summary { height: auto; padding: 1 0; }
    #modal { width: 90; height: auto; max-height: 80%; padding: 1 2; background: $panel; border: thick $primary; }
    #modal-log { height: auto; max-height: 30; }
    #confirm-buttons { height: auto; margin-top: 1; }
    #confirm-buttons Button { margin: 0 2 0 0; }
    #coverage-summary { height: auto; padding: 0 0 1 0; }
    #qa-box { height: 1fr; }
    #qa-log { height: 1fr; border: round $primary; background: $background; }
    #qa-status { height: auto; padding: 0 1; }
    #repl-box { height: 1fr; }
    #repl-log { height: 1fr; border: round $primary; background: $background; }
    #repl-line { height: auto; }
    #repl-prompt { width: 5; padding: 1 0 0 1; color: $secondary; text-style: bold; }
    #repl-input { width: 1fr; }
    #perf-log { height: 1fr; border: round $primary; background: $background; }
    ModalScreen { align: center middle; background: $background 70%; }
    Button.-primary { background: $primary; color: $background; text-style: bold; }
    """

    def on_mount(self):
        theme = load_settings().get("theme", DEFAULT_THEME)
        self.theme = theme if theme in self.available_themes else DEFAULT_THEME
        apply_palette(self)
        self.push_screen(HomeScreen())
        if load_settings().get("pull_on_start", True):
            self.git_pull(startup=True)

    def watch_theme(self, theme):
        apply_palette(self)
        save_settings(theme=theme)
        for screen in self.screen_stack:
            if hasattr(screen, "refresh_theme"):
                screen.refresh_theme()

    def action_doctor(self):
        self.push_screen(DoctorModal())

    @work(thread=True, exclusive=True, group="git")
    def git_pull(self, startup=False):
        if not startup:
            self.call_from_thread(self.notify, "Pulling...")
        ok, out = autosync.with_lock(autosync.pull)
        if startup:
            self.call_from_thread(self.startup_pull_done, ok, out)
        else:
            self.call_from_thread(self.git_done, "git pull", 0 if ok else 1, out)

    def startup_pull_done(self, ok, out):
        if not ok:
            self.notify("Couldn't pull the latest problems (offline?). Press g on the home screen to retry.",
                        severity="warning", timeout=6)
        elif "Already up to date" not in out and "is up to date" not in out:
            self.notify("Pulled the latest from GitHub.", timeout=4)
        for screen in self.screen_stack:
            if isinstance(screen, HomeScreen):
                screen.action_refresh()

    @work(thread=True, exclusive=True, group="git")
    def git_push(self):
        self.call_from_thread(self.notify, "Committing and pushing...")
        ok, msg = autosync.with_lock(lambda: autosync.sync_once(["problems"]))
        autosync.log(ok, msg)
        self.call_from_thread(self.git_done, "git push", 0 if ok else 1, msg)

    def git_done(self, what, code, out):
        if code == 0:
            self.notify(f"{what}: done")
        else:
            self.push_screen(LogModal(f"{what} failed", [escape(x) for x in out.splitlines()]))
        if isinstance(self.screen, HomeScreen):
            self.screen.action_refresh()


if __name__ == "__main__":
    PracticeApp().run()
