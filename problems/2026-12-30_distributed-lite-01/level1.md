# Blob Cache Shard Router — Level 1 of 4 (bug squash)

Your team runs the cache tier in front of a blob store: model weights, container layers and dataset shards are fetched through a fleet of cache nodes. Every client library embeds a **shard router** that decides, for any blob key, which cache node owns it and which nodes hold its replicas. The router uses consistent hashing with weighted virtual nodes, so adding or removing one cache node only moves a small slice of keys.

`solution.py` holds the router a teammate wrote. It runs, it passes the examples below, and it is wrong in several places. **Your job is to find and fix the bugs.** This file is the complete specification of how the router must behave; levels 2-4 add no new features, only tests that concentrate on different areas.

## Signature

```python
def route(ring_size: int, replicas: int, commands: list[str]) -> list:
```

- `ring_size`: the ring has positions `0, 1, ..., ring_size − 1`; `1 ≤ ring_size ≤ 2³²`.
- `replicas`: R, the replica-set size, `1 ≤ R ≤ 5`.
- `commands`: the command log, processed in order. Returns one output per valid command, in order.

## The hash

Every position comes from this function (characters are ASCII, `ord` is the character code):

```python
def ring_hash(text, ring_size):
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) % 2**32
    h = (h * 2654435761) % 2**32
    h = h ^ (h >> 15)
    return h % ring_size
```

A key's position is `ring_hash(key, ring_size)`.

## The ring

- A node that joins with weight `w` gets `w` virtual nodes ("vnodes") with indices `0 .. w − 1`. Vnode `i` of node `N` sits at position `ring_hash(N + "#" + str(i), ring_size)`; for example vnode 2 of `cache-a` is hashed from the text `cache-a#2`.
- The ring orders all live vnodes by **(position, node name, vnode index)** ascending. Node names compare as plain strings (by character code). Different vnodes may share a position, even vnodes of the same node; this ordering decides between them.
- The **owner** (primary) of a key at position `p` is the first vnode in ring order whose position is `≥ p`. If no vnode has position `≥ p`, it wraps around: the owner is the first vnode in ring order. The owning node is that vnode's node.
- The **replica set** of a key: start at the owner vnode and walk forward through the ring order (wrapping from the last vnode to the first), collecting each vnode's node if it isn't already collected, until R distinct nodes are collected or every live node has been collected. The list is in collection order, so it always starts with the owner. Walking never visits the same vnode twice.

## Commands

| command | effect | output |
|---|---|---|
| `JOIN node weight` | the node joins with `weight` vnodes, `1 ≤ weight ≤ 200` | number of tracked keys that move (see below); −1 if `node` is already live (nothing changes) |
| `LEAVE node` | the node and all its vnodes leave; it may join again later, with any weight | number of tracked keys that move; −1 if `node` is not live |
| `TRACK key` | adds `key` to the tracked set (the keys the operator watches during a rebalance); tracking a key twice has no extra effect | the number of distinct tracked keys |
| `OWNER key` | — | the owning node's name; `"NONE"` if no node is live |
| `REPLICAS key` | — | the replica set as a list of node names; `[]` if no node is live |

A tracked key **moves** when its owner node after the JOIN/LEAVE differs from its owner node before. "No owner" (an empty ring) counts as an owner here, so the first JOIN into an empty ring moves every tracked key, and so does the LEAVE that empties the ring. Only owners count, not replica sets. Tracked keys never get untracked.

## Parsing

Commands come from an operator console and an automation script, so the log is a little messy:

- Tokens are separated by any run of spaces and/or tabs; leading and trailing whitespace is ignored.
- A line that is empty or whitespace-only, or whose first token starts with `#`, is a comment: skip it, no output.
- Command words are exactly `JOIN`, `LEAVE`, `TRACK`, `OWNER`, `REPLICAS` (case-sensitive).
- Node names and keys are non-empty tokens of the characters `A-Z a-z 0-9 _ . : -`.
- `weight` is written in decimal digits only (leading zeros allowed, so `007` is 7).
- Any other line is **malformed** and is skipped with no output: unknown command word, wrong number of tokens, a node name or key with other characters, or a weight that isn't digits or is outside 1..200. A skipped line changes nothing.

## Constraints

- Up to 100,000 commands, each at most 200 printable ASCII characters (tabs allowed).
- At most 300 valid JOIN/LEAVE commands in total; the total weight of live nodes never exceeds 20,000.
- At most 50,000 distinct tracked keys.

## Example 1

```python
route(1000, 2, [
    "JOIN cache-a 3", "TRACK user:42", "TRACK img:cat.png", "TRACK cart:1",
    "JOIN cache-b 3", "OWNER user:42",
    "# cache-c comes up after its warm-up",
    "JOIN cache-c 3", "OWNER user:42", "REPLICAS img:cat.png", "REPLICAS cart:1",
    "JOIN cache-d 0", "OWNER", "LEAVE cache-c", "OWNER user:42"])
# -> [0, 1, 2, 3, 1, "cache-b", 1, "cache-c",
#     ["cache-a", "cache-b"], ["cache-a", "cache-c"], 1, "cache-b"]
```

Vnode positions: `cache-a` at 440, 22, 468 (indices 0, 1, 2); `cache-b` at 607, 95, 767; `cache-c` at 135, 191, 527. Keys: `user:42` at 514, `img:cat.png` at 913, `cart:1` at 279.

- The first JOIN moves nothing because nothing is tracked yet. When `cache-b` joins, `user:42` (514) moves from `cache-a` to `cache-b`'s vnode at 607; the other two keys stay with `cache-a`, so the output is 1.
- `cache-c`'s vnode at 527 then takes `user:42` (another move of 1).
- `img:cat.png` at 913 is past the last vnode (767), so it wraps to `cache-a`'s vnode at 22; the walk continues to 95 (`cache-b`).
- `cart:1` at 279 lands on `cache-a`'s vnode at 440; the next vnode (468) is also `cache-a`, so it is skipped and the walk reaches `cache-c` at 527.
- `JOIN cache-d 0` (weight out of range) and the bare `OWNER` are malformed and produce no output. When `cache-c` leaves, `user:42` goes back to `cache-b`.

## Example 2

```python
route(64, 3, ["OWNER job:7", "REPLICAS job:7", "TRACK job:7", "TRACK job:7",
              "LEAVE ghost", "JOIN solo 1", "JOIN solo 2", "REPLICAS job:7"])
# -> ["NONE", [], 1, 1, -1, 1, -1, ["solo"]]
```

The ring starts empty. Tracking `job:7` twice still leaves one tracked key. `JOIN solo 1` moves it from "no owner" to `solo`. `solo` is already live, so the second JOIN is rejected. With one live node, the replica set has one entry even though R is 3.

When this level passes, open `level2.md`.
