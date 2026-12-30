# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Your manager returns -1 when the pool is exhausted mid-decode. What should the scheduler above it do with a running sequence that can't get its next block (preempt and recompute, swap its blocks to host memory, or reserve headroom up front), and how would you pick the victim?
2. Prefix-cache keys here are exact token prefixes. Real engines key blocks by a chained hash instead. What breaks if two different prefixes collide, and how would you make collisions either impossible or harmless?
3. Model weights are now sharded across 8 GPUs with tensor parallelism, and each GPU holds its slice of every KV block. Where does the block manager run, and what has to stay consistent across the GPUs when a block is allocated, copied on write, or evicted?
4. A cache hit saves prefill compute but pins memory. How would you measure whether prefix caching pays off for a workload, and when would you rather evict a cached block early or refuse to cache at all?
