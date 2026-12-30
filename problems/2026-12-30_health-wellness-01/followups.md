# Design follow-ups (ungraded)

Discussed in a short live interview once you've solved the problem (press `a` in the TUI).

1. The report now has to run live: uploads keep arriving all day, and the leaderboard and streaks must update within seconds. Which parts of your batch design still work, and what would you change for RANK in particular?
2. A band that was offline for a week syncs all at once, and the same upload is sometimes delivered twice by a retrying phone. How would you make ingestion idempotent, and what would that do to streaks that have already been shown?
3. Participants live in different time zones, so "day 3" differs between them. Where in this design would you handle that, and what goes wrong for a user who flies across several zones mid-challenge?
4. A company-wide challenge has 2 million participants spread over many servers. How would you answer "what place am I today?" without collecting every daily total on one machine, and would an approximate place be acceptable?
