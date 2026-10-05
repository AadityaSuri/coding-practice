# coding-practice

A new coding problem with an executable test suite on a schedule (Mon/Wed/Fri/Sun, 1pm Pacific). Topic and difficulty come from your history in `progress.json`; each problem is written from scratch.

## Solving a problem

```
git pull
cd problems/<id>
# read problem.md, then edit solution.py
cd ../..
python runner.py problems/<id> --visible     # quick check, not logged
python runner.py problems/<id>               # full suite, logged
git add progress.json && git commit -m "progress" && git push
```

The full run prints visible and hidden pass counts, timeouts, and the first failing case. Every full run counts as an attempt. Pushing `progress.json` is what makes the next problem respond to your results.

If a problem is broken (ambiguous statement, wrong expected output): `python runner.py problems/<id> --bad "reason"`, then push `progress.json`. It is excluded from your stats.

Don't open `tests/hidden.json` or `_ref/` before you've solved it.

## How the next problem is chosen

`python pick_next.py --explain` shows the spec and per-topic weights. The policy and its constants are documented at the top of `pick_next.py`. Generation rules for the scheduled run are in `CONVENTIONS.md`.

## Checking a generated problem

`python tools/validate.py problems/<id>` re-runs the checks the scheduled run uses: reference vs brute force on thousands of small inputs, reference passes the full suite within a quarter of the time limit, and the starter stub fails.
