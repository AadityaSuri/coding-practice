from collections import defaultdict

def compute_bills_me(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    """Return {user_id: amount owed in cents} for the month. See level1.md."""
    user_sub_cost = defaultdict(dict)

    for subscription in subscriptions:
        user, sub, cost = subscription.split(",")
        user_sub_cost[user][sub] = (int(cost), 0)

    print(user_sub_cost)

    user_changes = defaultdict(list)

    for change in changes:
        user, cursub, newsub, newcost, changeday = change.split(",")
        user_changes[user].append((cursub, newsub, int(newcost), int(changeday)))

    print(user_changes)
    
    for user in user_changes:
      user_changes[user].sort(key=lambda x: x[3])

    print(user_changes)

    return {}

def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    timeline_dict = {}
    
    for change in changes:
        user, current_sub, new_sub, new_price, day = change.split(",")
        if user not in timeline_dict:w
            timeline_dict[user] = []
        timeline_dict[user].append((int(new_price), int(day)))
    
    for changes in timeline_dict.values():
        changes.sort(key=lambda x: x[1])
        print(changes)

    solution = {}
    print(timeline_dict)

    for subscription in subscriptions:
        user, subscription, price = subscription.split(",")
        bill = 0
        last_segment_price = int(price)
        last_segment_start = 0
        print(user, subscription, price)
        if user not in timeline_dict:
            bill += price
        else:
            for change in timeline_dict[user]:
                new_price, switch_day = change
                bill += last_segment_price * (switch_day - last_segment_start) / 30
                last_segment_price = new_price
                last_segment_start = switch_day
        
        if user not in solution:
        solution[user] += bill

    return solution
