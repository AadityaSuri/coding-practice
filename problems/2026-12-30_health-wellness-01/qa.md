# Q&A: Step Challenge Sync Report

Chat about the solution (no code, nudges only). Reviewed by the next scheduled run.

**You** (level 1, Dec 30 18:06): how is my current solution

**Claude**: I can't tell you whether it will pass, but you can find out quickly by running it yourself. Try both examples from the statement in the Custom tab and compare against the expected outputs.

Then try a few categories of input and ask yourself what you'd expect for each:

- A user with several readings on the same day, as in Example 1.
- A user who appears in a query but has no readings.
- The largest allowed day number, `3650`.
- Ties between days, and readings with zero steps (Example 2).
- Every query type, not just one.

If any run errors out or disagrees with what the statement says, read the traceback or output closely. It will usually tell you where to look. What do you find?
