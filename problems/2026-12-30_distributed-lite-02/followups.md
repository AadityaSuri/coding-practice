# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. Your follower replies OK as soon as it has appended entries. In a real node those entries must be fsynced before the reply. How would you batch disk writes across many AppendEntries without breaking the guarantee the leader relies on when it counts a match?
2. A leader's commit index only advances by counting current-term entries. What goes wrong for clients if a newly elected leader has no client writes for a while, and how do real systems (etcd, the Raft paper) fix it?
3. Reads: a client asks the leader for a key. Why can serving it straight from the leader's state machine return stale data, and what do ReadIndex or leader leases add to make it linearizable?
4. Snapshots here are instantaneous. In a real system a snapshot of a multi-GB state machine takes minutes to stream. How would you send it in chunks, keep accepting writes meanwhile, and decide when a lagging follower should get a snapshot instead of entries?
