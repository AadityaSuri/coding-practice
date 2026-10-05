# Level 3 of 4 — Usage-based products

On top of subscriptions, customers now pay for metered products such as API calls or storage, with tiered (graduated) pricing.

## Input

`products` has one entry per pricing tier:

```
product_id,tier_max,unit_price
```

- `tier_max` is a positive integer or the literal string `inf`.
- `unit_price` is a non-negative integer, in cents per unit.
- A product's tiers may appear in any order, interleaved with other products' tiers.

`usages` has entries

```
user_id,product_id,units
```

where `units` is a non-negative integer.

## Pricing

Sort a product's tiers by `tier_max`. The first tier covers units 1 through its `tier_max`. Each later tier covers units from the previous `tier_max` + 1 through its own `tier_max`. Every unit is charged the `unit_price` of the tier it falls in. This is graduated pricing: crossing into a higher tier doesn't reprice the earlier units.

**Tiering applies to a user's total usage of a product for the month.** Add up all of a user's `usages` records for the same product first, then price the sum.

## Output

The dict now contains every user who appears in `subscriptions` or in `usages`. A user's total is their subscription charges (as in level 2) plus their usage charges for every product. Users who appear only in `usages` have no subscription charges.

## Guarantees

- Each product has at least one tier, distinct `tier_max` values, and exactly one tier with `tier_max = inf`.
- Every `product_id` in `usages` appears in `products`.
- `len(products)` ≤ 1,000, `len(usages)` ≤ 50,000, `units` ≤ 1,000,000, `unit_price` ≤ 10,000.

## Example 1

```python
compute_bills(
    ["alice,basic,1000"],
    [],
    ["api,inf,1", "api,1000,3", "api,5000,2", "storage,inf,10"],
    ["alice,api,700", "alice,api,700", "bob,storage,3", "alice,storage,0"])
# -> {"alice": 4800, "bob": 30}
```

`api` tiers: units 1-1000 at 3, 1001-5000 at 2, 5001 and up at 1. Alice used 1400 `api` units in total, which costs 1000 × 3 + 400 × 2 = 3800 (pricing each 700 separately would give 4200, which is wrong). Her storage costs 0, and her subscription 1000. Bob only has usage: 3 × 10 = 30.

## Example 2

```python
compute_bills(
    [], [],
    ["api,inf,1", "api,1000,3", "api,5000,2"],
    ["carl,api,1000", "dee,api,1001", "eve,api,6000"])
# -> {"carl": 3000, "dee": 3002, "eve": 12000}
```

Eve: 1000 × 3 + 4000 × 2 + 1000 × 1 = 12000.

When this level passes, open `level4.md`.
