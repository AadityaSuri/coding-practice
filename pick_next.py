#!/usr/bin/env python3
"""Decide the spec for the next problem from your history in progress.json.

Prints JSON: {"topic", "difficulty", "variant_of", "reason"}. It never picks problem
text; the model writes a brand-new problem for the spec each time.

Usage:
    python pick_next.py              print the spec
    python pick_next.py --explain    also print per-topic weights and levels to stderr
    python pick_next.py --seed 7     reproducible choice

Policy (tune the constants below):
  1. Variant: a problem you attempted but never solved, older than VARIANT_AFTER_DAYS,
     comes back as a new problem on the same idea. Never twice in a row.
  2. Explore: RANDOM_SHARE of picks use a uniformly random topic.
  3. Otherwise: topics are sampled by weakness (low solve rate, many attempts,
     slow solves), with a bonus for untouched topics and a penalty for topics
     used in the last two problems.
Difficulty is tracked per topic: +1 after two clean solves in a row, -1 after a
failed or abandoned problem. Problems you never ran are ignored (no signal).
Problems marked bad are ignored.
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

TOPICS = [
    "arrays-hashing", "two-pointers", "sliding-window", "prefix-sums", "strings",
    "stack-monotonic", "binary-search", "heap-priority-queue", "intervals", "greedy",
    "trees", "graphs-bfs-dfs", "shortest-paths", "union-find", "topological-sort",
    "dp-1d", "dp-2d", "backtracking", "bit-manipulation", "math-number-theory",
]

VARIANT_AFTER_DAYS = 7
RANDOM_SHARE = 0.20
CLEAN_MAX_ATTEMPTS = 3      # a solve in <= this many full runs counts as "clean"
STREAK_TO_LEVEL_UP = 2
MIN_LEVEL, MAX_LEVEL, DEFAULT_LEVEL = 1, 5, 2
BASELINE_SECS = {1: 600, 2: 1200, 3: 2400, 4: 3600, 5: 5400}  # rough "expected" solve time
NOVELTY_BONUS = 1.0
RECENT_PENALTY = 0.3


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


def is_resolved(rec, now):
    """Solved, or unsolved long enough to count as failed/abandoned."""
    if rec["solved"]:
        return True
    return (now - rec["first_run_ts"]) >= VARIANT_AFTER_DAYS * 86400


def topic_stats(records, now):
    stats = {t: {"resolved": 0, "solved": 0, "attempts": [], "slow": []} for t in TOPICS}
    for rec in records:
        s = stats.get(rec["topic"])
        if s is None or not is_resolved(rec, now):
            continue
        s["resolved"] += 1
        if rec["solved"]:
            s["solved"] += 1
            s["attempts"].append(min(rec["attempts"], 10))
            if rec.get("secs_to_first_pass") is not None:
                base = BASELINE_SECS.get(rec["difficulty"], 2400)
                s["slow"].append(min(rec["secs_to_first_pass"] / base, 3.0))
    return stats


def topic_weight(s):
    solve_rate = (s["solved"] + 1) / (s["resolved"] + 2)  # Beta(1,1) prior
    mean_attempts = statistics.mean(s["attempts"]) if s["attempts"] else 1.0
    mean_slow = statistics.mean(s["slow"]) if s["slow"] else 1.0
    w = 0.5 + 3.0 * (1 - solve_rate) + 0.3 * min(mean_attempts - 1, 5) + 0.3 * min(mean_slow, 3)
    if s["resolved"] == 0:
        w += NOVELTY_BONUS
    return w


def topic_levels(records, now):
    """Replay resolved problems per topic in id (date) order."""
    levels, streaks, seen = {}, {}, {}
    for rec in sorted(records, key=lambda r: r["id"]):
        if not is_resolved(rec, now):
            continue
        t = rec["topic"]
        if t not in levels:
            levels[t] = new_topic_level(levels)
            streaks[t] = 0
        if rec["solved"] and rec["attempts"] <= CLEAN_MAX_ATTEMPTS:
            streaks[t] += 1
            if streaks[t] >= STREAK_TO_LEVEL_UP:
                levels[t] = min(MAX_LEVEL, levels[t] + 1)
                streaks[t] = 0
        elif rec["solved"]:
            streaks[t] = 0
        else:
            levels[t] = max(MIN_LEVEL, levels[t] - 1)
            streaks[t] = 0
    return levels


def new_topic_level(levels):
    if not levels:
        return DEFAULT_LEVEL
    return max(MIN_LEVEL, min(4, round(statistics.mean(levels.values()))))


def pick(rng, explain=False):
    now = int(time.time())
    progress = load_progress()
    metas = load_metas()
    records = [r for r in progress.values() if not r.get("bad") and r["attempts"] >= 1]
    levels = topic_levels(records, now)
    ids_in_order = sorted(metas)
    recent = ids_in_order[-2:]
    recent_topics = {metas[i]["topic"] for i in recent}

    # 1. variant of an old unsolved problem
    already_varied = {m.get("variant_of") for m in metas.values() if m.get("variant_of")}
    last_two_variant = any(metas[i].get("variant_of") for i in recent)
    eligible = sorted(
        (r for r in records
         if not r["solved"] and r["id"] not in already_varied
         and now - r["first_run_ts"] >= VARIANT_AFTER_DAYS * 86400),
        key=lambda r: r["first_run_ts"],
    )
    if eligible and not last_two_variant:
        r = eligible[0]
        return {
            "topic": r["topic"], "difficulty": r["difficulty"], "variant_of": r["id"],
            "reason": f"variant: {r['id']} unsolved after {(now - r['first_run_ts']) // 86400} days "
                      f"(best {r['best_passed']}/{r['total']})",
        }, None

    stats = topic_stats(records, now)
    weights = {t: topic_weight(stats[t]) * (RECENT_PENALTY if t in recent_topics else 1.0) for t in TOPICS}

    table = None
    if explain:
        rows = []
        for t in TOPICS:
            s = stats[t]
            rows.append(f"{t:22s} resolved={s['resolved']:2d} solved={s['solved']:2d} "
                        f"weight={weights[t]:.2f} level={levels.get(t, new_topic_level(levels))}")
        table = "\n".join(rows)

    # 2. explore / 3. weighted
    if rng.random() < RANDOM_SHARE:
        topic, why = rng.choice(TOPICS), "explore: uniformly random topic"
    else:
        topic = rng.choices(TOPICS, weights=[weights[t] for t in TOPICS])[0]
        why = f"weakness-weighted (weight {weights[topic]:.2f})"
    level = levels.get(topic, new_topic_level(levels))
    return {"topic": topic, "difficulty": level, "variant_of": None, "reason": why}, table


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--explain", action="store_true")
    ap.add_argument("--seed", type=int)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    spec, table = pick(rng, args.explain)
    if table:
        print(table, file=sys.stderr)
    print(json.dumps(spec, indent=2))


if __name__ == "__main__":
    main()
