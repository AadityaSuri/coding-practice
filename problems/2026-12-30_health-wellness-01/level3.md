# Level 3 of 3 — Daily leaderboard

The challenge now shows each participant where they placed on a given day, and the report has to cope with whole-company challenges.

## New query

| query | answer |
|---|---|
| `RANK user_id day` | the user's place on that day's leaderboard; −1 if the user has no readings on `day` |

A day's leaderboard includes every user with at least one reading on that day, including readings of 0 steps. A user's place is

```
1 + (number of users on that day's leaderboard whose daily total is strictly greater than theirs)
```

So users with equal totals share a place, and the next place is skipped: totals 900, 700, 700, 500 get places 1, 2, 2, 4.

The earlier queries behave exactly as before.

## Constraints

This level raises the scale:

- Up to **50,000 readings**, 50,000 goals and **50,000 queries**, any mix of query types.
- A single day can have tens of thousands of users on its leaderboard, and many queries may ask about the same day.

## Example 1

```python
step_report(
    ["ana,7,9000", "ben,7,12000", "cleo,7,9000", "dev,7,0",
     "ana,8,3000", "ben,8,1000", "ben,8,2500"],
    [],
    ["RANK ben 7", "RANK ana 7", "RANK cleo 7", "RANK dev 7",
     "RANK ana 8", "RANK ben 8", "RANK cleo 8", "RANK zed 7"])
# -> [1, 2, 2, 4, 2, 1, -1, -1]
```

On day 7 Ben leads with 12000. Ana and Cleo tie at 9000 and share place 2, and Dev (0 steps, but he has a reading) is 4th. On day 8 Ben's two uploads add up to 3500, which beats Ana's 3000. Cleo has no reading on day 8, and Zed has no readings at all.
