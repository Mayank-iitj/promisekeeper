# System Design
## Tables
- **messages**(id, chat_id, order_id, role, text, sent_at)
- **promises**(id, chat_id, order_id, message_id, quote, type, amount, due_at, status, created_at)
- **records**(order_id, type, status, amount, updated_at, reference)
- **actions**(id, promise_id, kind, draft, approval, created_at); unique(promise_id, kind)
- **audit**(id, promise_id, event, detail, at)
## States
open → due → kept | broken | unverifiable
broken → awaiting_approval → notified → escalated
needs_review: vague date, missing order, or invalid model output
## Date rules (IST)
| Phrase | Due |
|---|---|
| today | that day, 23:59 |
| tomorrow | next day, 23:59 |
| in N days / within N hours | add N |
| N working days | skip Saturday and Sunday; holidays ignored in v1 |
| by Friday | next Friday, 23:59 |
| soon, shortly, ASAP | no date; needs_review |
## Proof rules
| Type | Kept only if |
|---|---|
| refund | refund record is success, amount at least the promised amount, updated by due time |
| shipment | record shows dispatched by due time |
| callback | call log has a completed call by due time |

No record means **unverifiable**, never kept. A success after the due time is **broken (late)**.
## Allowed agent actions
send_update, ask_customer, create_finance_ticket, escalate_to_lead. Nothing moves money.
