# UI and UX
One Streamlit app. Header always shows: **SIMULATED TIME** and the current demo date.
## Screens
1. **Chats:** pick or paste a chat. “Find promises” highlights each quote.
2. **Promise board:** tabs for Open, Broken, Needs review, Kept. Each row shows promise, order, due, status.
3. **Approval queue:** quote beside record beside draft. Approve, Edit, Reject.
4. **Quality:** latest test scores and a trace screenshot or link.
## Design rules
- Status uses word and colour: Kept (green), Broken (red), Needs review (amber).
- Every verdict has a “Why?” panel with quote and record reference.
- Empty state: “No promises found in this chat.”
- Error state says what failed and that a human must check.
## Demo (under 3 minutes)
1. 0:00 The problem, one sentence.
2. 0:20 Extract a promise; show the quote.
3. 0:50 Judge picks: refund succeeded or still pending.
4. 1:10 Advance 3 days; checker runs.
5. 1:40 Approve the honest update.
6. 2:10 Show a blocked false claim, the trace and before/after scores.
