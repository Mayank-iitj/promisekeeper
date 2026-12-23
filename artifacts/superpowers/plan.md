# Promise Keeper — Implementation Plan

## Step 1: Environment & Project Scaffolding
- Create `.venv` using `py -3.12 -m venv .venv`
- Create `requirements.txt`, `.env.example`, `.gitignore`
- Install core dependencies (`streamlit`, `pydantic>=2`, `openai`, `python-dotenv`, `pytest`) — attempt optional Future AGI packages if compatible with Python 3.12.
- **Verify:** `.venv\Scripts\python.exe --version` returns 3.12.x and imports succeed.

## Step 2: Core Data Models, Config, and SQLite Ledger
- Create `keeper/__init__.py`, `keeper/config.py`, `keeper/models.py`, `keeper/db.py`
- Implement SQLite schema: `messages`, `promises`, `records`, `actions` (`UNIQUE(promise_id, kind)`), `audit`, plus `app_state` for the persisted simulated clock.
- Implement full audit logging and idempotent CRUD helpers (`decide`, `advance_clock`, etc.).
- **Verify:** Unit test DB initialization, uniqueness constraint, and state transitions.

## Step 3: Deterministic IST Date Rules & Claim Guard
- Create `keeper/dates.py` implementing all rules from `DESIGN.md`: `today`, `tomorrow`, `in N days`, `within N hours`, `N working days`, `by Friday`, vague phrases (`soon`, `shortly`, `ASAP` → `None` + `needs_review`).
- Create `keeper/guard.py` validating drafts against allowed facts (order ID, amount, status, due date). Block unsupported statuses (e.g., claiming "refunded"/"issued" when record is `pending`/`failed`), wrong amounts, invented dates, and provide safe fixed templates.
- **Verify:** `pytest tests/test_dates.py tests/test_guard.py`.

## Step 4: Tracing Wrapper & LLM Client
- Create `keeper/trace.py` supporting Future AGI `fi_instrumentation` + `traceai_openai` when keys are present, plus local JSONL span recording (`artifacts/traces.jsonl`) so every run produces an inspectable trace even offline.
- Create `keeper/llm.py` with OpenAI-compatible client (Gemini endpoint configurable via `.env`), 30s timeout, 2 retries, low temperature, model-name logging, and clear `MODEL_TIMEOUT` error handling.
- **Verify:** Import & offline span recording test; mock retry/timeout test.

## Step 5: Extractor, Checker, and Action Agent
- Create `keeper/extract.py`: staff-only promise extraction, strict Pydantic validation, verbatim quote verification (`QUOTE_NOT_FOUND`), schema failure handling (`INVALID_OUTPUT`), prompt-injection resistance, and optional clearly-labeled deterministic fallback extractor for key-free demo mode.
- Create `keeper/check.py`: code-only record verification (`refund`, `shipment`, `callback`) returning `kept`, `broken` (including late/wrong-amount/failed), or `unverifiable` (`NO_RECORD`). Idempotent action creation.
- Create `keeper/agent.py`: chooses allowed action (`send_update`, `ask_customer`, `create_finance_ticket`, `escalate_to_lead`), drafts honest update, runs `guard()`, falls back to safe template on failure, and queues for human approval.
- **Verify:** `pytest tests/test_extract.py tests/test_check.py tests/test_agent.py`.

## Step 6: Datasets & Seed Data
- Create `data/sample_chats.json` (20 realistic online clothing shop chats covering refund/shipment/callback, vague dates, conditional language, customer-only requests, empty chats, prompt injection).
- Create `data/eval_chats_fresh.json` (held-out fresh set for final unbiased scoring).
- Create `keeper/seed.py` to populate demo SQLite DB with realistic chats, orders, and records matching the 3-minute demo flow.
- **Verify:** `python -m keeper.seed --reset` succeeds and counts match expectations.

## Step 7: Polished Streamlit UI (`app.py`)
- High-contrast, clean, hackathon-ready Streamlit app with persistent **SIMULATED TIME** header, clock controls (`+24h`, `+3 days`, custom hours), judge toggle (e.g., flip refund record between `pending` and `success`), and 4 screens:
  1. **Chats** (pick seeded chat or paste custom chat, "Find promises", inline quote highlights, clear empty/error states)
  2. **Promise board** (tabs: `Open`, `Broken`, `Needs review`, `Kept`, color+word badges, expandable "Why?" panel with quote + record reference + audit trail)
  3. **Approval queue** (quote beside record beside draft, claim-guard status badge, Approve / Edit / Reject with safe-template indicator)
  4. **Quality** (latest eval scores table, before/after comparison, blocked-claim live demo button, recent trace spans viewer)
- **Verify:** `py -3.12 -m py_compile app.py` and headless Streamlit smoke check.

## Step 8: Evals, Tests, Docs & Review Pass
- Create `evals/run_evals.py` to run Stage 1 (extraction accuracy, recall, invented promises, due-date accuracy) and Stage 2 (verdict & guard checks), writing `artifacts/eval_report.json`.
- Update `README.md` with exact setup steps, architecture overview, anti-hallucination paragraph (verified true), demo script, and honest metrics.
- Run full `pytest` suite and `evals/run_evals.py`.
- Perform severity-ranked review pass (`Blocker / Major / Minor / Nit`) and save `artifacts/superpowers/review.md` and `artifacts/superpowers/finish.md`.
