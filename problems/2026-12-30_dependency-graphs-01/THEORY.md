# Durable execution: event histories, replay, retries and leases

A short primer on how runtimes such as Temporal, Restate or AWS Step Functions keep a long-running workflow alive across crashes. AI-agent platforms use the same idea: an agent run that makes forty LLM and tool calls over ten minutes must not start over (and pay for every call again) because one process restarted.

## Workflows and activities

A durable runtime splits a program into two kinds of code:

- The **workflow** is the coordination logic: "first plan, then search and browse in parallel, then answer". It decides *what* runs next. It must be **deterministic**: given the same inputs and the same results of earlier steps, it makes the same decisions.
- **Activities** are the steps that touch the outside world: an LLM call, an HTTP request, a database write. They can be slow, can fail, and may not be safe to run twice. Workers pick them up and run them.

The **orchestrator** sits between the two. It tracks which activities are ready (all their dependencies done), hands them to free workers, and records everything that happens.

## The event history

Every decision and every outcome is appended to an **event history** before anything acts on it. The history is the source of truth; the orchestrator's in-memory state is just a cache of it. Here is a booking workflow (different from the problem's data) with three activities: `quote`, then `hold-seat` and `hold-hotel` in parallel.

```text
   # time   event       activity    attempt
 ┌──┬─────┬───────────┬────────────┬───────┐
 │ 0│   0 │ STARTED   │ quote      │   1   │
 │ 1│  40 │ COMPLETED │ quote      │   1   │  ← result: price 412 EUR
 │ 2│  40 │ STARTED   │ hold-seat  │   1   │
 │ 3│  40 │ STARTED   │ hold-hotel │   1   │
 │ 4│  55 │ HEARTBEAT │ hold-hotel │   1   │
 │ 5│  61 │ FAILED    │ hold-seat  │   1   │  ← airline API returned 503
 │ 6│  70 │ HEARTBEAT │ hold-hotel │   1   │
 └──┴─────┴───────────┴────────────┴───────┘
                     ✕ orchestrator crashes at 75
```
*The log is append-only and ordered; a crash loses memory, never history.*

## Replay instead of re-execution

When a new orchestrator process takes over, it does not re-run `quote`. It **replays** the history: it walks the events in order and rebuilds its state, feeding recorded results back to the workflow logic as if the activities had just returned them. Only work that has no recorded outcome is scheduled again.

```text
  before the crash (1 column = 5 ms)

  time        0       40  61 75
              │       │   │  │
  quote       ████████              COMPLETED @40
  hold-seat           ████✕         FAILED @61
  hold-hotel          ███████?      no outcome yet
                             ✕ orchestrator crash @75

  after the restart at 90
  quote       replayed: done @40, not re-run
  hold-seat   retry once its backoff has passed
  hold-hotel  in flight: is its worker still alive?
```
*Replay rebuilds state from recorded facts. The 40 ms quote call is never paid for twice.*

Recorded results win over anything the current code would predict. If `quote` "should" take 30 ms but the history says it completed at 40, it completed at 40.

## Nondeterminism errors

Replay only works if the workflow code makes the same decisions it made the first time. Suppose a developer redeploys the booking workflow with a new rule: "run `fraud-check` before `hold-seat`". Replaying the old history, the runtime sees `STARTED hold-seat` at line 2, but under the new code `hold-seat` can't start until `fraud-check` has completed, and the history has no such event. The code and the history disagree about the past, so the runtime cannot tell what the correct current state is.

Durable runtimes refuse to continue in that case and report a **nondeterminism error** pointing at the first history event that the current code can't explain. Two common shapes:

- the history mentions an activity the new code doesn't have (renamed or deleted);
- the history shows an activity starting before something the new code says it must wait for.

Changes that don't alter past decisions are safe: a different timeout, a new activity that nothing already-run depends on.

## Retries with exponential backoff

A failed activity attempt is usually retried. A **retry policy** has a maximum number of attempts and a backoff schedule. Exponential backoff doubles the wait after each failure, up to a cap, so a struggling dependency isn't hammered:

| failed attempt k | base 100 ms, cap 500 ms: wait = min(100 × 2^(k−1), 500) |
|---|---|
| 1 | 100 |
| 2 | 200 |
| 3 | 400 |
| 4 | 500 (capped) |

During backoff the activity holds no worker; it is simply not ready yet. After the last allowed attempt fails, the activity has failed for good, and everything downstream of it can never run, so the runtime cancels it. Independent branches are unaffected.

## Leases, heartbeats and timeouts

When a worker takes an activity, it gets a **lease**: "this attempt is mine until time X". Long activities **heartbeat** to renew it. If heartbeats stop, the orchestrator can't distinguish a crashed worker from a slow one, so it waits until the lease runs out and then declares the attempt lost. A lost attempt counts as a failed attempt and goes through the retry policy like any other failure.

```text
  lease length 20, attempt started at 40

  time     40             55             70                  90
           │              │              │                   │
  events   STARTED        HEARTBEAT      HEARTBEAT
  lease                                  ├───────────────────┤
                                         70 + 20 = 90

  restart at 85: 85 < 90  → lease live, worker presumed running
  restart at 90: 90 ≥ 90  → lease expired, attempt is lost
```
*A lease is measured from the latest heartbeat (or the start), not from the original start time.*

A live lease means the worker is still out there doing the work, so the new orchestrator must count that worker as busy and wait for its result. An expired lease frees the activity for a new attempt.

## Worked example: resuming the booking workflow

Policy: max 3 attempts, base 100, cap 500, lease 20, durations quote 30, hold-seat 25, hold-hotel 40. The new orchestrator starts at 90.

| activity | history says | state at 90 |
|---|---|---|
| quote | COMPLETED @40 | done at 40 (replayed) |
| hold-seat | FAILED attempt 1 @61 | backoff 100 → ready at 161 |
| hold-hotel | in flight, last heartbeat 70 | 70 + 20 = 90 ≤ 90 → lost at 90 |

So at 90 `hold-hotel` attempt 1 is a failure (backoff 100 → ready at 190), and `hold-seat` attempt 2 starts at 161. If the restart had been at 85 instead, `hold-hotel` would still be running on its worker and its result would arrive when its 40 ms are up.

## Pitfalls

- Don't re-run activities that already have a recorded outcome; that is the whole point.
- A retry can't begin while the orchestrator is down: a backoff that ended during the outage is ready at the restart, not in the past.
- A lost attempt uses up an attempt number.
- Check the history against the *current* code before acting on it, and report the first event that doesn't fit.
- At scale, don't rescan every activity to find ready ones after each event: track how many unfinished dependencies each one still has.

## Vocabulary

- **workflow / activity (step)**: coordination logic / a unit of side-effecting work.
- **attempt**: one try at running an activity; attempts are numbered from 1.
- **event history**: the append-only log of starts, heartbeats, completions and failures.
- **replay**: rebuilding state from the history instead of re-executing.
- **lease / heartbeat**: a worker's time-limited claim on an attempt / its renewal.
- **nondeterminism error**: the current code can't reproduce the recorded history.
