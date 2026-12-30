"""Settings read from environment variables. No secrets are stored here."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY_DIR = ROOT / "policies"


def database_path() -> Path:
    """Path of the SQLite file."""
    raw = os.environ.get("DATABASE_PATH", "").strip()
    if raw:
        return Path(raw)
    # Vercel sets VERCEL=1 and its files are read-only except /tmp.
    if os.environ.get("VERCEL"):
        return Path("/tmp/opsledger.db")
    return ROOT / "data" / "opsledger.db"


def env(name: str, default: str = "") -> str:
    """Read one environment variable as a trimmed string."""
    return os.environ.get(name, default).strip()


def env_float(name: str, default: float) -> float:
    """Read one environment variable as a float."""
    try:
        return float(env(name, str(default)))
    except ValueError:
        return default


# Agent loop safety limits.
MAX_AGENT_STEPS = 6
MAX_EXECUTE_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 0.2

# Chaos Mode order IDs.
CHAOS_503_ORDER = "ORD-1901"
CHAOS_TIMEOUT_ORDER = "ORD-1902"
CHAOS_503_FAILURES = 2
