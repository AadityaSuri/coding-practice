# Level 4 of 4 — Production scale

No new features. The tests are at the full constraints from `level1.md`: up to 100,000 commands against a ring of up to 20,000 live vnodes, with tens of thousands of OWNER and REPLICAS lookups and up to 50,000 tracked keys. Each test must finish within the 3-second limit, so every lookup has to be much cheaper than a pass over the whole ring.
