# Level 4 of 4 — Log compaction and snapshots

A log of 10^15 entries can't live forever. Nodes now compact: everything up to some committed index is folded into a state-machine snapshot and dropped from the log. Read the snapshot section of `THEORY.md` if it's new.

## New state

- `snapshotIndex` and `snapshotTerm`, both starting at 0. The entries at indexes `≤ snapshotIndex` are gone, except that the node still knows the **term of the entry at `snapshotIndex`** (it is `snapshotTerm`). Before any compaction this is exactly the level-1 sentinel: index 0 with term 0.
- The node's **known entries** are the indexes from `snapshotIndex` to `lastIndex`. Everywhere earlier levels look up "the node's entry at index i", `i` is now always a known index, except where a rule below says otherwise.
- `snapshotIndex ≤ commitIndex` always holds. `RESTART` now resets `commitIndex` to `snapshotIndex` instead of 0.

## Compacting

```
COMPACT <index>
```

Both roles. If `index ≤ snapshotIndex` or `index > commitIndex`, reply `NOOP`. Otherwise set `snapshotTerm` to the term of the entry at `index`, set `snapshotIndex = index`, drop the entries below and at it, and reply `COMPACTED <index> <snapshotTerm>`.

## APPEND with a compacted prefix

- **Consistency check.** If `prevIndex < snapshotIndex`, the check passes (those entries were committed, so they matched). Otherwise it runs as before, on known entries. A REJECT's `ci` is the smallest **known** index holding term `ct`, which is `snapshotIndex` itself when `snapshotTerm = ct`.
- **Conflict scan.** Message entries at indexes `< snapshotIndex` are skipped, never compared. The entry at `snapshotIndex`, if the message carries one, is compared with `snapshotTerm` like any other; since `snapshotIndex ≤ commitIndex`, a mismatch there is `FATAL <snapshotIndex>`.
- Everything else (truncation, appending past `lastIndex`, commit update, reply) is unchanged. `lastNew` may be below `snapshotIndex`.

## Installing a leader's snapshot

```
INSTALL <term> <snapshotIndex> <snapshotTerm>
```

A leader sends its snapshot to a follower that is too far behind. Guarantees: `snapshotIndex ≥ 1`, `1 ≤ snapshotTerm ≤ term`, and a leader never receives one with its own term. With `si`, `st` the message's values:

1. If `term < currentTerm`: reply `REJECT <currentTerm> 0 0`.
2. If `term > currentTerm`: adopt it (and become follower), as for APPEND.
3. If `si ≤ commitIndex`: the node already has all of it. Reply `OK <currentTerm> <commitIndex>`, nothing else changes.
4. Otherwise, if `si ≤ lastIndex` and the node's entry at `si` has term `st`, keep the entries after `si` (compact up to `si`). If not, discard the whole log: `lastIndex = si`. In both cases `snapshotIndex = si`, `snapshotTerm = st`, `commitIndex = si`. Reply `OK <currentTerm> <si>`.

## Leader side

In the REJECT handling of level 3, "the last index holding term `conflictTerm`" looks only at known entries (`snapshotTerm` counts for `snapshotIndex`). After clamping, if `n − 1 < snapshotIndex`, the entries the peer needs are gone: set the peer's `nextIndex = snapshotIndex + 1` and reply `SNAPSHOT <peer> <snapshotIndex> <snapshotTerm>` instead of `RETRY`.

## Output

Unchanged. `log` lists only the entries after `snapshotIndex`.

## Constraints

- As in level 3: up to 200,000 lines, counts up to 10^9, indexes up to 10^15.
- Compactions are frequent, often only a few entries apart.

## Example 1

```python
replay(["APPEND 2 0 0 4 1x2,2x3", "COMPACT 3", "COMPACT 5", "APPEND 2 1 1 5 1x1,2x4",
        "APPEND 3 3 1 5 3x1", "INSTALL 3 8 3", "APPEND 3 9 3 9 3x1", "APPEND 3 8 3 9 3x2"])
# -> {"replies": ["OK 2 5", "COMPACTED 3 2", "NOOP", "OK 2 6", "REJECT 3 2 3", "OK 3 8",
#                 "REJECT 3 0 9", "OK 3 10"],
#     "term": 3, "commit": 9, "log": [[9, 10, 3]]}
```

Index 5 isn't committed yet, so the second compaction is refused. The next APPEND starts inside the snapshot: its index-2 entry is skipped, index 3 matches `snapshotTerm`, and index 6 is new. The probe at index 3 fails against `snapshotTerm` 2, the first known index of term 2 being 3. The snapshot at 8 lies beyond the log, so the log is discarded.

## Example 2

```python
replay(["APPEND 1 0 0 0 1x4", "LEAD 2 p,q", "PROPOSE 4", "ACK p 2 OK 6", "COMPACT 5",
        "ACK q 2 REJECT 1 2", "ACK q 2 OK 5", "ACK p 2 REJECT 2 5"])
# -> {"replies": ["OK 1 4", "LEADER 2 4", "INDEX 8", "COMMIT 6", "COMPACTED 5 2",
#                 "SNAPSHOT q 5 2", "COMMIT 6", "RETRY p 8 2"],
#     "term": 2, "commit": 6, "log": [[6, 8, 2]]}
```

After compacting to 5, the leader's only known term-1 entries are gone, so `q` falls back to index 2, which is inside the snapshot. `p`'s hint names term 2, whose last known index is 8.
