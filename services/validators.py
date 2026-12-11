"""Reusable input validators. Every function raises ``ValidationError`` with a
message that can be shown to the user directly."""
from __future__ import annotations

from datetime import date, datetime

from config import DATE_FORMATS, PAYMENT_METHODS, TRANSACTION_TYPES
from services.money import ValidationError

__all__ = ["ValidationError", "require_text", "parse_date", "require_choice", "validate_month",
           "validate_hex_color"]


def require_text(value, field: str, max_len: int = 120) -> str:
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"{field} is required.")
    if len(text) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters.")
    return text


def parse_date(value, field: str = "Date", preferred_format: str | None = None) -> str:
    """Accept a ``date`` or a string in any supported format; return ISO ``YYYY-MM-DD``."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"{field} is required.")
    patterns = list(DATE_FORMATS.values())
    if preferred_format:
        patterns.insert(0, preferred_format)
    for pattern in patterns:
        try:
            parsed = datetime.strptime(text, pattern).date()
        except ValueError:
            continue
        if parsed.year < 1970 or parsed.year > 2100:
            raise ValidationError(f"{field} year must be between 1970 and 2100.")
        return parsed.isoformat()
    raise ValidationError(f"{field} '{text}' is not a valid date.")


def require_choice(value, choices, field: str) -> str:
    if value not in choices:
        raise ValidationError(f"{field} must be one of: {', '.join(choices)}.")
    return value


def validate_type(value) -> str:
    return require_choice(value, TRANSACTION_TYPES, "Transaction type")


def validate_payment_method(value) -> str:
    return require_choice(value, PAYMENT_METHODS, "Payment method")


def validate_month(value) -> str:
    """Validate ``YYYY-MM``."""
    try:
        parsed = datetime.strptime((value or "").strip(), "%Y-%m")
    except ValueError:
        raise ValidationError("Month must be in YYYY-MM format.") from None
    return parsed.strftime("%Y-%m")


def validate_hex_color(value) -> str:
    text = (value or "").strip()
    if len(text) != 7 or not text.startswith("#"):
        raise ValidationError("Color must look like #22D3EE.")
    try:
        int(text[1:], 16)
    except ValueError:
        raise ValidationError("Color must look like #22D3EE.") from None
    return text.upper()
