# coding-practice

Systems-flavoured, multi-level coding problems (billing engines, KV stores, log processors, schedulers...) generated on a schedule: Mon/Wed/Sat, around 1pm Pacific. Each problem has 3-5 levels that extend the same code, like a progressive interview round. Theme and difficulty come from your history in `progress.json`; every problem is written from scratch.

## Solving a problem

```
git pull
# read problems/<id>/level1.md, edit problems/<id>/solution.py
python runner.py problems/<id> --visible     # quick check on examples, not logged
python runner.py problems/<id>               # full tests for your current level, logged
# when it says "Level 2 unlocked", open level2.md and keep going
git add progress.json && git commit -m progress && git push
```

The runner tests your current level plus every earlier level (later changes can break earlier behaviour), prints per-level pass counts, and shows the first failing case. Pushing `progress.json` is what makes the next problem respond to your results.

- `--level N` runs levels 1..N regardless of progress.
- `--bad "reason"` marks a broken problem; it is excluded from your stats.
- Don't open `tests/` or `_ref/` until you're done.

## Difficulty and selection

Difficulty is a global tier from 1 to 5, starting at 1. After a randomized gap of 3-5 problems, it steps up if you passed at least 60% of levels over that stretch; two weak problems in a row step it down. For the first two months it is capped: at most tier 2 (easy-medium) until Nov 5, at most tier 3 (medium) until Dec 5. About 1 in 10 problems is a stretch one tier up (within the cap), and problems you struggled with come back as variants after a week. `python pick_next.py --explain` shows the current state; the policy is documented at the top of `pick_next.py`. Generation rules are in `CONVENTIONS.md`.

`python tools/validate.py problems/<id>` re-runs the generator's checks: reference vs an independent brute-force implementation on thousands of small inputs per level, reference passes everything well inside the time limit, starter stub fails.
