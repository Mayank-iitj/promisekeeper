"""Continuous 24x7 background checker worker with heartbeat & exception isolation."""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from keeper import db
from keeper.agent import plan_action
from keeper.check import check_all_due
from keeper.config import IST, get_settings
from keeper.events import publish
from keeper.notify import send_lead_alert

logger = logging.getLogger("promisekeeper.worker")


def run_worker_tick(
    now: Optional[datetime] = None,
    *,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Execute one idempotent check-and-plan cycle and persist worker heartbeat."""
    tick_now = now or db.get_effective_now(db_path=db_path)
    checked_count = 0
    queued_count = 0
    error_msg: Optional[str] = None

    try:
        results = check_all_due(tick_now, db_path=db_path)
        checked_count = len(results)
        for res in results:
            if res.verdict in ("broken", "unverifiable"):
                planned = plan_action(res.promise_id, db_path=db_path)
                if planned.get("created"):
                    queued_count += 1
                    send_lead_alert(
                        "promise_awaiting_approval",
                        {
                            "promise_id": res.promise_id,
                            "action_id": planned["action_id"],
                            "verdict": res.verdict,
                            "kind": planned["kind"],
                            "detail": res.detail,
                        },
                    )
    except Exception as exc:
        error_msg = f"{type(exc).__name__}: {exc}"
        logger.exception("Worker tick failed: %s", error_msg)

    # Persist heartbeat metrics in SQLite (survives restarts, visible on /readyz and /api/ops/status)
    wall_iso = datetime.now(IST).isoformat()
    runs_raw = db.get_state_value("worker_runs_total", "0", db_path=db_path) or "0"
    try:
        runs_total = int(runs_raw) + 1
    except ValueError:
        runs_total = 1

    db.set_state_value("worker_last_run", wall_iso, db_path=db_path)
    db.set_state_value("worker_runs_total", str(runs_total), db_path=db_path)
    db.set_state_value("worker_last_checked", str(checked_count), db_path=db_path)
    db.set_state_value("worker_last_queued", str(queued_count), db_path=db_path)
    db.set_state_value("worker_last_error", error_msg or "", db_path=db_path)

    payload = {
        "ran_at": wall_iso,
        "clock_now": tick_now.isoformat(),
        "runs_total": runs_total,
        "checked_count": checked_count,
        "queued_count": queued_count,
        "error": error_msg,
    }
    publish("worker_tick", payload)
    return payload


def get_worker_heartbeat(db_path: Optional[Path] = None) -> dict[str, Any]:
    runs_raw = db.get_state_value("worker_runs_total", "0", db_path=db_path) or "0"
    checked_raw = db.get_state_value("worker_last_checked", "0", db_path=db_path) or "0"
    queued_raw = db.get_state_value("worker_last_queued", "0", db_path=db_path) or "0"
    return {
        "last_run": db.get_state_value("worker_last_run", None, db_path=db_path),
        "runs_total": int(runs_raw) if runs_raw.isdigit() else 0,
        "last_checked": int(checked_raw) if checked_raw.isdigit() else 0,
        "last_queued": int(queued_raw) if queued_raw.isdigit() else 0,
        "last_error": db.get_state_value("worker_last_error", "", db_path=db_path) or None,
    }


class PromiseWorkerDaemon:
    """Thread-safe daemon running run_worker_tick() continuously with graceful shutdown."""

    def __init__(self, interval_seconds: Optional[int] = None):
        self.interval = max(5, int(interval_seconds or get_settings().check_interval_seconds))
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="promise-keeper-worker", daemon=True)
        self._thread.start()
        logger.info("Promise Keeper 24x7 worker started (interval=%ss)", self.interval)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        logger.info("Promise Keeper 24x7 worker stopped")

    def _loop(self) -> None:
        # Run an initial tick quickly at startup, then sleep on stop_event
        run_worker_tick()
        while not self._stop_event.wait(self.interval):
            run_worker_tick()
