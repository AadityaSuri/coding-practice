from collections import defaultdict

def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    """Return {user_id: amount owed in cents} for the month. See level1.md."""
    answer = defaultdict(int)

    for subscription in subscriptions:
       subscription_entries = subscription.split(',')
       user_id, subscription_id, price = subscription_entries
       price_int = int(price)
       
       answer[user_id] += price_int
                      
    return dict(answer)
