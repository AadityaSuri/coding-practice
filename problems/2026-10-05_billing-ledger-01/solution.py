from collections import defaultdict
from pprint import pp

def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    """Return {user_id: amount owed in cents} for the month. See level1.md."""

    user_sub_cost = defaultdict(dict)
    user_activesubs = defaultdict(set)

    for subscription in subscriptions:
        user_id, sub_id, cost = subscription.split(",")

        user_sub_cost[user_id][sub_id] = (int(cost), 30)
        user_activesubs[user_id].add(sub_id)

    print(dict(user_sub_cost))
    print(dict(user_activesubs))

    for change in changes:
        user_id, currsub, newsub, newcost, changeday = change.split(",")
        newcost, changeday = int(newcost), int(changeday)

        if currsub in user_activesubs[user_id]:
            currsubcost, currsubend = user_sub_cost[user_id][currsub]
            user_sub_cost[user_id][currsub] = (currsubcost, changeday)
            user_sub_cost[user_id][newsub] = (newcost, currsubend - changeday)
            user_activesubs[user_id].remove(currsub)
            user_activesubs[user_id].add(newsub)

        else:
            user_sub_cost[user_id][currsub] = (newcost, changeday)

    print(dict(user_sub_cost))
    print(dict(user_activesubs))

    return {}