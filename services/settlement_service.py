"""Debt calculation and settlement optimisation for expense groups.

Balance model (per member, per group)::

    net = paid - fair_share + settlements_sent - settlements_received

``minimize_transfers`` returns the *provably minimal* number of payments for
groups of up to 14 members with a non-zero balance (a set of n balances can be
settled in n - k transfers, where k is the maximum number of disjoint zero-sum
subsets; we find k with a bitmask DP). Larger groups fall back to the classic
greedy algorithm, which needs at most n - 1 transfers.
"""
from __future__ import annotations

from datetime import date as _date
from decimal import Decimal

from database.db_manager import DatabaseManager
from models.group import Settlement, Transfer
from models.member import Member, MemberBalance
from services.money import ZERO, ValidationError, from_cents, to_cents, to_decimal
from services.validators import parse_date

EXACT_LIMIT = 14


# --------------------------------------------------------------- pure logic
def _greedy(items: list[tuple[int, int]]) -> list[tuple[int, int, int]]:
    """Largest debtor pays largest creditor until everyone is square. (cents)"""
    creditors = sorted([[c, mid] for mid, c in items if c > 0], key=lambda x: (-x[0], x[1]))
    debtors = sorted([[-c, mid] for mid, c in items if c < 0], key=lambda x: (-x[0], x[1]))
    out = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        pay = min(debtors[i][0], creditors[j][0])
        out.append((debtors[i][1], creditors[j][1], pay))
        debtors[i][0] -= pay
        creditors[j][0] -= pay
        if debtors[i][0] == 0:
            i += 1
        if creditors[j][0] == 0:
            j += 1
    return out


def _zero_sum_partition(items: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Split balances into the maximum number of disjoint zero-sum subsets."""
    n = len(items)
    full = (1 << n) - 1
    sums = [0] * (1 << n)
    for mask in range(1, 1 << n):
        low = mask & -mask
        sums[mask] = sums[mask ^ low] + items[low.bit_length() - 1][1]
    dp = [0] * (1 << n)
    for mask in range(1, 1 << n):
        best = 0
        m = mask
        while m:
            low = m & -m
            best = max(best, dp[mask ^ low])
            m ^= low
        dp[mask] = best + (1 if sums[mask] == 0 else 0)
    # Walk back along an optimal removal chain; zero-sum masks delimit groups.
    groups, mask, boundary = [], full, full
    while mask:
        m = mask
        while m:
            low = m & -m
            prev = mask ^ low
            if dp[prev] + (1 if sums[mask] == 0 else 0) == dp[mask]:
                break
            m ^= low
        mask = prev
        if sums[mask] == 0:
            part = boundary ^ mask
            groups.append([items[b] for b in range(n) if part >> b & 1])
            boundary = mask
    return groups


def minimize_transfers(balances: dict[int, Decimal]) -> list[Transfer]:
    """Turn net balances into the fewest payments ``debtor -> creditor``."""
    items = [(mid, to_cents(v)) for mid, v in sorted(balances.items()) if to_cents(v) != 0]
    if sum(c for _, c in items) != 0:
        raise ValidationError("Balances do not sum to zero; group data is inconsistent.")
    if not items:
        return []
    if len(items) <= EXACT_LIMIT:
        raw = [t for part in _zero_sum_partition(items) for t in _greedy(part)]
    else:
        raw = _greedy(items)
    raw.sort(key=lambda t: (-t[2], t[0], t[1]))
    return [Transfer(f, t, from_cents(c)) for f, t, c in raw]


# ------------------------------------------------------------ DB-backed API
class SettlementService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    def group_members(self, group_id: int) -> list[Member]:
        rows = self.db.query("SELECT m.* FROM members m JOIN group_members gm ON gm.member_id = m.id "
                             "WHERE gm.group_id=? ORDER BY m.user_id IS NULL, m.name COLLATE NOCASE", (group_id,))
        return [Member.from_row(r) for r in rows]

    def balances(self, group_id: int) -> list[MemberBalance]:
        """Paid / share / settlements / net for every member of the group."""
        result = {m.id: MemberBalance(m) for m in self.group_members(group_id)}

        def ensure(mid):  # a removed-but-referenced member should still be counted
            if mid not in result:
                row = self.db.query_one("SELECT * FROM members WHERE id=?", (mid,))
                result[mid] = MemberBalance(Member.from_row(row))
            return result[mid]

        for r in self.db.query("SELECT paid_by, SUM(amount_cents) s FROM shared_expenses WHERE group_id=? "
                               "GROUP BY paid_by", (group_id,)):
            ensure(r["paid_by"]).paid = from_cents(r["s"])
        for r in self.db.query("SELECT p.member_id, SUM(p.share_cents) s FROM expense_participants p "
                               "JOIN shared_expenses e ON e.id = p.expense_id WHERE e.group_id=? "
                               "GROUP BY p.member_id", (group_id,)):
            ensure(r["member_id"]).share = from_cents(r["s"])
        for r in self.db.query("SELECT from_member, SUM(amount_cents) s FROM settlements WHERE group_id=? "
                               "GROUP BY from_member", (group_id,)):
            ensure(r["from_member"]).sent = from_cents(r["s"])
        for r in self.db.query("SELECT to_member, SUM(amount_cents) s FROM settlements WHERE group_id=? "
                               "GROUP BY to_member", (group_id,)):
            ensure(r["to_member"]).received = from_cents(r["s"])
        return list(result.values())

    def suggestions(self, group_id: int) -> list[Transfer]:
        balances = self.balances(group_id)
        names = {b.member.id: b.member.name for b in balances}
        transfers = minimize_transfers({b.member.id: b.net for b in balances})
        for t in transfers:
            t.from_name, t.to_name = names[t.from_id], names[t.to_id]
        return transfers

    def outstanding_total(self, group_id: int) -> Decimal:
        return sum((b.owes for b in self.balances(group_id)), ZERO)

    def record_settlement(self, group_id: int, from_id: int, to_id: int, amount, date=None, notes="") -> int:
        """Record a completed payment. Refuses payments larger than the real debt."""
        amount = to_decimal(amount, "Settlement amount")
        date = parse_date(date or _date.today())
        if from_id == to_id:
            raise ValidationError("A member cannot pay themselves.")
        balances = {b.member.id: b for b in self.balances(group_id)}
        member_ids = {m.id for m in self.group_members(group_id)}
        if from_id not in member_ids or to_id not in member_ids:
            raise ValidationError("Both members must belong to this group.")
        payer, payee = balances[from_id], balances[to_id]
        if payer.owes <= 0:
            raise ValidationError(f"{payer.member.name} does not owe anything in this group.")
        if payee.should_receive <= 0:
            raise ValidationError(f"{payee.member.name} is not owed anything in this group.")
        limit = min(payer.owes, payee.should_receive)
        if amount > limit:
            raise ValidationError(f"Settlement exceeds the outstanding debt. The most "
                                  f"{payer.member.name} can pay {payee.member.name} is {limit:,.2f}.")
        cur = self.db.execute("INSERT INTO settlements (group_id, from_member, to_member, amount_cents, date, notes)"
                              " VALUES (?, ?, ?, ?, ?, ?)",
                              (group_id, from_id, to_id, to_cents(amount), date, (notes or "").strip()[:300]))
        return cur.lastrowid

    def list_settlements(self, group_id: int) -> list[Settlement]:
        rows = self.db.query(
            "SELECT s.*, f.name AS fname, t.name AS tname FROM settlements s "
            "JOIN members f ON f.id = s.from_member JOIN members t ON t.id = s.to_member "
            "WHERE s.group_id=? ORDER BY s.date DESC, s.id DESC", (group_id,))
        return [Settlement(r["id"], r["group_id"], r["from_member"], r["to_member"], from_cents(r["amount_cents"]),
                           r["date"], r["notes"], r["fname"], r["tname"]) for r in rows]

    def delete_settlement(self, settlement_id: int) -> None:
        """Undo a settlement (balances are recomputed automatically)."""
        self.db.execute("DELETE FROM settlements WHERE id=?", (settlement_id,))

    def self_net_balance(self) -> Decimal:
        """The app owner's net position across every group (+ = others owe you)."""
        me = self.db.scalar("SELECT id FROM members WHERE user_id IS NOT NULL")
        if me is None:
            return ZERO
        total = ZERO
        for r in self.db.query("SELECT group_id FROM group_members WHERE member_id=?", (me,)):
            for b in self.balances(r["group_id"]):
                if b.member.id == me:
                    total += b.net
        return total
