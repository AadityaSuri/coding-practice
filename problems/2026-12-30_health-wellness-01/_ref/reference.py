from bisect import bisect_right
from collections import defaultdict


def step_report(readings, goals, queries):
    daily = defaultdict(lambda: defaultdict(int))     # user -> day -> total
    for line in readings:
        user, day, steps = line.split(",")
        daily[user][int(day)] += int(steps)

    goal_of = {}
    for line in goals:
        user, goal = line.split(",")
        goal_of[user] = int(goal)

    board = defaultdict(list)                         # day -> sorted totals
    for days in daily.values():
        for day, total in days.items():
            board[day].append(total)
    for totals in board.values():
        totals.sort()

    best_cache, streak_cache = {}, {}

    def best(user):
        days = daily.get(user)
        if not days:
            return -1
        if user not in best_cache:
            best_cache[user] = min(days, key=lambda d: (-days[d], d))
        return best_cache[user]

    def streak(user):
        if user not in goal_of:
            return -1
        if user not in streak_cache:
            goal, longest, run, prev = goal_of[user], 0, 0, None
            for d in sorted(daily.get(user, {})):
                if daily[user][d] < goal:
                    run, prev = 0, None
                    continue
                run = run + 1 if prev == d - 1 else 1
                prev = d
                longest = max(longest, run)
            streak_cache[user] = longest
        return streak_cache[user]

    out = []
    for q in queries:
        parts = q.split(" ")
        kind, user = parts[0], parts[1]
        days = daily.get(user, {})
        if kind == "TOTAL":
            out.append(sum(days.values()))
        elif kind == "DAY":
            out.append(days.get(int(parts[2]), 0))
        elif kind == "BEST":
            out.append(best(user))
        elif kind == "STREAK":
            out.append(streak(user))
        elif kind == "RANK":
            day = int(parts[2])
            if day not in days:
                out.append(-1)
            else:
                totals = board[day]
                out.append(1 + len(totals) - bisect_right(totals, days[day]))
    return out
