# Level 2 of 4 — Tiny rings: collisions and wrap-around

No new features. This level's tests use very small rings (`ring_size` from 1 to a few hundred), so many vnodes share a position and many keys sit past the last vnode and wrap around. Re-read the ring ordering and ownership rules in `level1.md`, and check that JOIN/LEAVE move counts agree with what OWNER would report before and after.

When this level passes, open `level3.md`.
