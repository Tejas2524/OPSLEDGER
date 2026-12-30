"""Vercel entry point: exposes the FastAPI app as one serverless function."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import db, seed  # noqa: E402
from app.main import app  # noqa: E402

# Serverless instances can start without the ASGI lifespan hook running.
# Create tables and seed the demo data now if the database is empty.
db.init_db()
with db.connection() as _conn:
    seed.ensure_seed(_conn)

__all__ = ["app"]
