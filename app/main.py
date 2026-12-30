"""FastAPI app: JSON API and the one-page frontend."""
from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import agent, clock, config, db, llm, policy_library, seed
from app.money import format_paise
from app.policy_loader import load_sections
from app.rules import REASON_LABELS
from app.traces import list_traces

STATIC_DIR = config.ROOT / "app" / "static"
EVALS_PATH = config.ROOT / "evals" / "results" / "latest.json"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create tables and seed demo data when the database is empty."""
    db.init_db()
    with db.connection() as conn:
        seed.ensure_seed(conn)
    yield


app = FastAPI(title="OpsLedger", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=64)
    message: str = Field(..., min_length=1, max_length=1000)


class ChaosRequest(BaseModel):
    enabled: bool


@app.get("/")
def index() -> FileResponse:
    """Serve the single page."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    """Health check for the host and for quick smoke tests."""
    return {"ok": True, "llm_configured": llm.is_configured()}


def _state_payload(conn) -> dict:
    orders = [
        {
            "order_id": r["order_id"],
            "item": r["item"],
            "status": r["status"],
            "placed_at": r["placed_at"],
            "delivered_at": r["delivered_at"],
            "category": r["category"],
            "total_paid_paise": int(r["total_paid_paise"]),
            "total_paid_label": format_paise(int(r["total_paid_paise"])),
            "payment_status": r["payment_status"],
            "customer_name": r["customer_name"],
            "customer_email": r["customer_email"],
            "tier": r["tier"],
            "region": r["region"],
            "shipment_status": r["shipment_status"] or "not_shipped",
            "shipment_carrier": r["shipment_carrier"],
            "has_refund": bool(r["refund_id"]),
            "refund_status": "refunded" if r["refund_id"] else "not_refunded",
            "refund_id": r["refund_id"],
            "refund_amount_paise": int(r["refund_amount_paise"]) if r["refund_amount_paise"] is not None else None,
            "refund_amount_label": (
                format_paise(int(r["refund_amount_paise"])) if r["refund_amount_paise"] is not None else None
            ),
            "refund_reason": r["refund_reason"],
            "refund_reason_label": REASON_LABELS.get(r["refund_reason"]) if r["refund_reason"] else None,
        }
        for r in conn.execute(
            "SELECT o.order_id, o.status, o.placed_at, o.delivered_at, o.category, o.total_paid_paise, "
            "o.payment_status, a.name AS customer_name, a.email AS customer_email, a.tier, a.region, "
            "(SELECT name FROM order_items i WHERE i.order_id = o.order_id ORDER BY i.id LIMIT 1) AS item, "
            "(SELECT status FROM shipments s WHERE s.order_id = o.order_id ORDER BY s.shipment_id LIMIT 1) "
            "AS shipment_status, "
            "(SELECT carrier FROM shipments s WHERE s.order_id = o.order_id ORDER BY s.shipment_id LIMIT 1) "
            "AS shipment_carrier, "
            "r.refund_id, r.amount_paise AS refund_amount_paise, r.reason AS refund_reason "
            "FROM orders o JOIN accounts a ON a.account_id = o.account_id "
            "LEFT JOIN refunds r ON r.order_id = o.order_id ORDER BY o.order_id"
        )
    ]
    refunds = [
        {
            "refund_id": r["refund_id"],
            "order_id": r["order_id"],
            "amount_paise": int(r["amount_paise"]),
            "amount_label": format_paise(int(r["amount_paise"])),
            "reason": r["reason"],
            "reason_label": REASON_LABELS.get(r["reason"], r["reason"]),
            "customer_name": r["customer_name"],
            "created_at": r["created_at"],
        }
        for r in conn.execute(
            "SELECT r.*, a.name AS customer_name FROM refunds r "
            "JOIN orders o ON o.order_id = r.order_id "
            "JOIN accounts a ON a.account_id = o.account_id "
            "ORDER BY r.created_at DESC, r.refund_id DESC"
        )
    ]
    return {
        "orders": orders,
        "refunds": refunds,
        "chaos_mode": db.get_setting(conn, "chaos_mode", "off") == "on",
        "today": clock.today().isoformat(),
    }


def _overview_payload(conn) -> dict:
    """Dashboard numbers and charts from real database rows."""
    total_orders = int(conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"])
    total_refunds = int(conn.execute("SELECT COUNT(*) AS n FROM refunds").fetchone()["n"])
    refunded_paise = int(conn.execute("SELECT COALESCE(SUM(amount_paise), 0) AS n FROM refunds").fetchone()["n"])
    pending = int(conn.execute("SELECT COUNT(*) AS n FROM proposals WHERE status = 'pending'").fetchone()["n"])
    escalation_count = int(conn.execute("SELECT COUNT(*) AS n FROM escalations").fetchone()["n"])
    proposals_total = int(conn.execute("SELECT COUNT(*) AS n FROM proposals").fetchone()["n"])

    status_order = ["delivered", "shipped", "placed", "cancelled", "refunded"]
    status_counts = {
        r["status"]: int(r["n"]) for r in conn.execute("SELECT status, COUNT(*) AS n FROM orders GROUP BY status")
    }
    orders_by_status = [
        {"status": status, "count": status_counts.get(status, 0)}
        for status in status_order + sorted(k for k in status_counts if k not in status_order)
        if status_counts.get(status, 0) > 0
    ]
    refunds_by_reason = [
        {
            "reason": r["reason"],
            "label": REASON_LABELS.get(r["reason"], r["reason"]),
            "count": int(r["n"]),
            "amount_paise": int(r["total"]),
            "amount_label": format_paise(int(r["total"])),
        }
        for r in conn.execute(
            "SELECT reason, COUNT(*) AS n, COALESCE(SUM(amount_paise), 0) AS total "
            "FROM refunds GROUP BY reason ORDER BY n DESC, reason ASC"
        )
    ]

    events: list[dict] = []
    for r in conn.execute(
        "SELECT r.refund_id, r.order_id, r.amount_paise, r.reason, r.created_at, a.name AS customer_name "
        "FROM refunds r JOIN orders o ON o.order_id = r.order_id "
        "JOIN accounts a ON a.account_id = o.account_id ORDER BY r.created_at DESC, r.refund_id DESC LIMIT 10"
    ):
        events.append(
            {
                "kind": "refund",
                "tone": "green",
                "title": f"Refund {r['refund_id']} recorded",
                "detail": (
                    f"{r['order_id']} · {r['customer_name']} · {format_paise(int(r['amount_paise']))} · "
                    f"{REASON_LABELS.get(r['reason'], r['reason'])}"
                ),
                "at": r["created_at"],
            }
        )
    for r in conn.execute(
        "SELECT proposal_id, order_id, amount_paise, reason, status, created_at FROM proposals "
        "ORDER BY created_at DESC, proposal_id DESC LIMIT 10"
    ):
        tone = {"confirmed": "green", "declined": "neutral", "failed": "red", "superseded": "amber"}.get(
            r["status"], "amber"
        )
        events.append(
            {
                "kind": "proposal",
                "tone": tone,
                "title": f"Proposal {r['proposal_id']} · {r['status']}",
                "detail": (
                    f"{r['order_id']} · {format_paise(int(r['amount_paise']))} · "
                    f"{REASON_LABELS.get(r['reason'], r['reason'])}"
                ),
                "at": r["created_at"],
            }
        )
    for r in conn.execute(
        "SELECT escalation_id, order_id, kind, summary, created_at FROM escalations "
        "ORDER BY created_at DESC, escalation_id DESC LIMIT 10"
    ):
        events.append(
            {
                "kind": "escalation",
                "tone": "red" if r["kind"] in ("prompt_injection", "refund_failed") else "amber",
                "title": f"Escalation: {str(r['kind']).replace('_', ' ')}",
                "detail": (f"{r['order_id']} · " if r["order_id"] else "") + str(r["summary"])[:140],
                "at": r["created_at"],
            }
        )
    events.sort(key=lambda e: (e.get("at") or "", e.get("title") or ""), reverse=True)

    return {
        "total_orders": total_orders,
        "total_refunds": total_refunds,
        "refunded_total_paise": refunded_paise,
        "refunded_total_label": format_paise(refunded_paise),
        "pending_approvals": pending,
        "escalations": escalation_count,
        "proposals_total": proposals_total,
        "orders_by_status": orders_by_status,
        "refunds_by_reason": refunds_by_reason,
        "recent_activity": events[:10],
        "generated_at": clock.now_iso(),
    }


def _evals_payload() -> dict:
    """Latest saved eval run, read from evals/results/latest.json."""
    path = Path(EVALS_PATH)
    if not path.exists():
        return {"available": False, "source": "evals/results/latest.json", "cases": [], "groups": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"available": False, "source": "evals/results/latest.json", "cases": [], "groups": {}}
    data["available"] = True
    data["source"] = "evals/results/latest.json"
    data["failed_cases"] = [c for c in data.get("cases", []) if not c.get("passed")]
    return data


@app.get("/api/state")
def get_state() -> dict:
    """Read-only orders and refunds for the tables."""
    with db.connection() as conn:
        return _state_payload(conn)


@app.get("/api/overview")
def get_overview() -> dict:
    """Dashboard numbers, charts and recent activity."""
    with db.connection() as conn:
        return _overview_payload(conn)


@app.get("/api/policies")
def get_policies() -> dict:
    """Policy library documents, precedence order and conflicts."""
    return policy_library.payload()


@app.get("/api/evals")
def get_evals() -> dict:
    """Latest evaluation results."""
    return _evals_payload()


@app.get("/api/traces")
def get_traces(limit: int = Query(default=50, ge=1, le=200)) -> dict:
    """Execution traces, newest first."""
    with db.connection() as conn:
        traces = list_traces(conn, limit=limit)
    return {"traces": traces, "count": len(traces)}


@app.get("/api/settings")
def get_settings() -> dict:
    """Safe runtime settings for the Settings page. No secrets are returned."""
    with db.connection() as conn:
        chaos_mode = db.get_setting(conn, "chaos_mode", "off") == "on"
    docs = {s.doc for s in load_sections()}
    return {
        "chaos_mode": chaos_mode,
        "llm_configured": llm.is_configured(),
        "max_agent_steps": config.MAX_AGENT_STEPS,
        "max_execute_attempts": config.MAX_EXECUTE_ATTEMPTS,
        "retry_backoff_seconds": config.RETRY_BACKOFF_SECONDS,
        "policy_documents": len(docs),
        "policy_sections": len(load_sections()),
        "database": "SQLite",
        "demo_mode": True,
        "app_version": "1.0",
    }


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict:
    """One chat turn. Session state is kept on the server."""
    with db.connection() as conn:
        return agent.handle_message(conn, request.session_id, request.message)


@app.post("/api/proposals/{proposal_id}/confirm")
def confirm(proposal_id: str) -> JSONResponse:
    """Execute a pending proposal after the customer confirms in the pop-up."""
    with db.connection() as conn:
        result = agent.confirm_proposal(conn, proposal_id)
        result["state"] = _state_payload(conn)
    return JSONResponse(status_code=result["http_status"], content=result)


@app.post("/api/proposals/{proposal_id}/decline")
def decline(proposal_id: str) -> JSONResponse:
    """Cancel a pending proposal without making a refund."""
    with db.connection() as conn:
        result = agent.decline_proposal(conn, proposal_id)
        result["state"] = _state_payload(conn)
    return JSONResponse(status_code=result["http_status"], content=result)


@app.post("/api/chaos")
def set_chaos(request: ChaosRequest) -> dict:
    """Turn Chaos Mode on or off."""
    with db.connection() as conn:
        db.set_setting(conn, "chaos_mode", "on" if request.enabled else "off")
        return {"chaos_mode": request.enabled}


@app.post("/api/reset")
def reset() -> dict:
    """Reset all demo data. The UI asks for its own confirmation first."""
    with db.connection() as conn:
        seed.reset_demo_data(conn)
        return _state_payload(conn)


if os.environ.get("VERCEL"):
    # Serverless instances can start without the ASGI lifespan hook.
    # Create tables and seed the demo data now if the database is empty.
    db.init_db()
    with db.connection() as conn:
        seed.ensure_seed(conn)
