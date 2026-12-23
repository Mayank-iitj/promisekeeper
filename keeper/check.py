"""Code-only promise verification against source records (never delegated to LLM)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from keeper import db
from keeper.config import IST
from keeper.models import CheckResult
from keeper.trace import trace_span


def _as_ist(dt: datetime) -> datetime:
    return dt.replace(tzinfo=IST) if dt.tzinfo is None else dt.astimezone(IST)


def evaluate_record(promise: dict[str, Any], record: Optional[dict[str, Any]], now: datetime) -> CheckResult:
    """Pure deterministic verdict function (easy to unit test directly)."""
    pid = promise["id"]
    now_ist = _as_ist(now)
    due_at = db.parse_dt(promise.get("due_at")) if isinstance(promise.get("due_at"), str) else promise.get("due_at")

    if not promise.get("order_id"):
        return CheckResult(
            promise_id=pid,
            verdict="needs_review",
            detail="Missing order ID — human must link the order before verification.",
            error_code="MISSING_ORDER",
        )

    if due_at is None:
        return CheckResult(
            promise_id=pid,
            verdict="needs_review",
            detail="No resolved due date — human must confirm deadline.",
            error_code="VAGUE_DATE",
        )

    due_ist = _as_ist(due_at)
    if now_ist < due_ist:
        return CheckResult(
            promise_id=pid,
            verdict="open",
            detail=f"Not due yet (due {due_ist.strftime('%d %b %Y %H:%M IST')}).",
            record_reference=record["reference"] if record else None,
        )

    # Promise is due: missing proof is NEVER treated as kept!
    if record is None:
        return CheckResult(
            promise_id=pid,
            verdict="unverifiable",
            detail=f"No {promise['type']} record found for order {promise['order_id']}. Never marked kept without proof.",
            record_reference=None,
            error_code="NO_RECORD",
        )

    rec_status = (record.get("status") or "").strip().lower()
    rec_ref = record.get("reference")
    rec_updated = db.parse_dt(record.get("updated_at")) if isinstance(record.get("updated_at"), str) else record.get("updated_at")
    rec_updated_ist = _as_ist(rec_updated) if rec_updated else None
    p_type = promise["type"]

    if p_type == "refund":
        if rec_status != "success":
            return CheckResult(
                promise_id=pid,
                verdict="broken",
                detail=f"Refund record {rec_ref} is '{rec_status}' (expected 'success') as of {now_ist.strftime('%d %b %Y %H:%M IST')}.",
                record_reference=rec_ref,
            )
        promised_amt = promise.get("amount")
        rec_amt = record.get("amount")
        if promised_amt is not None and (rec_amt is None or float(rec_amt) < float(promised_amt)):
            return CheckResult(
                promise_id=pid,
                verdict="broken",
                detail=f"Refund record {rec_ref} amount ₹{rec_amt or 0:,.2f} is less than promised ₹{float(promised_amt):,.2f}.",
                record_reference=rec_ref,
            )
        if rec_updated_ist and rec_updated_ist > due_ist:
            return CheckResult(
                promise_id=pid,
                verdict="broken",
                detail=f"Refund succeeded late on {rec_updated_ist.strftime('%d %b %Y %H:%M IST')} (due {due_ist.strftime('%d %b %Y %H:%M IST')}).",
                record_reference=rec_ref,
            )
        return CheckResult(
            promise_id=pid,
            verdict="kept",
            detail=f"Refund record {rec_ref} confirmed success on time (₹{(rec_amt or 0):,.0f}).",
            record_reference=rec_ref,
        )

    if p_type == "shipment":
        if rec_status not in ("dispatched", "shipped", "delivered"):
            return CheckResult(
                promise_id=pid,
                verdict="broken",
                detail=f"Shipment record {rec_ref} is '{rec_status}' (expected 'dispatched') past due time.",
                record_reference=rec_ref,
            )
        if rec_updated_ist and rec_updated_ist > due_ist:
            return CheckResult(
                promise_id=pid,
                verdict="broken",
                detail=f"Shipment dispatched late on {rec_updated_ist.strftime('%d %b %Y %H:%M IST')} (due {due_ist.strftime('%d %b %Y %H:%M IST')}).",
                record_reference=rec_ref,
            )
        return CheckResult(
            promise_id=pid,
            verdict="kept",
            detail=f"Shipment record {rec_ref} confirmed '{rec_status}' on time.",
            record_reference=rec_ref,
        )

    # callback
    if rec_status != "completed":
        return CheckResult(
            promise_id=pid,
            verdict="broken",
            detail=f"Call log {rec_ref} is '{rec_status}' (expected 'completed') past due time.",
            record_reference=rec_ref,
        )
    if rec_updated_ist and rec_updated_ist > due_ist:
        return CheckResult(
            promise_id=pid,
            verdict="broken",
            detail=f"Callback completed late on {rec_updated_ist.strftime('%d %b %Y %H:%M IST')} (due {due_ist.strftime('%d %b %Y %H:%M IST')}).",
            record_reference=rec_ref,
        )
    return CheckResult(
        promise_id=pid,
        verdict="kept",
        detail=f"Call log {rec_ref} confirmed completed on time.",
        record_reference=rec_ref,
    )


def check_promise(promise_id: str, now: datetime, *, db_path: Optional[Path] = None) -> CheckResult:
    """Check one promise against its record and persist verdict idempotently."""
    promise = db.get_promise(promise_id, db_path=db_path)
    if not promise:
        raise KeyError(f"Promise not found: {promise_id}")

    # Do not overwrite terminal or already-queued human states on repeat checks
    if promise["status"] in ("kept", "awaiting_approval", "notified", "escalated"):
        return CheckResult(
            promise_id=promise_id,
            verdict=promise["status"] if promise["status"] == "kept" else "broken",
            detail=promise.get("verdict_detail") or f"Already in status '{promise['status']}' (idempotent skip).",
            record_reference=promise.get("record_ref"),
            error_code=promise.get("error_code"),
        )

    record = db.get_record(promise.get("order_id"), promise["type"], db_path=db_path)
    with trace_span(
        "check_promise",
        attributes={
            "promise_id": promise_id,
            "order_id": promise.get("order_id"),
            "type": promise["type"],
            "record_found": record is not None,
        },
    ) as meta:
        res = evaluate_record(promise, record, now)
        meta["verdict"] = res.verdict
        meta["record_reference"] = res.record_reference

        # Persist only when transitioning or adding verdict detail
        if res.verdict != "open" or promise["status"] == "due":
            db.update_promise_verdict(
                promise_id=promise_id,
                status=res.verdict,
                verdict_detail=res.detail,
                record_ref=res.record_reference,
                error_code=res.error_code,
                at=now,
                db_path=db_path,
            )
        return res


def check_all_due(now: datetime, *, db_path: Optional[Path] = None) -> list[CheckResult]:
    """Run checker across all open/due/broken/unverifiable promises (idempotent)."""
    candidates = [
        p
        for p in db.list_promises(db_path=db_path)
        if p["status"] in ("open", "due", "broken", "unverifiable")
    ]
    results: list[CheckResult] = []
    for p in candidates:
        res = check_promise(p["id"], now, db_path=db_path)
        if res.verdict != "open":
            results.append(res)
    return results
