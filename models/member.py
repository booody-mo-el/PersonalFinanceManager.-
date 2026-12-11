"""Friend / group member model and per-group balance snapshot."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from services.money import ZERO


@dataclass
class Member:
    id: int
    name: str
    phone: str = ""
    email: str = ""
    is_self: bool = False

    @classmethod
    def from_row(cls, row) -> "Member":
        return cls(row["id"], row["name"], row["phone"] or "", row["email"] or "", row["user_id"] is not None)


@dataclass
class MemberBalance:
    """Where a member stands inside one group.

    net = paid - share + settlements_sent - settlements_received
      * net > 0  -> the group owes this member (should receive)
      * net < 0  -> this member owes the group (should pay)
    """

    member: Member
    paid: Decimal = ZERO
    share: Decimal = ZERO
    sent: Decimal = ZERO
    received: Decimal = ZERO

    @property
    def net(self) -> Decimal:
        return self.paid - self.share + self.sent - self.received

    @property
    def owes(self) -> Decimal:
        return -self.net if self.net < 0 else ZERO

    @property
    def should_receive(self) -> Decimal:
        return self.net if self.net > 0 else ZERO

    @property
    def status(self) -> str:
        if self.net > 0:
            return "Gets back"
        if self.net < 0:
            return "Owes"
        return "Settled"
