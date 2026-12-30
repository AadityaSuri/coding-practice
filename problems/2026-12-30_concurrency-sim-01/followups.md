# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Real GPUs run several kernels at once when each leaves SMs free. How would you change the compute-engine model to capture that, and what would you need to know about each kernel?
2. H2D and D2H copies in opposite directions share one PCIe link that is not quite full-duplex in practice. How would you model bandwidth sharing between concurrent copies without giving up the event-driven design?
3. The team wants the tool to suggest fixes, such as "move this copy to a non-blocking stream" or "this SYNC costs 4 ms". What would you compute from the simulated timeline to rank such suggestions?
4. CUDA Graphs capture a whole iteration once and replay it with a single launch. How would replaying a captured graph change the dependency structure and the host-side cost compared with the call-by-call trace you simulate?
