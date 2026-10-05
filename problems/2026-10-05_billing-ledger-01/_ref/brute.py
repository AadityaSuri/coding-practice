"""Literal simulation: walk the month day by day, price usage unit by unit,
rescan earlier records for duplicate event ids."""
import re
from fractions import Fraction


def _split(line):
    return re.split(r"\s*,\s*", line.strip())


def _round_half_up(x):
    # x is a non-negative Fraction
    whole = x.numerator // x.denominator
    return whole + 1 if x - whole >= Fraction(1, 2) else whole


def _usage_record(line, product_ids):
    """Return (user, product, units, event_or_None) or None if malformed."""
    parts = _split(line)
    if len(parts) not in (3, 4):
        return None
    user, pid, units = parts[0], parts[1], parts[2]
    if user == "" or pid == "" or pid not in product_ids:
        return None
    if re.fullmatch(r"[0-9]+", units) is None:
        return None
    event = parts[3] if len(parts) == 4 and parts[3] != "" else None
    return user, pid, int(units), event


def compute_bills(subscriptions, changes, products, usages):
    users = []
    owed = {}

    def touch(u):
        if u not in owed:
            owed[u] = 0
            users.append(u)

    # holdings: list of [user, sub_id, price, days_counted, active]
    holdings = []
    for line in subscriptions:
        u, s, p = _split(line)
        touch(u)
        holdings.append([u, s, int(p), 0, True])

    parsed_changes = [_split(c) for c in changes]

    def apply_changes_on(day):
        for u, old, new, p, d in parsed_changes:
            if int(d) != day:
                continue
            for h in holdings:
                if h[0] == u and h[1] == old and h[4]:
                    h[4] = False
                    break
            else:
                raise AssertionError("change refers to a subscription not held")
            holdings.append([u, new, int(p), 0, True])

    for day in range(30):
        apply_changes_on(day)
        for h in holdings:
            if h[4]:
                h[3] += 1
    apply_changes_on(30)

    for u, _s, p, days, _active in holdings:
        owed[u] += _round_half_up(Fraction(p * days, 30))

    tier_lines = [_split(p) for p in products]
    product_ids = {t[0] for t in tier_lines}

    def unit_price(pid, k):
        best = None
        for t_pid, cap, price in tier_lines:
            if t_pid != pid:
                continue
            cap_v = float("inf") if cap == "inf" else int(cap)
            if k <= cap_v and (best is None or cap_v < best[0]):
                best = (cap_v, int(price))
        return best[1]

    totals_units = {}
    records = [_usage_record(line, product_ids) for line in usages]
    for i, rec in enumerate(records):
        if rec is None:
            continue
        user, pid, units, event = rec
        if event is not None and any(r is not None and r[3] == event for r in records[:i]):
            # an earlier valid record with this id exists; the earliest valid one is the counted one
            continue
        touch(user)
        totals_units[(user, pid)] = totals_units.get((user, pid), 0) + units

    for (user, pid), n in totals_units.items():
        owed[user] += sum(unit_price(pid, k) for k in range(1, n + 1))

    return owed
