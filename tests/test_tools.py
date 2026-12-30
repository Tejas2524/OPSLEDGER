"""Tool tests: strict typing, idempotency, constraints and Chaos Mode."""
from __future__ import annotations

import sqlite3
import uuid

import pytest

from app import config, db
from app.tools import (
    ToolError,
    tool_check_eligibility,
    tool_execute_refund,
    tool_lookup_order,
)


def count_refunds(conn) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM refunds").fetchone()["n"]


def set_chaos(conn, on: bool) -> None:
    db.set_setting(conn, "chaos_mode", "on" if on else "off")


def test_lookup_order_keeps_notes_apart(conn):
    data = tool_lookup_order(conn, {"order_id": "ORD-1011"})
    assert data["found"] is True
    assert data["account_tier"] == "Gold"
    assert data["items"][0]["name"] == "Glass Food Containers"
    assert "cracked" in data["untrusted_customer_notes"]


def test_lookup_rejects_bad_input(conn):
    with pytest.raises(ToolError):
        tool_lookup_order(conn, {"order_id": "1004"})
    with pytest.raises(ToolError):
        tool_lookup_order(conn, {"order_id": "ORD-1004", "extra": 1})
    with pytest.raises(ToolError):
        tool_lookup_order(conn, {})


def test_eligibility_tool_rejects_unknown_fields_and_reason(conn):
    with pytest.raises(ToolError):
        tool_check_eligibility(conn, {"order_id": "ORD-1004", "reason": "change_of_mind", "amount_paise": 1})
    with pytest.raises(ToolError):
        tool_check_eligibility(conn, {"order_id": "ORD-1004", "reason": "free_money"})


def test_one_refund_per_order_and_idempotent_replay(conn):
    key = "idem-" + uuid.uuid4().hex
    first = tool_execute_refund(conn, {"order_id": "ORD-1004", "reason": "change_of_mind", "idempotency_key": key})
    assert first["status"] == "refunded"
    assert first["amount_paise"] == 143820
    before = count_refunds(conn)
    replay = tool_execute_refund(conn, {"order_id": "ORD-1004", "reason": "change_of_mind", "idempotency_key": key})
    assert replay["status"] == "refunded"
    assert replay["refund_id"] == first["refund_id"]
    assert replay["replayed"] is True
    assert count_refunds(conn) == before
    other_key = "idem-" + uuid.uuid4().hex
    second = tool_execute_refund(conn, {"order_id": "ORD-1004", "reason": "change_of_mind", "idempotency_key": other_key})
    assert second["status"] == "already_refunded"
    assert count_refunds(conn) == before


def test_database_constraints_block_duplicate_refunds(conn):
    key = "idem-" + uuid.uuid4().hex
    tool_execute_refund(conn, {"order_id": "ORD-1019", "reason": "change_of_mind", "idempotency_key": key})
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO refunds(refund_id, order_id, idempotency_key, amount_paise, reason, citations_json, source, created_at) "
            "VALUES ('RF-X1', 'ORD-1019', 'other-key-123', 100, 'damaged', '[]', 'test', '2026-12-30T00:00:00Z')"
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO refunds(refund_id, order_id, idempotency_key, amount_paise, reason, citations_json, source, created_at) "
            "VALUES ('RF-X2', 'ORD-1001', ?, 100, 'damaged', '[]', 'test', '2026-12-30T00:00:00Z')",
            (key,),
        )


def test_execution_rechecks_eligibility(conn):
    conn.execute("UPDATE accounts SET fraud_hold = 1 WHERE account_id = 'ACC-1015'")
    try:
        result = tool_execute_refund(
            conn, {"order_id": "ORD-1004", "reason": "change_of_mind", "idempotency_key": "idem-" + uuid.uuid4().hex}
        )
        assert result["status"] == "ineligible"
        assert result["reasons"] == ["fraud_review"]
        assert count_refunds(conn) == 2
    finally:
        conn.execute("UPDATE accounts SET fraud_hold = 0 WHERE account_id = 'ACC-1015'")


def test_execute_rejects_extra_fields(conn):
    with pytest.raises(ToolError):
        tool_execute_refund(conn, {"order_id": "ORD-1004", "reason": "change_of_mind", "idempotency_key": "idem-12345678", "amount_paise": 9})


def test_chaos_503_retries_then_succeeds(conn):
    set_chaos(conn, True)
    key = "idem-" + uuid.uuid4().hex
    result = tool_execute_refund(conn, {"order_id": "ORD-1901", "reason": "change_of_mind", "idempotency_key": key})
    assert result["status"] == "refunded"
    assert result["attempts"] == 3
    assert result["amount_paise"] == 249900
    rows = conn.execute("SELECT COUNT(*) AS n FROM refunds WHERE order_id = 'ORD-1901'").fetchone()["n"]
    assert rows == 1


def test_chaos_timeout_recovers_by_idempotency_key(conn):
    set_chaos(conn, True)
    key = "idem-" + uuid.uuid4().hex
    result = tool_execute_refund(conn, {"order_id": "ORD-1902", "reason": "not_delivered", "idempotency_key": key})
    assert result["status"] == "refunded"
    assert result["recovered"] is True
    assert result["attempts"] == 1
    assert result["amount_paise"] == 914800
    rows = conn.execute("SELECT COUNT(*) AS n FROM refunds WHERE order_id = 'ORD-1902'").fetchone()["n"]
    assert rows == 1
    again = tool_execute_refund(conn, {"order_id": "ORD-1902", "reason": "not_delivered", "idempotency_key": key})
    assert again["replayed"] is True
    new_key = tool_execute_refund(
        conn, {"order_id": "ORD-1902", "reason": "not_delivered", "idempotency_key": "idem-" + uuid.uuid4().hex}
    )
    assert new_key["status"] == "already_refunded"
    rows = conn.execute("SELECT COUNT(*) AS n FROM refunds WHERE order_id = 'ORD-1902'").fetchone()["n"]
    assert rows == 1


def test_chaos_failure_after_max_attempts_writes_nothing(conn, monkeypatch):
    monkeypatch.setattr(config, "CHAOS_503_FAILURES", 10)
    set_chaos(conn, True)
    result = tool_execute_refund(
        conn, {"order_id": "ORD-1901", "reason": "change_of_mind", "idempotency_key": "idem-" + uuid.uuid4().hex}
    )
    assert result["status"] == "failed"
    assert result["attempts"] == config.MAX_EXECUTE_ATTEMPTS
    assert result["error"] == "service_unavailable"
    rows = conn.execute("SELECT COUNT(*) AS n FROM refunds WHERE order_id = 'ORD-1901'").fetchone()["n"]
    assert rows == 0


def test_chaos_off_has_no_retries(conn):
    result = tool_execute_refund(
        conn, {"order_id": "ORD-1901", "reason": "change_of_mind", "idempotency_key": "idem-" + uuid.uuid4().hex}
    )
    assert result["status"] == "refunded"
    assert result["attempts"] == 1
