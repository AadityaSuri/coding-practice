# Level 4 of 4 — A messy usage feed

Usage records now come from an at-least-once event pipeline: some are retried duplicates and some are garbage. Records also arrive with stray whitespace.

## Whitespace (all four lists)

Any field in any record may have spaces or tabs around it, e.g. `" alice , basic ,1000 "`. Strip each field before using it. No field contains whitespace in the middle.

## Event ids (`usages`)

A usage record may have an optional fourth field:

```
user_id,product_id,units,event_id
```

Event ids are globally unique per real event, so a repeated event id is a retry of the same event. Process `usages` **in list order**. A valid record whose `event_id` was already used by an earlier **counted** record is a duplicate and is skipped. Records without an event id are always counted. If the fourth field is empty after stripping (e.g. `"alice,api,2,"`), the record has no event id.

## Malformed usage records

A usage record is malformed, and ignored completely, if any of these hold:

- it doesn't have exactly 3 or 4 comma-separated fields
- `user_id` or `product_id` is empty after stripping
- `units`, after stripping, is not a non-empty string of ASCII digits `0-9` (so `-5`, `3.5`, `1e3` and the empty string are all invalid; leading zeros like `007` are fine and mean 7)
- `product_id` doesn't appear in `products`

The malformed check comes first. A malformed record doesn't count as a use of its event id, so a later valid record with the same id is still counted.

## Output

A user appears in the result if they appear in `subscriptions` or in at least one **counted** usage record. Users who only appear in malformed or duplicate records are not listed.

`subscriptions`, `changes` and `products` are otherwise well-formed, with the same guarantees as before.

## Example 1

```python
compute_bills(
    [" alice , basic , 1000 "],
    [],
    ["api, inf, 1"],
    ["alice,api,10,evt_1", "alice,api,10,evt_1", "alice,api,-5", "alice,api,5,evt_2",
     "bob,api,abc", "alice, api ,3", "alice,storage,9", "alice,api,4,evt_2,extra", "alice,api,2,"])
# -> {"alice": 1020}
```

Counted records: 10 (evt_1), 5 (evt_2), 3 (no id), 2 (empty id), for a total of 20 units at 1 cent. The second evt_1 is a duplicate. `-5` and `abc` are malformed, `storage` is an unknown product, and the 5-field record is malformed. Bob only appears in a malformed record, so he isn't listed.

## Example 2

```python
compute_bills(
    [], [], ["api,inf,1"],
    ["carl,api,x,evt_9", "carl,api,7,evt_9", "dee,api,7,evt_9"])
# -> {"carl": 7}
```

The first record is malformed, so it doesn't use up `evt_9`. The second is counted, and the third is a duplicate (event ids are global, whatever the user).
