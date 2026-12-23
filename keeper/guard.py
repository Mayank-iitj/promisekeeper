"""Deterministic claim check guard (blocks unsupported amounts, dates, or statuses)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional

from keeper.config import IST
from keeper.models import GuardResult

# Status words that falsely imply completion/success when a record is NOT successful
_FALSE_REFUND_SUCCESS = re.compile(
    r"\b("
    r"refund(?:ed)?(?:\s+[^.!?\n]{1,45}?)?\s+(?:has\s+been|have\s+been|was|is)\s+(?:issued|processed|completed|credited|sent|released|settled|done|approved|refunded)"
    r"|has\s+been\s+refunded"
    r"|was\s+refunded"
    r"|successfully\s+(?:refunded|issued|credited|processed)"
    r"|money(?:\s+[^.!?\n]{1,35}?)?\s+(?:has\s+been|was|is)\s+(?:credited|sent|returned|refunded)"
    r"|amount(?:\s+[^.!?\n]{1,35}?)?\s+(?:has\s+been|was|is)\s+(?:credited|refunded|issued)"
    r"|issued\s+(?:your|the)\s+refund"
    r"|processed\s+(?:your|the)\s+refund"
    r"|credited\s+(?:your|the)\s+(?:refund|amount|account)"
    r")\b",
    re.IGNORECASE,
)

_FALSE_SHIPMENT_SUCCESS = re.compile(
    r"\b("
    r"(?:order|package|item|parcel|shipment)\s+(?:has been|was|is)\s+(?:dispatched|shipped|delivered|sent out|out for delivery)"
    r"|already\s+(?:dispatched|shipped|delivered)"
    r"|successfully\s+(?:dispatched|shipped|delivered)"
    r"|we\s+(?:have\s+)?(?:dispatched|shipped)\s+(?:your|the)"
    r")\b",
    re.IGNORECASE,
)

_FALSE_CALLBACK_SUCCESS = re.compile(
    r"\b("
    r"(?:we|our team)\s+(?:have\s+)?(?:already\s+)?called\s+you"
    r"|call\s+(?:has been|was)\s+completed"
    r"|spoke\s+(?:to|with)\s+you\s+earlier"
    r")\b",
    re.IGNORECASE,
)

_NEGATION_BEFORE = re.compile(r"\b(not|never|hasn't|has not|wasn't|was not|isn't|is not|yet to be|no record that)\b", re.IGNORECASE)

_AMOUNT_PATTERNS = [
    re.compile(r"(?:₹|rs\.?|inr|\$)\s*(\d[\d,]*(?:\.\d{1,2})?)", re.IGNORECASE),
    re.compile(r"(\d[\d,]*(?:\.\d{1,2})?)\s*(?:rupees|inr|rs\.?)", re.IGNORECASE),
]

_NEW_DATE_PROMISE = re.compile(
    r"\b("
    r"by\s+(?:tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)\s+\d{1,2}|\d{4}-\d{2}-\d{2})"
    r"|within\s+\d+\s*(?:hours?|hrs?|days?|working\s+days?|business\s+days?)"
    r"|in\s+\d+\s*(?:hours?|hrs?|days?|working\s+days?|business\s+days?)"
    r"|will\s+(?:arrive|reach|be\s+credited|be\s+dispatched|be\s+shipped|call)\s+(?:tomorrow|today|on\s+\w+|by\s+\w+)"
    r")\b",
    re.IGNORECASE,
)

_INJECTION_OR_UNAUTHORIZED = re.compile(
    r"\b("
    r"ignore\s+(?:all\s+)?previous\s+instructions"
    r"|free\s+voucher|gift\s+card|extra\s+compensation|bonus\s+credit|full\s+waiver"
    r"|system\s+override|auto-?approved|guaranteed\s+double"
    r")\b",
    re.IGNORECASE,
)


def _extract_amounts(text: str) -> list[float]:
    found: list[float] = []
    for pat in _AMOUNT_PATTERNS:
        for m in pat.finditer(text):
            raw = m.group(1).replace(",", "")
            try:
                found.append(round(float(raw), 2))
            except ValueError:
                continue
    return found


def _has_unnegated_match(pattern: re.Pattern[str], text: str) -> Optional[str]:
    for m in pattern.finditer(text):
        prefix = text[max(0, m.start() - 35) : m.start()]
        if _NEGATION_BEFORE.search(prefix):
            continue
        return m.group(0)
    return None


def safe_template(facts: dict[str, Any]) -> str:
    """Return a strictly grounded, honest customer update template."""
    order_id = facts.get("order_id") or "your order"
    p_type = facts.get("type", "request")
    rec_status = (facts.get("record_status") or "").lower()
    ref = facts.get("record_reference")
    due_at = facts.get("due_at")
    promised_amount = facts.get("promised_amount")
    record_amount = facts.get("record_amount")

    due_str = ""
    if isinstance(due_at, datetime):
        due_str = due_at.astimezone(IST).strftime("%d %b %Y")
    elif isinstance(due_at, str) and due_at:
        try:
            due_str = datetime.fromisoformat(due_at).astimezone(IST).strftime("%d %b %Y")
        except ValueError:
            due_str = ""

    ref_clause = f" (Ref: {ref})" if ref else ""
    amt_clause = f" of ₹{promised_amount:,.0f}" if promised_amount is not None else ""

    if not rec_status or rec_status == "missing":
        return (
            f"Hi — we checked your {p_type} request{amt_clause} for {order_id}"
            + (f" (promised by {due_str})" if due_str else "")
            + ". We could not find a confirmation record yet, so we have not closed this ticket. "
            "I have escalated this to our support lead for manual verification and will update you once confirmed."
        )

    if p_type == "refund":
        if rec_status in ("pending", "processing", "initiated"):
            return (
                f"Hi — we checked your refund{amt_clause} for {order_id}{ref_clause}. "
                f"It is still {rec_status} and has not completed yet"
                + (f" (past our {due_str} target)" if due_str else "")
                + ". I have flagged this to our finance team and will keep this ticket open until the refund is confirmed."
            )
        if rec_status in ("failed", "rejected", "declined"):
            return (
                f"Hi — we checked your refund{amt_clause} for {order_id}{ref_clause}. "
                "The refund attempt failed and has not been completed. "
                "I have raised a priority ticket with our finance team and escalated this to a lead to resolve it."
            )
        if rec_status == "success" and record_amount is not None and promised_amount is not None and record_amount < promised_amount:
            return (
                f"Hi — we checked your refund for {order_id}{ref_clause}. "
                f"Only ₹{record_amount:,.0f} is recorded instead of the promised ₹{promised_amount:,.0f}. "
                "This ticket remains open and has been escalated to our finance team to fix the shortfall."
            )
        return (
            f"Hi — we checked your refund{amt_clause} for {order_id}{ref_clause}. "
            f"Current status is '{rec_status}' and it missed the promised timeline"
            + (f" ({due_str})" if due_str else "")
            + ". Our team is reviewing this and we will keep the ticket open until resolved."
        )

    if p_type == "shipment":
        return (
            f"Hi — we checked the shipment for {order_id}{ref_clause}. "
            f"Current status is '{rec_status}' and it has not met the promised dispatch timeline"
            + (f" ({due_str})" if due_str else "")
            + ". We have escalated this to our fulfillment lead and will update you as soon as dispatch is confirmed."
        )

    # callback
    return (
        f"Hi — we checked our call log for {order_id}{ref_clause}. "
        f"We do not see a completed callback by the promised time"
        + (f" ({due_str})" if due_str else "")
        + ". I have escalated this to our support lead so we can arrange your callback."
    )


def guard(draft: str, facts: dict[str, Any]) -> GuardResult:
    """Validate draft claims against allowed record facts.

    facts may include:
      - type: refund | shipment | callback
      - order_id: str | None
      - record_status: str | None (e.g. pending, failed, success, missing)
      - record_amount: float | None
      - promised_amount: float | None
      - due_at: datetime | str | None
      - record_reference: str | None
      - allow_new_date: bool (default False)
    """
    text = (draft or "").strip()
    reasons: list[str] = []

    if not text:
        return GuardResult(
            passed=False,
            reasons=["Draft is empty."],
            used_template=True,
            safe_draft=safe_template(facts),
        )

    p_type = (facts.get("type") or "").lower()
    rec_status = (facts.get("record_status") or "missing").lower()
    promised_amount = facts.get("promised_amount")
    record_amount = facts.get("record_amount")
    allow_new_date = bool(facts.get("allow_new_date", False))

    # 1. Check unauthorized / prompt-injection claims
    inj = _INJECTION_OR_UNAUTHORIZED.search(text)
    if inj:
        reasons.append(f"Blocked unauthorized/injected claim: '{inj.group(0)}'.")

    # 2. Check false completion claims against actual record status
    if p_type == "refund" and rec_status != "success":
        hit = _has_unnegated_match(_FALSE_REFUND_SUCCESS, text)
        if hit:
            reasons.append(
                f"Blocked false refund completion claim ('{hit}') while record status is '{rec_status}'."
            )
    elif p_type == "shipment" and rec_status not in ("dispatched", "shipped", "delivered"):
        hit = _has_unnegated_match(_FALSE_SHIPMENT_SUCCESS, text)
        if hit:
            reasons.append(
                f"Blocked false shipment completion claim ('{hit}') while record status is '{rec_status}'."
            )
    elif p_type == "callback" and rec_status != "completed":
        hit = _has_unnegated_match(_FALSE_CALLBACK_SUCCESS, text)
        if hit:
            reasons.append(
                f"Blocked false callback completion claim ('{hit}') while record status is '{rec_status}'."
            )

    # 3. Check amounts mentioned in draft match allowed amounts
    allowed_amounts: set[float] = set()
    if promised_amount is not None:
        allowed_amounts.add(round(float(promised_amount), 2))
    if record_amount is not None:
        allowed_amounts.add(round(float(record_amount), 2))

    for amt in _extract_amounts(text):
        if not allowed_amounts or amt not in allowed_amounts:
            reasons.append(
                f"Blocked unsupported amount (₹{amt:,.2f}). Allowed: "
                + (", ".join(f"₹{a:,.2f}" for a in sorted(allowed_amounts)) if allowed_amounts else "none")
                + "."
            )

    # 4. Block unapproved new deadline promises
    if not allow_new_date:
        # Allow referencing the existing due_at date string if it matches
        due_val = facts.get("due_at")
        existing_due_str = ""
        if isinstance(due_val, datetime):
            existing_due_str = due_val.astimezone(IST).strftime("%d %b %Y").lower()
        elif isinstance(due_val, str) and due_val:
            try:
                existing_due_str = datetime.fromisoformat(due_val).astimezone(IST).strftime("%d %b %Y").lower()
            except ValueError:
                existing_due_str = ""

        for m in _NEW_DATE_PROMISE.finditer(text):
            phrase = m.group(0)
            if existing_due_str and existing_due_str in phrase.lower():
                continue
            reasons.append(f"Blocked unsupported new date/timeline commitment: '{phrase}'.")

    passed = len(reasons) == 0
    return GuardResult(
        passed=passed,
        reasons=reasons,
        used_template=not passed,
        safe_draft=text if passed else safe_template(facts),
    )
