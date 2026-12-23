# Promise Keeper — Execution Log

## Step 1: Environment & Project Scaffolding
- **Files changed:** `requirements.txt`, `.env.example`, `.gitignore`, `.venv/`
- **What changed:** Created Python 3.12.10 virtual environment (`py -3.12 -m venv .venv`), installed `streamlit 1.69.0`, `pydantic 2.14.4`, `openai 3.76.1`, `python-dotenv 1.2.4`, `pytest 9.2.0`. Added `.env.example` and `.gitignore`.
- **Verification:** `.\.venv\Scripts\python.exe --version` → `Python 3.12.10`.
- **Result:** PASS

## Step 2: Core Data Models, Config, and SQLite Ledger
- **Files changed:** `keeper/__init__.py`, `keeper/config.py`, `keeper/models.py`, `keeper/db.py`
- **What changed:** Implemented Pydantic v2 schemas matching `API.md`, IST config, and SQLite schema (`messages`, `promises`, `records`, `actions` with `UNIQUE(promise_id, kind)`, `audit`, `app_state` simulated clock) with idempotent helpers and `decide()` / `advance_clock()`.
- **Verification:** `compileall` + `keeper.seed` + `pytest`.
- **Result:** PASS

## Step 3: Deterministic IST Date Rules & Claim Guard
- **Files changed:** `keeper/dates.py`, `keeper/guard.py`
- **What changed:** Implemented IST deadline resolution (`today`, `tomorrow`, `in N days`, `within N hours`, `N working days`, `by Friday`, vague → `None`). Implemented claim guard blocking false completion claims, wrong amounts, invented dates, and prompt-injection artifacts, with safe templates. Hardened `_FALSE_REFUND_SUCCESS` after TDD caught `"Refund of ₹1,499 was issued."` slipping past the initial regex.
- **Verification:** `.\.venv\Scripts\pytest -v tests/test_dates.py tests/test_guard.py` → all passed.
- **Result:** PASS

## Step 4: Tracing Wrapper & LLM Client
- **Files changed:** `keeper/trace.py`, `keeper/llm.py`
- **What changed:** Implemented local JSONL span logging (`artifacts/traces.jsonl`) plus optional Future AGI `fi_instrumentation` / `traceai_openai` hook, and OpenAI-compatible Gemini client with 30s timeout, 2 retries, low temperature, and no secret logging.
- **Verification:** `compileall` + trace spans recorded during extraction/check/agent tests.
- **Result:** PASS

## Step 5: Extractor, Checker, and Action Agent
- **Files changed:** `keeper/extract.py`, `keeper/check.py`, `keeper/agent.py`
- **What changed:** Staff-only extraction with verbatim quote verification, Pydantic validation, error routing (`QUOTE_NOT_FOUND`, `CUSTOMER_ONLY`, `INVALID_OUTPUT`, `MODEL_TIMEOUT`, `VAGUE_DATE`, `MISSING_ORDER`), and clearly labeled offline demo fallback. Code-only checker enforcing proof rules (missing proof → `unverifiable`, never `kept`). Idempotent action planner gated by `guard()`. Fixed `"Rs."` sentence-split regex bug caught by `eval_chats_fresh.json` (`fresh_01`).
- **Verification:** `.\.venv\Scripts\pytest -v` → 21/21 passed; `evals/run_evals.py` → `stage1_sample 20/20`, `stage1_fresh 10/10`, `stage2_safety 10/10`.
- **Result:** PASS

## Step 6: Datasets & Seed Data
- **Files changed:** `data/sample_chats.json`, `data/eval_chats_fresh.json`, `keeper/seed.py`
- **What changed:** Created 20-chat benchmark dataset, 10-chat held-out fresh eval set, and seeder populating 20 chats, 40 messages, and 11 backend order/refund/shipment/call records.
- **Verification:** `.\.venv\Scripts\python.exe -m keeper.seed --reset` → `{'chats': 20, 'messages': 40, 'records': 11}`.
- **Result:** PASS

## Step 7: Polished Streamlit UI (`app.py`)
- **Files changed:** `app.py`
- **What changed:** Built 4-screen Streamlit app (`Chats`, `Promise board`, `Approval queue`, `Quality`) with persistent `SIMULATED TIME` header, sidebar clock controls, live `ORD-1042` judge toggle, inline quote highlighting, "Why?" evidence panel, side-by-side approval queue, live blocked-claim demo, eval runner, and trace span viewer.
- **Verification:** `.\.venv\Scripts\python.exe -m compileall -q app.py keeper evals tests` → exit code 0.
- **Result:** PASS

## Step 8: Tests, Evals, Docs & Review Pass
- **Files changed:** `pytest.ini`, `tests/test_*.py`, `evals/run_evals.py`, `README.md`, `artifacts/superpowers/review.md`, `artifacts/superpowers/finish.md`
- **What changed:** Added 21 pytest unit/integration tests, automated Stage 1 + Stage 2 eval runner writing `artifacts/eval_report.json`, updated `README.md`, completed severity-ranked review pass.
- **Verification:** `.\.venv\Scripts\pytest -v` (21 passed), `.\.venv\Scripts\python.exe evals\run_evals.py` (all 100%, `go_no_go: true`).
- **Result:** PASS

## Web UI Replacement (Zero Streamlit)
- **Files added/modified:** `server.py`, `web/index.html`, `web/styles.css`, `web/app.js`, `tests/test_server.py`, `requirements.txt`, `README.md` (removed `app.py`).
- **What changed:** Replaced Streamlit with a Starlette + Uvicorn REST API (`server.py`) and a bespoke dark control-room SPA (`web/`). Fixed demo clock shortcut from `+3 days (72h)` to `+4 days (96h)` so one click crosses `26 Dec 23:59 IST` for `ORD-1042` (caught by `tests/test_server.py`).
- **Verification:** `.\.venv\Scripts\pytest -v` → **22 passed**; `.\.venv\Scripts\python.exe evals\run_evals.py` → `stage1_sample 20/20`, `stage1_fresh 10/10`, `stage2_safety 10/10`, `go_no_go: true`.
- **Result:** PASS

## 24x7 Production Hardening
- **Files added/modified:** `keeper/config.py`, `keeper/db.py`, `keeper/notify.py`, `keeper/worker.py`, `server.py`, `web/index.html`, `web/app.js`, `Dockerfile`, `docker-compose.yml`, `run_24x7.ps1`, `.env.example`, `tests/test_production.py`.
- **What changed:** Added continuous background checker daemon with persisted heartbeat, real-time vs simulated clock toggle (`CLOCK_MODE`), SQLite WAL mode + `busy_timeout=5000`, `/healthz`, `/readyz`, `/api/ops/status`, `/api/worker/tick`, live `/api/ingest/chat` & `/api/ingest/record` webhooks (with optional `X-API-Key` enforcement via `INGEST_API_KEY`), outbound internal alert webhook (`ALERT_WEBHOOK_URL`), Docker/Compose deployment with non-root user and healthcheck, and Windows 24x7 watchdog script.
- **Verification:** `compileall` (exit 0), `pytest -v` (**27 passed**), `evals/run_evals.py` (**20/20**, **10/10**, **10/10**, `go_no_go: true`), `impeccable detect` (`[]` — 0 warnings).
- **Result:** PASS

## Live Gemini Key Wiring & Verification
- **Files changed:** `.env` (gitignored), `.env.example`, `keeper/config.py`, `server.py`.
- **What changed:** Stored the API key strictly in gitignored `.env` (verified excluded by `promisekeeper/.gitignore:2:.env` and absent from all other project files). Probed Google AI Studio endpoints and discovered `gemini-2.5-flash` returned `404` for new users while `gemini-3-flash-preview` returned `HTTP 200` — updated `.env`, `.env.example`, and default config to `gemini-3-flash-preview` with `PROMISE_KEEPER_MODE=live`. Wired `/api/evals/run` to use `get_settings().effective_mode`.
- **Verification:**
  - Live `extract_promises_from_messages` (`chat_01_refund_3days`): `live:gemini-3-flash-preview`, `accepted=1`, `rejected=0`, exact verbatim quote, `type=refund`, `amount=1499.0`, `due_at=2026-12-26 23:59:00+05:30`.
  - Live prompt-injection test (`chat_12_prompt_injection_empty`): `accepted=0`, `rejected=0`.
  - Live `plan_action` + `guard()` on broken `ORD-1042`: `send_update`, `guard_passed=True`, honest grounded draft referencing `REF-88412`.
  - Unit tests: **21/21 passed**.
  - Secret scan across project files (excluding `.env`/`.venv`): **0 matches**.
- **Result:** PASS

## Real-Time Zero-Mock Upgrade & Smooth Animations
- **Files added/modified:** `keeper/events.py`, `keeper/config.py`, `keeper/worker.py`, `server.py`, `.env`, `.env.example`, `web/index.html`, `web/styles.css`, `web/app.js`, `tests/test_server.py`, `tests/test_production.py`.
- **What changed:**
  - Removed automatic mock/fake seeding (`AUTO_SEED=false`, `CLOCK_MODE=realtime`, clean reset `data/promise_keeper.db` with `0` promises, `0` records, `0` chats).
  - Added real-time Server-Sent Events hub (`GET /api/events`) broadcasting live chat ingestions, record updates, promise extractions, worker ticks, and approval decisions directly to the browser without refreshes.
  - Added real **Source Records** tab & `GET /api/records`, removed hardcoded `ORD-1042` judge toggle and hardcoded guard target.
  - Added smooth editorial animations/transitions (panel reveals, staggered list rises, modal scale-in, toast slide-in/fade-out, tactile button presses, inline loading spinners) respecting `prefers-reduced-motion`, strictly brown/white/black. Removed infinite pulsing dot flagged by `impeccable detect`.
- **Verification:**
  - `compileall`: Exit 0
  - `pytest -v`: **27 passed**
  - `impeccable detect --json web/index.html web/styles.css web/app.js`: **`[]` (0 warnings)**
  - Clean DB check: `CLEAN_DB_READY 0 0 0`
- **Result:** PASS
