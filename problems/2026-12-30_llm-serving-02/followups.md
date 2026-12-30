# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Strict priorities let a steady stream of chat traffic starve batch jobs forever. How would you change admission so every request eventually runs, and what would you track per request to do it cheaply?
2. Your scheduler never preempts. When a priority-0 request arrives to a full batch of long decodes, what are the options (wait, preempt and recompute, preempt and swap KV state to host memory), and how would you choose between them?
3. How would you pick `token_budget` for a real GPU? Describe the trade-off between time-to-first-token and the per-token latency of requests already decoding, and what you would measure.
4. The service now runs 50 engine replicas behind one gateway. Where do the waiting queues live, how does the gateway route a new request, and how does a CANCEL reach the right replica quickly?
