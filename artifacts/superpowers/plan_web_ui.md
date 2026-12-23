# Promise Keeper — Web UI Replacement Plan (Zero Streamlit)

## Goal
Replace the Streamlit UI (`app.py`) with a fast, modern, hackathon-winning web application built on **Starlette + Uvicorn** (already installed in `.venv` — zero extra installs) and a bespoke **HTML/CSS/JS single-page dashboard** under `web/`.

## Why Starlette + Bespoke SPA
- Zero Streamlit, zero heavy Node build step, starts in <1 second with `.\.venv\Scripts\python.exe server.py`.
- Full visual control: crisp dark/light SaaS aesthetic, refined typography, color+word status badges, smooth view transitions, inline verbatim quote highlights, expandable "Why?" evidence drawers, side-by-side 3-column approval queue, live blocked-claim demo, animated KPI counters, and interactive trace span table.
- Reuses 100% of the tested `keeper/` backend (`db`, `extract`, `check`, `agent`, `guard`, `evals`, `trace`, `seed`) without altering core safety guarantees.

## Constraints & Risks
- **No extra pip installs:** Use `starlette` + `uvicorn` (already in `.venv`).
- **Keep core logic intact:** All 21 existing `pytest` tests and 40/40 evals must keep passing.
- **No XSS from pasted chats:** Escape all untrusted chat text in JS before rendering quote highlights.
- **Clear simulated-time labeling:** Persistent `SIMULATED TIME` pill in header.

## Step-by-Step Plan
1. **Build `server.py` (Starlette REST API + static file server)**
   - JSON endpoints wrapping `keeper/`:
     - `GET /api/state` (mode, simulated time, summary counts, ORD-1042 status)
     - `GET /api/chats`, `GET /api/chats/{chat_id}`, `POST /api/chats/custom`
     - `POST /api/chats/{chat_id}/extract`, `POST /api/chats/extract-all`
     - `GET /api/promises` (optional `?status=`), `GET /api/promises/{promise_id}/evidence`
     - `POST /api/clock/advance`, `POST /api/checker/run`, `POST /api/judge/ord1042`, `POST /api/reset`
     - `GET /api/actions`, `POST /api/actions/{action_id}/decide`
     - `POST /api/guard/test`, `GET /api/evals`, `POST /api/evals/run`, `GET /api/traces`
   - Serve `web/` static assets and `index.html` at `/`.
   - **Verify:** `.\.venv\Scripts\python.exe -m compileall -q server.py` and API smoke test via `starlette.testclient`.

2. **Build `web/index.html`, `web/styles.css`, `web/app.js`**
   - Cohesive modern control-room UI with sidebar (Engine badge, Simulated Clock controls, Judge Toggle for `ORD-1042`, Reset DB) and persistent top bar showing **SIMULATED TIME**.
   - 4 crisp tabs:
     1. **Chats** — seeded chat picker + custom chat form, "Find promises", "Extract ALL 20 chats", verbatim highlighted quotes, empty/error states.
     2. **Promise Board** — KPI strip + filter pills (`Open`, `Broken / Unverifiable`, `Needs Review`, `Kept`), expandable "Why?" drawer with quote, record JSON, and audit log.
     3. **Approval Queue** — 3-column side-by-side (`Original Quote` | `Backend Record` | `Proposed Draft`), guard pass/blocked badge, Approve / Save Edit / Reject actions.
     4. **Quality** — Live Blocked-Claim Demo (`ORD-1042` pending vs `"refund has been issued"`), eval score cards + "Run evals now", and trace span table.
   - **Verify:** Load in browser or verify HTTP 200 on `/`, `/styles.css`, `/app.js`, and all key `/api/*` endpoints.

3. **Add API tests, remove `app.py` (Streamlit), update `requirements.txt` & `README.md`**
   - Add `tests/test_server.py` covering core API routes, extraction, clock advance, judge toggle, guard blocking, and XSS-safe JSON responses.
   - Remove `app.py`, replace `streamlit` with `starlette` + `uvicorn` in `requirements.txt`, update `README.md` launch command to `.\.venv\Scripts\python.exe server.py`.
   - **Verify:** `.\.venv\Scripts\pytest -v` and `.\.venv\Scripts\python.exe evals\run_evals.py`.

4. **Review & Finish**
   - Append to `artifacts/superpowers/execution.md`, update `artifacts/superpowers/review.md` and `artifacts/superpowers/finish.md`.
