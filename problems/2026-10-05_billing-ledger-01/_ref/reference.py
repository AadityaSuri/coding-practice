DAYS = 30


def _segment_cost(price, days):
    # price * days / 30, rounded half up, in integer arithmetic
    return (2 * price * days + DAYS) // (2 * DAYS)


def _fields(line):
    return [f.strip() for f in line.split(",")]


def _graduated(tiers, units):
    cost, prev = 0, 0
    for cap, price in tiers:
        if units <= prev:
            break
        upto = units if cap is None else min(units, cap)
        cost += (upto - prev) * price
        if cap is None:
            break
        prev = cap
    return cost


def compute_bills(subscriptions, changes, products, usages):
    totals = {}
    held = {}  # user -> {subscription_id: (price, start_day)}

    for line in subscriptions:
        user, sub, price = _fields(line)
        held.setdefault(user, {})[sub] = (int(price), 0)
        totals.setdefault(user, 0)

    per_user = {}
    for line in changes:
        user, old, new, price, day = _fields(line)
        per_user.setdefault(user, []).append((int(day), old, new, int(price)))

    for user, events in per_user.items():
        events.sort()
        subs = held[user]
        for day, old, new, price in events:
            old_price, start = subs.pop(old)
            totals[user] += _segment_cost(old_price, day - start)
            subs[new] = (price, day)

    for user, subs in held.items():
        for price, start in subs.values():
            totals[user] += _segment_cost(price, DAYS - start)

    tiers = {}
    for line in products:
        pid, cap, price = _fields(line)
        tiers.setdefault(pid, []).append((None if cap == "inf" else int(cap), int(price)))
    for t in tiers.values():
        t.sort(key=lambda x: float("inf") if x[0] is None else x[0])

    used = {}
    seen_events = set()
    for line in usages:
        f = _fields(line)
        if len(f) not in (3, 4):
            continue
        user, pid, units = f[0], f[1], f[2]
        if not user or not pid or pid not in tiers:
            continue
        if not (units and units.isascii() and units.isdigit()):
            continue
        event = f[3] if len(f) == 4 else ""
        if event:
            if event in seen_events:
                continue
            seen_events.add(event)
        used[(user, pid)] = used.get((user, pid), 0) + int(units)
        totals.setdefault(user, 0)

    for (user, pid), units in used.items():
        totals[user] += _graduated(tiers[pid], units)

    return totals
