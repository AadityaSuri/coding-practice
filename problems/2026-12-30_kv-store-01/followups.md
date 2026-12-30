# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Your recovery keeps every write of an open transaction in memory until its COMMIT. A batch job opens one transaction that writes 50 GB before committing. What breaks, and how do real engines (redo-only vs undo/redo logging, steal/no-steal) deal with it?
2. The tail of the log on disk can be torn: the machine lost power halfway through writing a record. How would you detect a torn or corrupt record during recovery, and why is it safe to stop at the first bad one rather than skip over it?
3. Checkpoints let you truncate the log. Exactly which LSN is it safe to truncate before, given transactions that were open when the checkpoint began, and what goes wrong if you truncate at the checkpoint's own begin LSN?
4. Point-in-time reads (level 3) keep every version of every key. How would you bound that memory in a long-running store, and how does this relate to MVCC garbage collection in something like Postgres or etcd's compaction?
