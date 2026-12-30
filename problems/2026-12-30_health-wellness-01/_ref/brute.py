def step_report(readings, goals, queries):
    totals = {}                       # (user, day) -> daily total
    for line in readings:
        user, day, steps = line.split(",")
        key = (user, int(day))
        totals[key] = totals.get(key, 0) + int(steps)
    goal_of = {}
    for line in goals:
        user, goal = line.split(",")
        goal_of[user] = int(goal)

    out = []
    for q in queries:
        parts = q.split()
        kind, user = parts[0], parts[1]
        mine = {d: t for (u, d), t in totals.items() if u == user}
        if kind == "TOTAL":
            out.append(sum(mine.values()))
        elif kind == "DAY":
            out.append(mine.get(int(parts[2]), 0))
        elif kind == "BEST":
            ans, top = -1, -1
            for d in range(0, 3651):
                if d in mine and mine[d] > top:
                    ans, top = d, mine[d]
            out.append(ans)
        elif kind == "STREAK":
            if user not in goal_of:
                out.append(-1)
                continue
            longest = run = 0
            for d in range(0, 3651):
                if mine.get(d, 0) >= goal_of[user]:
                    run += 1
                    longest = max(longest, run)
                else:
                    run = 0
            out.append(longest)
        elif kind == "RANK":
            day = int(parts[2])
            if day not in mine:
                out.append(-1)
                continue
            better = sum(1 for (u, d), t in totals.items() if d == day and t > mine[day])
            out.append(1 + better)
    return out
