# Raft Log Replay — Level 1 of 4

Your team runs the metadata store behind a GPU cluster scheduler: a small Raft-style consensus group (think etcd) that keeps job placements and node leases consistent across replicas. A replica recently diverged in production and nobody can say why. You captured the exact sequence of replication messages that one node received, and you're writing a deterministic **replay tool** for that node's replicated-log module: feed it the trace, get back every reply the module would have sent and its final state.

If terms, the log matching property or commit indexes are new to you, read `THEORY.md` first (Theory tab). It explains the concepts with a different example; this file gives the exact rules.

## Signature

```python
def replay(trace: list[str]) -> dict:
```

## The node's state

- `currentTerm`, starting at 0.
- The **log**: entries at indexes 1, 2, 3, ... Each entry carries the term of the leader that created it; payloads are elided from the trace, so an entry *is* just its term. `lastIndex` is the index of the last entry (0 for an empty log). Index 0 is a sentinel that always exists and has term 0.
- `commitIndex`, starting at 0: the highest index known to be committed.

## The trace

Each line is one message, tokens separated by single spaces. At this level every line is an AppendEntries request from a leader:

```
APPEND <term> <prevIndex> <prevTerm> <leaderCommit> <entries>
```

- `<entries>` is `-` (no entries, a heartbeat) or a comma-separated list of runs `<t>x<c>`, meaning `c` consecutive entries of term `t`. They are the entries at indexes `prevIndex + 1`, `prevIndex + 2`, ... in order. For example `2x3,4x1` with `prevIndex = 5` is: index 6, 7, 8 have term 2, index 9 has term 4.
- Let `lastNew = prevIndex + (total number of entries in the message)`.

Guarantees: all numbers are non-negative integers; `term ≥ 1`; `prevTerm = 0` exactly when `prevIndex = 0`; `prevTerm ≤ term`; every run has `c ≥ 1` and the run terms are non-decreasing, each ≥ `prevTerm` and ≤ `term`. At this level, message terms never decrease along the trace.

## Processing an APPEND

1. If `term > currentTerm`, set `currentTerm = term`.
2. **Consistency check.** If `prevIndex > lastIndex`, reply `REJECT <currentTerm> 0 <lastIndex + 1>`. Otherwise, if the term of the node's entry at `prevIndex` differs from `prevTerm`, let `ct` be that entry's term and `ci` the smallest index in the log whose entry has term `ct`; reply `REJECT <currentTerm> <ct> <ci>`. Either way, nothing else changes.
3. **Find the first conflict.** Walk the message's entries in index order and compare each with the node's entry at the same index, stopping at the first index beyond `lastIndex`. The first index where both exist but the terms differ is the **conflict index**.
4. If there is a conflict index `f` and `f ≤ commitIndex`, the leader is trying to overwrite a committed entry. Reply `FATAL <f>` and change nothing else (the term update from step 1 still stands).
5. If there is a conflict index `f`, delete the node's entries at `f` and above. Then append every message entry whose index is greater than the node's current `lastIndex`.
   **Never delete anything without a conflict**: if the message's entries all match but the node's log is longer than `lastNew`, the extra entries stay.
6. If `leaderCommit > commitIndex`, set `commitIndex = max(commitIndex, min(leaderCommit, lastNew))`.
7. Reply `OK <currentTerm> <lastNew>`.

## Output

```python
{"replies": [...],   # one string per trace line, in order
 "term": currentTerm,
 "commit": commitIndex,
 "log": [[first, last, term], ...]}
```

`log` describes the final log as maximal runs of consecutive indexes that hold the same term, in index order (`[]` for an empty log).

## Constraints

- Up to 2,000 lines.
- In every message `prevIndex + (number of entries) ≤ 10,000` and `leaderCommit ≤ 10,000`.

## Example 1

```python
replay(["APPEND 1 0 0 0 1x3",
        "APPEND 1 3 1 2 -",
        "APPEND 2 3 1 2 2x2",
        "APPEND 3 6 2 2 3x1",
        "APPEND 3 4 3 2 3x2",
        "APPEND 3 3 1 4 3x3"])
# -> {"replies": ["OK 1 3", "OK 1 3", "OK 2 5", "REJECT 3 0 6", "REJECT 3 2 4", "OK 3 6"],
#     "term": 3, "commit": 4, "log": [[1, 3, 1], [4, 6, 3]]}
```

The heartbeat commits up to index 2. The term-2 leader appends indexes 4-5. The term-3 leader first probes past the end (`6 > 5`), then probes index 4 with the wrong term: the node's entry there has term 2, whose first index is 4. Its third message matches at index 3, conflicts at index 4, so 4-5 are replaced by three term-3 entries, and the commit index moves to `min(4, 6) = 4`.

## Example 2

```python
replay(["APPEND 2 0 0 0 1x2,2x2",
        "APPEND 2 1 1 3 1x1",
        "APPEND 4 2 1 0 4x1",
        "APPEND 5 1 1 5 5x2"])
# -> {"replies": ["OK 2 4", "OK 2 2", "OK 4 3", "FATAL 2"],
#     "term": 5, "commit": 2, "log": [[1, 2, 1], [3, 3, 4]]}
```

The second message matches entirely, so indexes 3-4 survive it, and the commit index becomes `min(3, 2) = 2`. The third message conflicts at index 3 and truncates. The last message conflicts at index 2, which is committed.

When this level passes, open `level2.md`.
