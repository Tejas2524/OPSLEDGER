"""API tests: chat, confirm, chaos toggle, reset and startup seed."""
from __future__ import annotations


def test_health_and_state(client):
    health = client.get("/api/health").json()
    assert health["ok"] is True
    state = client.get("/api/state").json()
    assert len(state["orders"]) >= 25
    assert len(state["refunds"]) == 2
    assert state["chaos_mode"] is False


def test_index_page_is_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "OpsLedger" in page.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_full_chat_confirm_flow(client):
    response = client.post("/api/chat", json={"message": "Refund ORD-1019, I changed my mind."})
    assert response.status_code == 200
    data = response.json()
    proposal = data["proposal"]
    assert proposal["amount_paise"] == 149900
    confirmed = client.post(f"/api/proposals/{proposal['proposal_id']}/confirm")
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["status"] == "refunded"
    assert body["refund"]["amount_paise"] == 149900
    orders = {o["order_id"]: o for o in body["state"]["orders"]}
    assert orders["ORD-1019"]["has_refund"] is True
    assert len(body["state"]["refunds"]) == 3
    second = client.post(f"/api/proposals/{proposal['proposal_id']}/confirm")
    assert second.status_code == 409


def test_multi_turn_session_over_http(client):
    first = client.post("/api/chat", json={"message": "I want a refund, the item arrived damaged."}).json()
    sid = first["session_id"]
    second = client.post("/api/chat", json={"session_id": sid, "message": "ORD-1012"}).json()
    assert second["session_id"] == sid
    assert second["proposal"]["amount_paise"] == 135800


def test_chaos_toggle(client):
    assert client.post("/api/chaos", json={"enabled": True}).json()["chaos_mode"] is True
    state = client.get("/api/state").json()
    assert state["chaos_mode"] is True
    chat = client.post("/api/chat", json={"message": "Refund ORD-1901, I changed my mind."}).json()
    confirmed = client.post(f"/api/proposals/{chat['proposal']['proposal_id']}/confirm").json()
    assert confirmed["status"] == "refunded"
    assert confirmed["attempts"] == 3


def test_reset_demo_data(client):
    chat = client.post("/api/chat", json={"message": "Refund ORD-1019, I changed my mind."}).json()
    client.post(f"/api/proposals/{chat['proposal']['proposal_id']}/confirm")
    assert len(client.get("/api/state").json()["refunds"]) == 3
    client.post("/api/chaos", json={"enabled": True})
    reset = client.post("/api/reset")
    assert reset.status_code == 200
    state = reset.json()
    assert len(state["refunds"]) == 2
    assert state["chaos_mode"] is False
    assert len(state["orders"]) >= 25


def test_unknown_proposal_returns_404(client):
    assert client.post("/api/proposals/PR-NOPE/confirm").status_code == 404
    assert client.post("/api/proposals/PR-NOPE/decline").status_code == 404


def test_decline_over_http(client):
    chat = client.post("/api/chat", json={"message": "Refund ORD-1019, I changed my mind."}).json()
    declined = client.post(f"/api/proposals/{chat['proposal']['proposal_id']}/decline")
    assert declined.status_code == 200
    assert declined.json()["status"] == "declined"
    assert len(declined.json()["state"]["refunds"]) == 2


def test_seed_is_idempotent(tmp_path, monkeypatch):
    from app import db, seed

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "seed.db"))
    db.init_db()
    with db.connection() as conn:
        first = seed.ensure_seed(conn)
        second = seed.ensure_seed(conn)
        count = conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"]
    assert first is True
    assert second is False
    assert count == 31
