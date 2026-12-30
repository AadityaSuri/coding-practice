# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Admission here reserves blocks for prompt plus the full max_new_tokens up front. Real servers reserve only the prompt and grow as tokens are generated. What does that buy you, and what has to happen when the pool runs out mid-generation?
2. The planner now has to answer BATCH-style questions while requests keep arriving and finishing every few milliseconds. Which parts of your prefix-sum design survive, and what structure would you switch to?
3. A model is sharded across 4 GPUs with tensor parallelism, so each GPU holds a quarter of the KV heads. How does the per-token KV formula change per GPU, and what goes wrong if kv_heads isn't divisible by 4?
4. The reserved-headroom percentage is a guess. How would you pick it in production, and what signals would tell you it is too small or too large?
