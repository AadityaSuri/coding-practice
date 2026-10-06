# Q&A: Monthly Invoice Engine

Chat about the solution (no code, nudges only). Reviewed by the next scheduled run.

**You** (level 2, Oct 05 21:40): i know i can solve this question using sorting, but is there a feasible way to extend my current attempt for level 2

**Claude**: Reread the Guarantees section. The promise that a user holds `old_subscription_id` at each change is stated only for a particular processing order. If your loop sees changes in a different order, what could you no longer rely on?

It may also help to trace Example 2 by hand against your structure:

- How would it represent `basic` appearing in two separate segments with different prices?
- How would it handle a change that arrives out of order?

Once you can answer those, you can judge whether extending your approach is feasible or whether the guarantee is pointing you toward something else. What order do you think the problem wants you to process each user's changes in, and why?
