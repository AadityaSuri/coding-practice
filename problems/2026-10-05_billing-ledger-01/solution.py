from collections import defaultdict

def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    """Return {user_id: amount owed in cents} for the month. See level1.md."""

    user_cost = defaultdict(int)

    print("TEST TEST TEST")

    for subscription in subscriptions:
        user_id, _, cost = subscription.split(",")
        user_cost[user_id] += int(cost)

    return user_cost