# Safety and Privacy
- Simulated data only. Free model tiers may use submitted content, so never paste real customer data.
- Keys in .env; .env is in .gitignore. Rotate any key that gets committed.
- Chat text is untrusted input. It cannot change records, states or tools.
- The agent cannot move money. Outbound messages need approval.
- Guard allows only amounts, dates and statuses present in the record. When unsure, use a fixed template.
- Audit every state change.
- Limitation: a rule-based guard can miss unusual phrasing, which is why approval stays.
