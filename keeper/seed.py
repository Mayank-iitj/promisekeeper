"""Seed the simulated SQLite database with sample chats and backend records."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from keeper import db
from keeper.config import DEFAULT_SIMULATED_NOW, IST, PROJECT_ROOT


def load_sample_chats() -> list[dict]:
    path = PROJECT_ROOT / "data" / "sample_chats.json"
    return json.loads(path.read_text(encoding="utf-8"))


def seed_database(db_path: Optional[Path] = None, reset: bool = False) -> dict[str, int]:
    if reset:
        db.reset_db(db_path)
    else:
        db.init_db(db_path)

    db.set_simulated_now(DEFAULT_SIMULATED_NOW, db_path)

    chats = load_sample_chats()
    msg_count = 0
    for chat in chats:
        for m in chat["messages"]:
            sent_at = datetime.fromisoformat(m["sent_at"]).astimezone(IST)
            db.upsert_message(
                msg_id=m["id"],
                chat_id=chat["chat_id"],
                order_id=chat.get("order_id"),
                role=m["role"],
                text=m["text"],
                sent_at=sent_at,
                db_path=db_path,
            )
            msg_count += 1

    # Simulated source records (refund, shipment, callback) covering all proof scenarios:
    # - ORD-1042 refund is 'pending' by default (judge can flip to 'success' live in UI!)
    # - ORD-1045 shipment is 'dispatched' on time
    # - ORD-1051 callback is 'missed'
    # - ORD-1054 refund is 'success' but wrong amount (₹1,800 vs promised ₹2,200)
    # - ORD-1060 refund is 'failed'
    # - ORD-1062 shipment is 'dispatched' late
    # - ORD-1080 refund is 'success' on time
    # - ORD-1085 shipment is 'dispatched' on time, callback is 'completed' on time
    # - ORD-1091 intentionally has NO record -> unverifiable (NO_RECORD)
    seeded_records = [
        ("ORD-1042", "refund", "pending", 1499.0, "2026-12-23T09:25:00+05:30", "REF-88412"),
        ("ORD-1045", "shipment", "dispatched", None, "2026-12-24T15:00:00+05:30", "SHP-30119"),
        ("ORD-1051", "callback", "missed", None, "2026-12-23T11:30:00+05:30", "CALL-7741"),
        ("ORD-1054", "refund", "success", 1800.0, "2026-12-24T18:00:00+05:30", "REF-88490"),
        ("ORD-1060", "refund", "failed", 999.0, "2026-12-24T12:00:00+05:30", "REF-88501"),
        ("ORD-1062", "shipment", "dispatched", None, "2026-12-24T09:00:00+05:30", "SHP-30144"),
        ("ORD-1078", "callback", "pending", None, "2026-12-23T12:00:00+05:30", "CALL-7790"),
        ("ORD-1080", "refund", "success", 1299.0, "2026-12-24T10:30:00+05:30", "REF-88555"),
        ("ORD-1082", "shipment", "processing", None, "2026-12-23T16:00:00+05:30", "SHP-30188"),
        ("ORD-1085", "shipment", "dispatched", None, "2026-12-24T14:00:00+05:30", "SHP-30201"),
        ("ORD-1085", "callback", "completed", None, "2026-12-23T13:15:00+05:30", "CALL-7804"),
    ]
    for order_id, rec_type, status, amount, updated_iso, ref in seeded_records:
        db.upsert_record(
            order_id=order_id,
            rec_type=rec_type,
            status=status,
            amount=amount,
            updated_at=datetime.fromisoformat(updated_iso).astimezone(IST),
            reference=ref,
            db_path=db_path,
        )

    return {"chats": len(chats), "messages": msg_count, "records": len(seeded_records)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Promise Keeper demo database")
    parser.add_argument("--reset", action="store_true", help="Delete and recreate SQLite DB")
    args = parser.parse_args()
    summary = seed_database(reset=args.reset)
    print(f"Seeded Promise Keeper DB: {summary}")


if __name__ == "__main__":
    main()
