# Monthly Invoice Engine — Level 1 of 4

You're building the piece of a payments platform that computes what each customer owes at the end of a billing month. Over the next levels it will grow to handle mid-month plan changes and usage-based products. For now, customers only hold flat-rate subscriptions for the whole month.

## Signature

```python
def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
```

All four arguments are lists of comma-separated records. At this level, `changes`, `products` and `usages` are always empty; later levels give them meaning.

## Input

Each entry of `subscriptions` is

```
user_id,subscription_id,monthly_price
```

- `user_id` and `subscription_id` are non-empty strings of letters, digits and `_`.
- `monthly_price` is a non-negative integer, in cents.
- A user can hold several subscriptions. A `subscription_id` identifies a subscription within its user, so different users may reuse the same id, but no `(user_id, subscription_id)` pair appears twice.
- Records are in no particular order.

## Output

A dict mapping every `user_id` that appears in `subscriptions` to the total amount owed for the month, in cents. A subscription held for the whole month is charged its full `monthly_price`.

## Constraints

- `len(subscriptions)` ≤ 50,000
- `0 ≤ monthly_price ≤ 1,000,000`

## Example 1

```python
compute_bills(
    ["alice,basic,1000", "alice,storage,250", "bob,pro,4999"],
    [], [], [])
# -> {"alice": 1250, "bob": 4999}
```

## Example 2

```python
compute_bills(["carol,team,0"], [], [], [])
# -> {"carol": 0}
```

A user is listed even if they owe nothing.

When this level passes, open `level2.md`.
