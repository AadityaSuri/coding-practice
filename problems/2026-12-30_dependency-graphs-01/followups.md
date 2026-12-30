# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. A workflow has been running for three weeks and its history now has two million events. What does replay cost on every restart, and how would you bound it (snapshots, continue-as-new, caching workflow state on a sticky worker)? What breaks with each?
2. Your nondeterminism check refuses to resume when the code changed. How would a team ship a fix to a workflow that has thousands of executions in flight, without failing them all?
3. A worker whose lease expired was only partitioned, not dead, and it finishes the attempt after the retry has started. What can go wrong for a step like "charge the customer's card" or "send the email", and how do you make that safe end to end?
4. Many tenants share the orchestrator and one of them submits 50,000 LLM steps at once. How would you keep everyone else's latency sane, and what would you measure to know it works?
