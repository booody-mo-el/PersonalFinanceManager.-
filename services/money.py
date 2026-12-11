"""Exact monetary arithmetic helpers.

All money is handled as ``decimal.Decimal`` in Python and stored as INTEGER
minor units (cents / piasters) in SQLite, so no floating-point error can ever
enter a balance.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


class ValidationError(ValueError):
    """Raised when user input fails validation. The message is user-facing."""


def to_decimal(value, field: str = "Amount", allow_zero: bool = False,
               allow_negative: bool = False) -> Decimal:
    """Parse ``value`` into a 2-decimal Decimal, validating sign and format."""
    if isinstance(value, float):
        value = repr(value)  # avoid binary-float artefacts
    if isinstance(value, str):
        value = value.strip().replace(",", "").replace(" ", "")
        if not value:
            raise ValidationError(f"{field} is required.")
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"{field} must be a valid number.") from None
    if not amount.is_finite():
        raise ValidationError(f"{field} must be a valid number.")
    if abs(amount) >= Decimal("1000000000000"):
        raise ValidationError(f"{field} is unrealistically large.")
    if amount != amount.quantize(CENT, rounding=ROUND_HALF_UP):
        raise ValidationError(f"{field} can have at most 2 decimal places.")
    amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    if amount < 0 and not allow_negative:
        raise ValidationError(f"{field} cannot be negative.")
    if amount == 0 and not allow_zero:
        raise ValidationError(f"{field} must be greater than zero.")
    return amount


def to_cents(amount: Decimal) -> int:
    """Decimal -> integer minor units (exact)."""
    return int((Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP) * 100).to_integral_value())


def from_cents(cents: int | None) -> Decimal:
    """Integer minor units -> Decimal with 2 places."""
    return (Decimal(int(cents or 0)) / 100).quantize(CENT)


def format_money(amount: Decimal, currency: str = "EGP", signed: bool = False) -> str:
    """Format as e.g. ``EGP 1,234.50`` (``+``/``-`` prefix when signed)."""
    amount = Decimal(amount).quantize(CENT)
    sign = ""
    if amount < 0:
        sign = "-"
    elif signed and amount > 0:
        sign = "+"
    return f"{sign}{currency} {abs(amount):,.2f}"


def format_compact(amount: Decimal) -> str:
    """Short axis-label form: 1.2K, 3.4M."""
    value = float(amount)
    for div, suffix in ((1_000_000, "M"), (1_000, "K")):
        if abs(value) >= div:
            return f"{value / div:.1f}{suffix}"
    return f"{value:.0f}"
