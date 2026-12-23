"""Production & 24x7 operational tests: health probes, WAL mode, webhooks, API key auth, worker."""

from pathlib import Path

from starlette.testclient import TestClient

from keeper import db
from keeper.seed import seed_database
from keeper.worker import get_worker_heartbeat, run_worker_tick
from server import app


def test_sqlite_wal_mode_enabled(tmp_path: Path):
    test_db = tmp_path / "wal_check.db"
    db.init_db(test_db)
    with db.connect(test_db) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert str(mode).lower() == "wal"


def test_health_readiness_and_ops_status():
    seed_database(reset=True)
    client = TestClient(app)

    h = client.get("/healthz")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    r = client.get("/readyz")
    assert r.status_code == 200
    assert r.json()["db"] == "ok"

    ops = client.get("/api/ops/status")
    assert ops.status_code == 200
    assert "heartbeat" in ops.json()
    assert "uptime_seconds" in ops.json()


def test_worker_tick_persists_heartbeat(tmp_path: Path):
    test_db = tmp_path / "worker.db"
    db.init_db(test_db)
    res1 = run_worker_tick(db_path=test_db)
    assert res1["runs_total"] == 1
    assert res1["error"] is None

    res2 = run_worker_tick(db_path=test_db)
    assert res2["runs_total"] == 2
    hb = get_worker_heartbeat(db_path=test_db)
    assert hb["runs_total"] == 2
    assert hb["last_run"] is not None


def test_ingest_chat_and_record_webhooks(monkeypatch):
    monkeypatch.setenv("PROMISE_KEEPER_MODE", "demo")
    db.reset_db()
    client = TestClient(app)

    # Push live chat via webhook
    chat_resp = client.post(
        "/api/ingest/chat",
        json={
            "chat_id": "live_wh_1",
            "order_id": "ORD-WH-1",
            "messages": [
                {"id": "wh_m1", "role": "customer", "text": "Where is my refund?"},
                {"id": "wh_m2", "role": "staff", "text": "Your refund of ₹850 will be processed tomorrow."},
            ],
        },
    )
    assert chat_resp.status_code == 201
    data = chat_resp.json()
    assert data["messages_saved"] == 2
    assert len(data["promises"]) == 1

    # Push live backend record update via webhook
    rec_resp = client.post(
        "/api/ingest/record",
        json={
            "order_id": "ORD-WH-1",
            "type": "refund",
            "status": "success",
            "amount": 850,
            "reference": "REF-WH-99",
        },
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()["reference"] == "REF-WH-99"
    assert rec_resp.json()["worker_tick"]["error"] is None


def test_ingest_api_key_auth_enforced(monkeypatch):
    monkeypatch.setenv("INGEST_API_KEY", "top-secret-key-123")
    client = TestClient(app)

    unauth = client.post("/api/ingest/record", json={"order_id": "ORD-X", "type": "refund", "status": "pending", "reference": "R1"})
    assert unauth.status_code == 401

    wrong = client.post(
        "/api/ingest/record",
        headers={"X-API-Key": "wrong"},
        json={"order_id": "ORD-X", "type": "refund", "status": "pending", "reference": "R1"},
    )
    assert wrong.status_code == 401

    ok = client.post(
        "/api/ingest/record",
        headers={"X-API-Key": "top-secret-key-123"},
        json={"order_id": "ORD-X", "type": "refund", "status": "pending", "reference": "R1"},
    )
    assert ok.status_code == 200
