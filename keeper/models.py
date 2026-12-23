"""Pydantic v2 contracts matching docs/API.md and docs/DESIGN.md."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

PromiseType = Literal["refund", "shipment", "callback"]
PromiseStatus = Literal[
    "open",
    "due",
    "kept",
    "broken",
    "unverifiable",
    "awaiting_approval",
    "notified",
    "escalated",
    "needs_review",
]
ActionKind = Literal[
    "send_update",
    "ask_customer",
    "create_finance_ticket",
    "escalate_to_lead",
]
ApprovalStatus = Literal["pending", "approved", "edited", "rejected"]
ErrorCode = Literal[
    "INVALID_OUTPUT",
    "QUOTE_NOT_FOUND",
    "NO_RECORD",
    "MODEL_TIMEOUT",
    "VAGUE_DATE",
    "MISSING_ORDER",
    "CONDITIONAL_PROMISE",
    "CUSTOMER_ONLY",
]


class ExtractedPromiseItem(BaseModel):
    """Schema enforced on LLM extractor output."""

    message_id: str = Field(..., min_length=1)
    quote: str = Field(..., min_length=1)
    type: PromiseType
    amount: Optional[float] = Field(default=None, ge=0)
    due_phrase: Optional[str] = None
    needs_review: bool = False

    @field_validator("quote", "message_id")
    @classmethod
    def strip_required(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("must not be blank")
        return s

    @field_validator("due_phrase")
    @classmethod
    def strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        return s if s else None


class ExtractorResponse(BaseModel):
    promises: list[ExtractedPromiseItem] = Field(default_factory=list)


class AgentDecision(BaseModel):
    """Schema enforced on agent action planner output."""

    kind: ActionKind
    draft: str = Field(..., min_length=1)
    rationale: str = ""


class GuardResult(BaseModel):
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    used_template: bool = False
    safe_draft: Optional[str] = None


class CheckResult(BaseModel):
    promise_id: str
    verdict: Literal["open", "kept", "broken", "unverifiable", "needs_review"]
    detail: str
    record_reference: Optional[str] = None
    error_code: Optional[str] = None


class MessageRecord(BaseModel):
    id: str
    chat_id: str
    order_id: Optional[str] = None
    role: Literal["staff", "customer"]
    text: str
    sent_at: datetime
