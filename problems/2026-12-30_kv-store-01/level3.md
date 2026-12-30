# Level 3 of 3 — Point-in-time reads

An incident review wants to know what the store looked like at specific moments before the crash, so recovery now also answers **as-of** queries against the log.

## Queries

Each entry of `queries` is a command; parts are separated by single spaces:

| query | answer |
|---|---|
| `GET key N` | the value of `key` in the state as of LSN `N` (a string), or `None` if the key is absent then |
| `SIZE N` | the number of keys present in the state as of LSN `N` (an integer) |

The **state as of LSN N** is what recovery (levels 1-2) would produce if only transactions with a `COMMIT` LSN ≤ N had committed: start from the latest complete checkpoint's snapshot (or an empty store if there is none), then apply, in `COMMIT` order, the committed transactions whose `COMMIT` LSN is greater than S and at most N.

- `0 ≤ N ≤ 10⁹`. N may be past the end of the log; then the answer is about the final recovered state.
- N is never smaller than S, the `CKPT_BEGIN` LSN of the latest complete checkpoint (0 if the log has none). The state as of exactly S is the snapshot.

`"answers"` holds one answer per query, in query order. `"state"` is the final recovered state, as before.

## Constraints

This level raises the scale:

- Up to **50,000 log records** and **50,000 queries**.

## Example 1

```python
recover(
    ["1 BEGIN t1", "2 PUT t1 a 10", "3 PUT t1 b 20", "4 BEGIN t2", "5 COMMIT t1",
     "6 PUT t2 a 11", "7 DEL t2 b", "8 COMMIT t2", "9 BEGIN t3", "10 PUT t3 c 5"],
    ["GET a 4", "GET a 5", "GET a 7", "GET a 8", "GET b 8", "SIZE 0", "SIZE 5",
     "SIZE 8", "GET c 100", "SIZE 100"])
# -> {"state": {"a": "11"},
#     "answers": [None, "10", "10", "11", None, 0, 2, 1, None, 1]}
```

`t1`'s writes become visible at its `COMMIT` (LSN 5), not at the `PUT`s. At LSN 7 `t2` has written but not committed, so `a` is still `"10"`. `t3` never commits, so `c` is absent at every LSN.

## Example 2

```python
recover(["20 CKPT_BEGIN", "21 SNAP k old", "22 CKPT_END", "23 BEGIN t5",
         "24 PUT t5 k new", "25 COMMIT t5"],
        ["GET k 20", "GET k 24", "GET k 25", "SIZE 20", "GET zz 25"])
# -> {"state": {"k": "new"}, "answers": ["old", "old", "new", 1, None]}
```
