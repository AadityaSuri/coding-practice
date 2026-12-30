# Level 3 of 4 — Membership churn and replica sets

No new features. These tests have few nodes with small weights, R up to 5, and a lot of joining, leaving and re-joining, including nodes that leave and come back and LEAVE/JOIN commands that should be rejected. Replica sets are queried heavily: check them against the walk described in `level1.md`, especially when one node's vnodes are scattered between other nodes' vnodes.

When this level passes, open `level4.md`.
