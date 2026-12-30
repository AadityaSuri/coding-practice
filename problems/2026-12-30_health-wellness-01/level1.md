# Step Challenge Sync Report — Level 1 of 3

You work on the backend of a workplace wellness app that runs step challenges. Participants wear fitness bands that sync with the app whenever their phone is nearby. One day of walking usually reaches the server in several uploads, each carrying the steps counted since the previous upload. Those uploads arrive in no particular order.

At the end of a challenge, the app runs a batch report: it loads every upload and then answers a list of queries about it. You're writing that report.

## Signature

```python
def step_report(readings: list[str], goals: list[str], queries: list[str]) -> list[int]:
```

At this level `goals` is always empty.

## Readings

Each entry of `readings` is one upload:

```
user_id,day,steps
```

- `user_id` is a non-empty string of letters, digits and `_`.
- `day` is an integer day number of the challenge, `0 ≤ day ≤ 3650`.
- `steps` is an integer, `0 ≤ steps ≤ 100,000`: the steps counted in this upload.
- Readings are in no particular order. A user can have any number of readings for the same day.

A user's **daily total** for a day is the sum of `steps` over all their readings for that day. It is 0 for a day on which they have no readings.

## Queries

Each entry of `queries` is a command. Its parts are separated by single spaces:

| query | answer |
|---|---|
| `TOTAL user_id` | the sum of the user's steps over all days; 0 if they have no readings |
| `DAY user_id day` | the user's daily total for `day` (`0 ≤ day ≤ 3650`) |
| `BEST user_id` | the day with the user's highest daily total, choosing the earliest such day if several are tied; −1 if the user has no readings at all |

Return a list holding one integer answer per query, in query order. A query can name a user who has no readings.

## Constraints

- Up to 10,000 readings and 10,000 queries.

## Example 1

```python
step_report(
    ["maya,3,4000", "leo,3,7500", "maya,3,2500", "maya,5,6500", "leo,4,100"],
    [],
    ["TOTAL maya", "DAY maya 3", "BEST maya", "BEST leo", "TOTAL sam", "BEST sam", "DAY leo 5"])
# -> [13000, 6500, 3, 3, 0, -1, 0]
```

Maya walked 6500 steps on day 3 (two uploads) and 6500 on day 5. That's a tie, so `BEST maya` is the earlier day, 3. Sam has no readings.

## Example 2

```python
step_report(["kai,0,0"], [], ["BEST kai", "TOTAL kai"])
# -> [0, 0]
```

Kai has a reading, even though it carries zero steps, so `BEST kai` is day 0 rather than −1.

When this level passes, open `level2.md`.
