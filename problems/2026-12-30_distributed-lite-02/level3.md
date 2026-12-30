# Level 3 of 4 — The node wins an election

The captured node also spent time as leader. The trace now includes its election, the client writes it accepted, and the replies its followers sent back. Election timing itself is not modelled: the trace just tells you when the node won.

The node is either a **follower** (the start state) or the **leader**. As leader it tracks, for every peer, `nextIndex` (the next entry to send) and `matchIndex` (the highest index known to be replicated on that peer).

## Becoming leader and losing it

```
LEAD <term> <peers>
```

The node won the election for `term` (guaranteed `> currentTerm`). `peers` is a comma-separated list of 1 to 8 distinct peer names (lowercase letters, digits, `-`); the cluster is the node plus its peers. Set `currentTerm = term`, become leader, and for every peer set `nextIndex = lastIndex + 1` and `matchIndex = 0`. Reply `LEADER <term> <lastIndex>`.

The node goes back to being a follower (forgetting all peer state) whenever it adopts a higher term: an APPEND with `term > currentTerm` (step 1 of level 1, which then processes the APPEND normally), an ACK below with a higher term, and on `RESTART`. A leader never receives an APPEND with a term equal to its own.

## Client writes

```
PROPOSE <count>
```

As leader: append `count` entries of term `currentTerm` and reply `INDEX <lastIndex>`. As follower: reply `NOT_LEADER`.

## Follower replies

```
ACK <peer> <term> OK <matchIndex>
ACK <peer> <term> REJECT <conflictTerm> <conflictIndex>
```

These are a peer's replies to AppendEntries requests the node sent as leader (not in the trace); `term` is the peer's own term. They are the replies a level-1 follower produces: `OK` carries that follower's `lastNew`; `REJECT` carries its `ct` and `ci` hint. Check in this order:

1. Not leader: reply `NOT_LEADER`.
2. `term > currentTerm`: set `currentTerm = term`, become follower, reply `STEPDOWN <term>`.
3. `term < currentTerm`: a reply to a request from an earlier term; reply `STALE`.
4. While leading, `peer` is always one of the node's peers.

**OK.** If `matchIndex > lastIndex`, reply `STALE`. Otherwise set the peer's `matchIndex` to the max of its old value and the new one, and its `nextIndex` to the max of its old value and `matchIndex + 1`. Then try to advance the commit index:

- Let `N` be the largest index such that a **majority** of the cluster (strictly more than half, counting the node itself, whose own match point is `lastIndex`) has a match point `≥ N`.
- If `N > commitIndex` and the node's entry at `N` has term `currentTerm`, set `commitIndex = N`. Otherwise nothing changes: a leader never commits an entry from an earlier term by counting replicas (THEORY.md shows why).

Reply `COMMIT <commitIndex>`.

**REJECT.** Compute the peer's new `nextIndex`:

- If `conflictTerm = 0`: `n = conflictIndex`.
- Otherwise, if the node's log has entries of term `conflictTerm`: `n = (last index holding that term) + 1`. If it has none: `n = conflictIndex`.
- Clamp: `n = max(n, matchIndex + 1)`, then `n = min(n, lastIndex + 1)`, using that peer's `matchIndex`.

Set the peer's `nextIndex = n` and reply `RETRY <peer> <n − 1> <term of the node's entry at n − 1>` (the `prevIndex`/`prevTerm` of the next request; index 0 has term 0).

## Scale

The trace elides payloads, and this cluster batches hard: a single PROPOSE or APPEND run can carry **up to 10^9 entries**, and indexes can reach 10^15. A list with one slot per entry won't survive. Note that terms never decrease along a Raft log (THEORY.md), which gives the log a lot of structure to exploit.

## Constraints

- Up to 200,000 lines.
- Every count `c` and `PROPOSE` count is between 1 and 10^9; every number in the trace is ≤ 10^15.
- The level-1 limit of 10,000 on indexes no longer applies.

## Example 1

```python
replay(["APPEND 1 0 0 0 1x2", "LEAD 2 n2,n3", "PROPOSE 3",
        "ACK n2 2 OK 2", "ACK n3 2 REJECT 1 1", "ACK n3 2 OK 4",
        "ACK n2 1 OK 5", "ACK n2 3 OK 5", "PROPOSE 1"])
# -> {"replies": ["OK 1 2", "LEADER 2 2", "INDEX 5", "COMMIT 0", "RETRY n3 2 1",
#                 "COMMIT 4", "STALE", "STEPDOWN 3", "NOT_LEADER"],
#     "term": 3, "commit": 4, "log": [[1, 2, 1], [3, 5, 2]]}
```

After `n2` acks index 2, a majority (node at 5, `n2` at 2) has index 2, but that entry is from term 1, so nothing commits. `n3`'s hint names term 1, whose last index here is 2, so the next request starts after index 2. Once `n3` has index 4 (a term-2 entry), the majority point is 4 and it commits, carrying the term-1 entries with it.

## Example 2

```python
replay(["APPEND 1 0 0 0 1x4", "APPEND 3 4 1 0 3x2", "LEAD 5 a,b,c,d", "PROPOSE 2",
        "ACK a 5 REJECT 2 3", "ACK b 5 REJECT 0 9", "ACK c 5 OK 8",
        "ACK a 5 REJECT 3 5", "ACK d 5 OK 7"])
# -> {"replies": ["OK 1 4", "OK 3 6", "LEADER 5 6", "INDEX 8", "RETRY a 2 1", "RETRY b 8 5",
#                 "COMMIT 0", "RETRY a 6 3", "COMMIT 7"],
#     "term": 5, "commit": 7, "log": [[1, 4, 1], [5, 6, 3], [7, 8, 5]]}
```

The node has no term-2 entries, so `a` goes back to its `conflictIndex` 3. `b`'s index 9 is clamped to `lastIndex + 1`. With 5 members, a majority is 3: after `c` the third-highest match point is 0, after `d` it is 7.

When this level passes, open `level4.md`.
