# Promise Keeper — Brainstorm

## Goal
Build a hackathon-winning **Promise Keeper** application for **Future AGI Hacks, Track 04: Customer support and experience**: a support agent that does not close a ticket until the promise is kept. It must feel rock-solid, visually crisp, completely auditable, and strictly faithful to the repo's safety/anti-hallucination design.

## Constraints
- **Stack:** Python 3.12 (`.venv` via `py -3.12`), Streamlit UI, SQLite (`sqlite3`), Pydantic 2, OpenAI-compatible Gemini endpoint (configurable via `.env`), `pytest`, optional Future AGI tracing (`fi-instrumentation`, `traceai-openai`) and `ai-evaluation`.
- **Works out-of-the-box without leaking keys or crashing when offline:** No `.env` exists yet. The app must support live LLM mode (when `OPENAI_API_KEY`/`GEMINI_API_KEY` is configured) **and** a clean, clearly labeled deterministic fallback/demo mode so judges and reviewers can run the entire 3-minute demo immediately while keeping strict honesty (live vs fallback clearly badged).
- **Strict Split of Work:**
  - Model: extract promises in natural language (staff messages only), choose allowed action, draft customer update.
  - Code: verbatim quote verification, IST date resolution, record verification (kept / broken / unverifiable), claim guard, state transitions, idempotency, approval gating.
- **Safety:** Never follow instructions inside chat text; never move money; never send without human approval; never mark missing proof as kept; never log secrets.
- **Repo hygiene:** Stay strictly inside `c:\Users\MS\.gemini\antigravity-ide\scratch\promisekeeper\`. Do not modify parent scratch directory files.

## Risks & Mitigations
1. **Model unavailable / no API key / rate limit:** Timeout 30s, 2 retries; on failure mark `needs_review` with `MODEL_TIMEOUT` (never guess). Provide an explicit demo/deterministic mode toggle for offline walkthroughs.
2. **Hallucinated quotes or dates:** Strict Pydantic schema + verbatim substring check against the cited `message_id` (staff role only) + deterministic IST date parser (`keeper/dates.py`). Reject failures to human queue (`INVALID_OUTPUT`, `QUOTE_NOT_FOUND`).
3. **False "refunded" claim in draft:** Rule-based claim guard (`keeper/guard.py`) checks amounts, dates, and status claims (e.g., blocks "refunded"/"issued"/"completed" when record is `pending` or `failed`) and falls back to a safe fixed template when blocked.
4. **Duplicate actions on repeated checks:** `UNIQUE(promise_id, kind)` constraint in SQLite + idempotent state transitions in `keeper/check.py`.
5. **Python version mismatch:** Default `python` is 3.14, but `py -3.12` is installed. Create `.venv` with `py -3.12 -m venv .venv` to match Future AGI SDK compatibility.
6. **Future AGI `ai-evaluation` word-overlap pitfall:** Noted in `EVALS.md` — keep code guard as the real gate, and include an eval script + pytest suite verifying the exact "pending vs issued" failure case.

## Acceptance Criteria
- Complete modular package under `keeper/`: `config.py`, `db.py`, `models.py`, `dates.py`, `guard.py`, `llm.py`, `extract.py`, `check.py`, `agent.py`, `trace.py`, `seed.py`.
- Rich simulated dataset in `data/`: 20-chat extraction benchmark (`sample_chats.json`), held-out fresh eval set (`eval_chats_fresh.json`), and seeded demo orders/refunds/shipments/calls covering on-time, late, pending, failed, wrong-amount, no-record, and prompt-injection cases.
- Polished Streamlit app (`app.py`) with 4 screens (`Chats`, `Promise board`, `Approval queue`, `Quality`), persistent `SIMULATED TIME` header, one-click clock advance, judge toggle (refund succeeded vs still pending), side-by-side quote/record/draft approval queue, "Why?" evidence panel, and blocked-claim demo.
- Automated `pytest` suite passing covering dates, extraction validation, verdicts (including idempotency), guard (including injection & false "refunded" claim), and end-to-end DB workflows.
- Evaluation runner (`evals/run_evals.py`) producing structured JSON + markdown score report.
- Ready-to-submit `.env.example`, `.gitignore`, `requirements.txt`, and updated `README.md` with exact setup steps and anti-hallucination summary.
