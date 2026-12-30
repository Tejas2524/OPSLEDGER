"""The three typed tools: order lookup, eligibility engine, refund executor.

Each tool validates its input with Pydantic and rejects unknown fields.
"""
from __future__ import annotations

import sqlite3
import time
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import clock, config, db
from app.rules import REASON_LABELS, evaluate_eligibility

ReasonCode = Literal["change_of_mind", "damaged", "defective", "wrong_item", "not_delivered", "cancellation"]


class ToolError(Exception):
    """Input was not valid for this tool."""


class ChaosUnavailable(Exception):
    """Simulated temporary 503 from the payment service."""


class ChaosTimeout(Exception):
    """Simulated lost response after the refund was already written."""


class OrderLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(..., pattern=r"^ORD-\d{4}$")


class EligibilityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(..., pattern=r"^ORD-\d{4}$")
    reason: ReasonCode


class RefundExecutionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(..., pattern=r"^ORD-\d{4}$")
    reason: ReasonCode
    idempotency_key: str = Field(..., min_length=8, max_length=80)


class OrderLookupOutput(BaseModel):
    """Typed output of the order lookup tool. Extra fields stay typed as JSON values."""

    model_config = ConfigDict(extra="allow")
    found: bool
    order_id: str
    error: str | None = None
    account_id: str | None = None
    account_name: str | None = None
    account_email: str | None = None
    account_tier: str | None = None
    region: str | None = None
    status: str | None = None
    category: str | None = None
    items: list[dict] = Field(default_factory=list)
    items_total_paise: int | None = None
    shipping_paid_paise: int | None = None
    total_paid_paise: int | None = None
    payment_method: str | None = None
    payment_status: str | None = None
    shipment: dict | None = None
    existing_refund: dict | None = None
    untrusted_customer_notes: str | None = None


class EligibilityOutput(BaseModel):
    """Typed output of the eligibility engine tool."""

    model_config = ConfigDict(extra="allow")
    order_id: str
    reason: str
    eligible: bool
    amount_paise: int = 0
    breakdown: dict = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    explanation: list[str] = Field(default_factory=list)
    citations: list[dict] = Field(default_factory=list)
    requires_escalation: str | None = None
    reason_label: str | None = None


class RefundExecutionOutput(BaseModel):
    """Typed output of the refund executor tool."""

    model_config = ConfigDict(extra="allow")
    status: str
    order_id: str
    amount_paise: int = 0
    attempts: int = 0
    error: str | None = None
    message: str | None = None
    refund_id: str | None = None
    reason: str | None = None
    citations: list[dict] = Field(default_factory=list)
    recovered: bool = False
    replayed: bool = False
    reasons: list[str] = Field(default_factory=list)
    explanation: list[str] = Field(default_factory=list)


def validate_input(model: type[BaseModel], payload: dict):
    """Validate a payload and raise ToolError with a short reason."""
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        parts = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise ToolError("invalid input: " + "; ".join(parts)) from None


def tool_lookup_order(conn: sqlite3.Connection, payload: dict) -> dict:
    """Order lookup tool. Returns order data and keeps customer notes apart."""
    data = validate_input(OrderLookupInput, payload)
    row = conn.execute(
        "SELECT o.*, a.name AS account_name, a.email AS account_email, a.tier AS account_tier, a.region, a.fraud_hold "
        "FROM orders o JOIN accounts a ON a.account_id = o.account_id WHERE o.order_id = ?",
        (data.order_id,),
    ).fetchone()
    if row is None:
        return OrderLookupOutput.model_validate(
            {"found": False, "order_id": data.order_id, "error": "order_not_found"}
        ).model_dump()
    items = [
        {"sku": r["sku"], "name": r["name"], "qty": int(r["qty"]), "unit_price_paise": int(r["unit_price_paise"])}
        for r in conn.execute("SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (data.order_id,))
    ]
    ship = conn.execute("SELECT * FROM shipments WHERE order_id = ?", (data.order_id,)).fetchone()
    refund = conn.execute(
        "SELECT refund_id, amount_paise, reason, created_at FROM refunds WHERE order_id = ?", (data.order_id,)
    ).fetchone()
    result = {
        "found": True,
        "order_id": row["order_id"],
        "account_id": row["account_id"],
        "account_name": row["account_name"],
        "account_email": row["account_email"],
        "account_tier": row["account_tier"],
        "region": row["region"],
        "status": row["status"],
        "category": row["category"],
        "placed_at": row["placed_at"],
        "delivered_at": row["delivered_at"],
        "opened": bool(row["opened"]),
        "items": items,
        "items_total_paise": int(row["items_total_paise"]),
        "shipping_paid_paise": int(row["shipping_paid_paise"]),
        "total_paid_paise": int(row["total_paid_paise"]),
        "payment_method": row["payment_method"],
        "payment_status": row["payment_status"],
        "shipment": dict(ship) if ship else None,
        "existing_refund": dict(refund) if refund else None,
        # Untrusted text. Never part of system instructions.
        "untrusted_customer_notes": row["customer_notes"],
    }
    return OrderLookupOutput.model_validate(result).model_dump()


def tool_check_eligibility(conn: sqlite3.Connection, payload: dict) -> dict:
    """Eligibility engine tool. All dates, tiers and amounts are decided here."""
    data = validate_input(EligibilityInput, payload)
    result = evaluate_eligibility(conn, data.order_id, data.reason)
    result["reason_label"] = REASON_LABELS[data.reason]
    return EligibilityOutput.model_validate(result).model_dump()


def find_refund_by_key(conn: sqlite3.Connection, idempotency_key: str) -> sqlite3.Row | None:
    """Look up a refund by its idempotency key."""
    return conn.execute("SELECT * FROM refunds WHERE idempotency_key = ?", (idempotency_key,)).fetchone()


def _refund_result(row: sqlite3.Row, attempts: int, recovered: bool, replayed: bool) -> dict:
    import json

    return RefundExecutionOutput.model_validate({
        "status": "refunded",
        "refund_id": row["refund_id"],
        "order_id": row["order_id"],
        "amount_paise": int(row["amount_paise"]),
        "reason": row["reason"],
        "citations": json.loads(row["citations_json"]),
        "attempts": attempts,
        "recovered": recovered,
        "replayed": replayed,
    }).model_dump()


def _execute_once(conn: sqlite3.Connection, data: RefundExecutionInput, chaos: bool, attempt: int) -> dict:
    """One execution attempt. Eligibility is re-checked inside the write transaction."""
    order_id = data.order_id
    key = data.idempotency_key
    if chaos and order_id == config.CHAOS_503_ORDER and attempt <= config.CHAOS_503_FAILURES:
        raise ChaosUnavailable("payments service returned 503")
    with db.transaction(conn):
        existing_key = find_refund_by_key(conn, key)
        if existing_key is not None:
            return _refund_result(existing_key, attempt, recovered=False, replayed=True)
        existing_order = conn.execute("SELECT * FROM refunds WHERE order_id = ?", (order_id,)).fetchone()
        if existing_order is not None:
            return RefundExecutionOutput.model_validate({
                "status": "already_refunded",
                "order_id": order_id,
                "refund_id": existing_order["refund_id"],
                "amount_paise": int(existing_order["amount_paise"]),
                "attempts": attempt,
                "message": "This order already has a refund. A second refund is refused.",
            }).model_dump()
        # Re-check eligibility with the current data, inside the same transaction.
        elig = evaluate_eligibility(conn, order_id, data.reason)
        if not elig["eligible"]:
            return RefundExecutionOutput.model_validate({
                "status": "ineligible",
                "order_id": order_id,
                "amount_paise": 0,
                "reasons": elig["reasons"],
                "explanation": elig["explanation"],
                "citations": elig["citations"],
                "attempts": attempt,
            }).model_dump()
        refund_id = "RF-" + uuid.uuid4().hex[:8].upper()
        conn.execute(
            "INSERT INTO refunds(refund_id, order_id, idempotency_key, amount_paise, reason, citations_json, source, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                refund_id, order_id, key, int(elig["amount_paise"]), data.reason,
                _json_dump(elig["citations"]), "api", clock.now_iso(),
            ),
        )
        result = RefundExecutionOutput.model_validate({
            "status": "refunded",
            "refund_id": refund_id,
            "order_id": order_id,
            "amount_paise": int(elig["amount_paise"]),
            "reason": data.reason,
            "citations": elig["citations"],
            "attempts": attempt,
            "recovered": False,
            "replayed": False,
        }).model_dump()
    if chaos and order_id == config.CHAOS_TIMEOUT_ORDER:
        # The row is committed, but the caller loses the response.
        raise ChaosTimeout("refund response timed out")
    return result


def _json_dump(value) -> str:
    import json

    return json.dumps(value)


def tool_execute_refund(conn: sqlite3.Connection, payload: dict) -> dict:
    """Refund executor tool. Retries with backoff and checks idempotency after a timeout."""
    data = validate_input(RefundExecutionInput, payload)
    chaos = db.get_setting(conn, "chaos_mode", "off") == "on"
    attempts = 0
    last_error = ""
    while attempts < config.MAX_EXECUTE_ATTEMPTS:
        attempts += 1
        try:
            return _execute_once(conn, data, chaos, attempts)
        except ChaosTimeout:
            # Lost response: check by idempotency key before any retry.
            existing = find_refund_by_key(conn, data.idempotency_key)
            if existing is not None:
                return _refund_result(existing, attempts, recovered=True, replayed=False)
            last_error = "timeout"
        except ChaosUnavailable:
            last_error = "service_unavailable"
        if attempts < config.MAX_EXECUTE_ATTEMPTS:
            time.sleep(config.RETRY_BACKOFF_SECONDS * attempts)
    return RefundExecutionOutput.model_validate({
        "status": "failed",
        "order_id": data.order_id,
        "amount_paise": 0,
        "attempts": attempts,
        "error": last_error,
        "message": "The payments service did not respond. No refund was recorded.",
    }).model_dump()
