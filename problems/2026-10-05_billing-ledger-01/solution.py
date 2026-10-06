from collections import defaultdict
from pprint import pp

def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    """Return {user_id: amount owed in cents} for the month. See level1.md."""

    user_sub_cost = defaultdict(dict)

    for subscription in subscriptions:
        user_id, sub_id, cost = subscription.split(",")
        user_sub_cost[user_id][sub_id] = [(sub_id)]
        user_sub_cost[user_id][sub_id] = cost

    print(dict(user_sub_cost))




    return {}