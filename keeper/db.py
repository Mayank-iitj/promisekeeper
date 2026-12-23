"""SQLite ledger, simulated clock, actions queue, and full audit log."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator, Optional

from keeper.config import DEFAULT_SIMULATED_NOW, IST, get_settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    chat_id TEXT NOT NULL,
    order_id TEXT,
    role TEXT NOT NULL CHECK(role IN ('staff', 'customer')),
    text TEXT NOT NULL,
    sent_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS promises (
    id TEXT PRIMARY KEY,
    chat_id TEXT NOT NULL,
    order_id TEXT,
    message_id TEXT NOT NULL,
    quote TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('refund', 'shipment', 'callback')),
    amount REAL,
    due_phrase TEXT,
    due_at TEXT,
    status TEXT NOT NULL,
    verdict_detail TEXT,
    record_ref TEXT,
    needs_review INTEGER NOT NULL DEFAULT 0,
    error_code TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(chat_id, message_id, quote)
);

CREATE TABLE IF NOT EXISTS records (
    order_id TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('refund', 'shipment', 'callback')),
    status TEXT NOT NULL,
    amount REAL,
    updated_at TEXT NOT NULL,
    reference TEXT NOT NULL,
    PRIMARY KEY (order_id, type)
);

CREATE TABLE IF NOT EXISTS actions (
    id TEXT PRIMARY KEY,
    promise_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('send_update', 'ask_customer', 'create_finance_ticket', 'escalate_to_lead')),
    draft TEXT NOT NULL,
    original_draft TEXT NOT NULL,
    guard_passed INTEGER NOT NULL DEFAULT 0,
    guard_reasons TEXT NOT NULL DEFAULT '[]',
    used_template INTEGER NOT NULL DEFAULT 0,
    approval TEXT NOT NULL DEFAULT 'pending' CHECK(approval IN ('pending', 'approved', 'edited', 'rejected')),
    created_at TEXT NOT NULL,
    decided_at TEXT,
    UNIQUE(promise_id, kind),
    FOREIGN KEY(promise_id) REFERENCES promises(id)
);

CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    promise_id TEXT,
    event TEXT NOT NULL,
    detail TEXT NOT NULL,
    at TEXT NOT NULL
);
"""


def parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def format_dt(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=IST)
    return value.astimezone(IST).isoformat()


def get_db_path(db_path: Optional[Path] = None) -> Path:
    path = Path(db_path) if db_path else get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    path = get_db_path(db_path)
    conn = sqlite3.connect(str(path), timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        row = conn.execute("SELECT value FROM app_state WHERE key = 'simulated_now'").fetchone()
        if not row:
            conn.execute(
                "INSERT INTO app_state (key, value) VALUES ('simulated_now', ?)",
                (format_dt(DEFAULT_SIMULATED_NOW),),
            )


def reset_db(db_path: Optional[Path] = None) -> None:
    path = get_db_path(db_path)
    if path.exists():
        path.unlink()
    init_db(path)


def get_state_value(key: str, default: Optional[str] = None, db_path: Optional[Path] = None) -> Optional[str]:
    init_db(db_path)
    with connect(db_path) as conn:
        row = conn.execute("SELECT value FROM app_state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_state_value(key: str, value: str, db_path: Optional[Path] = None) -> None:
    init_db(db_path)
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO app_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_effective_now(db_path: Optional[Path] = None) -> datetime:
    """Return real IST wall clock in CLOCK_MODE=realtime, otherwise simulated clock."""
    if get_settings().is_realtime_clock:
        return datetime.now(IST)
    return get_simulated_now(db_path)


def get_simulated_now(db_path: Optional[Path] = None) -> datetime:
    init_db(db_path)
    with connect(db_path) as conn:
        row = conn.execute("SELECT value FROM app_state WHERE key = 'simulated_now'").fetchone()
        return parse_dt(row["value"]) if row else DEFAULT_SIMULATED_NOW


def set_simulated_now(new_time: datetime, db_path: Optional[Path] = None) -> datetime:
    init_db(db_path)
    iso = format_dt(new_time)
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO app_state (key, value) VALUES ('simulated_now', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (iso,),
        )
        conn.execute(
            "INSERT INTO audit (promise_id, event, detail, at) VALUES (NULL, ?, ?, ?)",
            ("clock_changed", f"Simulated clock set to {iso}", iso),
        )
    return parse_dt(iso) or new_time


def log_audit(
    promise_id: Optional[str],
    event: str,
    detail: str,
    at: Optional[datetime] = None,
    db_path: Optional[Path] = None,
) -> None:
    ts = format_dt(at or get_simulated_now(db_path))
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO audit (promise_id, event, detail, at) VALUES (?, ?, ?, ?)",
            (promise_id, event, detail, ts),
        )


def upsert_message(
    msg_id: str,
    chat_id: str,
    order_id: Optional[str],
    role: str,
    text: str,
    sent_at: datetime,
    db_path: Optional[Path] = None,
) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO messages (id, chat_id, order_id, role, text, sent_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                chat_id = excluded.chat_id,
                order_id = excluded.order_id,
                role = excluded.role,
                text = excluded.text,
                sent_at = excluded.sent_at
            """,
            (msg_id, chat_id, order_id, role, text, format_dt(sent_at)),
        )


def get_chat_ids(db_path: Optional[Path] = None) -> list[str]:
    init_db(db_path)
    with connect(db_path) as conn:
        rows = conn.execute("SELECT DISTINCT chat_id FROM messages ORDER BY chat_id").fetchall()
        return [r["chat_id"] for r in rows]


def get_messages(chat_id: str, db_path: Optional[Path] = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE chat_id = ? ORDER BY sent_at, id",
            (chat_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_message(message_id: str, db_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        return dict(row) if row else None


def upsert_record(
    order_id: str,
    rec_type: str,
    status: str,
    amount: Optional[float],
    updated_at: datetime,
    reference: str,
    db_path: Optional[Path] = None,
) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO records (order_id, type, status, amount, updated_at, reference)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(order_id, type) DO UPDATE SET
                status = excluded.status,
                amount = excluded.amount,
                updated_at = excluded.updated_at,
                reference = excluded.reference
            """,
            (order_id, rec_type, status, amount, format_dt(updated_at), reference),
        )


def get_record(order_id: Optional[str], rec_type: str, db_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    if not order_id:
        return None
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM records WHERE order_id = ? AND type = ?",
            (order_id, rec_type),
        ).fetchone()
        return dict(row) if row else None


def list_records(db_path: Optional[Path] = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM records ORDER BY order_id, type").fetchall()
        return [dict(r) for r in rows]


def insert_promise(
    chat_id: str,
    order_id: Optional[str],
    message_id: str,
    quote: str,
    promise_type: str,
    amount: Optional[float],
    due_phrase: Optional[str],
    due_at: Optional[datetime],
    status: str,
    needs_review: bool = False,
    error_code: Optional[str] = None,
    verdict_detail: Optional[str] = None,
    created_at: Optional[datetime] = None,
    db_path: Optional[Path] = None,
) -> tuple[str, bool]:
    """Insert promise idempotently by (chat_id, message_id, quote). Returns (id, created)."""
    now = created_at or get_simulated_now(db_path)
    with connect(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM promises WHERE chat_id = ? AND message_id = ? AND quote = ?",
            (chat_id, message_id, quote),
        ).fetchone()
        if existing:
            return existing["id"], False
        pid = f"p_{uuid.uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO promises (
                id, chat_id, order_id, message_id, quote, type, amount,
                due_phrase, due_at, status, verdict_detail, record_ref,
                needs_review, error_code, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                pid,
                chat_id,
                order_id,
                message_id,
                quote,
                promise_type,
                amount,
                due_phrase,
                format_dt(due_at) if due_at else None,
                status,
                verdict_detail,
                1 if needs_review else 0,
                error_code,
                format_dt(now),
            ),
        )
        conn.execute(
            "INSERT INTO audit (promise_id, event, detail, at) VALUES (?, ?, ?, ?)",
            (pid, "promise_extracted", f"Saved {promise_type} promise ({status}): {quote[:80]}", format_dt(now)),
        )
        return pid, True


def get_promise(promise_id: str, db_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM promises WHERE id = ?", (promise_id,)).fetchone()
        return dict(row) if row else None


def list_promises(status: Optional[str] = None, db_path: Optional[Path] = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with connect(db_path) as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM promises WHERE status = ? ORDER BY due_at IS NULL, due_at, created_at",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM promises ORDER BY due_at IS NULL, due_at, created_at"
            ).fetchall()
        return [dict(r) for r in rows]


def update_promise_verdict(
    promise_id: str,
    status: str,
    verdict_detail: str,
    record_ref: Optional[str] = None,
    error_code: Optional[str] = None,
    at: Optional[datetime] = None,
    db_path: Optional[Path] = None,
) -> None:
    ts = format_dt(at or get_simulated_now(db_path))
    with connect(db_path) as conn:
        conn.execute(
            """
            UPDATE promises
            SET status = ?, verdict_detail = ?, record_ref = ?, error_code = ?
            WHERE id = ?
            """,
            (status, verdict_detail, record_ref, error_code, promise_id),
        )
        conn.execute(
            "INSERT INTO audit (promise_id, event, detail, at) VALUES (?, ?, ?, ?)",
            (promise_id, "promise_checked", f"Verdict={status}; ref={record_ref or 'NONE'}; {verdict_detail}", ts),
        )


def upsert_action(
    promise_id: str,
    kind: str,
    draft: str,
    original_draft: str,
    guard_passed: bool,
    guard_reasons: list[str],
    used_template: bool,
    at: Optional[datetime] = None,
    db_path: Optional[Path] = None,
) -> tuple[str, bool]:
    """Create action idempotently on UNIQUE(promise_id, kind). Returns (action_id, created)."""
    ts = format_dt(at or get_simulated_now(db_path))
    with connect(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM actions WHERE promise_id = ? AND kind = ?",
            (promise_id, kind),
        ).fetchone()
        if existing:
            return existing["id"], False
        aid = f"a_{uuid.uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO actions (
                id, promise_id, kind, draft, original_draft,
                guard_passed, guard_reasons, used_template, approval, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                aid,
                promise_id,
                kind,
                draft,
                original_draft,
                1 if guard_passed else 0,
                json.dumps(guard_reasons),
                1 if used_template else 0,
                ts,
            ),
        )
        conn.execute(
            "UPDATE promises SET status = 'awaiting_approval' WHERE id = ? AND status IN ('broken', 'unverifiable')",
            (promise_id,),
        )
        conn.execute(
            "INSERT INTO audit (promise_id, event, detail, at) VALUES (?, ?, ?, ?)",
            (
                promise_id,
                "action_queued",
                f"Action={kind}; guard_passed={guard_passed}; used_template={used_template}",
                ts,
            ),
        )
        return aid, True


def list_actions(approval: Optional[str] = None, db_path: Optional[Path] = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with connect(db_path) as conn:
        query = """
            SELECT a.*, p.chat_id, p.order_id, p.quote, p.type AS promise_type,
                   p.amount AS promised_amount, p.due_at, p.status AS promise_status,
                   p.verdict_detail, p.record_ref
            FROM actions a
            JOIN promises p ON p.id = a.promise_id
        """
        if approval:
            rows = conn.execute(query + " WHERE a.approval = ? ORDER BY a.created_at DESC", (approval,)).fetchall()
        else:
            rows = conn.execute(query + " ORDER BY a.created_at DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["guard_reasons"] = json.loads(d.get("guard_reasons") or "[]")
            out.append(d)
        return out


def decide(
    action_id: str,
    choice: str,
    text: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Human approval decision: approve, edit, or reject."""
    normalized = choice.strip().lower()
    mapping = {"approve": "approved", "approved": "approved", "edit": "edited", "edited": "edited", "reject": "rejected", "rejected": "rejected"}
    if normalized not in mapping:
        raise ValueError(f"Unsupported choice: {choice!r}")
    new_approval = mapping[normalized]
    ts_dt = get_simulated_now(db_path)
    ts = format_dt(ts_dt)

    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM actions WHERE id = ?", (action_id,)).fetchone()
        if not row:
            raise KeyError(f"Action not found: {action_id}")
        final_draft = text.strip() if (new_approval == "edited" and text and text.strip()) else row["draft"]
        conn.execute(
            "UPDATE actions SET approval = ?, draft = ?, decided_at = ? WHERE id = ?",
            (new_approval, final_draft, ts, action_id),
        )
        new_promise_status = "notified" if new_approval in ("approved", "edited") else "escalated"
        conn.execute(
            "UPDATE promises SET status = ? WHERE id = ?",
            (new_promise_status, row["promise_id"]),
        )
        conn.execute(
            "INSERT INTO audit (promise_id, event, detail, at) VALUES (?, ?, ?, ?)",
            (row["promise_id"], f"action_{new_approval}", f"Action {action_id} {new_approval} -> promise {new_promise_status}", ts),
        )
        updated = conn.execute("SELECT * FROM actions WHERE id = ?", (action_id,)).fetchone()
        res = dict(updated)
        res["guard_reasons"] = json.loads(res.get("guard_reasons") or "[]")
        return res


def get_audit(promise_id: Optional[str] = None, limit: int = 100, db_path: Optional[Path] = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with connect(db_path) as conn:
        if promise_id:
            rows = conn.execute(
                "SELECT * FROM audit WHERE promise_id = ? ORDER BY id DESC LIMIT ?",
                (promise_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def advance_clock(hours: int, db_path: Optional[Path] = None) -> tuple[datetime, list[Any]]:
    """Advance simulated clock by N hours and run checker + action planner."""
    from keeper.agent import plan_action
    from keeper.check import check_all_due

    current = get_simulated_now(db_path)
    new_now = current + timedelta(hours=int(hours))
    set_simulated_now(new_now, db_path)
    results = check_all_due(new_now, db_path=db_path)
    for res in results:
        if res.verdict in ("broken", "unverifiable"):
            plan_action(res.promise_id, db_path=db_path)
    return new_now, results
