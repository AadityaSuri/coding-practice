# Raft log replication in one sitting

Systems like etcd, Consul, CockroachDB and TiKV keep a few replicas of the same data consistent with a **replicated log**: an ordered list of commands that every replica applies in the same order. If every replica applies the same commands in the same order, every replica ends up in the same state. Raft is the most widely deployed protocol for agreeing on that log. This file covers the part of Raft that moves log entries around; leader election timing and voting are out of scope.

## Vocabulary

- **Leader / follower.** At any moment at most one replica per term acts as leader. Clients send writes to it; it appends them to its own log and replicates them to the followers.
- **Term.** A logical clock that counts elections: 1, 2, 3, ... Every message carries the sender's term. A replica that sees a higher term than its own adopts it (and, if it was leader, steps down). A message with a lower term comes from a deposed leader and is refused.
- **Entry.** `(index, term)` plus a command. The term is the term of the leader that first created the entry. Indexes start at 1.
- **matchIndex / nextIndex.** The leader's bookkeeping per follower: the highest index known to be identical on that follower, and the index of the next entry to send it.
- **commitIndex.** The highest index known to be **committed**: durably stored on a majority, so it can never be lost or changed. Only committed entries are applied to the state machine.

Two facts about terms inside a log are worth internalising:

- A leader only appends entries of its own current term, and its term is at least as large as every term already in its log. So **terms never decrease** as you walk along any Raft log. A log is a sequence of blocks: some entries of term 1, then some of term 3, then some of term 4, and so on.
- Entries are identified by `(index, term)`. Two different leaders can never create different entries with the same index and term, because each term has at most one leader.

## The log matching property

Raft maintains this invariant:

> If two logs contain an entry with the same index and the same term, the two logs are identical in all entries up to and including that index.

It is what lets a leader check a single entry instead of a whole prefix.

```text
  index        1     2     3     4     5     6
            ┌─────┬─────┬─────┬─────┬─────┬─────┐
  leader S1 │  1  │  1  │  2  │  4  │  4  │  4  │   (current term 4)
            └─────┴─────┴─────┴─────┴─────┴─────┘
            ┌─────┬─────┬─────┬─────┐
  S2        │  1  │  1  │  2  │  4  │               agrees with S1 up to index 4
            └─────┴─────┴─────┴─────┘
            ┌─────┬─────┬─────┬─────┬─────┐
  S3        │  1  │  1  │  2  │  3  │  3  │         agrees up to 3, diverges at 4
            └─────┴─────┴─────┴─────┴─────┘
```
*S2 holds (4, term 4) like S1, so indexes 1-4 are identical without comparing them. S3's term-3 entries came from a leader that never committed them; they will be overwritten.*

## AppendEntries: the consistency check

A leader replicates with one request type, AppendEntries. It carries:

- `prevIndex`, `prevTerm`: the index and term of the entry just **before** the new ones;
- the new entries;
- `leaderCommit`: the leader's commit index.

The follower accepts only if it has an entry at `prevIndex` whose term is `prevTerm`. By the log matching property, that single check proves the follower's log equals the leader's up to `prevIndex`, so the new entries can safely go right after it. (`prevIndex = 0` always passes: it means "from the start".) If the check fails, the follower refuses, and the leader retries from an earlier point. Repeat until the check passes; the logs then agree up to there.

### Conflict truncation, and why "only on conflict" matters

After the check passes, the follower walks the new entries one by one:

- same index, same term as an existing entry → it is already there; skip it;
- same index, **different** term → a conflict: delete that entry and everything after it, then append the leader's entries from there;
- index beyond the end → append.

```text
  request: prevIndex=2 prevTerm=1, entries at 3..5 = [2, 5, 5]

  before    index  1   2   3   4   5   6
                 ┌───┬───┬───┬───┬───┬───┐
  follower       │ 1 │ 1 │ 2 │ 3 │ 3 │ 3 │
                 └───┴───┴───┴───┴───┴───┘
                           ▲   ▲
                    match ─┘   └─ first conflict (3 ≠ 5): delete 4..6

  after     index  1   2   3   4   5
                 ┌───┬───┬───┬───┬───┐
  follower       │ 1 │ 1 │ 2 │ 5 │ 5 │
                 └───┴───┴───┴───┴───┘
```
*Only the suffix from the first conflict is replaced; the matching entry at index 3 is kept.*

The tempting shortcut, "replace everything after `prevIndex` with the request's entries", is wrong. Networks reorder packets. Suppose the leader sent request A (entries 3..4), then request B (entries 3..8), and B arrives first. When the late A arrives, all of its entries match. Cutting the log back to index 4 would throw away 5..8, which the follower may already have acknowledged, and the leader may have counted toward a commit. So a follower **never deletes entries unless one actually conflicts**.

### Fast backoff with a conflict hint

Retrying one index at a time is slow when a follower is far behind or holds a long divergent suffix. Real implementations let the refusal carry a hint:

- if the follower's log is too short: "my log ends at L, start at L + 1";
- if the entry at `prevIndex` has the wrong term T: "my entry there has term T, and my first entry of term T is at index i".

The leader then jumps. If it has entries of term T itself, the two logs probably agree through the leader's last T entry, so it retries just after that. If it has no T entries at all, every entry of term T on the follower must go, so it retries at i. Either way one round trip skips a whole term's worth of entries. Because terms never decrease along a log, "the first/last entry of term T" is a well-defined block boundary.

## When is an entry committed?

**Follower side.** A follower learns the commit point from `leaderCommit`. It may only commit what it knows matches the leader, which is everything up to the last entry of the current request, so it sets `commitIndex = min(leaderCommit, index of last new entry)`, and never moves it backwards. (The cap matters: entries past the request's end might be stale leftovers from an older term.)

**Leader side.** An entry from the leader's current term is committed as soon as it is stored on a majority. The leader takes the replicas' `matchIndex` values plus its own last index and finds the highest index that a majority has reached. With 5 replicas whose match points are `9, 9, 7, 4, 2`, the third-highest is 7, so a majority has index 7.

But there is a famous trap: **a leader must not commit an entry from an earlier term just because a majority has it.** Five servers, S1..S5, one index of interest:

```text
                                                          index 2 on
  step  what happens                                      S1 S2 S3 S4 S5
  ────  ────────────────────────────────────────────────  ──────────────
   a    S1 leads term 2, writes (2, t2), copies it to S2  t2 t2 -  -  -
   b    S1 crashes; S5 wins term 3 (votes S3, S4, S5)
        and writes its own (2, t3)                        t2 t2 -  -  t3
   c    S5 crashes; S1 wins term 4 and copies (2, t2)
        to S3: now on a majority!                         t2 t2 t2 -  t3
   d    S1 crashes; S5 wins term 5 (its last term 3
        beats their 2), overwrites index 2 everywhere     t3 t3 t3 t3 t3
```
*At step c, (2, t2) sat on a majority, yet step d legally replaced it. Had S1 committed it at step c, a committed entry would have been lost.*

The fix: the leader advances `commitIndex` by counting replicas **only for an entry of its own current term**. Once such an entry at index N is on a majority, everything before N is committed with it, by the log matching property. In the story, S1 would first replicate a term-4 entry at index 3 to a majority; after that S5 could no longer win an election, and index 2 is safe. Leaders often append an empty entry right after election to get this going.

## Snapshots and log compaction

A log grows forever, but the state machine does not need old commands once their effect is captured. A replica can **compact**: write a snapshot of the state machine as of some committed index S, then drop all entries up to S. It remembers S and the term of entry S, so that the consistency check still works for `prevIndex = S`. Before any compaction, think of S = 0 with term 0: the empty-log sentinel.

```text
             snapshot covers 1..120          live log
         ┌───────────────────────────┐ ┌─────┬─────┬─────┬─────┐
  S2     │ state as of index 120     │ │ 121 │ 122 │ 123 │ 124 │
         │ last included term = 6    │ │ t6  │ t7  │ t7  │ t7  │
         └───────────────────────────┘ └─────┴─────┴─────┴─────┘
              entries 1..119 gone        known: 120 (t6) .. 124
```
*Index 120's term is still known (it is the snapshot's last included term); anything earlier can no longer be compared.*

Consequences:

- A request whose `prevIndex` falls inside a replica's snapshot can't be checked entry by entry, but it doesn't need to be: those entries were committed, and committed entries are identical everywhere. The replica just ignores the part of the request it already has in the snapshot.
- When a leader would need to send a follower entries it has already compacted away, it sends its snapshot instead (InstallSnapshot). A follower that receives a snapshot newer than its commit point either keeps the part of its log that comes after the snapshot (if its entry at the snapshot index has the snapshot's term, so the logs agree there) or throws its whole log away and starts fresh from the snapshot.
- Only committed entries can be compacted. A snapshot is a promise that its contents are final.

## Pitfalls

- Truncating without a conflict (the reordered-request bug above).
- Committing past what the current request proved: forgetting the `min` with the request's last index.
- Letting `commitIndex` move backwards because of a delayed message.
- Committing an older-term entry by counting replicas.
- Treating a refusal from a stale term as information about the current leadership.
