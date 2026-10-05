# Conventions for generated problems

The scheduled run reads this file and follows it exactly. Edit it to change how problems are generated.

## What these problems are

Practical, systems-flavoured coding problems in the style of progressive interview rounds (Stripe, OpenAI, Anthropic, Databricks, Baseten): you build a small piece of a real system — a billing engine, a KV store, a log aggregator, a scheduler — and each **level** adds requirements to the same code. They are not LeetCode puzzles:

- The difficulty comes from modelling state correctly, handling edge cases in a precise spec, and choosing the right data structure or algorithm. Conventional DS&A is welcome and expected — heaps, trees, tries, graphs (BFS/DFS, shortest paths, topological sort), union-find, binary search, intervals, prefix sums, DP — but always **inside the system**: the graph is a service dependency map or a city road network, the heap is a job queue or an order book, the binary search is over a version history or a time-ordered log. It should feel like low-level-design coding, never like a bare algorithm exercise with a story pasted on. No obscure contest algorithms.
- `SKILLS` in `pick_next.py` is a starting toolbox, not a boundary. Any technique a real system would use is fair game: probabilistic structures, specialised trees, scheduling policies, consistency protocols, compression schemes, and so on. When the spec says `core_skill: "open"`, choose the technique yourself, ideally one not used recently, and tag it in `skills` (new tags are fine).
- The spec's `core_skill` is what the problem's harder levels should lean on. Earlier levels are usually parsing and bookkeeping; the level where the core skill becomes necessary should make the naive approach visibly too slow or too messy.
- Most problems take **raw text** (log lines, CSV rows, command strings, headers) that has to be parsed.
- The scenario must be concrete and plausible. Names, fields and units read like a real system.
- **Every problem is new.** IDEAS.md seeds and researched interview questions are inspiration for themes and mechanisms only. Never hand over a found question verbatim or a lightly reworded copy: invent a different scenario, combine mechanisms, change what the levels add, and write your own statement, numbers and examples. A reader who knows the source question should see a different problem.

## Scheduled run procedure

1. Sync: `git pull --rebase origin main`.
2. Spec: `python pick_next.py --explain`. Use its `theme`, `tier`, `core_skill` and `variant_of` exactly as printed. If the core skill truly can't fit the theme naturally, use the closest-fitting skill allowed at that tier and say so in the final reply.
3. Research (best effort, about 5 minutes; skip if web search is unavailable): run 2-4 web searches for practical, low-level-design, machine-coding or multi-level ("progressive") interview questions, OA write-ups or engineering blog posts related to the theme or core skill. Rotate sources: big tech, AI labs, fintech, infra and observability companies, trading firms, startups, interview prep sites, real system internals (Redis, Kafka, Postgres, Linux schedulers, CDN, payments). Prefer companies and topics not already cited in `IDEAS.md`. Append 3-6 new seeds to `IDEAS.md` in its format, skipping duplicates.
4. Design: pick or combine seeds that fit the spec (or invent a scenario), then make it your own as described above. Mark any seed you drew on with `(used: <id>)`.
5. Avoid repeats: read every `problems/*/meta.json` (title, summary, skills). The new problem must be a different scenario and a different mechanism from all of them. Avoid `avoid_skills` other than the core skill. For a variant, read the original's `level*.md` (never `_ref/`) and write a new scenario that exercises the same mechanism the user struggled with.
6. Create `problems/YYYY-MM-DD_<theme>-NN/` (date in America/Vancouver, NN = 01, 02, ... for that day). The folder name is the `id`.
7. Write the files described below.
8. `python tools/build_tests.py problems/<id>` then `python tools/validate.py problems/<id>`.
9. If validation fails, find the cause and fix it, deciding who is right from the statement; if the statement is ambiguous, fix the statement. Rebuild and revalidate. Up to 4 attempts. If it still fails, delete the folder, push nothing (except new IDEAS.md seeds), and end with a failure summary containing the validator output.
10. Commit `problems/<id>/` and `IDEAS.md` with message `Add problem <id>: <title>`, then `git pull --rebase origin main` and `git push origin main`.
11. Never modify `progress.json`, the tooling, or existing problems.
12. Final reply (it becomes the notification): title, theme, tier, core skill, number of levels, folder, one-sentence scenario, validation result. No hints about the solution.

## Tiers

| tier | levels | what it feels like | efficiency from | max scale |
|---|---|---|---|---|
| 1 | 3 | parse + bookkeeping with dicts/lists; each level is one clear new rule; clean input | last level | 5·10^4 records |
| 2 | 3-4 | one level needs a deliberate data-structure choice (heap, sorted list, deque); input has mild mess (whitespace, malformed lines to skip) | last 1-2 levels | 10^5 |
| 3 | 4 | state over time (TTL, windows, versions, rollback, out-of-order events) | last 2 levels | 2·10^5 ops |
| 4 | 4 | interacting features (transactions + TTL, proration + tiers + refunds), subtle spec edge cases | level 2-3 onward | 2·10^5 ops |
| 5 | 4-5 | persistence/replay + crash recovery, deterministic concurrency simulation, oracle with a query budget, or several interacting subsystems | level 2-3 onward | 2·10^5 ops |

Each level should take roughly 10-25 minutes. Level 1 should always be approachable.

## Efficiency

Time complexity matters, but on the higher levels of a problem, where the system would really be under load:

- Set `meta.efficiency_level` to the first level where an efficient approach is required (see the table). From that level on, the `large` tests must be big enough that the **natural naive approach** a reasonable candidate would write first (rescanning all history per query, linear search through sorted data, re-sorting on every insert, unit-by-unit loops, O(n) list membership) exceeds `time_limit_s`, while the intended approach runs in ≤ a quarter of it. The validator enforces this by running `_ref/brute.py` on those tests: it must time out on most of them, never return wrong answers.
- Below `efficiency_level`, keep large inputs moderate. Efficiency shouldn't be what the early levels test.
- The statement must give real constraints (max records, max ops, value ranges) so the user can reason about complexity. Each level that raises scale says so explicitly ("up to 200,000 operations").
- `null` only when the scenario has no meaningful scaling dimension. That should be rare; explain why in the final reply.

## Level design

- Every level extends the previous one; the final code handles all levels. **Backward compatible**: inputs from level k must produce the same output under the final spec. New behaviour comes from new commands, new record types, new optional fields or new methods — never from changing what an old input means.
- Each `levelN.md` describes only what that level adds (plus anything it clarifies), with 1-3 worked examples. `level1.md` also has the scenario, the full input format for level 1, and the signature. Later level files are not opened until the earlier level passes, so level 1 must not hint at what comes later.
- Spec precision is the point. Pin down: ordering and tie-breaks, rounding (money is integer cents; state the rounding rule), inclusive/exclusive boundaries, what happens to unknown IDs or malformed input (or guarantee it can't happen), output order, and duplicate handling. If the input can be unsorted, say so.
- Errors are return values (e.g. `"ERROR"`, `null`, `false`), never exceptions.

## Interface modes (`meta.mode`)

- `function`: one function `entry(*args)`. Test input is the args list. Use a single signature for all levels (later levels may just use parts of the input earlier levels leave empty).
- `class`: a class `entry`; test input is a list of operations `[["method", arg1, ...], ...]`, optionally starting with `["__init__", ...]`. The output is the list of every op's return value (`None` for void). `solution.py` contains only the level-1 methods; each `levelN.md` gives the signatures of the methods it adds. Use this for stores, caches, schedulers, limiters.
- `custom`: `harness.py` in the problem folder defines `run(solution_module, test_input) -> output`. Use for oracle/black-box problems (the harness builds the oracle from hidden data, counts calls, and returns e.g. `{"answer": ..., "within_budget": true}`) or for invariant checks. It must be deterministic. Don't use real threads or wall-clock time in any mode: model time and interleavings as explicit inputs.

Arguments and outputs are JSON types only. Dict keys are strings.

## Files

```
level1.md ... levelN.md   scenario + level specs, examples
solution.py               stub: imports, signature(s) with type hints and docstrings, bodies `pass`
meta.json
tests/levelN.json         written by build_tests.py
_ref/reference.py         clean intended solution covering all levels
_ref/brute.py             independent naive implementation of the same spec (simulate the most literal way)
_ref/gen_tests.py         generators
harness.py                only for mode=custom
```

`meta.json`:

```json
{
  "id": "2026-10-05_billing-ledger-01",
  "title": "Monthly Invoice Engine",
  "theme": "billing-ledger",
  "tier": 2,
  "levels": 4,
  "mode": "function",
  "entry": "compute_bills",
  "efficiency_level": 3,
  "time_limit_s": 3,
  "compare": "exact",
  "summary": "One line describing the scenario, not the solution.",
  "skills": ["parsing", "hashing", "intervals"],
  "created": "2026-10-05",
  "variant_of": null
}
```

`theme` must be a key of `THEMES` in `pick_next.py`. `skills` are 2-4 short tags for the core mechanisms used.

`_ref/brute.py` is written from the statement, not from the reference: replay day by day, rescan all history, recompute everything per query. It may not import the reference. It only has to be fast on `small` inputs. It doubles as the "natural naive approach" for the efficiency check, so make it the straightforward version a candidate would plausibly write first, not something artificially slow.

`_ref/gen_tests.py` defines, each taking the level number:

- `valid(inp, level) -> bool`: checks every guarantee the statement makes for that level. Every generated input is asserted against it.
- `visible(level)`: exactly the examples shown in `levelN.md`.
- `edge(level)`: up to 6 edge cases for features introduced at that level.
- `small(rng, level)`: tiny, high-variety inputs with lots of collisions and boundary values (brute must run in milliseconds). Should exercise every feature up to `level`, especially that level's.
- `medium(rng, level)`: hundreds to a few thousand records.
- `large(rng, level)`: for levels ≥ `efficiency_level`, at the scale where the naive approach clearly times out, including worst-case shapes for it. Below that, moderate. Keep each level's test file under ~4MB.

`rng` is a `random.Random`. Inputs for level k use only features introduced at levels ≤ k.

`time_limit_s`: the reference must run each test in ≤ a quarter of it in CPython. Usually 2-4.
