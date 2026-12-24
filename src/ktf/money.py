"""Money is whole cents everywhere. Nothing here guesses at an amount."""

from __future__ import annotations

import math
import re
from decimal import Decimal

AMOUNT = re.compile(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?|\.[0-9]{1,2}")
MOST = 100_000_000_000  # a billion dollars in cents; more is a mistake, not an amount


def tidy(text: str) -> str:
    """Remove repeated spaces, and characters that a spreadsheet file cannot hold."""
    return " ".join(re.sub("[\\x00-\\x1f\\x7f\\ud800-\\udfff\\ufffe\\uffff]", " ", text).split())


def parse(text: str) -> int | None:
    """Read an amount such as -1,234.50, $5, or (5.00). Return None if it is not clear."""
    text = text.strip()
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1].strip()
        if text[:1] in ("-", "+"):
            return None
    match = re.fullmatch(r"([-+]?)\$?([-+]?)(.*)", text)
    if not match or (match[1] and match[2]):
        return None
    if not AMOUNT.fullmatch(match[3]):
        return None
    cents = int(Decimal(match[3].replace(",", "")) * 100)
    if cents > MOST:
        return None
    return -cents if negative or "-" in (match[1], match[2]) else cents


def from_cell(value: object) -> int | None:
    """Read an amount from a spreadsheet cell. Return None if it is blank or not clear."""
    if isinstance(value, str):
        return parse(value)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or abs(value) * 100 > MOST:
        return None
    exact = Decimal(repr(value)) * 100
    cents = exact.to_integral_value()
    # A formula can leave noise such as 0.30000000000000004, but 1.234 is not an amount.
    return int(cents) if abs(exact - cents) < Decimal("0.0001") else None


def show(cents: int | None) -> str:
    return "" if cents is None else f"{Decimal(cents) / 100:,.2f}"


def signed(cents: int | None) -> str:
    """Show a difference. Plus is under budget, and minus is over."""
    return "" if cents is None else f"{Decimal(cents) / 100:+,.2f}" if cents else "0.00"
