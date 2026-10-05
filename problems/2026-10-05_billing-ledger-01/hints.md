# Hints for Monthly Invoice Engine

Each hint lowers this problem's score.

## Hint 1 (level 1, Oct 05 02:12)

Your function body is just `pass`, so it currently returns `None` instead of a dict. Before worrying about the billing math, how would you walk through each entry in `subscriptions` to pull out the three fields it contains, and what should happen the first time you see a `user_id` you haven't encountered yet versus a later time you see the same one again?
