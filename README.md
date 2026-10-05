# coding-practice

Systems-flavoured, multi-level coding problems (billing engines, KV stores, buffer pools, batching schedulers, log processors...) generated on a schedule: Mon/Wed/Sat, around 1pm Pacific. Each problem has 3-5 levels that extend the same single-file solution, like a progressive interview round. Theme, format and difficulty come from your history in `progress.json`; every problem is written from scratch.

## Solving a problem

```
git pull
# if the folder has THEORY.md, read it first
# read problems/<id>/level1.md, edit problems/<id>/solution.py
python runner.py problems/<id> --visible     # quick check on examples, not logged
python runner.py problems/<id>               # full tests for your current level, logged
# when it says "Level 2 unlocked", open level2.md and keep going
# when complete: answer followups.md in answers.md
git add problems/<id> progress.json && git commit -m "solve <id>" && git push
```

The runner tests your current level plus every earlier level (later changes can break earlier behaviour), prints per-level pass counts, and shows the first failing case. Push both `progress.json` and your `solution.py`: progress drives what comes next, and your code is what gets reviewed and reused in callbacks.

- `--level N` runs levels 1..N regardless of progress.
- `--bad "reason"` marks a broken problem; it is excluded from your stats.
- Don't open `tests/` or `_ref/` until you're done.

## Formats

- **build** (most problems): start from a stub.
- **bug-squash** (occasionally): `solution.py` is a working-looking implementation with planted bugs; the failing tests are your clues. `level1.md` is the full spec.
- **extend** (occasionally): `solution.py` is existing, slightly messy code that already passes the first levels; add the new features without breaking it.
- **callback** (every few weeks): extends one of your own solved problems, starting from your committed solution.

Every problem ends with `followups.md`: ungraded design questions (scaling, failure, concurrency). Write answers in `answers.md`.

## Reviews

After you push a fully passing solution, the next scheduled run writes `REVIEW.md` in that problem's folder: verdict, complexity per level, correctness risks, structure and naming, Python idioms, feedback on your follow-up answers, and one thing to practise next.

## Difficulty and selection

Difficulty is a global tier from 1 to 5, starting at 1. After a randomized gap of 3-5 problems, it steps up if you passed at least 60% of levels over that stretch; two weak problems in a row step it down. For the first two months it is capped: at most tier 2 (easy-medium) until Nov 5, at most tier 3 (medium) until Dec 5. About 1 in 10 problems is a stretch one tier up (within the cap), and problems you struggled with come back as variants after a week. Efficiency matters on the upper levels of each problem: the large tests there are sized so a naive approach times out. `python pick_next.py --explain` shows the current state; the policy is documented at the top of `pick_next.py`. Generation rules are in `CONVENTIONS.md`.

`python tools/validate.py problems/<id>` re-runs the generator's checks: reference vs an independent brute-force implementation on thousands of small inputs per level, reference passes everything well inside the time limit, the starting code behaves as its format requires, and the naive approach times out where efficiency should matter.
