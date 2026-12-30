# Level 2 of 4 — Stale leaders, late packets, restarts

The real network reorders and duplicates packets, and deposed leaders keep talking for a while. The trace now contains all of that.

## Stale terms

Message terms may now go down along the trace. An APPEND whose `term` is **less than** `currentTerm` comes from a deposed leader: reply `REJECT <currentTerm> 0 0` and change nothing. This check comes before step 1 of level 1.

## Duplicated and delayed messages

An APPEND from the current leader may arrive late, after newer ones, or more than once. No new rule is needed: the level-1 rules already handle it, as long as you follow them exactly. In particular, a late message whose entries all match must never shorten the log, and its `leaderCommit` can only move the commit index forward, capped by its own `lastNew`.

## Restarts

A new line:

```
RESTART
```

The node crashed and came back. `currentTerm` and the log are on disk and survive; `commitIndex` is volatile and resets to 0. Reply `RESTARTED <currentTerm> <lastIndex>`.

## Constraints

- Up to 10,000 lines. The level-1 limits on indexes still hold.

## Example

```python
replay(["APPEND 3 0 0 1 1x1,3x2",
        "APPEND 2 1 1 0 2x5",
        "APPEND 3 1 1 3 3x1",
        "APPEND 3 3 3 3 3x2",
        "RESTART",
        "APPEND 3 5 3 4 -"])
# -> {"replies": ["OK 3 3", "REJECT 3 0 0", "OK 3 2", "OK 3 5", "RESTARTED 3 5", "OK 3 5"],
#     "term": 3, "commit": 4, "log": [[1, 1, 1], [2, 5, 3]]}
```

The term-2 message is stale and ignored. The third message is a delayed copy of an earlier one: it matches index 2 and leaves index 3 alone, while its `leaderCommit` of 3 is capped at its `lastNew` of 2. After the restart the commit index is 0 until the next heartbeat brings it back to 4.

When this level passes, open `level3.md`.
