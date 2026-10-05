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
  Score of a problem = levels passed / levels total.
  Only problems you've run count. A problem counts once it's fully passed or
  RESOLVE_DAYS old; unrun problems and problems marked bad are ignored.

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
}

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


def tier_state(records, now):
    """Replay resolved problems chronologically. Returns (tier, problems_since_step, gap, log)."""
    g = gaps()
    tier, gap, window, at_tier, log = MIN_TIER, next(g), [], [], []
    for rec in sorted(records, key=lambda r: r["id"]):
        if not resolved(rec, now):
            continue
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
        if len(window) >= gap and tier < MAX_TIER and statistics.mean(window[-gap:]) >= RAMP_GATE:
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

    spec["theme_brief"] = THEMES[spec["theme"]]
    spec["avoid_skills"] = avoid_skills
    return spec, "\n".join(out_lines)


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
