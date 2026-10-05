#!/usr/bin/env python3
"""Decide the spec for the next problem from your history in progress.json.

Prints JSON: theme, tier, variant_of, reason, avoid_skills. It never picks problem
text: the scheduled run writes a brand-new problem for the spec.

Usage:
    python pick_next.py              print the spec
    python pick_next.py --explain    also print tier state and theme weights to stderr
    python pick_next.py --seed 7     reproducible choice

Difficulty (a global tier, 1-5, starts at 1):
  * Ramp on a randomized cadence: the gap before each step up is drawn from
    GAP_RANGE problems (fixed seed, so it's reproducible). When the gap is reached,
    the tier goes up only if your mean score over those problems is >= RAMP_GATE;
    otherwise it waits and re-checks after every further problem.
  * Step down if your last two problems at the current tier both scored < DROP_BELOW.
  * STRETCH_SHARE of picks are one tier above the current one.
  * TIER_CAPS keeps the first months easy-medium: at most tier 2 until 2026-11-05,
    at most tier 3 until 2026-12-05 (ramping and stretches stop at the cap).
  Score of a problem = levels passed / levels total.
  Only problems you've run count. A problem counts once it's fully passed or
  RESOLVE_DAYS old; unrun problems and problems marked bad are ignored.

Core skill: a data structure / algorithm (SKILLS) the problem should lean on,
  restricted to skills allowed at the tier, weighted toward skills not used in
  the last SKILL_LOOKBACK problems and skills you score poorly on. SKILLS is a
  starting toolbox, not a limit: OPEN_SKILL_SHARE of picks are "open", and the
  generator picks any technique that fits, listed or not.

Theme:
  1. Variant: a resolved problem scoring < VARIANT_BELOW, older than VARIANT_AFTER_DAYS,
     comes back as a new problem in the same theme, exercising the same core skill.
     At most one of the last two problems is a variant.
  2. Explore: RANDOM_SHARE of picks use a random theme not used in the last 3 problems.
  3. Otherwise themes are sampled by weakness (low mean score), with a bonus for
     untouched themes and a penalty for the last 3 themes.
"""
import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROGRESS = ROOT / "progress.json"
PROBLEMS = ROOT / "problems"

THEMES = {
    "kv-store": "key-value / in-memory DB: versioning, TTL, transactions, snapshots, WAL replay, compaction",
    "billing-ledger": "billing and money movement: proration, tiered usage, credits, refunds, out-of-order events, idempotency",
    "log-analytics": "parse raw logs: top-k, time windows, sessionization, exclusive time from call logs, error aggregation",
    "rate-limiting": "fixed/sliding windows, token buckets, per-tenant quotas, bursts, hierarchical limits",
    "caching": "LRU/LFU, TTL, size-aware eviction, write-back vs write-through, cache stats",
    "scheduling": "job queues, priorities, deadlines, retries/backoff, worker pools, GPU/slot allocation, preemption",
    "file-systems": "paths, mkdir/ls/mv, symlinks, quotas, permissions, dedup by content, disk usage",
    "networking": "packet reassembly, CIDR/IP matching, routing tables, connection tracking, protocol framing",
    "event-streams": "merging streams, out-of-order events with watermarks, dedup, exactly-once, joins",
    "resource-allocation": "memory/port/IP allocators, booking calendars, fragmentation, reservations, leases",
    "dependency-graphs": "build systems, package resolution, task DAGs, cycles, incremental rebuilds, critical path",
    "query-engines": "mini SQL over tables, filters/group-by, spreadsheet formulas, expression parsing and evaluation",
    "concurrency-sim": "deterministic simulation of threads: locks, deadlock detection, producer/consumer, barriers, linearizability checks",
    "distributed-lite": "consistent hashing, replication and quorums, vector/Lamport clocks, leader election, sharding, gossip",
    "black-box-queries": "oracle APIs with a query budget: bisecting versions, probing ranges, counting with limited queries",
    "text-protocols": "tokenizers, config/INI/JSON-lite parsing, HTTP header normalization, CSV with quoting, templating",
    "rules-engines": "rules as data: nested AND/OR/NOT conditions, policy evaluation, feature flags, permission checks",
    "encoding": "codecs and formats: RLE, varints, bit packing, delta encoding, framing, checksums, diffing",
    "games-engines": "game/simulation engines: board state, move validation, win detection, turn systems, replays",
    "geo-routing": "maps and logistics: grid/city graphs, routing, nearest facility, delivery batching, fleet dispatch",
    "marketplace": "matching and ranking: order books, ride/driver matching, auctions, leaderboards, voting",
}

# Core data structures / algorithms to rotate through, with the minimum tier at which each may be featured.
# Every problem is still a thematic, LLD-style system; the core skill is what its hardest level leans on.
SKILLS = {
    "hash-maps": 1,
    "sorting": 1,
    "stacks": 1,
    "state-machines": 1,
    "simulation": 1,
    "heaps": 1,
    "binary-search": 1,
    "intervals": 1,
    "sliding-window": 1,
    "linked-lists": 2,
    "trees": 2,
    "tries": 2,
    "graphs-bfs-dfs": 2,
    "topological-sort": 2,
    "union-find": 2,
    "expression-parsing": 2,
    "prefix-sums": 2,
    "bit-manipulation": 2,
    "shortest-paths": 3,
    "sorted-containers": 3,
    "dp": 3,
    "fenwick-tree": 4,
    "segment-tree": 4,
    "probabilistic": 4,
    # broader systems / algorithmic toolbox
    "deques": 1,
    "ring-buffers": 1,
    "two-pointers": 1,
    "greedy": 1,
    "iterators-generators": 1,
    "recursion": 1,
    "event-queue": 2,
    "k-way-merge": 2,
    "two-heaps": 2,
    "lazy-deletion": 2,
    "monotonic-stack-queue": 2,
    "string-matching": 2,
    "glob-regex-matching": 2,
    "grid-traversal": 2,
    "cycle-detection": 2,
    "lru-lfu-structures": 2,
    "bitsets": 2,
    "backtracking": 3,
    "sweep-line": 3,
    "quickselect": 3,
    "rolling-hash": 3,
    "consistent-hashing": 3,
    "mvcc-versioning": 3,
    "write-ahead-log": 3,
    "external-sort-merge": 3,
    "diff-lcs": 3,
    "minimum-spanning-tree": 3,
    "interval-trees": 4,
    "skip-lists": 4,
    "merkle-trees": 4,
    "vector-clocks": 4,
    "crdts": 4,
    "lsm-compaction": 4,
    "bipartite-matching": 5,
    "max-flow": 5,
}
EXTRA_TAGS = {"parsing"}
SKILL_LOOKBACK = 12
# Share of picks where the generator chooses the core technique itself; it may use
# anything that fits the system, including techniques not listed in SKILLS.
OPEN_SKILL_SHARE = 0.15

# Early ceiling so the first months stay easy-medium: (first date the cap no longer applies, max tier).
# Applied both when replaying history (by each problem's date) and to the next pick (by today's date).
TIER_CAPS = [("2026-11-05", 2), ("2026-12-05", 3)]

GAP_RANGE = (3, 5)
GAP_SEED = 20261005
RAMP_GATE = 0.6
DROP_BELOW = 0.34
STRETCH_SHARE = 0.10
MIN_TIER, MAX_TIER = 1, 5
RESOLVE_DAYS = 4
VARIANT_AFTER_DAYS = 7
VARIANT_BELOW = 0.5
RANDOM_SHARE = 0.20
NOVELTY_BONUS = 1.0
RECENT_PENALTY = 0.2
RECENT_N = 3


def load_progress():
    if PROGRESS.exists():
        return json.loads(PROGRESS.read_text()).get("problems", {})
    return {}


def load_metas():
    metas = {}
    if PROBLEMS.exists():
        for d in sorted(PROBLEMS.iterdir()):
            f = d / "meta.json"
            if f.is_file():
                try:
                    metas[d.name] = json.loads(f.read_text())
                except json.JSONDecodeError:
                    pass
    return metas


def score(rec):
    return rec["levels_passed"] / max(1, rec["levels_total"])


def resolved(rec, now):
    return rec["levels_passed"] >= rec["levels_total"] or now - rec["first_run_ts"] >= RESOLVE_DAYS * 86400


def gaps():
    rng = random.Random(GAP_SEED)
    while True:
        yield rng.randint(*GAP_RANGE)


def tier_cap(date_str):
    for until, cap in TIER_CAPS:
        if date_str < until:
            return cap
    return MAX_TIER


def today():
    # dates in ids are America/Vancouver; UTC-8 is close enough for a cap boundary
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() - 8 * 3600))


def tier_state(records, now):
    """Replay resolved problems chronologically. Returns (tier, problems_since_step, gap, log)."""
    g = gaps()
    tier, gap, window, at_tier, log = MIN_TIER, next(g), [], [], []
    for rec in sorted(records, key=lambda r: r["id"]):
        if not resolved(rec, now):
            continue
        cap = tier_cap(rec["id"][:10])
        s = score(rec)
        if rec["tier"] >= tier:
            window.append(s)
        if rec["tier"] <= tier:
            at_tier.append(s)
        if tier > MIN_TIER and len(at_tier) >= 2 and all(x < DROP_BELOW for x in at_tier[-2:]):
            tier -= 1
            log.append(f"{rec['id']}: down to tier {tier} (two low scores)")
            window, at_tier = [], []
            continue
        if len(window) >= gap and tier < cap and statistics.mean(window[-gap:]) >= RAMP_GATE:
            tier += 1
            log.append(f"{rec['id']}: up to tier {tier} (mean {statistics.mean(window[-gap:]):.2f} over {gap})")
            gap, window, at_tier = next(g), [], []
    return tier, len(window), gap, log


def theme_weights(records, now, recent_themes):
    weights, stats = {}, {}
    for t in THEMES:
        scores = [score(r) for r in records if r["theme"] == t and resolved(r, now)]
        mean = (sum(scores) + 1) / (len(scores) + 2)  # prior of 0.5
        w = 0.5 + 2.5 * (1 - mean) + (NOVELTY_BONUS if not scores else 0)
        if t in recent_themes:
            w *= RECENT_PENALTY
        weights[t], stats[t] = w, (len(scores), mean)
    return weights, stats


def pick(rng, explain=False):
    now = int(time.time())
    progress = load_progress()
    metas = load_metas()
    records = [r for r in progress.values() if not r.get("bad") and r["attempts"] >= 1]
    ordered = sorted(metas)
    recent = ordered[-RECENT_N:]
    recent_themes = {metas[i]["theme"] for i in recent}
    avoid_skills = sorted({s for i in ordered[-4:] for s in metas[i].get("skills", [])})

    tier, since, gap, log = tier_state(records, now)
    out_lines = [f"tier {tier}: {since}/{gap} problems toward the next step-up check (gate mean >= {RAMP_GATE})"]
    out_lines += [f"  {line}" for line in log[-6:]]

    # 1. variant
    varied = {m.get("variant_of") for m in metas.values() if m.get("variant_of")}
    recent_variant = any(metas[i].get("variant_of") for i in ordered[-2:])
    eligible = sorted((r for r in records
                       if resolved(r, now) and score(r) < VARIANT_BELOW and r["id"] not in varied
                       and now - r["first_run_ts"] >= VARIANT_AFTER_DAYS * 86400),
                      key=lambda r: r["first_run_ts"])
    if eligible and not recent_variant:
        r = eligible[0]
        spec = {"theme": r["theme"], "tier": r["tier"], "variant_of": r["id"],
                "reason": f"variant of {r['id']} (passed {r['levels_passed']}/{r['levels_total']} levels)"}
    else:
        weights, stats = theme_weights(records, now, recent_themes)
        if explain:
            for t in THEMES:
                n, m = stats[t]
                out_lines.append(f"  {t:20s} problems={n:2d} mean_score={m:.2f} weight={weights[t]:.2f}")
        if rng.random() < RANDOM_SHARE:
            theme = rng.choice([t for t in THEMES if t not in recent_themes] or list(THEMES))
            why = "explore: random theme"
        else:
            theme = rng.choices(list(THEMES), weights=[weights[t] for t in THEMES])[0]
            why = f"weakness-weighted (weight {weights[theme]:.2f})"
        t = tier
        if tier < MAX_TIER and rng.random() < STRETCH_SHARE:
            t, why = tier + 1, why + "; stretch: one tier above current"
        spec = {"theme": theme, "tier": t, "variant_of": None, "reason": why}

    cap = tier_cap(today())
    if spec["tier"] > cap:
        spec["tier"] = cap
        spec["reason"] += f"; capped at tier {cap} until the early-months ceiling lifts"
    if explain and cap < MAX_TIER:
        out_lines.insert(1, f"  early-months ceiling: tier <= {cap} today ({TIER_CAPS})")
    spec["theme_brief"] = THEMES[spec["theme"]]
    spec["core_skill"], skill_lines = pick_skill(rng, records, metas, ordered, spec["tier"], now)
    if explain:
        out_lines += skill_lines
    spec["avoid_skills"] = [s for s in avoid_skills if s != spec["core_skill"]]
    return spec, "\n".join(out_lines)


def pick_skill(rng, records, metas, ordered, tier, now):
    """Favour skills not used recently and skills you score poorly on."""
    recent = [metas[i] for i in ordered[-SKILL_LOOKBACK:]]
    by_id = {r["id"]: r for r in records}
    lines = []
    weights = {}
    for skill, min_tier in SKILLS.items():
        if min_tier > tier:
            continue
        uses = sum(skill in m.get("skills", []) for m in recent)
        scores = [score(by_id[m["id"]]) for m in metas.values()
                  if skill in m.get("skills", []) and m["id"] in by_id and resolved(by_id[m["id"]], now)]
        mean = (sum(scores) + 1) / (len(scores) + 2)
        weights[skill] = (1.0 / (1 + 2 * uses)) * (0.5 + 1.5 * (1 - mean))
        lines.append(f"  skill {skill:20s} recent_uses={uses} mean_score={mean:.2f} weight={weights[skill]:.2f}")
    if rng.random() < OPEN_SKILL_SHARE:
        return "open", lines + ["  core skill: open (generator's choice)"]
    skill = rng.choices(list(weights), weights=list(weights.values()))[0]
    return skill, lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--explain", action="store_true")
    ap.add_argument("--seed", type=int)
    args = ap.parse_args()
    spec, table = pick(random.Random(args.seed), args.explain)
    if args.explain:
        print(table, file=sys.stderr)
    print(json.dumps(spec, indent=2))


if __name__ == "__main__":
    main()
