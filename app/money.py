"""Money helpers. Amounts are always integer paise."""
from __future__ import annotations


def format_paise(amount: int) -> str:
    """Format paise as rupees, for example 143820 -> 'Rs 1,438.20'."""
    sign = "-" if amount < 0 else ""
    value = abs(int(amount))
    rupees, paise = divmod(value, 100)
    return f"{sign}Rs {rupees:,}.{paise:02d}"
