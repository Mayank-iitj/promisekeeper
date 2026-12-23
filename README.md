# Promise Keeper

A support agent that does not close a ticket until the promise is kept.  
**Future AGI Hacks, Track 04:** Customer support and experience.

## Problem
Support says *"your refund will arrive in 3 days"* and nobody checks. The customer has to come back and complain.

## What It Does
1. **Reads** a support chat and finds explicit promises made by **staff only**.
2. **Saves** each promise with its **verbatim quote**, **IST due date** (computed in code), and the backend record that proves it.
3. **Checks** that record when due (`refund`, `shipment`, `callback`). Missing proof is **never** marked kept.
4. **Closes** verified promises — or **drafts an honest update**, runs a deterministic **claim guard**, and queues it for **human approval**.

## How It Avoids Hallucination
The model finds promises but must quote them verbatim from staff messages; code verifies every quote, computes IST due dates, and compares backend records. Missing proof is never treated as success, a rule-based claim guard blocks unsupported amounts/dates/statuses (falling back to a safe fixed template), and a human approves every customer message.

## Architecture & Layout
| Path | Responsibility |
|---|---|
| `server.py` + `web/` | Starlette REST API & bespoke dark control-room SPA (`Chats`, `Promise board`, `Approval queue`, `Quality`) with persistent `SIMULATED TIME` pill |
| `keeper/config.py` | Environment settings (`.env`) and IST timezone defaults |
| `keeper/models.py` | Pydantic 2 contracts for extraction, agent decisions, verdicts, and guard |
| `keeper/db.py` | SQLite ledger (`messages`, `promises`, `records`, `actions` with `UNIQUE(promise_id, kind)`, `audit`, simulated clock) |
| `keeper/dates.py` | Deterministic IST date resolution (`today`, `tomorrow`, `in N days`, `within N hours`, `N working days`, `by Friday`, vague → `None`) |
| `keeper/guard.py` | Claim check guard blocking false `"refunded"`/`"issued"` claims, wrong amounts, new dates, and prompt injections |
| `keeper/trace.py` | Local JSONL span tracing + optional Future AGI `fi_instrumentation` & `traceai_openai` hook |
| `keeper/llm.py` | OpenAI-compatible client (Gemini Flash default), 30s timeout, 2 retries, low temperature |
| `keeper/extract.py` | Staff-only promise extraction, verbatim quote check, `needs_review` routing, and clearly labeled offline demo fallback |
| `keeper/check.py` | Code-only record verification (`kept`, `broken`, `unverifiable`) |
| `keeper/agent.py` | Allowed action planner (`send_update`, `ask_customer`, `create_finance_ticket`, `escalate_to_lead`) |
| `keeper/seed.py` | Seeds SQLite with 20 sample chats and simulated order/refund/shipment/call records |
| `data/` | `sample_chats.json` (20-chat test set) and `eval_chats_fresh.json` (10-chat held-out set) |
| `tests/` | `pytest` suite covering dates, guard, extraction, verdicts, idempotency, and approval flow |
| `evals/run_evals.py` | Stage 1 (extraction accuracy) + Stage 2 (verdict & safety) eval runner |

## Setup (Python 3.12)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env    # optional: add LLM_API_KEY for live Gemini mode
python -m keeper.seed --reset
python server.py
```

Open **http://127.0.0.1:8000** in your browser.

On macOS/Linux:
```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m keeper.seed --reset
python server.py
```

> **Live vs Demo Mode:** By default `PROMISE_KEEPER_MODE=auto`. When `LLM_API_KEY` is set in `.env`, Promise Keeper calls the configured OpenAI-compatible Gemini endpoint (`gemini-2.5-flash` by default). Without a key, it runs in a clearly labeled **DEMO (offline deterministic)** mode so judges can run the full workflow immediately.

## Verification Commands
```powershell
.\.venv\Scripts\pytest -v
.\.venv\Scripts\python.exe evals/run_evals.py
```

## 3-Minute Demo Flow
1. **Chats:** Select `chat_01_refund_3days` (`ORD-1042`) and click **Find promises** — see the verbatim highlighted quote and IST due date.
2. **Judge Toggle:** In the sidebar, keep `ORD-1042` refund as `pending` (or flip to `success` to test the kept path).
3. **Advance Clock:** Click **+3 days (72h) & check due**.
4. **Promise Board:** Open the **Why?** panel to inspect quote, backend record `REF-88412`, verdict, and audit trail.
5. **Approval Queue:** Review quote beside record beside draft, then Approve / Edit / Reject.
6. **Quality Tab:** Click **Run Claim Guard against ORD-1042 (pending)** to watch a false *"refund has been issued"* claim get blocked and replaced by the safe template, then inspect eval scores and trace spans.

## Optional Future AGI Tracing & Evals
Uncomment `fi-instrumentation`, `traceai-openai`, and `ai-evaluation[nli]` in `requirements.txt` and add `FI_API_KEY` / `FI_SECRET_KEY` to `.env`. Keep the code guard (`keeper/guard.py`) enabled as the real safety gate — as noted in `EVALS.md`, non-NLI word-overlap scorers can falsely mark *"refund issued"* as supported by *"refund pending"*.
# promisekeeper
