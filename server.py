"""Promise Keeper — Real-Time 24x7 Production Starlette API & Web Server.

Zero Streamlit. Zero auto-seeded mock data in production.
Features:
- Real-time Server-Sent Events (/api/events) for instant UI updates
- Continuous 24x7 background checker daemon with heartbeat
- Live Gemini extraction & action planning (via .env LLM_API_KEY)
- Real helpdesk/record webhook ingestion (/api/ingest/chat, /api/ingest/record)
- SQLite WAL concurrency, health/readiness probes, structured JSON logging
"""

from __future__ import annotations

import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncIterator, Optional

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from evals.run_evals import run_all_evals
from keeper import db
from keeper.config import PROJECT_ROOT, get_settings
from keeper.events import publish, subscribe
from keeper.extract import extract_promises
from keeper.guard import guard
from keeper.seed import load_sample_chats, seed_database
from keeper.trace import load_recent_traces
from keeper.worker import PromiseWorkerDaemon, get_worker_heartbeat, run_worker_tick

logging.basicConfig(
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
)
logger = logging.getLogger("promisekeeper.server")

WEB_DIR = PROJECT_ROOT / "web"
STARTED_AT = time.time()
_worker = PromiseWorkerDaemon()


def _ensure_db() -> None:
    db.init_db()
    if get_settings().auto_seed and not db.get_chat_ids():
        seed_database(reset=False)


def _chat_title_map() -> dict[str, str]:
    try:
        return {c["chat_id"]: c.get("title", c["chat_id"]) for c in load_sample_chats()}
    except Exception:
        return {}


def _serialize_promise(p: dict[str, Any]) -> dict[str, Any]:
    out = dict(p)
    out["needs_review"] = bool(out.get("needs_review"))
    return out


def _check_ingest_auth(request: Request) -> Optional[JSONResponse]:
    expected = get_settings().ingest_api_key
    if not expected:
        return None
    supplied = (request.headers.get("x-api-key") or "").strip()
    if not hmac.compare_digest(supplied, expected):
        return JSONResponse({"error": "Unauthorized: invalid or missing X-API-Key"}, status_code=401)
    return None


def _parse_iso_or_now(raw: Optional[str]) -> datetime:
    if not raw:
        return db.get_effective_now()
    dt = db.parse_dt(str(raw))
    return dt if dt else db.get_effective_now()


@asynccontextmanager
async def lifespan(_: Starlette) -> AsyncIterator[None]:
    _ensure_db()
    settings = get_settings()
    if settings.enable_worker:
        _worker.interval = settings.check_interval_seconds
        _worker.start()
    logger.info(
        "Server ready mode=%s clock_mode=%s auto_seed=%s worker=%s interval=%ss",
        settings.effective_mode,
        settings.clock_mode,
        settings.auto_seed,
        _worker.is_running,
        settings.check_interval_seconds,
    )
    try:
        yield
    finally:
        _worker.stop()


# ---------- Real-Time SSE Stream ----------
async def api_events(_: Request) -> StreamingResponse:
    return StreamingResponse(
        subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------- Health & Operations Probes ----------
async def healthz(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "promise-keeper"})


async def readyz(_: Request) -> JSONResponse:
    try:
        db.init_db()
        with db.connect() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception as exc:
        return JSONResponse({"status": "not_ready", "db": "error", "detail": type(exc).__name__}, status_code=503)

    settings = get_settings()
    hb = get_worker_heartbeat()
    return JSONResponse(
        {
            "status": "ready",
            "db": "ok",
            "mode": settings.effective_mode,
            "model": settings.llm_model,
            "clock_mode": settings.clock_mode,
            "auto_seed": settings.auto_seed,
            "worker_enabled": settings.enable_worker,
            "worker_running": _worker.is_running,
            "worker_last_run": hb["last_run"],
        }
    )


async def api_ops_status(_: Request) -> JSONResponse:
    _ensure_db()
    settings = get_settings()
    db_file = settings.db_path
    db_bytes = db_file.stat().st_size if db_file.exists() else 0
    return JSONResponse(
        {
            "uptime_seconds": round(time.time() - STARTED_AT, 1),
            "mode": settings.effective_mode,
            "model": settings.llm_model,
            "clock_mode": settings.clock_mode,
            "auto_seed": settings.auto_seed,
            "check_interval_seconds": settings.check_interval_seconds,
            "worker_running": _worker.is_running,
            "ingest_auth_enabled": bool(settings.ingest_api_key),
            "alert_webhook_enabled": bool(settings.alert_webhook_url),
            "db_size_bytes": db_bytes,
            "total_records": len(db.list_records()),
            "pending_actions": len(db.list_actions(approval="pending")),
            "total_promises": len(db.list_promises()),
            "heartbeat": get_worker_heartbeat(),
        }
    )


async def api_worker_tick(_: Request) -> JSONResponse:
    _ensure_db()
    res = run_worker_tick()
    return JSONResponse(res)


# ---------- Real External Ingestion Webhooks ----------
async def api_ingest_chat(request: Request) -> JSONResponse:
    auth_err = _check_ingest_auth(request)
    if auth_err:
        return auth_err
    _ensure_db()
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    chat_id = str(body.get("chat_id") or "").strip()[:120]
    order_id = str(body.get("order_id") or "").strip()[:120] or None
    messages = body.get("messages")
    if not chat_id or not isinstance(messages, list) or not messages:
        return JSONResponse({"error": "chat_id and non-empty messages[] are required"}, status_code=400)

    saved_msgs = 0
    for idx, m in enumerate(messages[:100]):
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "").strip().lower()
        text = str(m.get("text") or "").strip()[:4000]
        if role not in ("staff", "customer") or not text:
            continue
        msg_id = str(m.get("id") or f"{chat_id}_m{idx + 1}").strip()[:120]
        sent_at = _parse_iso_or_now(m.get("sent_at"))
        msg_order = str(m.get("order_id") or "").strip()[:120] or order_id
        db.upsert_message(msg_id, chat_id, msg_order, role, text, sent_at)
        saved_msgs += 1

    if saved_msgs == 0:
        return JSONResponse({"error": "No valid messages (role must be staff/customer with non-empty text)"}, status_code=400)

    res = extract_promises(chat_id)
    promises = [_serialize_promise(p) for p in db.list_promises() if p["chat_id"] == chat_id]
    publish("chat_ingested", {"chat_id": chat_id, "order_id": order_id, "promises": len(promises)})
    return JSONResponse(
        {
            "chat_id": chat_id,
            "messages_saved": saved_msgs,
            "source": res["source"],
            "saved_ids": res.get("saved_ids", []),
            "rejected": res.get("rejected", []),
            "promises": promises,
        },
        status_code=201,
    )


async def api_ingest_record(request: Request) -> JSONResponse:
    auth_err = _check_ingest_auth(request)
    if auth_err:
        return auth_err
    _ensure_db()
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    order_id = str(body.get("order_id") or "").strip()[:120]
    rec_type = str(body.get("type") or "").strip().lower()
    status = str(body.get("status") or "").strip().lower()[:60]
    reference = str(body.get("reference") or "").strip()[:120]
    raw_amount = body.get("amount")
    amount: Optional[float] = None
    if raw_amount is not None and raw_amount != "":
        try:
            amount = float(raw_amount)
        except (TypeError, ValueError):
            return JSONResponse({"error": "amount must be numeric"}, status_code=400)

    if not order_id or rec_type not in ("refund", "shipment", "callback") or not status or not reference:
        return JSONResponse(
            {"error": "order_id, type (refund|shipment|callback), status, and reference are required"},
            status_code=400,
        )

    updated_at = _parse_iso_or_now(body.get("updated_at"))
    db.upsert_record(order_id, rec_type, status, amount, updated_at, reference)
    tick = run_worker_tick()
    publish("record_updated", {"order_id": order_id, "type": rec_type, "status": status, "reference": reference})
    return JSONResponse(
        {
            "order_id": order_id,
            "type": rec_type,
            "status": status,
            "amount": amount,
            "reference": reference,
            "updated_at": updated_at.isoformat(),
            "worker_tick": tick,
        }
    )


# ---------- Dashboard API ----------
async def api_state(_: Request) -> JSONResponse:
    _ensure_db()
    settings = get_settings()
    now_dt = db.get_effective_now()
    all_p = db.list_promises()
    pending_actions = db.list_actions(approval="pending")
    records = db.list_records()

    counts = {
        "total": len(all_p),
        "open": sum(1 for p in all_p if p["status"] in ("open", "due")),
        "broken": sum(
            1
            for p in all_p
            if p["status"] in ("broken", "unverifiable", "awaiting_approval", "notified", "escalated")
        ),
        "needs_review": sum(1 for p in all_p if p["status"] == "needs_review"),
        "kept": sum(1 for p in all_p if p["status"] == "kept"),
        "pending_actions": len(pending_actions),
        "records": len(records),
    }

    return JSONResponse(
        {
            "mode": settings.effective_mode,
            "model": settings.llm_model,
            "clock_mode": settings.clock_mode,
            "auto_seed": settings.auto_seed,
            "server_now": now_dt.isoformat(),
            "server_now_label": now_dt.strftime("%a, %d %b %Y · %H:%M:%S IST"),
            "worker_running": _worker.is_running,
            "heartbeat": get_worker_heartbeat(),
            "counts": counts,
        }
    )


async def api_list_records(_: Request) -> JSONResponse:
    _ensure_db()
    return JSONResponse({"records": db.list_records()})


async def api_list_chats(_: Request) -> JSONResponse:
    _ensure_db()
    titles = _chat_title_map()
    all_p = db.list_promises()
    p_count: dict[str, int] = {}
    for p in all_p:
        p_count[p["chat_id"]] = p_count.get(p["chat_id"], 0) + 1
    chats = [
        {"chat_id": cid, "title": titles.get(cid, cid), "promise_count": p_count.get(cid, 0)}
        for cid in db.get_chat_ids()
    ]
    return JSONResponse({"chats": chats})


async def api_get_chat(request: Request) -> JSONResponse:
    _ensure_db()
    chat_id = request.path_params["chat_id"]
    messages = db.get_messages(chat_id)
    if not messages:
        return JSONResponse({"error": "Chat not found"}, status_code=404)
    promises = [_serialize_promise(p) for p in db.list_promises() if p["chat_id"] == chat_id]
    titles = _chat_title_map()
    return JSONResponse(
        {
            "chat_id": chat_id,
            "title": titles.get(chat_id, chat_id),
            "messages": messages,
            "promises": promises,
        }
    )


async def api_create_custom_chat(request: Request) -> JSONResponse:
    _ensure_db()
    body = await request.json()
    chat_id = (body.get("chat_id") or f"chat_{int(time.time())}").strip()[:120]
    order_id = (body.get("order_id") or "").strip()[:120] or None
    customer_text = (body.get("customer_text") or "").strip()[:4000]
    staff_text = (body.get("staff_text") or "").strip()[:4000]
    if not staff_text and not customer_text:
        return JSONResponse({"error": "Provide at least one message."}, status_code=400)

    now_dt = db.get_effective_now()
    if customer_text:
        db.upsert_message(f"{chat_id}_m1", chat_id, order_id, "customer", customer_text, now_dt)
    if staff_text:
        db.upsert_message(f"{chat_id}_m2", chat_id, order_id, "staff", staff_text, now_dt)

    res = extract_promises(chat_id)
    promises = [_serialize_promise(p) for p in db.list_promises() if p["chat_id"] == chat_id]
    publish("chat_ingested", {"chat_id": chat_id, "order_id": order_id, "promises": len(promises)})
    return JSONResponse(
        {
            "chat_id": chat_id,
            "source": res["source"],
            "saved_ids": res.get("saved_ids", []),
            "rejected": res.get("rejected", []),
            "promises": promises,
        }
    )


async def api_extract_chat(request: Request) -> JSONResponse:
    _ensure_db()
    chat_id = request.path_params["chat_id"]
    if not db.get_messages(chat_id):
        return JSONResponse({"error": "Chat not found"}, status_code=404)
    res = extract_promises(chat_id)
    promises = [_serialize_promise(p) for p in db.list_promises() if p["chat_id"] == chat_id]
    publish("promises_extracted", {"chat_id": chat_id, "count": len(promises)})
    return JSONResponse(
        {
            "chat_id": chat_id,
            "source": res["source"],
            "saved_ids": res.get("saved_ids", []),
            "rejected": res.get("rejected", []),
            "promises": promises,
        }
    )


async def api_list_promises(request: Request) -> JSONResponse:
    _ensure_db()
    bucket = (request.query_params.get("bucket") or "all").lower()
    all_p = [_serialize_promise(p) for p in db.list_promises()]
    if bucket == "open":
        items = [p for p in all_p if p["status"] in ("open", "due")]
    elif bucket == "broken":
        items = [
            p
            for p in all_p
            if p["status"] in ("broken", "unverifiable", "awaiting_approval", "notified", "escalated")
        ]
    elif bucket == "needs_review":
        items = [p for p in all_p if p["status"] == "needs_review"]
    elif bucket == "kept":
        items = [p for p in all_p if p["status"] == "kept"]
    else:
        items = all_p
    return JSONResponse({"promises": items})


async def api_promise_evidence(request: Request) -> JSONResponse:
    _ensure_db()
    pid = request.path_params["promise_id"]
    p = db.get_promise(pid)
    if not p:
        return JSONResponse({"error": "Promise not found"}, status_code=404)
    record = db.get_record(p.get("order_id"), p["type"])
    audit = db.get_audit(pid, limit=25)
    return JSONResponse({"promise": _serialize_promise(p), "record": record, "audit": audit})


async def api_run_checker(_: Request) -> JSONResponse:
    _ensure_db()
    tick = run_worker_tick()
    return JSONResponse({"checked_count": tick["checked_count"], "tick": tick})


async def api_reset(request: Request) -> JSONResponse:
    """Clear database cleanly. Only loads sample eval fixtures if {"seed": true} is explicitly sent."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    if body.get("seed") is True:
        summary = seed_database(reset=True)
        publish("db_reset", {"seeded": True})
        return JSONResponse({"reset": True, "seeded": True, "summary": summary})
    db.reset_db()
    publish("db_reset", {"seeded": False})
    return JSONResponse({"reset": True, "seeded": False})


async def api_list_actions(_: Request) -> JSONResponse:
    _ensure_db()
    actions = db.list_actions()
    enriched = []
    for a in actions:
        item = dict(a)
        item["record"] = db.get_record(a.get("order_id"), a["promise_type"])
        item["guard_passed"] = bool(item.get("guard_passed"))
        item["used_template"] = bool(item.get("used_template"))
        enriched.append(item)
    return JSONResponse(
        {
            "pending": [a for a in enriched if a["approval"] == "pending"],
            "decided": [a for a in enriched if a["approval"] != "pending"],
        }
    )


async def api_decide_action(request: Request) -> JSONResponse:
    _ensure_db()
    action_id = request.path_params["action_id"]
    body = await request.json()
    choice = (body.get("choice") or "").strip().lower()
    text = body.get("text")
    try:
        updated = db.decide(action_id, choice, text=text)
    except KeyError:
        return JSONResponse({"error": "Action not found"}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    publish("action_decided", {"action_id": action_id, "choice": choice})
    return JSONResponse({"action": updated})


async def api_test_guard(request: Request) -> JSONResponse:
    """Validate a draft message against a real DB record or explicitly supplied facts."""
    _ensure_db()
    body = await request.json()
    draft = body.get("draft") or ""
    order_id = (body.get("order_id") or "").strip() or None
    rec_type = (body.get("type") or "refund").strip().lower()
    rec = db.get_record(order_id, rec_type) if order_id else None

    if rec:
        facts = {
            "type": rec["type"],
            "order_id": rec["order_id"],
            "record_status": rec["status"],
            "record_amount": rec["amount"],
            "promised_amount": float(body.get("promised_amount")) if body.get("promised_amount") is not None else rec["amount"],
            "due_at": body.get("due_at"),
            "record_reference": rec["reference"],
        }
    else:
        raw_amt = body.get("promised_amount")
        facts = {
            "type": rec_type if rec_type in ("refund", "shipment", "callback") else "refund",
            "order_id": order_id or "UNKNOWN",
            "record_status": (body.get("record_status") or "pending").strip().lower(),
            "record_amount": float(raw_amt) if raw_amt not in (None, "") else None,
            "promised_amount": float(raw_amt) if raw_amt not in (None, "") else None,
            "due_at": body.get("due_at"),
            "record_reference": (body.get("reference") or "").strip() or None,
        }
    res = guard(draft, facts)
    return JSONResponse({"facts": facts, "result": res.model_dump()})


async def api_get_evals(_: Request) -> JSONResponse:
    report_path = PROJECT_ROOT / "artifacts" / "eval_report.json"
    if not report_path.exists():
        return JSONResponse({"exists": False, "report": None})
    return JSONResponse({"exists": True, "report": json.loads(report_path.read_text(encoding="utf-8"))})


async def api_run_evals(_: Request) -> JSONResponse:
    report = run_all_evals(mode=get_settings().effective_mode)
    publish("evals_completed", {"go_no_go": report.get("go_no_go")})
    return JSONResponse({"exists": True, "report": report})


async def api_get_traces(_: Request) -> JSONResponse:
    return JSONResponse({"traces": load_recent_traces(limit=50)})


FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="6" fill="#000000"/>'
    '<rect x="16" y="4" width="17" height="17" rx="2" transform="rotate(45 16 4)" fill="#ef233c"/>'
    '</svg>'
)


async def favicon(_: Request) -> Response:
    return Response(content=FAVICON_SVG, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


async def landing(_: Request) -> FileResponse:
    return FileResponse(WEB_DIR / "landing.html", headers={"Cache-Control": "no-store"})


async def index(_: Request) -> FileResponse:
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-store"})


routes = [
    Route("/", landing),
    Route("/favicon.ico", favicon),
    Route("/app", index),
    Route("/app/", index),
    Route("/healthz", healthz),
    Route("/readyz", readyz),
    Route("/api/events", api_events),
    Route("/api/ops/status", api_ops_status),
    Route("/api/worker/tick", api_worker_tick, methods=["POST"]),
    Route("/api/ingest/chat", api_ingest_chat, methods=["POST"]),
    Route("/api/ingest/record", api_ingest_record, methods=["POST"]),
    Route("/api/state", api_state),
    Route("/api/records", api_list_records),
    Route("/api/chats", api_list_chats),
    Route("/api/chats/custom", api_create_custom_chat, methods=["POST"]),
    Route("/api/chats/{chat_id}", api_get_chat),
    Route("/api/chats/{chat_id}/extract", api_extract_chat, methods=["POST"]),
    Route("/api/promises", api_list_promises),
    Route("/api/promises/{promise_id}/evidence", api_promise_evidence),
    Route("/api/checker/run", api_run_checker, methods=["POST"]),
    Route("/api/reset", api_reset, methods=["POST"]),
    Route("/api/actions", api_list_actions),
    Route("/api/actions/{action_id}/decide", api_decide_action, methods=["POST"]),
    Route("/api/guard/test", api_test_guard, methods=["POST"]),
    Route("/api/evals", api_get_evals),
    Route("/api/evals/run", api_run_evals, methods=["POST"]),
    Route("/api/traces", api_get_traces),
    Mount("/", app=StaticFiles(directory=str(WEB_DIR)), name="static"),
]

from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware


class _NoCacheAssetsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.endswith((".js", ".css", ".html")):
            response.headers["Cache-Control"] = "no-store"
        return response


app = Starlette(
    routes=routes,
    lifespan=lifespan,
    middleware=[Middleware(_NoCacheAssetsMiddleware)],
)


if __name__ == "__main__":
    settings = get_settings()
    _ensure_db()
    print(f"Promise Keeper running at http://{settings.host}:{settings.port} (mode={settings.effective_mode}, clock={settings.clock_mode})")
    uvicorn.run(app, host=settings.host, port=settings.port)
