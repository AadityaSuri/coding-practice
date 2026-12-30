# Level 2 of 3 — Checkpoints and a truncated log

Replaying the whole log on every restart got slow, and the log file kept growing. The store now takes **checkpoints**, and once a checkpoint is safely on disk, old log records are deleted.

## New records

| record | meaning |
|---|---|
| `lsn CKPT_BEGIN` | a checkpoint starts |
| `lsn SNAP key value` | one entry of that checkpoint's snapshot |
| `lsn CKPT_END` | the checkpoint finished |

A checkpoint's **snapshot** is the set of its `SNAP` entries. It is exactly the committed state at the moment of its `CKPT_BEGIN`: the result of applying every transaction whose `COMMIT` LSN is smaller than the `CKPT_BEGIN` LSN. Keys within one snapshot are distinct; an empty store gives a checkpoint with no `SNAP` records.

Checkpoints are **fuzzy**: transactions keep running while the snapshot is written, so their records can be interleaved with `SNAP` records. A transaction that commits after `CKPT_BEGIN` (even before `CKPT_END`) is not in the snapshot.

Checkpoints never overlap: after a `CKPT_BEGIN`, the next checkpoint record that isn't `SNAP` is `CKPT_END`. A checkpoint is **complete** if its `CKPT_END` is in the log. The process may have crashed in the middle of writing the last checkpoint, which then has a `CKPT_BEGIN`, maybe some `SNAP`s, and no `CKPT_END`.

## Truncation

The log may now start at any LSN ≥ 1, because records before it were deleted. LSNs are still consecutive from there. When the first LSN is greater than 1:

- the log contains at least one complete checkpoint;
- the first record is never a `SNAP` or `CKPT_END` (truncation never cuts into a checkpoint);
- some transactions may have records but no `BEGIN` in the log, because their `BEGIN` was deleted. Each of those has its `COMMIT` or `ABORT` in the log, before the `CKPT_BEGIN` of the latest complete checkpoint.

Apart from a missing `BEGIN` in that case, every level 1 rule about transaction records still holds.

## Recovery from a checkpoint

Let C be the **latest complete checkpoint** (largest `CKPT_BEGIN` LSN among complete ones), and S its `CKPT_BEGIN` LSN.

1. Start from C's snapshot instead of an empty store.
2. Apply, in `COMMIT` order, every committed transaction whose `COMMIT` LSN is greater than S. Each of these has its `BEGIN` in the log. All of its `PUT`/`DEL` records count, including any logged before S.
3. Transactions committed before S are already in the snapshot. Skip them.

If the log has no complete checkpoint, recover exactly as in level 1 (the log then starts at LSN 1). An incomplete checkpoint is ignored.

## Constraints

- Up to 10,000 log records. LSNs are at most 10⁹.

## Example 1

```python
recover([
    "40 BEGIN t8", "41 PUT t7 color blue", "42 COMMIT t7", "43 PUT t8 color red",
    "44 CKPT_BEGIN", "45 SNAP color blue", "46 BEGIN t9", "47 SNAP shape circle",
    "48 PUT t9 shape square", "49 COMMIT t9", "50 CKPT_END", "51 COMMIT t8",
    "52 CKPT_BEGIN", "53 SNAP color red"], [])
# -> {"state": {"color": "red", "shape": "square"}, "answers": []}
```

The checkpoint at LSN 52 never finished, so recovery starts from the one at 44: `color = blue, shape = circle`. `t7` began before the truncation point and committed at 42, before 44, so it's already in the snapshot. `t9` commits at 49, during the checkpoint, so it isn't in the snapshot and applies: `shape = square`. `t8` commits at 51; its `PUT` at LSN 43 counts even though it's before the checkpoint: `color = red`.

## Example 2

```python
recover(["1 BEGIN a", "2 PUT a x 1", "3 CKPT_BEGIN", "4 CKPT_END", "5 COMMIT a"], [])
# -> {"state": {"x": "1"}, "answers": []}
```

The store was empty at LSN 3, so the snapshot has no entries.

When this level passes, open `level3.md`.
