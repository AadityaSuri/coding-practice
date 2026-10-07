# Q&A: Monthly Invoice Engine

Chat about the solution (no code, nudges only). Reviewed by the next scheduled run.

**You** (level 2, Oct 05 21:40): i know i can solve this question using sorting, but is there a feasible way to extend my current attempt for level 2

**Claude**: Reread the Guarantees section. The promise that a user holds `old_subscription_id` at each change is stated only for a particular processing order. If your loop sees changes in a different order, what could you no longer rely on?

It may also help to trace Example 2 by hand against your structure:

- How would it represent `basic` appearing in two separate segments with different prices?
- How would it handle a change that arrives out of order?

Once you can answer those, you can judge whether extending your approach is feasible or whether the guarantee is pointing you toward something else. What order do you think the problem wants you to process each user's changes in, and why?

**You** (level 2, Oct 07 02:37): im getting confused about my current solution

**Claude**: That's normal at this point, so let's shrink it. Try working Example 1 by hand on paper, using only the problem statement and ignoring your code for now.

- For that one user, what do you know at the very start of the month?
- What happens to that knowledge when the day 10 change arrives?
- How many days did each subscription last, and what does each one cost?

Once you can say that in your own words, compare it to what you've already built. Which parts of your current code match what you just did by hand, and which parts feel unnecessary or unclear?

Also, which piece is the most confusing right now: the data you're storing, the order you process things in, or the proration math?

**You** (level 2, Oct 07 02:52): what about now

**Claude**: I can't tell you whether it's right, but you can find out yourself. Run Example 1 in the Custom tab or the REPL and compare the output to the expected `{"alice": 5000}`.

- What does your function return, and where does it differ from 5000?
- If it differs, at which step of your hand trace from Example 1 does your code stop matching what you did on paper?
- Once Example 1 works, try Example 3. What does the rounding at each segment boundary tell you about when you can add things up?

Tell me what you see and what you expected, and we can narrow down where to look.
