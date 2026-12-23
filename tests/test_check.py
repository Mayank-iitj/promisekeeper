"""Tests for code-only record verdicts and idempotency."""

from datetime import datetime
from pathlib import Path

from keeper import db
from keeper.agent import plan_action
from keeper.check import check_promise, evaluate_record
from keeper.config import IST


DUE = datetime(2026, 12, 26, 23, 59, tzinfo=IST)
AFTER_DUE = datetime(2026, 12, 27, 10, 0, tzinfo=IST)


def _promise(p_type="refund", amount=1000.0):
    return {
        "id": "p_test",
        "order_id": "ORD-1",
        "type": p_type,
        "amount": amount,
        "due_at": DUE.isoformat(),
    }


def test_refund_success_on_time():
    rec = {"status": "success", "amount": 1000.0, "updated_at": datetime(2026, 12, 26, 18, 0, tzinfo=IST).isoformat(), "reference": "REF-1"}
    res = evaluate_record(_promise(), rec, AFTER_DUE)
    assert res.verdict == "kept"
    assert res.record_reference == "REF-1"


def test_refund_success_late():
    rec = {"status": "success", "amount": 1000.0, "updated_at": datetime(2026, 12, 27, 9, 0, tzinfo=IST).isoformat(), "reference": "REF-1"}
    res = evaluate_record(_promise(), rec, AFTER_DUE)
    assert res.verdict == "broken"
    assert "late" in res.detail.lower()


def test_refund_pending_and_failed():
    for status in ("pending", "failed"):
        rec = {"status": status, "amount": 1000.0, "updated_at": DUE.isoformat(), "reference": "REF-1"}
        res = evaluate_record(_promise(), rec, AFTER_DUE)
        assert res.verdict == "broken"


def test_refund_wrong_amount():
    rec = {"status": "success", "amount": 700.0, "updated_at": datetime(2026, 12, 25, 12, 0, tzinfo=IST).isoformat(), "reference": "REF-1"}
    res = evaluate_record(_promise(amount=1000.0), rec, AFTER_DUE)
    assert res.verdict == "broken"
    assert "less than promised" in res.detail.lower()


def test_missing_record_is_unverifiable_never_kept():
    res = evaluate_record(_promise(), None, AFTER_DUE)
    assert res.verdict == "unverifiable"
    assert res.error_code == "NO_RECORD"


def test_repeated_check_and_action_are_idempotent(tmp_path: Path):
    test_db = tmp_path / "test.db"
    db.init_db(test_db)
    db.upsert_record("ORD-9", "refund", "pending", 1499.0, datetime(2026, 12, 23, 9, 0, tzinfo=IST), "REF-9", db_path=test_db)
    pid, created = db.insert_promise(
        chat_id="c1",
        order_id="ORD-9",
        message_id="m1",
        quote="Your refund of ₹1,499 will be processed in 3 days.",
        promise_type="refund",
        amount=1499.0,
        due_phrase="in 3 days",
        due_at=DUE,
        status="open",
        db_path=test_db,
    )
    assert created is True

    r1 = check_promise(pid, AFTER_DUE, db_path=test_db)
    assert r1.verdict == "broken"
    a1 = plan_action(pid, mode="demo", db_path=test_db)
    assert a1["created"] is True

    # Run again — must NOT duplicate actions
    check_promise(pid, AFTER_DUE, db_path=test_db)
    a2 = plan_action(pid, mode="demo", db_path=test_db)
    assert a2["created"] is False
    assert a2["action_id"] == a1["action_id"]
    assert len(db.list_actions(db_path=test_db)) == 1
