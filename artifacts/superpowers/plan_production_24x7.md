# Promise Keeper — Production & 24×7 Operational Plan

## Goal
Turn Promise Keeper from a local hackathon demo into a **robust, real, 24×7 operational service** with real-time chat/record ingestion webhooks, a continuous background promise-checker daemon, resilient SQLite concurrency (WAL mode + busy timeout), health/readiness endpoints, structured logging, Docker/Compose deployment, and complete operational tests.

## Honest External Boundaries
I will build and verify all application, worker, API, security, and container infrastructure directly in this repo. External live connections require credentials you supply in `.env`:
- **LLM:** `LLM_API_KEY` (Gemini / OpenAI-compatible)
- **Observability:** `FI_API_KEY`, `FI_SECRET_KEY` (Future AGI)
- **Outbound alerts (optional):** `ALERT_WEBHOOK_URL` (Slack/Discord/generic webhook) for notifying leads when a promise breaks or awaits approval
- **24×7 Hosting:** Deploy the provided `Dockerfile` / `docker-compose.yml` to any persistent host (VPS, Railway, Render, Fly.io, AWS EC2/Lightsail)

## Architecture Upgrades
1. **Real-Time Clock + Background 24×7 Worker (`keeper/worker.py`)**
   - Supports two explicit modes via `CLOCK_MODE`:
     - `simulated` (default for demo judge toggle)
     - `realtime` (true 24×7 wall-clock IST checking!)
   - Async/threaded daemon loop running inside `server.py` lifespan every `CHECK_INTERVAL_SECONDS` (default 60s), with graceful shutdown, exception isolation (never crashes loop), retry backoff, and heartbeat timestamp persisted in SQLite (`worker_last_run`, `worker_runs_total`, `worker_last_error`).
2. **SQLite Production Hardening (`keeper/db.py`)**
   - Enable `PRAGMA journal_mode = WAL;`, `PRAGMA busy_timeout = 5000;`, `PRAGMA synchronous = NORMAL;`.
   - Thread-safe connection handling for concurrent API requests + 24×7 worker ticks.
   - Add API-level idempotency and input validation (max lengths, safe JSON parsing).
3. **Real External Integration Endpoints (`server.py`)**
   - `GET /healthz` — liveness check (`200 OK`)
   - `GET /readyz` — checks SQLite connectivity + worker heartbeat status + configured mode
   - `POST /api/ingest/chat` — real webhook endpoint to ingest live support chat messages from any helpdesk (Zendesk, Freshdesk, Intercom, WhatsApp bridge, custom site) and immediately extract & track promises (optional `X-API-Key` header via `INGEST_API_KEY`)
   - `POST /api/ingest/record` — real webhook endpoint to push order/refund/shipment/callback updates from Shopify/Razorpay/Stripe/CRM
   - `POST /api/worker/tick` — trigger an immediate worker cycle (for ops/testing)
   - `GET /api/ops/status` — live operational telemetry (uptime, clock mode, worker heartbeat, pending queue, DB size, last errors)
   - Outbound notification hook (`keeper/notify.py`): on broken/unverifiable promise queued for approval, optionally POST signed JSON alert to `ALERT_WEBHOOK_URL` with timeout + retries (never sends customer messages automatically — approval gate stays sacred!).
4. **Structured Logging & Error Hardening (`server.py`, `keeper/worker.py`)**
   - JSON-structured logs (no secrets ever logged), consistent HTTP error handler (`400`/`401`/`404`/`500`), request validation.
5. **24×7 Deployment Artifacts**
   - `Dockerfile` (Python 3.12-slim, non-root user, persistent `/app/data` volume, built-in `HEALTHCHECK` against `/healthz`)
   - `docker-compose.yml` (`restart: unless-stopped`, persistent volumes for `data/` and `artifacts/`, `.env` loading)
   - `run_24x7.ps1` (Windows watchdog restart script for running 24×7 locally without Docker)
   - Update `.env.example` with `CLOCK_MODE`, `CHECK_INTERVAL_SECONDS`, `INGEST_API_KEY`, `ALERT_WEBHOOK_URL`, `HOST`, `PORT`.
6. **UI Operational Visibility (`web/`)**
   - Show live worker status & heartbeat indicator inside the existing strict **brown, white, and black** editorial UI (no new colors, no AI slop!).
7. **Full Automated Verification**
   - Add `tests/test_production.py` covering `/healthz`, `/readyz`, `/api/ops/status`, `/api/ingest/chat` + `/api/ingest/record` end-to-end webhook flow, `X-API-Key` auth enforcement, worker tick heartbeat, and SQLite WAL mode.
   - Re-run `pytest -v`, `evals/run_evals.py`, and `impeccable detect --json web/index.html web/styles.css web/app.js`.
   - Record execution, review, and finish artifacts under `artifacts/superpowers/`.
