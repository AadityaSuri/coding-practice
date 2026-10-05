# Level 2 of 4 — Mid-month plan changes

Customers can now switch plans during the month, and the bill is prorated.

## Input

`changes` now has entries of the form

```
user_id,old_subscription_id,new_subscription_id,new_monthly_price,day
```

Meaning: at the start of day `day`, the user's subscription `old_subscription_id` ends and the subscription `new_subscription_id` begins at `new_monthly_price` cents per month.

## The month

The month has exactly **30 days**, numbered 0 to 29. Day `t` in a change refers to the boundary at the *start* of day `t`, so `0 ≤ day ≤ 30`. A change on day 0 means the old subscription was never billed. A change on day 30 takes effect after the month ends, so the new subscription contributes nothing.

A subscription from `subscriptions` is held from day 0. Every subscription is held until a change ends it, or until day 30.

## Billing

Each continuous period during which a user holds one subscription at one price is a **segment**. A segment covering `d` days at monthly price `p` costs

```
p * d / 30, rounded to the nearest cent, with halves rounded up
```

Round each segment separately, then add the segments up. A user's total is the sum over all their segments.

`new_subscription_id` may equal `old_subscription_id`: that's a price change on the same subscription, and it still splits it into two segments (rounded separately).

## Guarantees

- `changes` is **not** in chronological order.
- Every `user_id` in `changes` also appears in `subscriptions`.
- For any one user, no two changes have the same `day`.
- If you apply a user's changes in increasing `day` order, then at each change the user currently holds `old_subscription_id`, and `new_subscription_id` is either equal to `old_subscription_id` or not currently held by that user. An id that was ended earlier may be picked up again by a later change.
- `0 ≤ new_monthly_price ≤ 1,000,000`, and `len(changes)` ≤ 50,000.

## Example 1

```python
compute_bills(["alice,basic,3000"], ["alice,basic,pro,6000,10"], [], [])
# -> {"alice": 5000}
```

`basic` covers days 0-9: 3000 × 10 / 30 = 1000. `pro` covers days 10-29: 6000 × 20 / 30 = 4000.

## Example 2

```python
compute_bills(
    ["dan,basic,1000", "dan,addon,500"],
    ["dan,pro,basic,1000,25", "dan,basic,pro,2000,7", "dan,addon,addon,700,30"],
    [], [])
# -> {"dan": 2100}
```

In day order: on day 7, `basic` becomes `pro` at 2000. On day 25, `pro` goes back to `basic` at 1000. On day 30, `addon` changes price, but the month is already over.

| segment | days | cost |
|---|---|---|
| basic @ 1000 | 0-6 (7 days) | 233.33 → 233 |
| pro @ 2000 | 7-24 (18 days) | 1200 |
| basic @ 1000 | 25-29 (5 days) | 166.67 → 167 |
| addon @ 500 | 0-29 (30 days) | 500 |
| addon @ 700 | none | 0 |

## Example 3

```python
compute_bills(["erin,mini,3"], ["erin,mini,mini,3,5"], [], [])
# -> {"erin": 4}
```

Two segments: 3 × 5 / 30 = 0.5 → 1, and 3 × 25 / 30 = 2.5 → 3. Rounding each segment separately matters: the unsplit month would have cost 3.

When this level passes, open `level3.md`.
