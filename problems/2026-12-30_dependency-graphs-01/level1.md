# Durable Agent Workflow Orchestrator — Level 1 of 4

You work on the runtime team of a durable-execution platform for AI agents. Customers describe an agent's work as a **workflow**: a set of **steps** (an LLM call, a tool call, a human approval, a code-sandbox run) where some steps must wait for others to finish. The platform's **orchestrator** decides which step runs on which worker and when. `THEORY.md` explains durable execution; you won't need it until later levels, but it gives the big picture.

You're writing a deterministic model of the orchestrator's scheduling core. Time is simulated: an integer clock in milliseconds that starts at 0, no real waiting.

## Signature

```python
def orchestrate(config: dict, workflow: list[str], history: list[str]) -> dict:
```

At this level `config` is `{"workers": W}` with `1 ≤ W ≤ 1000`, and `history` is always `[]`.

## The workflow

`workflow` is the workflow definition as raw text, one string per line. Split each line on runs of whitespace (spaces and tabs; leading and trailing whitespace is ignored).

- A line with no tokens, or whose first token starts with `#`, is a comment: skip it.
- Every other line declares one step:

  ```
  STEP <id> <kind> <field> <field> ...
  ```

  `<id>` is made of lowercase letters, digits and `-`. `<kind>` is a lowercase word such as `llm` or `tool`; it is informational at this level. The fields are `key=value` pairs **in any order**:
  - `dur=<d>` (required): the step takes `d` ms to run, `1 ≤ d ≤ 10,000`.
  - `after=<id>,<id>,...` (optional): the step may only start once every listed step has finished. No id is listed twice.

The input is well-formed: ids are unique, every id in an `after` list is declared somewhere in the workflow (possibly on a later line), and lines are in no particular order.

## Scheduling

There are `W` identical workers; each runs one step at a time. A step is **ready** once every step in its `after` list has finished (a step with no `after` is ready at time 0).

Process time instants in increasing order. At each instant `t`:

1. Every step whose run ends at `t` finishes, freeing its worker. A step started at `s` with duration `d` ends at `s + d`.
2. Steps whose dependencies are now all finished become ready.
3. **Dispatch**: while a worker is free and some step is ready, start the ready step with the **smallest id** (plain string comparison, so `"s10" < "s9"`). It starts at `t`.

Workers never sit idle while a step is ready. The run ends when nothing is running and nothing more can start.

## Output

```python
{"status": "COMPLETED", "makespan": M, "steps": {id: [start, end], ...}}
```

`steps` has an entry for every step. `makespan` is the time the last step ended (0 for a workflow with no steps).

If the dependencies contain a cycle (including a step that lists itself), the workflow can't run: return `{"error": "CYCLE"}` instead.

## Constraints

- Up to 5,000 workflow lines; at most 200,000 `after` entries in total.

## Example 1

```python
orchestrate({"workers": 2},
            ["# research agent v3",
             "STEP plan llm dur=3",
             "STEP search-web tool dur=4 after=plan",
             "STEP search-docs tool dur=2 after=plan",
             "",
             "STEP read-db tool dur=5",
             "STEP draft llm after=search-web,search-docs,read-db dur=3"], [])
# -> {"status": "COMPLETED", "makespan": 12,
#     "steps": {"plan": [0, 3], "read-db": [0, 5], "search-docs": [3, 5],
#               "search-web": [5, 9], "draft": [9, 12]}}
```

At 0, `plan` and `read-db` are ready and both workers take them. At 3, `plan` finishes and both searches become ready, but only one worker is free: `search-docs` wins on id. At 5 the other worker frees up for `search-web`; `draft` waits for it.

## Example 2

```python
orchestrate({"workers": 4},
            ["STEP a llm dur=1 after=c", "STEP b tool dur=1 after=a",
             "STEP c tool dur=1 after=b", "STEP d tool dur=1"], [])
# -> {"error": "CYCLE"}
```

When this level passes, open `level2.md`.
