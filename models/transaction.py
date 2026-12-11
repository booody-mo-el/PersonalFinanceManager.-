"""Transaction and Category domain models."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from services.money import from_cents


@dataclass
class Category:
    id: int
    name: str
    kind: str          # 'income' | 'expense'
    color: str
    icon: str
    is_default: bool

    @classmethod
    def from_row(cls, row) -> "Category":
        return cls(row["id"], row["name"], row["kind"], row["color"], row["icon"], bool(row["is_default"]))


@dataclass
class Transaction:
    id: int | None
    description: str
    amount: Decimal
    date: str               # ISO YYYY-MM-DD
    category_id: int
    type: str               # 'income' | 'expense'
    payment_method: str
    notes: str = ""
    category_name: str = ""
    category_color: str = ""

    @property
    def signed_amount(self) -> Decimal:
        return self.amount if self.type == "income" else -self.amount

    @classmethod
    def from_row(cls, row) -> "Transaction":
        keys = row.keys()
        return cls(
            id=row["id"],
            description=row["description"],
            amount=from_cents(row["amount_cents"]),
            date=row["date"],
            category_id=row["category_id"],
            type=row["type"],
            payment_method=row["payment_method"],
            notes=row["notes"] or "",
            category_name=row["category_name"] if "category_name" in keys else "",
            category_color=row["category_color"] if "category_color" in keys else "",
        )
