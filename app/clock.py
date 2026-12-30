"""One clock for the whole app. Tests swap it with set_clock()."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable

_clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)


def set_clock(fn: Callable[[], datetime]) -> None:
    """Replace the clock. Used by tests to freeze time."""
    global _clock
    _clock = fn


def reset_clock() -> None:
    """Go back to the real system clock."""
    global _clock
    _clock = lambda: datetime.now(timezone.utc)


def now_utc() -> datetime:
    """Current time, with timezone."""
    return _clock()


def now_iso() -> str:
    """Current time as an ISO string for the database."""
    return _clock().strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> date:
    """Current date."""
    return _clock().date()


def days_since(iso_date: str) -> int:
    """Whole days from an ISO date (YYYY-MM-DD) until today."""
    d = date.fromisoformat(iso_date[:10])
    return (today() - d).days
