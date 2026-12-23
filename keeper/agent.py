"""Action planner & draft generator. Always passes drafts through keeper.guard.guard()."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from pydantic import ValidationError

from keeper import db
from keeper.config import get_settings
from keeper.guard import guard, safe_template
from keeper.llm import LLMError, call_json_llm
from keeper.models import AgentDecision
from keeper.trace import trace_span

AGENT_SYSTEM_PROMPT = """You are a careful customer support escalation agent for Promise Keeper.
A promise made by staff was NOT confirmed as kept. Choose the single best allowed action and draft an honest customer message.

Allowed actions (kind):
- "send_update": clear status update when record is pending or late
- "ask_customer": ask customer for missing info when details are incomplete
- "create_finance_ticket": refund failed, stuck, or wrong amount
- "escalate_to_lead": missing record (unverifiable) or urgent missed callback

Rules:
1. State ONLY facts present in the record JSON. Never claim a refund was issued/credited, an order shipped, or a call completed unless the record status confirms it.
2. Do NOT invent new dates or delivery timelines.
3. Do NOT invent or alter currency amounts.
4. Keep the draft concise, honest, and empathetic (2-4 sentences).

Output strictly valid JSON:
{"kind": "send_update", "draft": "...", "rationale": "..."}
"""


def _build_facts(promise: dict[str, Any], record: Optional[dict[str, Any]]) -> dict[str, Any]:
    return {
        "promise_id": promise["id"],
        "order_id": promise.get("order_id"),
        "type": promise["type"],
        "promised_amount": promise.get("amount"),
        "due_at": promise.get("due_at"),
        "quote": promise.get("quote"),
        "record_status": record["status"] if record else "missing",
        "record_amount": record["amount"] if record else None,
        "record_reference": record["reference"] if record else None,
        "record_updated_at": record["updated_at"] if record else None,
    }


def _choose_action_kind(promise: dict[str, Any], record: Optional[dict[str, Any]]) -> str:
    if record is None:
        return "escalate_to_lead"
    rec_status = (record.get("status") or "").lower()
    p_type = promise["type"]
    if p_type == "refund":
        if rec_status in ("failed", "rejected", "declined"):
            return "create_finance_ticket"
        if rec_status == "success" and promise.get("amount") is not None and (record.get("amount") or 0) < promise["amount"]:
            return "create_finance_ticket"
        return "send_update"
    if p_type == "callback":
        return "escalate_to_lead"
    return "send_update"


def plan_action(
    promise_id: str,
    *,
    mode: Optional[str] = None,
    force_draft: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Plan an allowed action, draft update, run claim guard, and enqueue for human approval."""
    promise = db.get_promise(promise_id, db_path=db_path)
    if not promise:
        raise KeyError(f"Promise not found: {promise_id}")

    record = db.get_record(promise.get("order_id"), promise["type"], db_path=db_path)
    facts = _build_facts(promise, record)
    settings = get_settings()
    effective_mode = (mode or settings.effective_mode).lower()

    with trace_span(
        "plan_action",
        attributes={"promise_id": promise_id, "order_id": promise.get("order_id"), "mode": effective_mode},
    ) as meta:
        kind = _choose_action_kind(promise, record)
        if force_draft is not None:
            original_draft = force_draft
        elif effective_mode == "demo":
            original_draft = safe_template(facts)
        else:
            user_prompt = "Create an honest next action and draft from these verified facts:\n" + json.dumps(facts, indent=2)
            try:
                raw = call_json_llm(AGENT_SYSTEM_PROMPT, user_prompt, trace_name="llm.plan_action")
                decision = AgentDecision.model_validate(raw)
                kind = decision.kind
                original_draft = decision.draft
            except (LLMError, ValidationError):
                original_draft = safe_template(facts)

        with trace_span(
            "guard_claim_check",
            attributes={"promise_id": promise_id, "record_status": facts["record_status"]},
        ) as guard_meta:
            g_res = guard(original_draft, facts)
            guard_meta["passed"] = g_res.passed
            guard_meta["reasons"] = g_res.reasons
            guard_meta["used_template"] = g_res.used_template

        final_draft = g_res.safe_draft if (not g_res.passed and g_res.safe_draft) else original_draft
        action_id, created = db.upsert_action(
            promise_id=promise_id,
            kind=kind,
            draft=final_draft,
            original_draft=original_draft,
            guard_passed=g_res.passed,
            guard_reasons=g_res.reasons,
            used_template=g_res.used_template,
            db_path=db_path,
        )
        meta["action_id"] = action_id
        meta["kind"] = kind
        meta["guard_passed"] = g_res.passed
        meta["created"] = created

        return {
            "action_id": action_id,
            "created": created,
            "kind": kind,
            "original_draft": original_draft,
            "final_draft": final_draft,
            "guard": g_res.model_dump(),
        }
