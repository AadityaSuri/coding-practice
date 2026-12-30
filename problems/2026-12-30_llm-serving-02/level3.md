# Level 3 of 3 — Priorities and cancellation

The engine is shared by interactive chat (latency-sensitive) and offline batch jobs. Requests now carry a priority, and clients can hang up.

## Priorities

Arrival lines may carry one more field, `prio=<p>`, with `p` from 0 to 9; **0 is the most urgent**. A line without it has priority 5. A `prio` value that isn't a string of ASCII digits between 0 and 9 makes the line malformed (and a repeated `prio` key does too, as for any key).

The waiting queue is no longer first-come-first-served. Admission always takes the waiting request with the **lowest `prio` value**; among requests with equal priority, the level-1 queue order applies. Priorities only affect admission: running requests are never preempted, and step 3's in-progress prefill order is still admission order.

## Cancellation

A new line type:

```
CANCEL <step> <request_id>
```

It must have exactly 3 tokens and a step of ASCII digits (`≤ 1,000,000`), otherwise it is malformed and skipped. Effects:

- A **waiting** request is removed from the queue and will never run. It reports `[-1, -1]`.
- A **running** request leaves the batch and frees its slot. It reports `[first_token_step, -1]`, where the first-token step is −1 if it hadn't produced one yet. Its prefill progress is discarded.
- A CANCEL for an id that no well-formed arrival line declares, for a request whose arrival step is later than the cancel step, or for a request that was already cancelled, is ignored.

Cancels at the same step apply in log order, after that step's arrivals have joined the queue.

The simulation ends when every request has finished or been cancelled.

Some details are intentionally left unspecified. Ask the interviewer (press `i` in the TUI) when something isn't pinned down.

## Constraints

- Up to **100,000** log lines; the arrival guarantees from level 1 still hold.
- Bursts are common: tens of thousands of requests can be waiting at once.

## Example 1

```python
schedule({"max_batch": 1, "token_budget": 10},
         ["ARRIVE 0 batch-1 prompt=4 output=3 prio=7",
          "ARRIVE 1 batch-2 prompt=4 output=1 prio=7",
          "ARRIVE 1 chat-1 prompt=4 output=2 prio=1",
          "ARRIVE 2 chat-2 prompt=4 output=1",
          "CANCEL 3 batch-2",
          "CANCEL 4 nobody"])
# -> {"batch-1": [0, 2], "batch-2": [-1, -1], "chat-1": [3, 4], "chat-2": [5, 5]}
```

`batch-1` holds the only slot until step 2. When it frees, `chat-1` (priority 1) goes ahead of `chat-2` (default 5) and of `batch-2` (7), which is cancelled while still waiting. `nobody` is unknown.

## Example 2

```python
schedule({"max_batch": 2, "token_budget": 6},
         ["ARRIVE 0 p prompt=2 output=9", "ARRIVE 0 q prompt=2 output=2 prio=2",
          "CANCEL 3 p", "CANCEL 1 later", "ARRIVE 2 later prompt=1 output=1"])
# -> {"p": [0, -1], "q": [0, 1], "later": [2, 2]}
```

`q` is admitted before `p` at step 0, but both fit. `p` is cancelled mid-decode. The cancel for `later` comes before its arrival, so it is ignored.
