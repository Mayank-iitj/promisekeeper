"""Tests for agent action planning, forced unsafe draft blocking, and approval transitions."""

from datetime import datetime
from pathlib import Path

from keeper import db
from keeper.agent import plan_action
from keeper.config import IST


def test_agent_blocks_forced_false_claim_and_uses_safe_template(tmp_path: Path):
    test_db = tmp_path / "agent.db"
    db.init_db(test_db)
    db.upsert_record("ORD-42", "refund", "pending", 1499.0, datetime(2026, 12, 23, 9, 0, tzinfo=IST), "REF-42", db_path=test_db)
    pid, _ = db.insert_promise(
        chat_id="c42",
        order_id="ORD-42",
        message_id="m2",
        quote="Your refund of ₹1,499 will be processed in 3 days.",
        promise_type="refund",
        amount=1499.0,
        due_phrase="in 3 days",
        due_at=datetime(2026, 12, 26, 23, 59, tzinfo=IST),
        status="broken",
        db_path=test_db,
    )

    out = plan_action(
        pid,
        mode="demo",
        force_draft="Good news! Your refund of ₹1,499 has been issued.",
        db_path=test_db,
    )
    assert out["guard"]["passed"] is False
    assert out["guard"]["used_template"] is True
    assert "pending" in out["final_draft"].lower()

    # Approve via decide()
    decided = db.decide(out["action_id"], "approve", db_path=test_db)
    assert decided["approval"] == "approved"
    assert db.get_promise(pid, db_path=test_db)["status"] == "notified"
