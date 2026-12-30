# Continuous-Batching Step Scheduler — Level 1 of 3

You're on the inference team of an LLM serving engine. The GPU runs the model in **steps** (one forward pass each). In every step, each request in the running **batch** does some work, and new requests can join the batch the moment a slot frees up, instead of waiting for the whole batch to drain. This is continuous (iteration-level) batching; `THEORY.md` explains the idea and the prefill/decode vocabulary if it's new to you.

Before changing the real scheduler, the team wants a deterministic simulator: feed it the gateway's request log and the engine config, and it reports, for every request, the step that produced its first output token and the step that produced its last one. You're writing that simulator.

## Signature

```python
def schedule(config: dict, log: list[str]) -> dict[str, list[int]]:
```

At this level `config` is `{"max_batch": B}` with `1 ≤ B ≤ 64`.

## The log

`log` is the gateway log, one string per line, copied raw from a file. Split each line on runs of whitespace (spaces and tabs; leading and trailing whitespace is ignored). Then:

- A line with no tokens, or whose first token starts with `#`, is skipped.
- An arrival line looks like

  ```
  ARRIVE <step> <request_id> prompt=<P> output=<O>
  ```

  `<step>` is the step at which the request reaches the scheduler. `<request_id>` is any token. After the id come `key=value` fields **in any order**: `prompt` is the number of prompt tokens, `output` the number of tokens the request will generate.
- Anything else is **malformed** and skipped: an unknown command (commands are case-sensitive), fewer than 3 tokens, a step that isn't a string of ASCII digits, a field that isn't exactly one `key=value` pair, an unknown key, a repeated key, a value that isn't a string of ASCII digits, a missing `prompt` or `output`, or `prompt`/`output` equal to 0.
- Lines are **not** in step order.

Guarantees for well-formed arrival lines: `0 ≤ step ≤ 1,000,000`, `1 ≤ P, O ≤ 10,000`, request ids are unique, and Σ (P + O) over all requests ≤ 1,000,000.

## The engine

Each request goes **waiting → running → finished**. At step `s`, in this order:

1. Requests whose arrival step is `s` join the back of the waiting queue.
2. **Work.** Every running request that already has its first token generates one more token. If that was its `O`-th token, it finishes at step `s`.
3. **Admission.** While the batch has a free slot and the waiting queue is non-empty, the request at the front of the queue joins the batch and runs its whole prefill in this step. Prefill produces the request's **first output token**, so its first-token step is `s`; if `O = 1`, it also finishes at step `s`.

The batch holds at most `B` requests. A request occupies its slot in every step from the one that admits it through the one in which it finishes, inclusive; the slot is free again from step `s + 1`. Admitted requests are never removed before they finish.

When nothing is running and nothing is waiting, the engine idles until the next arrival. The simulation ends when every request has finished.

Some details are intentionally left unspecified. Ask the interviewer (press `i` in the TUI) when something isn't pinned down.

## Output

A dict mapping every request id from a well-formed arrival line to `[first_token_step, finish_step]`.

## Constraints

- Up to 10,000 log lines.

## Example 1

```python
schedule({"max_batch": 2},
         ["ARRIVE 0 chat-a prompt=40 output=3",
          "ARRIVE 1 chat-b prompt=12 output=1",
          "   ",
          "# replayed from gateway log",
          "ARRIVE 1 chat-c output=2",
          "ARRIVE 2 chat-c prompt=7 output=2",
          "ARRIVE  5\tchat-d   output=2 prompt=9  "])
# -> {"chat-a": [0, 2], "chat-b": [1, 1], "chat-c": [2, 3], "chat-d": [5, 6]}
```

`chat-a` is admitted at step 0 (first token), then decodes at steps 1 and 2. `chat-b` takes the second slot at step 1 and finishes there, since it only needs one token. The first `chat-c` line has no `prompt`, so it is skipped; the second one arrives at step 2, when `chat-b`'s slot is free again. `chat-d` shows the field order and whitespace can vary.

## Example 2

```python
schedule({"max_batch": 1},
         ["ARRIVE 3 job-2 prompt=5 output=2", "ARRIVE 0 job-1 prompt=5 output=4",
          "arrive 1 job-3 prompt=5 output=1", "ARRIVE 2 job-4 prompt=5 output=1 temperature=7"])
# -> {"job-1": [0, 3], "job-2": [4, 5]}
```

`job-1` holds the only slot for steps 0-3. `job-2` arrives at step 3, while `job-1` is still producing its last token, so it waits one step. The other two lines are malformed (lower-case command, unknown key).

When this level passes, open `level2.md`.
