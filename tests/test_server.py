"""Integration tests for the real-time Starlette API and static web UI (zero auto-mock)."""

from starlette.testclient import TestClient

from keeper import db
from server import app


def test_clean_zero_mock_startup_and_core_flow(monkeypatch):
    monkeypatch.setenv("PROMISE_KEEPER_MODE", "demo")
    monkeypatch.setenv("CLOCK_MODE", "realtime")
    monkeypatch.setenv("AUTO_SEED", "false")
    db.reset_db()

    client = TestClient(app)

    # Landing page (/) and live app (/app)
    landing_resp = client.get("/")
    assert landing_resp.status_code == 200
    assert "Never Close a Ticket" in landing_resp.text
    assert 'href="/app"' in landing_resp.text

    app_resp = client.get("/app")
    assert app_resp.status_code == 200
    assert "Promise Keeper" in app_resp.text
    assert client.get("/styles.css").status_code == 200
    assert client.get("/app.js").status_code == 200

    # Zero mock rows on clean startup
    st = client.get("/api/state").json()
    assert st["counts"]["total"] == 0
    assert st["counts"]["records"] == 0
    assert st["auto_seed"] is False
    assert client.get("/api/chats").json()["chats"] == []

    # Ingest a real chat
    ing = client.post(
        "/api/ingest/chat",
        json={
            "chat_id": "ticket-real-101",
            "order_id": "ORD-REAL-101",
            "messages": [
                {"id": "m1", "role": "customer", "text": "When will my refund arrive?"},
                {"id": "m2", "role": "staff", "text": "Your refund of ₹1,499 will be processed in 3 days."},
            ],
        },
    )
    assert ing.status_code == 201
    promises = ing.json()["promises"]
    assert len(promises) == 1
    pid = promises[0]["id"]

    # Ingest a real record
    rec = client.post(
        "/api/ingest/record",
        json={
            "order_id": "ORD-REAL-101",
            "type": "refund",
            "status": "pending",
            "amount": 1499,
            "reference": "RZP-REAL-101",
        },
    )
    assert rec.status_code == 200
    assert len(client.get("/api/records").json()["records"]) == 1

    # Evidence lookup returns real record
    ev = client.get(f"/api/promises/{pid}/evidence").json()
    assert ev["record"]["reference"] == "RZP-REAL-101"

    # Guard blocks false 'issued' claim against real pending record
    gt = client.post(
        "/api/guard/test",
        json={
            "order_id": "ORD-REAL-101",
            "draft": "Good news! Your refund of ₹1,499 has been issued.",
        },
    ).json()
    assert gt["result"]["passed"] is False
    assert gt["result"]["used_template"] is True

    # Reset with default (no seed) leaves DB cleanly empty
    client.post("/api/reset", json={"seed": False})
    assert client.get("/api/state").json()["counts"]["total"] == 0
