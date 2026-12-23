# Product Requirements
## Problem
Promises made in support chats are rarely tracked. Missed ones cause repeat contacts and lost trust.
This is an assumption to test: talk to at least one small online seller and record what they say.
## Users
- **Shop owner / support lead:** wants no promise forgotten.
- **Customer:** wants to be told the truth without chasing.
## Demo business
A small online clothing shop (fictional). All data is simulated.
## User stories
1. As a lead, I paste or pick a chat and see every promise with its quote and due date.
2. As a lead, I see what is due, kept and broken.
3. As a lead, I approve, edit or reject each customer message.
4. As a lead, I open any verdict and see the record behind it.
## Must have
- Promise extraction with exact evidence
- Three promise types: refund, shipment, callback
- Simulated clock, clearly labelled
- Record check, verdict, draft update, approval queue, escalation
- Claim check before any message
- Traces and evals
## Not in scope
Voice, real payments, live WhatsApp, multiple shops, multiple agents, self-learning.
## Success measures (targets, not results)
| Measure | Target |
|---|---|
| Promises found (recall) | at least 90% |
| Invented promises | 0 |
| Broken promise marked kept | 0 |
| Correct due date | at least 90% |
| Promises closed with no human | report the number honestly |
