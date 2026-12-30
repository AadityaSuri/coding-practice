# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Real frameworks build the buckets once, from parameter order, before the first step, but the actual order in which gradients become ready can differ (unused parameters, control flow, kernels finishing out of order). What goes wrong if workers disagree about bucket order, and how would you detect and recover from it?
2. Your planner assumes every worker finishes backward at the same moment. How would one straggler GPU that is 10% slower change the timeline, and what would you add to the model or the system to tolerate it?
3. The best cap for a 1 B parameter model on 8 GPUs is very different from the best cap on 1,024 GPUs. Explain which term of the cost model dominates in each case and why that moves the optimum.
4. How would you extend the planner for FSDP / ZeRO-style sharding, where each worker keeps only a shard of the parameters and needs a reduce-scatter in backward plus an all-gather before each layer's forward?
