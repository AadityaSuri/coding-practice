# Prefill, decode and continuous batching

A short primer on how an LLM server turns requests into GPU work. You don't need any ML background: everything here is about scheduling.

## Two phases of a request

A request to a language model has a **prompt** (P tokens of input) and produces **output** tokens one at a time.

- **Prefill.** The model reads the whole prompt. The GPU processes all P prompt tokens together in one forward pass (or a few, if it is split), and that pass already yields the first output token. Prefill is compute-heavy: its cost grows with P.
- **Decode.** Every further output token needs one more forward pass that processes just one new token for that request. A request with O output tokens needs O − 1 decode passes after its prefill.

So the first output token arrives at the end of the prefill, and each later token takes one more pass.

```text
  request r: P = 6 prompt tokens, O = 4 output tokens

  pass:            #1             #2         #3         #4
           ┌──────────────────┬──────────┬──────────┬──────────┐
  work     │ prefill 6 tokens │ decode 1 │ decode 1 │ decode 1 │
           └──────────────────┴──────────┴──────────┴──────────┘
  emits          token 1        token 2    token 3    token 4
                    ▲                                    ▲
               first token                          last token
```
*The prefill pass emits the first output token itself; O = 4 output tokens take 4 passes.*

Two latency numbers matter to users: **time to first token** (how long until the prefill completes) and **time per output token** (how fast the decodes after it come).

## Batching

One forward pass can serve many requests at once: the GPU stacks their tokens together, so a pass over 16 requests costs far less than 16 separate passes. The set of requests in a pass is the **batch**.

**Static batching** forms a batch, runs it until every member has finished, and only then starts the next batch. Short requests finish early and their slots sit idle while the longest one keeps going.

**Continuous batching** (also called iteration-level scheduling) re-decides the batch at every **step**, meaning every forward pass. A request that finished frees its slot, and a waiting request can take that slot at the very next step. The batch size cap (max_batch) comes from GPU memory: each running request keeps per-request state on the GPU.

```text
  max_batch = 2     step:      0    1    2    3    4    5
                             ┌────┬────┬────┬────┬────┬────┐
  slot 0                     │ A  │ A  │ C  │ C  │ C  │ ·  │
  slot 1                     │ B  │ B  │ B  │ B  │ D  │ D  │
                             └────┴────┴────┴────┴────┴────┘
  waiting before admission:   C,D  C,D   D    D    -    -
```
*A finishes at step 1, so C starts at step 2 instead of waiting for B; B's slot passes to D at step 4. A slot opens the step after its request finishes.*

## Token budgets and chunked prefill

A pass that mixes a 10,000-token prefill with 30 decodes takes as long as the prefill, so those 30 users see a long pause between two tokens. Servers therefore cap the tokens processed per step with a **token budget**:

- each decode in the step costs 1 token of budget;
- prefill costs 1 per prompt token processed.

**Chunked prefill** lets a long prompt use only part of the budget per step and continue in later steps. The request keeps its batch slot while partially prefilled, and its first token appears in the step that processes its last prompt token. Decodes are scheduled first in each step, so running requests keep a steady pace, and prefill uses what's left.

### Worked example

Budget 5 per step, max_batch 2. R1 is already decoding (needs 3 more tokens). R2 arrives with a 9-token prompt and 2 output tokens.

| step | R1 decode | R2 prefill this step | R2 prompt left | budget used | event |
|---|---|---|---|---|---|
| 0 | 1 | 4 | 5 | 5 | R2 admitted |
| 1 | 1 | 4 | 1 | 5 | |
| 2 | 1 | 1 | 0 | 2 | R1 finishes, R2's first token |
| 3 | - | decode 1 | 0 | 1 | R2 finishes |

Without chunking, R2's 9-token prefill would not fit a 5-token budget at all; with an unlimited budget, R1's step-0 token would wait for the whole prefill.

## Pitfalls

- The first output token comes from the prefill pass, not from a separate decode.
- A slot is occupied in the step where its request finishes; it is reusable from the next step.
- A partially prefilled request is running (it holds a slot) even though it has produced nothing yet.
- Steps are model passes, not wall-clock time; idle steps where nothing runs can be skipped.

## Vocabulary

- **step**: one forward pass of the engine.
- **batch / slot**: the set of running requests; max_batch slots in total.
- **prefill / decode**: processing the prompt / generating one further output token.
- **token budget**: the cap on prompt tokens plus decode tokens processed in one step.
- **chunked prefill**: splitting one request's prefill across several steps.
