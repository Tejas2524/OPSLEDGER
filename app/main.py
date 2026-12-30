"""FastAPI app: JSON API and the one-page frontend."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import agent, clock, config, db, llm, seed
from app.money import format_paise

STATIC_DIR = config.ROOT / "app" / "static"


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
            "delivered_at": r["delivered_at"],
            "total_paid_paise": int(r["total_paid_paise"]),
            "total_paid_label": format_paise(int(r["total_paid_paise"])),
            "tier": r["tier"],
            "region": r["region"],
            "has_refund": bool(r["has_refund"]),
        }
        for r in conn.execute(
            "SELECT o.order_id, o.status, o.delivered_at, o.total_paid_paise, a.tier, a.region, "
            "(SELECT name FROM order_items i WHERE i.order_id = o.order_id ORDER BY i.id LIMIT 1) AS item, "
            "EXISTS(SELECT 1 FROM refunds r WHERE r.order_id = o.order_id) AS has_refund "
            "FROM orders o JOIN accounts a ON a.account_id = o.account_id ORDER BY o.order_id"
        )
    ]
    refunds = [
        {
            "refund_id": r["refund_id"],
            "order_id": r["order_id"],
            "amount_paise": int(r["amount_paise"]),
            "amount_label": format_paise(int(r["amount_paise"])),
            "reason": r["reason"],
            "created_at": r["created_at"],
        }
        for r in conn.execute("SELECT * FROM refunds ORDER BY created_at DESC, refund_id DESC")
    ]
    return {
        "orders": orders,
        "refunds": refunds,
        "chaos_mode": db.get_setting(conn, "chaos_mode", "off") == "on",
        "today": clock.today().isoformat(),
    }


@app.get("/api/state")
def get_state() -> dict:
    """Read-only orders and refunds for the tables."""
    with db.connection() as conn:
        return _state_payload(conn)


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
