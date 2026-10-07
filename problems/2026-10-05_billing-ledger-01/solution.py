from collections import defaultdict
from pprint import pp

def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    """Return {user_id: amount owed in cents} for the month. See level1.md."""

    user_sub_cost = defaultdict(dict)
    user_changes_chrono = defaultdict(list)

    for subscription in subscriptions:
        user_id, sub_id, cost = subscription.split(",")
        user_sub_cost[user_id][sub_id] = (int(cost), 0)

    for change in changes:
        user_id, old_sub, new_sub, newcost, changeday = change.split(",")
        newcost, changeday = int(newcost), int(changeday)
        user_changes_chrono[user_id].append((old_sub, new_sub, newcost, changeday))

    for user, sub_changes in user_changes_chrono.items():
        user_changes_chrono[user].sort(key= lambda x: x[3])

    pp(dict(user_sub_cost))
    pp(dict(user_changes_chrono))

    totalcost = defaultdict(dict)

    return {}