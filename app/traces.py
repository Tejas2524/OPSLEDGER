"""Execution trace storage for the Execution Traces view."""
from __future__ import annotations

import json
import sqlite3

from app import clock

MAX_TRACE_ROWS = 200


def save_trace(conn: sqlite3.Connection, session_id: str | None, request: str, outcome: str, payload: dict) -> dict:
    """Store one trace and return the full trace object."""
    now = clock.now_iso()
    data = dict(payload)
    cursor = conn.execute(
        "INSERT INTO traces(session_id, request, outcome, created_at, payload_json) VALUES (?, ?, ?, ?, ?)",
        (session_id, request[:2000], outcome, now, "{}"),
    )
    trace_id = int(cursor.lastrowid)
    data["trace_id"] = trace_id
    data["session_id"] = session_id
    data["request"] = request[:2000]
    data["outcome"] = outcome
    data["created_at"] = now
    conn.execute("UPDATE traces SET payload_json = ? WHERE trace_id = ?", (json.dumps(data), trace_id))
    conn.execute(
        "DELETE FROM traces WHERE trace_id NOT IN "
        "(SELECT trace_id FROM traces ORDER BY trace_id DESC LIMIT ?)",
        (MAX_TRACE_ROWS,),
    )
    return data


def list_traces(conn: sqlite3.Connection, limit: int = 50) -> list[dict]:
    """Newest first, decoded trace records."""
    rows = conn.execute(
        "SELECT trace_id, session_id, request, outcome, created_at, payload_json "
        "FROM traces ORDER BY trace_id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    traces: list[dict] = []
    for row in rows:
        try:
            data = json.loads(row["payload_json"])
        except (json.JSONDecodeError, TypeError):
            data = {}
        data.update(
            {
                "trace_id": row["trace_id"],
                "session_id": row["session_id"],
                "request": row["request"],
                "outcome": row["outcome"],
                "created_at": row["created_at"],
            }
        )
        traces.append(data)
    return traces
