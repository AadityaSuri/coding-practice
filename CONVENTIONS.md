# Conventions for generated problems

The scheduled run reads this file and follows it exactly. Edit it to change how problems are generated.

## What these problems are

Practical, systems-flavoured coding problems in the style of progressive interview rounds: you build a small piece of a real system — a billing engine, a KV store, a buffer pool, a batching scheduler — and each **level** adds requirements to the same code. They are not LeetCode puzzles:

- The difficulty comes from modelling state correctly, handling edge cases in a precise spec, and choosing the right data structure or algorithm. Conventional DS&A is welcome and expected — heaps, trees, tries, graphs (BFS/DFS, shortest paths, topological sort), union-find, binary search, intervals, prefix sums, DP — but always **inside the system**: the graph is a service dependency map or a city road network, the heap is a job queue or an order book, the binary search is over a version history or a time-ordered log. It should feel like low-level-design coding, never like a bare algorithm exercise with a story pasted on. No obscure contest algorithms.
- `SKILLS` in `pick_next.py` is a starting toolbox, not a boundary. Any technique a real system would use is fair game: probabilistic structures, specialised trees, scheduling policies, consistency protocols, compression schemes, and so on. When the spec says `core_skill: "open"`, choose the technique yourself, ideally one not used recently, and tag it in `skills` (new tags are fine).
- The spec's `core_skill` is what the problem's harder levels should lean on. Earlier levels are usually parsing and bookkeeping; the level where the core skill becomes necessary should make the naive approach visibly too slow or too messy.
- Most problems take **raw text** (log lines, CSV rows, command strings, headers) that has to be parsed.
- The scenario must be concrete and plausible. Names, fields and units read like a real system.
- **Every problem is new.** IDEAS.md seeds and researched interview questions are inspiration for themes and mechanisms only. Never hand over a found question verbatim or a lightly reworded copy: invent a different scenario, combine mechanisms, change what the levels add, and write your own statement, numbers and examples. A reader who knows the source question should see a different problem.

## Single-file scope

Everything the user writes lives in **one file**, `solution.py`. Problems must be self-contained: no packages, no multi-module designs, no "write a whole codebase". A complete solution covering all levels should fit in roughly 80-300 non-blank lines; the validator fails anything over 450 lines in `_ref/reference.py` or in a starting `solution.py`. If a theme (DB or OS internals, an interpreter, a broker) would naturally be big, carve out one mechanism and simulate the rest in the input, e.g. pages arrive as a list of accesses rather than a real disk.

## Math notation

Every markdown file is read in a terminal (the TUI), which can't render LaTeX: `$...$`, `$$...$$` and commands like `\frac`, `\sum` or `\log` would show up as raw source. Write all math as plain text with Unicode symbols:

- comparisons and operators: `≤ ≥ ≠ ≈ × · ÷ ± −`, exponents `x²`, `n³`, `2ⁿ` (or `x^2` when a superscript isn't available), subscripts as `x_i` or words
- complexity: `O(n log n)`, `O(k + log n)`, `O(1)` amortized
- sums, rounding, sets: `Σ`, `⌈x⌉ ⌊x⌋`, `∈ ∉ ∪ ∩ ∅`, `∞`
- fractions inline (`price × days / 30`); for anything longer, a short ```text block laid out over several lines, or a worked example with numbers

The validator rejects LaTeX in the markdown (fenced and inline code are exempt).

## Theory files

If solving the problem requires a concept that a strong generalist engineer wouldn't reliably know (MVCC visibility rules, clock-sweep page replacement, paged attention block tables, operational transforms, three-way merge semantics, vector clocks, token buckets with refill math, ...), write `THEORY.md` and set `meta.theory: true`:

- Teach the concept, not the solution: what problem it solves in real systems, the core rules and invariants, a small worked example on different data from the problem, the common pitfalls, and the vocabulary used in the level files. About a 10-15 minute read.
- Everything needed to solve the problem must be in `THEORY.md` plus the level files. Never require outside reading.
- **Visuals.** Include at least two diagrams, placed next to the text they explain. `THEORY.md` is read in a terminal (the TUI's Theory tab), so diagrams are drawn in text, never images, Mermaid or HTML:
  - Put each diagram in a fenced ` ```text ` block, so it renders in monospace with alignment intact. Keep it within 90 columns.
  - Use Unicode box-drawing characters (`┌─┐│└┘├┤┬┴┼`, arrows `→ ← ↑ ↓`, `▲ ▼`, blocks `█ ░`) and plain ASCII. No emoji or other double-width characters, which break alignment.
  - Follow each diagram with a one-line caption in italics that says what to notice.
  - Good subjects: memory/data layouts (blocks, pages, buffers with pointers into them), structure diagrams (trees, graphs, linked lists, indexes), state machines (states as boxes, transitions as labelled arrows), timelines (events on a time axis, windows, intervals), and before → after snapshots of a data structure.
  - In the worked example, show the state visually after each meaningful step (a small diagram or a table of the data structure), so the reader can trace it without holding everything in their head.
  - Markdown tables are fine for state that is naturally tabular (ref counts per block, versions per key).

  - Check alignment before committing: in every diagram, box edges and arrows that should line up must sit in the same column on every line. Re-read each diagram line by line and count columns where it matters; a broken corner makes a diagram harder to read than none.

  Example of the expected style:

  ```text
   seq A  table [0, 1] ──┐       physical blocks
   seq B  table [0, 1] ──┤      ┌──────┬──────┬──────┬──────┐
                         └────► │  b0  │  b1  │  b2  │  b3  │
                                │ ref 2│ ref 2│ free │ free │
                                └──────┴──────┴──────┴──────┘
  ```
  *B was forked from A: both tables point at the same physical blocks, so b0 and b1 have ref count 2.*
- Don't write `THEORY.md` for things a working engineer knows (hash maps, heaps, BFS, LRU, binary search, sliding windows).

## Formats (`meta.format`, from the spec)

- **build** (default): `solution.py` is a stub; the user writes everything.
- **bug-squash**: `solution.py` is a complete, plausible implementation of the whole spec containing 3-6 planted bugs. It must look like reasonable working code: passes level 1's visible examples, no comments pointing at the bugs. Bugs are realistic: off-by-one at a boundary, wrong tie-break, inclusive/exclusive mix-up, stale state not cleared, aliasing/mutation, wrong rounding, missed edge case, and at most one complexity bug that only shows at scale. `level1.md` contains the full spec of how the system should behave (all features); `level2.md`..`levelN.md` are short notes saying which area that level's tests concentrate on (no examples needed). Levels group tests so each level exposes at least one bug, roughly from obvious to subtle. List every planted bug, with location and the test kind that catches it, in `_ref/bugs.md`. `prefilled_levels` is 0.
- **extend**: `solution.py` is existing code of about 150-350 lines that already implements levels 1..k (`prefilled_levels: k`, usually 2), written the way a real team's code looks: working, a bit messy, one or two awkward abstractions, inconsistent naming, a helper that almost does what you need. The user's job is levels k+1..N without breaking anything. Level files for 1..k document the existing behaviour (they're the "docs" of the codebase); later level files describe the new features. The validator checks the starting code passes levels 1..k and fails level k+1.
- **callback**: extends one of the user's earlier problems (`callback_of` from the spec), starting from **their own** committed `solution.py` for it. Copy their file unchanged as the new `solution.py` (and `_ref/starter.py`). Level 1 is "everything the original problem required" (generators may import the original's `_ref/gen_tests.py`; the new reference must stay backward compatible); levels 2..N add a meaningful extension in the same system (replication, persistence, a new query type, multi-tenancy, scale). `prefilled_levels: 1`. If their solution fails the new level 1 tests (so it can't serve as a base), fall back to a build-format problem in the same theme and say why in the final reply. Read their code and the original's `REVIEW.md` when designing, so the extension exercises their design decisions.
- Variants are always build format.

## Scheduled run procedure

1. Sync: `git pull --rebase origin main`.
2. **Reviews** (before generating): for every problem with `levels_passed == levels_total` in `progress.json`, whose `solution.py` differs from `_ref/starter.py`, and which has no `REVIEW.md` yet, write `REVIEW.md` in its folder (at most 2 per run, oldest first). See "Code review" below. Commit them with message `Review <id>`. (A redo moves the old `REVIEW.md` into `attempts/attemptN/`, so a finished redo gets a fresh review.)
3. Spec: `python pick_next.py --explain`.
   - If it prints `"action": "nudge"`, an earlier problem is still unsolved, and **no new problem is generated** this run. Skip steps 4-11: push any reviews from step 2 and nothing else. The final reply is a nudge (see "Nudges" below).
   - Otherwise (`"action": "generate"`), use its `theme`, `tier`, `format`, `core_skill`, `variant_of` and `callback_of` exactly as printed. If the core skill truly can't fit the theme naturally, use the closest-fitting skill allowed at that tier and say so in the final reply.
   - **`request`** (a topic the user asked for with `pick_next.py --request` or `n` in the TUI): build the problem around it. It overrides `theme` (use the closest key of `THEMES`) and, if it names a technique, `core_skill`; keep `tier` and `format` from the spec. After the problem validates, set that request's `status` to `"used"` and `used_by` to the new id in `requests.json`, and commit it with the problem.
   - **`clarify: true`**: leave 2-3 details deliberately unspecified and record their answers (see "Clarifying questions").
   - **`recent_feedback`** (the user's latest ratings: difficulty 1-5, fun 1-5, comment): adapt the style to the comments, e.g. less parsing, more state-over-time, shorter statements, a theme they loved. Don't change the tier yourself; the picker already uses the difficulty ratings.
4. Research (best effort, about 5 minutes; skip if web search is unavailable): run 2-4 web searches for practical, low-level-design, machine-coding or multi-level ("progressive") interview questions, OA write-ups or engineering blog posts related to the theme or core skill. Rotate sources: big tech, AI labs, fintech, infra and observability companies, trading firms, startups, interview prep sites, real system internals (Redis, Kafka, Postgres, Linux, vLLM, git, Lucene). Prefer companies and topics not already cited in `IDEAS.md`. Append 3-6 new seeds to `IDEAS.md` in its format, skipping duplicates.
5. Design: pick or combine seeds that fit the spec (or invent a scenario), then make it your own as described above. Mark any seed you drew on with `(used: <id>)`. Decide whether it needs `THEORY.md`.
6. Avoid repeats: read every `problems/*/meta.json` (title, summary, skills). The new problem must be a different scenario and a different mechanism from all of them. Avoid `avoid_skills` other than the core skill. For a variant, read the original's `level*.md` (never `_ref/`) and write a new scenario that exercises the same mechanism the user struggled with.
7. Create `problems/YYYY-MM-DD_<theme>-NN/` (date in America/Vancouver, NN = 01, 02, ... for that day). The folder name is the `id`.
8. Write the files described below.
9. `python tools/build_tests.py problems/<id>` then `python tools/validate.py problems/<id>`.
10. If validation fails, find the cause and fix it, deciding who is right from the statement; if the statement is ambiguous, fix the statement. Rebuild and revalidate. Up to 4 attempts. If it still fails, delete the folder, push nothing but reviews and IDEAS.md seeds, and end with a failure summary containing the validator output.
11. Commit `problems/<id>/`, `IDEAS.md` and (if a request was used) `requests.json` with message `Add problem <id>: <title>`, then `git pull --rebase origin main` and `git push origin main`.
12. Never modify `progress.json`, the tooling (`runner.py`, `pick_next.py`, `practice.py`, `autosync.py`, `qa.py`, `repair.py`, `doctor.py`, `interview.py`, `repl.py`, `panes.py`, `tools/`), or existing problems. The only exceptions: adding `REVIEW.md` files in step 2, and marking a used request in `requests.json`.
13. Final reply for a generated problem (it becomes the notification): title, theme, tier, format, core skill, number of levels, folder, one-sentence scenario, whether there's a THEORY.md, whether it answers one of their requests, validation result, and which problems got a REVIEW.md. End with how to start: `git pull`, then `python practice.py` (the TUI also pulls on launch). No hints about the solution.

## Nudges

When the spec says `"action": "nudge"`, the final reply (it becomes the push/email notification) is a short, direct reminder, not a problem announcement:

- First line: the problem's title and where they are (`status`: not started, or which level), plus how long it has been waiting (`days_waiting`). If `missed_slots` > 0, say that many new problems have been held back.
- One sentence on why it's worth finishing, specific to that problem: what the next level adds or what skill it builds. No spoilers or hints about the solution.
- If a REVIEW.md was written this run, mention it.
- The command to resume: `python practice.py` (or `python runner.py <folder>`), and that if the problem itself seems broken they can report it with `b` in the TUI (Claude repairs it) or mark it bad with `runner.py <folder> --bad "reason"` to unblock. Voluntary redos never block new problems; don't nudge about them.
- Plain tone. No guilt-tripping, no exclamation marks, no "Don't forget!". Vary the wording between runs.

## Clarifying questions (`meta.clarify`)

When the spec says `clarify: true`, write the problem the way real Stripe/OpenAI rounds are given: 2-3 details that a careful engineer would ask about are deliberately left out of the level files, and the user asks the interviewer about them from the TUI (`i`), which answers through Claude Sonnet 5.5 from your authoritative answers. Asking is free.

- Choose details a good candidate *should* ask about: tie-breaks, boundary inclusivity, ordering guarantees, what to do with duplicates or unknown ids, rounding, empty inputs. Never hide the core of the problem, and never something no one would think to ask.
- The tests must depend on each hidden detail (otherwise there's nothing to learn), and each must have exactly one correct answer.
- Put them in `_ref/clarifications.json`: `{"points": [{"id": "c1", "level": 2, "topic": "same-day changes", "answer": "Changes on the same day apply in input order; tests never ..."}]}`. `level` is where the detail first matters; the interviewer only reveals points for levels the user has unlocked. Write each `answer` as the precise rule the reference implements.
- In each level file that has a hidden point, say plainly that some details are intentionally unspecified and that they should ask the interviewer (press `i`), without hinting at which ones. The validator checks this.
- Examples must not give the hidden answers away, and `gen_tests.valid()` must accept inputs whichever way the user guessed (it checks the format, not the hidden rules).
- `meta.clarify` is `true`; leave it out (or `false`) otherwise.

## Code review (`REVIEW.md`)

Review the user's passing `solution.py` the way a strong interviewer at Stripe or OpenAI grades code quality after the tests pass. You may read `_ref/` to compare approaches; never paste the reference. Be specific, cite line numbers, and keep it to what matters, about one screen:

- **Verdict**: one or two sentences, like an interviewer's write-up.
- **Complexity**: per level, their time complexity vs what the constraints needed; anything that passed only because the tests weren't adversarial.
- **Correctness risks**: edge cases the tests didn't force but a real system would hit.
- **Structure and readability**: decomposition, naming, data modelling, duplicated logic, how well the design absorbed later levels (did level N force a rewrite?). If `snapshots/level<N>.py` exist, compare them: point out where an early decision made a later level painful, or where the design absorbed a new level cleanly. Later versions of a level (`snapshots/level<N>-<k>.py`, saved whenever an all-passing run had changed code; short titles in `snapshots/index.json`) show how they reworked a passing solution, such as a second approach after finishing: compare them and say which is better and why. If `notes.md` exists, compare the planned approach with what they built. `progress.json` has their run history (`runs`) and timed sessions (`timed_sessions`); mention them only when telling (e.g. many failed runs on one level).
- **Python**: idioms that would make the code shorter or clearer (collections, bisect, heapq, dataclasses, generators).
- **Problem issues**: if `REPAIRS.md` exists, don't hold time lost to a fixed defect against them.
- **Help used**: if `qa.md` exists (their Q&A chat with Claude about the problem; older problems may have `hints.md` instead), note what they asked about, what the nudges unblocked, and what that says about the gap to close. If this is a redo (`attempts/attempt<N>/` exists, `progress.json` has `previous_attempts`), compare with the earlier attempt: time taken, test runs, and how the design changed.
- **Design follow-ups**: if `interview.md` exists (the live follow-up interview, ending with `<!-- interview complete -->` when finished), grade it like an interviewer's debrief: for each question, what was strong, what was missing or wrong, and what they should be able to say next time. Note whether probes were needed to get there. If only the older `answers.md` exists, review that instead. If neither, list the follow-up questions as still open and remind them to press `a` in the TUI.
- **Clarifying questions**: if the problem has `meta.clarify`, read `clarifications.md` (their questions and the answers) against `_ref/clarifications.json`: which hidden points they asked about before coding, which they discovered only through failing tests or never asked, and whether their questions were well-targeted.
- **One thing to practise next.**

Header line: `Reviewed <date> against solution.py at commit <short sha>`.

## Tiers

| tier | levels | what it feels like | efficiency from | max scale |
|---|---|---|---|---|
| 1 | 3 | parse + bookkeeping with dicts/lists; each level is one clear new rule; clean input | last level | 5·10^4 records |
| 2 | 3-4 | one level needs a deliberate data-structure choice (heap, sorted list, deque); input has mild mess (whitespace, malformed lines to skip) | last 1-2 levels | 10^5 |
| 3 | 4 | state over time (TTL, windows, versions, rollback, out-of-order events) | last 2 levels | 2·10^5 ops |
| 4 | 4 | interacting features (transactions + TTL, proration + tiers + refunds), subtle spec edge cases | level 2-3 onward | 2·10^5 ops |
| 5 | 4-5 | persistence/replay + crash recovery, deterministic concurrency simulation, oracle with a query budget, or several interacting subsystems | level 2-3 onward | 2·10^5 ops |

Each level should take roughly 10-25 minutes. Level 1 should always be approachable. Extend and callback problems count only the new levels toward this budget.

## Efficiency

Time complexity matters, but on the higher levels of a problem, where the system would really be under load:

- Set `meta.efficiency_level` to the first level where an efficient approach is required (see the table). From that level on, the `large` tests must be big enough that the **natural naive approach** a reasonable candidate would write first (rescanning all history per query, linear search through sorted data, re-sorting on every insert, unit-by-unit loops, O(n) list membership) exceeds `time_limit_s`, while the intended approach runs in ≤ a quarter of it. The validator enforces this by running `_ref/brute.py` on those tests: it must time out on most of them, never return wrong answers.
- Below `efficiency_level`, keep large inputs moderate. Efficiency shouldn't be what the early levels test.
- The statement must give real constraints (max records, max ops, value ranges) so the user can reason about complexity. Each level that raises scale says so explicitly ("up to 200,000 operations").
- `null` only when the scenario has no meaningful scaling dimension. That should be rare; explain why in the final reply.
- **Profiling support.** The user can profile their solution against the reference on growing inputs (`z` in the TUI, `runner.py --profile`). For that, `gen_tests.scaled(rng, level, n)` must build an input whose size grows with `n`, and `meta.profile_max_n` is the largest `n` used (the reference should take roughly 20-500 ms there; the validator rejects more than 5 s). Define `n` as the quantity the constraints are stated in (records, operations, nodes...), so the reported slope means what the statement means.
- `meta.complexity` maps every level to the intended time complexity in the statement's terms, e.g. `"O(n log n) for n operations"`. It is shown to the user next to their profile, so make it precise and don't give away more than a complexity class.
- **Memory (optional).** Set `meta.memory_limit_mb` only when memory is part of the problem (bounded caches, streaming with limited state). The runner measures peak RSS growth per test, which is approximate, so leave at least 3x headroom over the reference and state the limit in the level that introduces it.

## Level design

- Every level extends the previous one; the final code handles all levels. **Backward compatible**: inputs from level k must produce the same output under the final spec. New behaviour comes from new commands, new record types, new optional fields or new methods — never from changing what an old input means.
- Each `levelN.md` describes only what that level adds (plus anything it clarifies), with 1-3 worked examples. `level1.md` also has the scenario, the full input format for level 1, and the signature. Later level files are not opened until the earlier level passes, so level 1 must not hint at what comes later.
- Spec precision is the point. Pin down: ordering and tie-breaks, rounding (money is integer cents; state the rounding rule), inclusive/exclusive boundaries, what happens to unknown IDs or malformed input (or guarantee it can't happen), output order, and duplicate handling. If the input can be unsorted, say so.
- Errors are return values (e.g. `"ERROR"`, `null`, `false`), never exceptions.
- Examples double as starting points for the user's custom inputs (the TUI's `n` key loads them), so keep them small and readable, and use only JSON-representable values.

## Design follow-ups (`followups.md`)

Every problem has `followups.md` with 2-4 numbered, ungraded discussion questions an interviewer would ask after the code works: scaling out ("across 10 machines"), concurrency, failure and recovery, persistence, observability, API evolution, or trade-offs between two designs. Specific to this system, not generic, and each answerable in a few spoken sentences. The user discusses them in a live interview with Claude Sonnet 5.5 once the problem is solved (TUI `a`, `interview.py`), which asks them in order and probes weak answers; the transcript (`interview.md`) is reviewed. The file starts with: "Discussed in a short live interview once you've solved the problem (press `a` in the TUI)." followed by the numbered questions (`1. ...`), one per line.

## Interface modes (`meta.mode`)

- `function`: one function `entry(*args)`. Test input is the args list. Use a single signature for all levels (later levels may just use parts of the input earlier levels leave empty).
- `class`: a class `entry`; test input is a list of operations `[["method", arg1, ...], ...]`, optionally starting with `["__init__", ...]`. The output is the list of every op's return value (`None` for void). In build format `solution.py` contains only the level-1 methods; each `levelN.md` gives the signatures of the methods it adds. Use this for stores, caches, schedulers, limiters.
- `custom`: `harness.py` in the problem folder defines `run(solution_module, test_input) -> output`. The user's custom inputs are passed to it the same way, so its input format must be something a person can type as JSON. Use for oracle/black-box problems (the harness builds the oracle from hidden data, counts calls, and returns e.g. `{"answer": ..., "within_budget": true}`) or for invariant checks. It must be deterministic. Don't use real threads or wall-clock time in any mode: model time and interleavings as explicit inputs.

Arguments and outputs are JSON types only. Dict keys are strings.

## Files

```
level1.md ... levelN.md   scenario + level specs, examples
THEORY.md                 only when meta.theory is true
followups.md              2-4 design discussion questions
solution.py               starting code (stub / buggy code / existing code / user's earlier solution)
meta.json
tests/levelN.json         written by build_tests.py
_ref/reference.py         clean intended solution covering all levels
_ref/brute.py             independent naive implementation of the same spec
_ref/gen_tests.py         generators
_ref/starter.py           exact copy of the starting solution.py (used to detect edits)
_ref/bugs.md              bug-squash only: the planted bugs
_ref/clarifications.json  only when meta.clarify: the deliberately unspecified details and their answers
harness.py                only for mode=custom
```

Created later by the user's tools (never by the generator): `answers.md` (follow-up answers), `notes.md` (planning notes), `qa.md` (their Q&A chat about the problem; `hints.md` on older problems), `snapshots/level<N>.py` (their solution when each level first passed), `attempts/attempt<N>/` (archived work from a redo), `interview.md` (the live follow-up interview transcript), `clarifications.md` (clarifying questions and the interviewer's answers), `REPAIRS.md` (issues the user reported and how `repair.py` resolved them). Local only, gitignored: `.custom_input.json`, `.timer.json`. Added by the scheduled run later: `REVIEW.md`.

Repository-level files the scheduled run reads: `progress.json` (never edit), `requests.json` (topic requests; mark used ones), `IDEAS.md` (append seeds).

`meta.json`:

```json
{
  "id": "2026-10-05_billing-ledger-01",
  "title": "Monthly Invoice Engine",
  "theme": "billing-ledger",
  "tier": 2,
  "levels": 4,
  "format": "build",
  "prefilled_levels": 0,
  "theory": false,
  "mode": "function",
  "entry": "compute_bills",
  "efficiency_level": 3,
  "time_limit_s": 3,
  "profile_max_n": 40000,
  "complexity": {
    "1": "O(n) in the number of records",
    "2": "O(n + c log c) for c changes",
    "3": "O(n + t log t) for t tiers",
    "4": "same as level 3, with O(1) duplicate checks"
  },
  "compare": "exact",
  "summary": "One line describing the scenario, not the solution.",
  "skills": ["parsing", "hash-maps", "sorting"],
  "created": "2026-10-05",
  "variant_of": null
}
```

Add `"clarify": true` when the spec asks for it, `"callback_of": "<id>"` for callbacks and `"memory_limit_mb": <int>` only when memory is part of the problem. `theme` must be a key of `THEMES` in `pick_next.py`. `skills` are 2-4 short kebab-case tags for the core mechanisms used, preferably from `SKILLS`.

`_ref/brute.py` is written from the statement, not from the reference: replay day by day, rescan all history, recompute everything per query. It may not import the reference. It only has to be fast on `small` inputs. It doubles as the "natural naive approach" for the efficiency check, so make it the straightforward version a candidate would plausibly write first, not something artificially slow.

`_ref/gen_tests.py` defines, each taking the level number:

- `valid(inp, level) -> bool`: checks every guarantee the statement makes for that level. Every generated input is asserted against it. It also gates the TUI's custom-input expected output, so it receives arbitrary user-typed JSON: it must return `False` (never raise) for anything malformed — wrong types, wrong arity, missing fields. Check the shape first (`isinstance`, lengths) before looking inside.
- `visible(level)`: exactly the examples shown in `levelN.md` (bug-squash: level 1 examples; later levels may return 1-2 representative cases).
- `edge(level)`: up to 6 edge cases for features introduced at that level.
- `small(rng, level)`: tiny, high-variety inputs with lots of collisions and boundary values (brute must run in milliseconds). Should exercise every feature up to `level`, especially that level's.
- `medium(rng, level)`: hundreds to a few thousand records.
- `large(rng, level)`: for levels ≥ `efficiency_level`, at the scale where the naive approach clearly times out, including worst-case shapes for it. Below that, moderate. Keep each level's test file under ~4MB.
- `scaled(rng, level, n)`: an input of size about `n` (see "Profiling support"), using every feature up to `level`, shaped like a typical large case. Must satisfy `valid`.

`rng` is a `random.Random`. Inputs for level k use only features introduced at levels ≤ k.

`time_limit_s`: the reference must run each test in ≤ a quarter of it in CPython. Usually 2-4.
