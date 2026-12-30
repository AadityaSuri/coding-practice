# WAL Crash Recovery — Level 1 of 3

You're on the team that owns a small embedded key-value store used for service config and session data. Every change goes through a transaction, and before anything is acknowledged the store appends a record describing it to its **write-ahead log** (WAL). The in-memory table is never written to disk directly: after a crash, the store rebuilds it by replaying the log.

The process just crashed. You're writing the recovery routine.

## Signature

```python
def recover(log: list[str], queries: list[str]) -> dict:
```

Return a dict `{"state": {...}, "answers": [...]}`. At this level `queries` is always empty, and `"answers"` must be an empty list.

## Log records

Each entry of `log` is one record. Fields are separated by single spaces, and the first field is the record's **LSN** (log sequence number):

| record | meaning |
|---|---|
| `lsn BEGIN txn` | transaction `txn` starts |
| `lsn PUT txn key value` | inside `txn`, set `key` to `value` |
| `lsn DEL txn key` | inside `txn`, remove `key` |
| `lsn COMMIT txn` | `txn` committed |
| `lsn ABORT txn` | `txn` rolled back |

- LSNs are `1, 2, 3, …` in log order (the first record has LSN 1, each next one is one higher).
- `txn` is 1-20 letters, digits or `_`. `key` and `value` are 1-40 characters from letters, digits and `_ : . / -`. Everything is case-sensitive.
- Each transaction has exactly one `BEGIN`, which comes before any other record of it. After it come any number of `PUT`/`DEL` records, then at most one `COMMIT` or `ABORT`, after which the transaction has no more records. A transaction id is never reused.
- Transactions are **interleaved**: records of different open transactions can appear in any mix.

## Recovery rules

1. Start from an empty store.
2. Only **committed** transactions count. An aborted transaction changes nothing. A transaction with no `COMMIT` or `ABORT` was still running at the crash, and also changes nothing.
3. A committed transaction's writes take effect all at once, at its `COMMIT` record. Committed transactions are applied in the order of their `COMMIT` records, not their `BEGIN` records.
4. Within a transaction, its `PUT`/`DEL` records apply in log order, so a later write to the same key wins. `DEL` of a key that isn't present is a no-op.

`"state"` maps every key present after recovery to its value (string). The order of keys in the dict doesn't matter.

## Constraints

- Up to 10,000 log records.

## Example 1

```python
recover([
    "1 BEGIN t1", "2 PUT t1 user:7 alice", "3 BEGIN t2", "4 PUT t2 user:7 bob",
    "5 PUT t2 cart:7 3", "6 COMMIT t2", "7 DEL t1 cart:7", "8 COMMIT t1",
    "9 BEGIN t3", "10 PUT t3 user:9 carol", "11 ABORT t3", "12 BEGIN t4",
    "13 PUT t4 user:9 dave"], [])
# -> {"state": {"user:7": "alice"}, "answers": []}
```

`t2` commits first (LSN 6): `user:7 = bob`, `cart:7 = 3`. Then `t1` commits (LSN 8): its writes, though logged earlier than some of `t2`'s, now apply on top, so `user:7 = alice` and `cart:7` is removed. `t3` aborted, and `t4` never finished.

## Example 2

```python
recover(["1 BEGIN a", "2 PUT a k v1", "3 DEL a k", "4 PUT a k2 x",
         "5 DEL a missing", "6 COMMIT a"], [])
# -> {"state": {"k2": "x"}, "answers": []}
```

When this level passes, open `level2.md`.
