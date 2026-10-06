# Hints for Monthly Invoice Engine

Each hint lowers this problem's score.

## Hint 1 (level 1, Oct 05 02:12)

Your function body is just `pass`, so it currently returns `None` instead of a dict. Before worrying about the billing math, how would you walk through each entry in `subscriptions` to pull out the three fields it contains, and what should happen the first time you see a `user_id` you haven't encountered yet versus a later time you see the same one again?

## Hint 2 (level 2, Oct 05 19:34)

**Key idea:** treat each user's subscriptions as a timeline, not a single price.

Your `user_sub_cost[user][sub_id]` keeps only a price, so it can't say *since when* that price applied. That start day is what you need to compute a segment's length. Track the current `(price, start_day)` per held subscription, and finalize a segment (and round it) when a change ends it. Whatever is still held at day 30 closes out the same way.

Two things to watch:
- `changes` arrives unordered, so group it by user and process it in day order.
- Prices are strings in your dict. For "halves round up", use integer arithmetic. Floats and Python's `round()` (banker's rounding) will break Example 3.
