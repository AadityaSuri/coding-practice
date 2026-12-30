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

**You** (level 1, Dec 30 18:06): im getting a syntaxerror for line 37?

**Claude**: A SyntaxError means Python couldn't even parse the file, so nothing ran yet. Look at the exact line the error points to and read the message under it.

- What statement or keyword is on that line?
- Which Python version is the app running your code with, and was that construct available in it?
- If it's version-related, is there a more traditional way to branch on the query type that works in any version?

What does the full error message say?

**You** (level 1, Dec 30 18:07): you can read it for me no? please fix

**Claude**: I can't write or patch the code for you, but I can help you get there. The SyntaxError message is the fastest clue, so could you paste it here, including the caret line and the text under it?

In the meantime:

- What exactly does the message say Python expected or didn't recognize?
- Do you know which Python version the app runs? Some newer syntax doesn't exist in older versions.
- Once it parses, run both statement examples in the Custom tab. What does each query type return?
