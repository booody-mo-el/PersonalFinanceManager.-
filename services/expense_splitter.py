"""Pure functions that split a shared expense between participants.

All three methods guarantee that the returned shares add up to the total
*exactly* (to the cent). Leftover cents caused by rounding are assigned
deterministically, so the same input always produces the same split.
"""
from __future__ import annotations

from decimal import ROUND_DOWN, Decimal, InvalidOperation

from services.money import ValidationError, from_cents, to_cents, to_decimal

EQUAL, CUSTOM, PERCENTAGE = "equal", "custom", "percentage"
HUNDRED = Decimal("100")


class SplitError(ValidationError):
    """Raised when a split is impossible or does not match the total."""


def _check_participants(member_ids) -> list[int]:
    ids = list(member_ids)
    if not ids:
        raise SplitError("Select at least one participating member.")
    if len(set(ids)) != len(ids):
        raise SplitError("A member was selected more than once.")
    return ids


def split_equal(total, member_ids) -> dict[int, Decimal]:
    """Divide ``total`` equally. 100.00 / 3 -> 33.34, 33.33, 33.33."""
    total = to_decimal(total, "Total amount")
    ids = _check_participants(member_ids)
    base, remainder = divmod(to_cents(total), len(ids))
    return {mid: from_cents(base + (1 if i < remainder else 0)) for i, mid in enumerate(ids)}


def split_custom(total, amounts: dict) -> dict[int, Decimal]:
    """Use explicit amounts; they must sum exactly to ``total``."""
    total = to_decimal(total, "Total amount")
    _check_participants(amounts.keys())
    shares = {mid: to_decimal(value, "Each member's amount", allow_zero=True) for mid, value in amounts.items()}
    allocated = sum(shares.values(), Decimal("0"))
    if allocated != total:
        diff = total - allocated
        hint = f"{abs(diff):,.2f} {'left to assign' if diff > 0 else 'over the total'}"
        raise SplitError(f"Custom amounts add up to {allocated:,.2f} but the total is {total:,.2f} ({hint}).")
    return shares


def parse_percentage(value) -> Decimal:
    try:
        pct = Decimal(str(value).strip().rstrip("%") or "x")
    except (InvalidOperation, ValueError):
        raise SplitError("Percentages must be numbers.") from None
    if not pct.is_finite() or pct < 0 or pct > HUNDRED:
        raise SplitError("Each percentage must be between 0 and 100.")
    if pct != pct.quantize(Decimal("0.01")):
        raise SplitError("Percentages can have at most 2 decimal places.")
    return pct


def split_percentage(total, percentages: dict) -> dict[int, Decimal]:
    """Split by percentages that must total exactly 100 %.

    Uses the largest-remainder method so rounded shares still sum to the total.
    """
    total = to_decimal(total, "Total amount")
    ids = _check_participants(percentages.keys())
    pcts = {mid: parse_percentage(v) for mid, v in percentages.items()}
    pct_sum = sum(pcts.values(), Decimal("0"))
    if pct_sum != HUNDRED:
        raise SplitError(f"Percentages add up to {pct_sum}% — they must total exactly 100%.")
    total_cents = to_cents(total)
    exact = {mid: Decimal(total_cents) * pcts[mid] / HUNDRED for mid in ids}
    floors = {mid: int(exact[mid].to_integral_value(rounding=ROUND_DOWN)) for mid in ids}
    leftover = total_cents - sum(floors.values())
    # Hand out remaining cents to the largest fractional parts (ties: input order).
    order = sorted(ids, key=lambda m: (-(exact[m] - floors[m]), ids.index(m)))
    for mid in order[:leftover]:
        floors[mid] += 1
    return {mid: from_cents(floors[mid]) for mid in ids}


def split_expense(method: str, total, member_ids, values: dict | None = None) -> dict[int, Decimal]:
    """Dispatch to the correct strategy. ``values`` holds amounts or percentages."""
    if method == EQUAL:
        return split_equal(total, member_ids)
    values = values or {}
    picked = {mid: values.get(mid, "") for mid in member_ids}
    if any(str(v).strip() == "" for v in picked.values()):
        raise SplitError("Enter a value for every participating member.")
    if method == CUSTOM:
        return split_custom(total, picked)
    if method == PERCENTAGE:
        return split_percentage(total, picked)
    raise SplitError(f"Unknown split method '{method}'.")
