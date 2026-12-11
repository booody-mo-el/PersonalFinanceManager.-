"""Group-expense domain models."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Group:
    id: int
    name: str
    description: str = ""
    created_at: str = ""
    member_count: int = 0


@dataclass
class Participant:
    member_id: int
    member_name: str
    share: Decimal
    percentage: Decimal | None = None


@dataclass
class SharedExpense:
    id: int | None
    group_id: int
    description: str
    amount: Decimal
    date: str
    paid_by: int
    category_id: int
    split_method: str
    notes: str = ""
    paid_by_name: str = ""
    category_name: str = ""
    participants: list[Participant] = field(default_factory=list)


@dataclass
class Transfer:
    """A suggested (or completed) payment from one member to another."""

    from_id: int
    to_id: int
    amount: Decimal
    from_name: str = ""
    to_name: str = ""


@dataclass
class Settlement:
    id: int
    group_id: int
    from_id: int
    to_id: int
    amount: Decimal
    date: str
    notes: str
    from_name: str = ""
    to_name: str = ""
