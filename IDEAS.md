# Idea log

Scenario seeds for future problems, collected from public write-ups of practical, LLD and progressive coding rounds. They are inspiration only: problems must use their own scenario, wording and parameters, never a reproduction of a reported question.

The scheduled run appends new seeds after its research step and marks a seed `(used: <problem id>)` when a problem draws on it. Format: `- [theme] scenario seed — mechanisms — source`, where `theme` is a key of `THEMES` in `pick_next.py` and mechanisms use `SKILLS` tags where one fits.

## Seeds

- [kv-store] KV store with set/get/delete, then TTL, then backup/restore preserving remaining TTL, then rollback to a timestamp — hash maps, sorted versions + binary search — https://www.lodely.com/blog/anthropic-oa, https://www.techinterview.org/post/3233476263/how-to-pass-ramp-engineering-interview-loop/
- [kv-store] Time-travel KV: set with timestamp, get value as of time t; out-of-order writes — binary search over versions — https://igotanoffer.com/en/advice/openai-coding-interview
- [kv-store] Snapshotable set: take snapshot ids, iterate a snapshot while the live set keeps changing — versioned entries, binary search — https://prachub.com/companies/databricks/categories/coding-and-algorithms
- [kv-store] Persistent KV via append-only log with commit markers; replay after crash ignores torn/uncommitted writes; compaction — parsing, state machines — (user's Baseten round)
- [kv-store] KV store that also reports sliding-window average QPS — deques, sliding window — https://prachub.com/companies/databricks/categories/coding-and-algorithms
- [billing-ledger] Subscription billing with proration, tiered usage and a deduplicated feed — hash maps, sorting, simulation — (user's Stripe OA) (used: 2026-10-05_billing-ledger-01)
- [billing-ledger] Compute-credit ledger: grants with expiry, charges consume earliest-expiring credit first, out-of-order requests, balance at time t — heaps, sorted events — https://igotanoffer.com/en/advice/openai-coding-interview
- [billing-ledger] Corporate-card ledger with double-entry postings; idempotency keys stop double charges; reconcile against a bank statement — hash maps, sorting, two pointers — https://www.techinterview.org/post/3233476263/how-to-pass-ramp-engineering-interview-loop/
- [billing-ledger] Courier delivery cost tracker: per-driver hourly rates, deliveries as time intervals, total cost and cost paid so far, overlapping deliveries counted once — intervals, prefix sums — https://prachub.com/companies/rippling
- [billing-ledger] Group expense splitting with settle-up minimizing transfers (greedy on balances) — heaps, greedy — https://workat.tech/machine-coding/practice
- [billing-ledger] Currency conversion from a rate table; then best conversion path; then max amount obtainable — graphs-bfs-dfs, shortest-paths — https://prachub.com/companies/rippling
- [log-analytics] Reconstruct call stacks and exclusive time per function from enter/exit logs, multiple threads interleaved — stacks — https://prachub.com/companies/anthropic/categories/coding-and-algorithms?page=3
- [log-analytics] Convert periodic samples (stack snapshots) into begin/end event intervals — stacks, diffing — https://prachub.com/companies/anthropic/categories/coding-and-algorithms?page=3
- [log-analytics] Top-N error codes from an unbounded stream, then per time window, then with bounded memory — heaps, hash maps — (user's Apple round), https://www.techinterview.org/companies/datadog/
- [log-analytics] Multi-line event aggregator correlating lines by request id; malformed input, out-of-order lines, ids that never close — parsing, hash maps — https://www.techinterview.org/companies/datadog/
- [log-analytics] In-memory logger with composable text transforms and ordered keyword search — tries, hash maps — https://prachub.com/companies/rippling
- [rate-limiting] Logger rate limiter / hit counter over the last N seconds, then per-key, then hierarchical tenant/user limits — deques, sliding window — https://www.lodely.com/blog/anthropic-oa, https://prachub.com/companies/databricks/categories/coding-and-algorithms
- [rate-limiting] Domain-restricted crawler simulation with per-host request budget per second — graphs-bfs-dfs, simulation — https://www.techinterview.org/post/3233476263/how-to-pass-ramp-engineering-interview-loop/
- [caching] Bounded LRU, then TTL, then persistence of the cache across restarts — hash maps, linked lists — https://prachub.com/companies/anthropic/categories/coding-and-algorithms?page=3
- [scheduling] Job priority queue with cancellations and priority updates — heaps (lazy deletion) — https://dataford.io/interview-guides/stripe/software-engineer
- [scheduling] Task scheduler with due dates, priority tiebreaks, filtering, parent/child dependencies — heaps, trees, topological-sort — https://prachub.com/companies/rippling
- [scheduling] Meeting-room / GPU slot allocator: book, cancel, find earliest free slot of length k — intervals, sorted containers — https://igotanoffer.com/en/advice/openai-coding-interview
- [file-systems] Cloud storage simulation: create/list/read with metadata, then per-user quotas, then backup/restore — trees, hash maps — https://www.lodely.com/blog/anthropic-oa
- [file-systems] Unix `cd` with `..`, `.` and symlink resolution, cycle detection — stacks, graphs — https://igotanoffer.com/en/advice/openai-coding-interview
- [file-systems] Find duplicate files by content without loading everything: size bucket → partial hash → full hash — hash maps — https://prachub.com/companies/anthropic/categories/coding-and-algorithms?page=3
- [networking] IPv4/CIDR allow/deny rule matcher, first-match then longest-prefix-match — tries, bit manipulation — https://prachub.com/companies/databricks/categories/coding-and-algorithms
- [networking] IP address range iterator, resumable — iterators, bit manipulation — https://igotanoffer.com/en/advice/openai-coding-interview
- [event-streams] Merge k sorted event streams lazily; then dedup; then late events with a watermark — heaps — https://www.techinterview.org/post/3233476800/what-xai-coding-loop-builds/
- [event-streams] Resumable iterator over a dataset: pause, resume from a serialized token, skip, reset — state machines — https://igotanoffer.com/en/advice/openai-coding-interview
- [query-engines] Spreadsheet getCell/setCell with formulas, dependency recomputation, cycle detection — graphs-bfs-dfs, topological-sort, expression-parsing — https://igotanoffer.com/en/advice/openai-coding-interview
- [query-engines] In-memory table with INSERT and SELECT ... WHERE; then ORDER BY; then indexes — parsing, sorted containers — https://igotanoffer.com/en/advice/openai-coding-interview
- [rules-engines] Expense rules engine with rules as data; nested AND/OR/NOT; trip-level aggregate rules — expression trees, recursion — https://prachub.com/companies/rippling
- [encoding] Streaming RLE codec, then bit-packed integers, then a combined container format — bit manipulation, state machines — https://prachub.com/companies/databricks/categories/coding-and-algorithms
- [encoding] Trie-based tokenizer with longest-match selection over a vocabulary — tries — https://www.techinterview.org/post/3233476800/what-xai-coding-loop-builds/
- [games-engines] n×n tic-tac-toe engine with O(1) win detection, then forced-win detection — hash maps, BFS/game-tree search — https://prachub.com/companies/databricks/categories/coding-and-algorithms
- [games-engines] Extensible hand evaluator for a simplified card game; then best/worst completion of partial hands — sorting, enumeration — https://prachub.com/companies/rippling
- [geo-routing] City grid commute: nearest transit stop from every cell (multi-source BFS), then cheapest mode per trip — graphs-bfs-dfs, shortest-paths — https://prachub.com/companies/databricks/categories/coding-and-algorithms
- [marketplace] Article/post voting with vote flips and a live top-k ranking — heaps / sorted containers — https://prachub.com/companies/rippling
- [marketplace] Order book matching engine: limit orders, cancels, partial fills, price-time priority — heaps, hash maps — (classic exchange LLD)
- [black-box-queries] Count 1s in a huge 0/1 array using a has_one(l, r) oracle with minimal queries — binary search, divide and conquer — (user's OA)
- [black-box-queries] Find the first bad build among N versions with a flaky test oracle and a query budget — binary search — (classic bisect)
- [concurrency-sim] Given a trace of lock acquire/release events per thread, detect deadlock potential (lock-order graph cycles) — graphs, cycle detection — (systems classic)
- [distributed-lite] Consistent-hash ring: add/remove nodes, key ownership, replicas on next k distinct nodes — sorted containers, binary search — (systems classic)
- [resource-allocation] Parking lot / garage allocator with spot sizes, nearest free spot per entrance, and reservations — heaps — https://workat.tech/machine-coding/practice
- [resource-allocation] Memory allocator: malloc/free with first-fit, coalescing, then best-fit with a free-list index — intervals, sorted containers — (systems classic)
- [dependency-graphs] Package resolver with version constraints; install order; detect conflicts — topological-sort, graphs — (systems classic)
- [llm-serving] Paged KV-cache block manager: allocate fixed-size blocks per sequence, share prefix blocks with refcounts, copy-on-write on divergence, evict when out of blocks — hash maps, refcounting, free lists — (vLLM PagedAttention design)
- [llm-serving] Continuous-batching scheduler with a per-step token budget: admit, preempt (recompute vs swap), and finish requests; report per-step batches — heaps, simulation — (vLLM / TGI scheduler design)
- [llm-serving] Prefix cache as a radix tree over token ids with LRU eviction of leaf blocks; hit-rate reporting — tries, lru-lfu-structures — (SGLang RadixAttention design)
- [db-internals] Buffer pool with pin counts and clock-sweep replacement; dirty pages flushed on eviction; report I/O counts — ring-buffers, state-machines — (Postgres buffer manager)
- [db-internals] MVCC row visibility: transactions with snapshots (xmin/xmax), which row versions each read sees, vacuum of dead versions — mvcc-versioning, binary-search — (Postgres MVCC)
- [os-internals] Process scheduler simulation: round-robin with quantum, then priorities with aging, then fair-share by virtual runtime — heaps, event-queue — (Linux CFS, textbook schedulers)
- [os-internals] Page table + TLB simulation with multi-level lookup, TLB eviction, page faults and dirty bits — hash maps, lru-lfu-structures — (OS textbook VM)
- [interpreters-runtimes] Stack-based bytecode VM for a tiny language: arithmetic, jumps, calls with frames; then closures; then a step budget — stacks, state-machines — (CPython / Lua VM style)
- [interpreters-runtimes] Mark-and-sweep GC over an object graph given as allocation/reference events; report freed objects per collection; then generational promotion — graphs-bfs-dfs — (runtime GC design)
- [version-control] Commit DAG with merge-base queries and three-way merge of line lists with conflict markers — graphs-bfs-dfs, diff-lcs — (git internals)
- [search-indexing] Inverted index with AND/OR queries, then phrase queries via positions, then ranked prefix autocomplete — tries, k-way-merge — (Lucene basics)
- [observability] Metrics store with rollups (1m→1h), downsampled queries, and alert rules with for-duration and hysteresis — prefix-sums, state-machines — (Prometheus alerting model)
- [realtime-embedded] Robot message bus: topics with deadlines, priority arbitration per tick, stale-message dropping, watchdog on missed heartbeats — heaps, simulation — (ROS-style / RoboCup SSL control loops)
- [media-pipelines] Jitter buffer for RTP-like packets: reorder by sequence number, playout deadline, loss concealment accounting — heaps, sliding-window — (WebRTC jitter buffer)
- [collab-editing] Operational transform for insert/delete on a shared string with concurrent ops from two clients and a server — state-machines — (OT literature, Google Docs model)
- [messaging-queues] Partitioned log with consumer groups: commit offsets, rebalance on join/leave, retention by size and time, compaction by key — hash maps, binary-search — (Kafka design)
- [cloud-infra] Canary deploy controller: shift traffic in steps, roll back on error-rate thresholds over sliding windows — sliding-window, state-machines — (progressive delivery tools)
- [security-auth] Hierarchical ACLs with inheritance, explicit deny, and group membership; then audit queries "who can access X" — trees, graphs-bfs-dfs — (cloud IAM models)
- [data-pipelines] Incremental ETL with watermarks and late-arriving updates; backfill a date range idempotently — sorting, hash maps — (data engineering patterns)
- [health-wellness] Medication schedule engine: doses with timezones, snooze/skip, adherence streaks across DST changes — intervals, simulation — (health app routines)
- [health-wellness] Habit tracker with per-habit schedules (daily, weekdays, every N days), streaks that tolerate "freeze" tokens, and backfilled check-ins that re-open closed streaks — hash maps, sorting, simulation — https://www.techinterview.org/post/3233475167/design-mobile-habit-tracking-app/
- [health-wellness] Course/program progress tracker: completion events out of order, milestone detection (first time crossing 25/50/75/100%), idempotent duplicate events — hash maps, sorting — https://www.techinterview.org/post/3233470582/lld-progress-tracker/
- [health-wellness] Glucose-sensor readings every 5 minutes with dropouts: time-in-range per day counting only covered time, interpolation across short gaps only, coverage threshold before a day counts — intervals, sliding-window — https://vbn.aau.dk/en/publications/assessing-the-accuracy-of-cgm-metrics-the-role-of-missing-data-an/
- [health-wellness] Step tracker with device handoff (phone vs watch counting the same minutes), dedup by per-minute max source, then weekly challenge leaderboards — hash maps, sorting, binary-search — https://algomaster.io/practice/low-level-design/design-step-tracker
