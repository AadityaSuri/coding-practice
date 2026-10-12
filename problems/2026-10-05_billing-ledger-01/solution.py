def compute_bills(subscriptions: list[str], changes: list[str],
                  products: list[str], usages: list[str]) -> dict[str, int]:
    """Return {user_id: amount owed in cents} for the month. See level1.md."""
    answer = {}
    for subscription in subscriptions:
       subscription_entries = subscription.split(',')
       for subscription_entry in subscription_entries:
            user_id, subscription_id, price = subscription_entry
            price_int = int(price)
            answer[user_id] += price_int
    return answer
