# Level 2 of 3 — Daily goals and streaks

Participants can now set a daily step goal, and the app shows their longest streak of days on which they hit it.

## Goals

Each entry of `goals` is

```
user_id,goal
```

- `goal` is an integer, `1 ≤ goal ≤ 1,000,000`.
- A user appears at most once in `goals`. A user with a goal may have no readings, and users with readings may have no goal.
- `goals` is in no particular order.

A user **meets their goal** on a day when their daily total for that day is ≥ their goal. Days with no readings have a daily total of 0, so they never meet a goal.

## New query

| query | answer |
|---|---|
| `STREAK user_id` | the length of the longest run of consecutive days on which the user met their goal every day; 0 if they never met it; −1 if the user has no goal |

The earlier queries behave exactly as before.

## Constraints

- Up to 10,000 readings, 10,000 goals and 10,000 queries.

## Example 1

```python
step_report(
    ["ana,1,8000", "ana,2,3000", "ana,2,5500", "ana,3,9000",
     "ana,5,12000", "ana,6,10000", "ben,2,20000"],
    ["ana,8000", "cleo,5000"],
    ["STREAK ana", "STREAK cleo", "STREAK ben", "DAY ana 2"])
# -> [3, 0, -1, 8500]
```

Ana's daily totals are 8000, 8500 and 9000 on days 1-3, so she meets her goal on each of them (8000 exactly counts). Day 4 has no readings, which breaks the streak, and days 5-6 form a streak of 2. Her longest is 3. Cleo has a goal but no readings. Ben has no goal.

When this level passes, open `level3.md`.
