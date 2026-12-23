# Technical Requirements
## Stack
| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Fits Future AGI SDKs |
| UI | Streamlit | One person, one codebase |
| Storage | SQLite (standard library) | No server |
| Model | Gemini 3.8 Flash via OpenAI-compatible endpoint | Listed on the free tier; model is set in .env |
| Validation | Pydantic 2 | Rejects malformed model output |
| Tracing | traceAI OpenAI instrumentor | Hackathon bonus |
| Evals | pytest plus ai-evaluation | Exact checks first |

Check your key's current free limits in Google AI Studio. No API call has been tested yet.
## Functional requirements
- F1 Extract promises from staff messages only.
- F2 Reject any promise whose quote is not found verbatim in the cited message.
- F3 Compute due dates in code, not in the model.
- F4 Decide kept or broken in code, from records.
- F5 Block any draft containing an unsupported amount, date or status.
- F6 No customer message is sent without approval.
- F7 Running a check twice creates no duplicate actions.
## Non-functional
- Model timeout 30 s, 2 retries. On failure, mark “needs human”; never guess.
- Temperature low. Log model name with every run.
- Secrets only in .env.
## Why not a simple script?
A timer can chase a date. It cannot read “you'll have it by Friday” and work out what was promised and how to prove it.
