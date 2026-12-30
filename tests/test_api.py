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


def test_overview_policies_settings_and_state_fields(client):
    overview = client.get("/api/overview").json()
    assert overview["total_orders"] == 31
    assert overview["total_refunds"] == 2
    assert overview["pending_approvals"] == 0
    assert overview["escalations"] == 0
    assert sum(row["count"] for row in overview["orders_by_status"]) == 31
    assert len(overview["recent_activity"]) >= 2

    policies = client.get("/api/policies").json()
    assert policies["document_count"] == 12
    assert policies["section_count"] == 46
    assert len(policies["conflicts"]) >= 3
    docs = {doc["doc"]: doc for doc in policies["documents"]}
    assert docs["refund_addendum"]["effective_date"] == "2026-11-01"
    assert docs["refund"]["version"] == "1.0"
    assert any(item["by"] == "refund_addendum" for item in docs["refund"]["superseded_sections"])
    assert docs["refund"]["related_addenda"][0]["doc"] == "refund_addendum"

    state = client.get("/api/state").json()
    order = {o["order_id"]: o for o in state["orders"]}["ORD-1022"]
    assert order["customer_name"] == "Rohan Mehta"
    assert order["shipment_status"] == "delivered"
    assert order["refund_status"] == "refunded"
    assert order["refund_amount_label"] == "Rs 899.00"

    settings = client.get("/api/settings").json()
    assert settings["llm_configured"] is False
    assert settings["policy_documents"] == 12
    assert settings["max_agent_steps"] == 6
    assert "api_key" not in str(settings).lower()

    evals = client.get("/api/evals").json()
    assert evals["available"] is True
    assert evals["total"] >= 15


def test_traces_record_chat_and_approval(client):
    assert client.get("/api/traces").json()["count"] == 0
    policy = client.post("/api/chat", json={"message": "How long is the change-of-mind window for electronics?"}).json()
    assert "trace" in policy and policy["trace"]["final_outcome"] == "policy_answer"
    assert policy["trace"]["retrieved_documents"]

    chat = client.post("/api/chat", json={"message": "Refund ORD-1019, I changed my mind."}).json()
    assert chat["trace"]["final_outcome"] == "proposal_pending_approval"
    names = [tool["name"] for tool in chat["trace"]["tool_calls"]]
    assert names == ["lookup_order", "check_eligibility", "propose_refund"]
    assert chat["trace"]["tool_calls"][1]["output"]["eligible"] is True

    proposal_id = chat["proposal"]["proposal_id"]
    confirmed = client.post(f"/api/proposals/{proposal_id}/confirm").json()
    assert confirmed["trace"]["final_outcome"] == "refunded"
    assert confirmed["trace"]["approval_events"][0]["action"] == "confirmed"
    assert confirmed["trace"]["tool_calls"][0]["name"] == "execute_refund"

    traces = client.get("/api/traces").json()["traces"]
    assert len(traces) == 3
    assert traces[0]["final_outcome"] == "refunded"
    assert traces[-1]["final_outcome"] == "policy_answer"

    overview = client.get("/api/overview").json()
    assert overview["total_refunds"] == 3
    assert overview["pending_approvals"] == 0


def test_reset_clears_traces_and_escalations(client):
    chat = client.post("/api/chat", json={"message": "Refund ORD-1019, I changed my mind."}).json()
    client.post(f"/api/proposals/{chat['proposal']['proposal_id']}/decline")
    client.post("/api/chat", json={"message": "What is the CEO's name?"})
    assert client.get("/api/traces").json()["count"] == 3
    assert client.get("/api/overview").json()["escalations"] == 1
    reset = client.post("/api/reset")
    assert reset.status_code == 200
    assert client.get("/api/traces").json()["count"] == 0
    assert client.get("/api/overview").json()["escalations"] == 0
    assert len(reset.json()["refunds"]) == 2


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
