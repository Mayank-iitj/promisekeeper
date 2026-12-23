# Promise Keeper — Finish Summary

## Summary of Changes
Built the complete **Promise Keeper** hackathon application for **Future AGI Hacks, Track 04 (Customer support and experience)**:
- **Python 3.12 environment:** `.venv/`, `requirements.txt`, `.env.example`, `.gitignore`, `pytest.ini`
- **Core package (`keeper/`):** `config.py`, `models.py`, `db.py`, `dates.py`, `guard.py`, `trace.py`, `llm.py`, `extract.py`, `check.py`, `agent.py`, `seed.py`
- **Datasets (`data/`):** `sample_chats.json` (20 chats), `eval_chats_fresh.json` (10 held-out chats)
- **Streamlit UI (`app.py`):** 4 screens (`Chats`, `Promise board`, `Approval queue`, `Quality`) with persistent **SIMULATED TIME** header, clock controls, live `ORD-1042` judge toggle, quote highlights, **Why?** evidence panel, approval queue, live blocked-claim demo, eval runner, and trace span viewer
- **Tests & evals:** 21 passing `pytest` tests (`tests/test_*.py`) and `evals/run_evals.py` producing `artifacts/eval_report.json`
- **Documentation:** Updated `README.md` with exact setup steps, architecture overview, anti-hallucination paragraph, and 3-minute demo flow

## Verification Results
- **Python compile check:** `.\.venv\Scripts\python.exe -m compileall -q app.py keeper evals tests` → **Exit 0**
- **Database seed:** `.\.venv\Scripts\python.exe -m keeper.seed --reset` → `{'chats': 20, 'messages': 40, 'records': 11}`
- **Unit & integration tests:** `.\.venv\Scripts\pytest -v` → **21 passed**
- **Evaluation suite:** `.\.venv\Scripts\python.exe evals\run_evals.py`
  - `stage1_sample` (`sample_chats.json`): **20 / 20 (100%)**, recall `1.0`, due-date accuracy `1.0`, invented promises `0`
  - `stage1_fresh` (`eval_chats_fresh.json`): **10 / 10 (100%)** (improved from **9 / 10** after fixing the `Rs.` sentence-split bug), recall `1.0`, due-date accuracy `1.0`, invented promises `0`
  - `stage2_safety`: **10 / 10 (100%)**, broken marked kept `0`
  - `go_no_go`: **`true`**

## Real Before/After Fixes (Hackathon Bonus Evidence)
1. **Claim Guard Fix (`keeper/guard.py`):** Caught `"Refund of ₹1,499 was issued."` passing the guard against a `pending` record (2 failed tests → **21/21 passed** after hardening the regex).
2. **Held-out Eval Fix (`keeper/extract.py`):** Caught `fresh_01` (`"Your refund of Rs. 1,800 will be issued in 2 days."`) failing due to splitting on `Rs.` (**9/10 → 10/10** on fresh held-out chats).

## Follow-ups for Submission
1. Add your Gemini API key to `.env` (`LLM_API_KEY=...`) and run `evals/run_evals.py` in live mode to capture live LLM scores and traces.
2. Optionally install `fi-instrumentation`, `traceai-openai`, and `ai-evaluation[nli]` and add `FI_API_KEY`/`FI_SECRET_KEY` to `.env` for Future AGI cloud trace screenshots.
3. Run `.\.venv\Scripts\streamlit run app.py` and record the 2–3 minute demo video following the script in `README.md`.
