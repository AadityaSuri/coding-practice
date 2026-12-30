# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Real L2/L3 caches don't do true LRU over 16+ ways; they use tree pseudo-LRU or RRIP with a few bits per line. Why, and how would you change your simulator to compare true LRU against tree-PLRU on the same trace?
2. The traces come from a 64-thread kernel, and each core has a private L1. What extra state would you need to model invalidations when two cores write different fields of the same 64-byte line, and what would that report tell the engineer to change in the struct layout?
3. A production trace is 50 GB of text. How would you make the simulator stream it with bounded memory, and could you split the work across machines by cache set without changing the results?
4. Hit/miss counts say a kernel is cache-hostile, but not which code to fix. What would you add to the trace format and the report so the engineer can attribute misses to source lines or data structures?
