# Conventions for generated problems

The scheduled run reads this file and follows it. Edit it to change how problems are generated.

## Scheduled run procedure

1. Sync: `git pull --rebase origin main`.
2. Get the spec: `python pick_next.py --explain`. Use its topic, difficulty and `variant_of` exactly as printed. Do not substitute your own.
3. Avoid repeats: list every `problems/*/meta.json` title and summary. The new problem must be a different idea from all of them. For a variant, read the original's `problem.md` (never its `_ref/`) and write a new problem on the same underlying idea with a different surface and parameters, not a rewording.
4. Create `problems/YYYY-MM-DD_<topic>-NN/` (date in America/Vancouver; NN is 01 for the first of the day, 02 for the next, ...). The folder name is the problem `id`.
5. Write the files described below.
6. `python tools/build_tests.py problems/<id>` then `python tools/validate.py problems/<id>`.
7. If validation fails, fix the cause and rerun both commands. Decide who is right using the statement; if the statement is ambiguous, fix the statement. Up to 4 attempts in total. If it still fails, delete the folder, push nothing, and end with a failure summary containing the validator output.
8. Commit only `problems/<id>/` with message `Add problem <id>: <title>`, then `git pull --rebase origin main` and `git push origin main`. If the push fails, say so at the top of the summary.
9. Do not touch `progress.json` (your runner writes it) and do not edit existing problems.
10. Final reply (it becomes the notification): title, topic, difficulty/5, folder name, whether it is a variant, validation result. No hints, no solution.

## What a good problem looks like

- Original. Do not copy statements from LeetCode, HackerRank, Codeforces or similar. The underlying idea may be classic; the scenario, wording and parameters must be your own.
- Python 3, standard library only. One function, named in `meta.function`, with type hints in the stub and statement.
- Arguments and return value are JSON types only: int, float, str, bool, null, list, dict with string keys. Trees are level-order lists with `null`; graphs are edge lists or adjacency lists; linked lists are plain arrays. No custom classes. No mutation of arguments as the output.
- Exactly one correct output per input. State tie-breaks (e.g. "return the lexicographically smallest"). If the answer is a collection whose order doesn't matter, set `compare` to `unordered`. Use `float` only when unavoidable.
- Don't name the technique or hint the algorithm in the statement.
- Difficulty guide: 1 = one simple idea, obvious approach; 2 = easy to easy-medium; 3 = typical medium, needs one key insight; 4 = medium-hard, combines ideas or has tricky edge cases; 5 = hard.
- Constraints must separate good from slow solutions. Pick the large-test size so the intended solution runs in at most a quarter of `time_limit_s` in CPython while the naive approach clearly exceeds it. Usual range: n between 1e4 and 2e5, `time_limit_s` between 1 and 5 (default 2).

## Files in a problem folder

```
problem.md          title, statement, signature, constraints, 2-3 examples (with explanations)
solution.py         stub: imports, the function with type hints and a docstring, body `pass`
meta.json
tests/visible.json  written by build_tests.py (the examples)
tests/hidden.json   written by build_tests.py
_ref/reference.py   intended efficient solution (same function name)
_ref/brute.py       obviously-correct slow solution, written independently (same function name)
_ref/gen_tests.py   input generators
```

`meta.json`:

```json
{
  "id": "2026-10-05_sliding-window-01",
  "title": "Longest Calm Stretch",
  "topic": "sliding-window",
  "difficulty": 3,
  "function": "longest_calm_stretch",
  "time_limit_s": 2,
  "compare": "exact",
  "summary": "One line describing the idea, not the solution.",
  "created": "2026-10-05",
  "variant_of": null
}
```

`topic` must be one of `TOPICS` in `pick_next.py`. `tests` counts are added by `build_tests.py`.

`problem.md` must contain at least two sections starting with "Example". Keep the statement tight: what to compute, input format, output format, constraints, examples.

`_ref/brute.py` is written from the definition in the statement (enumerate, simulate, try everything). Do not derive it from the reference and do not import from it. It only has to handle `small` inputs quickly.

`_ref/gen_tests.py` defines:

- `valid(args) -> bool`: encodes every constraint in the statement. Every generated input is asserted against it.
- `visible() -> list of args lists`: exactly the examples in `problem.md`.
- `edge() -> list of args lists`: minimum sizes, maximum values, degenerate structures, duplicates, negatives where allowed (at most 15).
- `small(rng) -> args list`: sized so brute finishes in milliseconds; high variety, plenty of collisions and boundary values.
- `medium(rng) -> args list`: roughly 100 to 2000 elements.
- `large(rng) -> args list`: at the maximum constraints; vary the shape across calls (random, sorted, reverse sorted, all equal, worst case for the naive approach). Keep the six large cases under about 6MB total in JSON.

`rng` is a `random.Random`. An "args list" is the list of positional arguments, e.g. `[[1, 2, 3], 5]`.
