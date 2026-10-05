# Design follow-ups (ungraded)

Answer in `answers.md` in this folder: a few sentences or bullets each. They're reviewed alongside your code.

1. Usage events stream in all month from many producers, and invoices must be ready minutes after month end. How would you compute bills incrementally, and how would you keep event-id deduplication correct when ingestion runs on 10 machines?
2. A plan change arrives after an invoice has been finalized and sent. How would you model invoices and line items so you can issue a correction without rewriting history?
3. Finance says your totals are off by a few cents for customers with many plan changes. How would you find out whether it's a rounding policy disagreement or a bug, and what would you change in the data model to make the rounding auditable?
