"""Monthly budgets: overall limit plus optional per-category limits."""
from __future__ import annotations

from decimal import Decimal

from database.db_manager import DatabaseManager
from models.budget import LEVEL_NORMAL, Budget, BudgetStatus
from services.money import ValidationError, from_cents, to_cents, to_decimal
from services.validators import validate_month


def month_bounds(month: str) -> tuple[str, str]:
    """ISO date range covering a ``YYYY-MM`` month (string compare-safe)."""
    return f"{month}-01", f"{month}-31"


class BudgetService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    @property
    def user_id(self) -> int:
        return self.db.scalar("SELECT MIN(id) FROM users", default=1)

    def set_budget(self, month: str, category_id: int | None, limit) -> int:
        """Create or update the budget for (month, category). Returns the budget id."""
        month = validate_month(month)
        amount = to_decimal(limit, "Budget limit")
        if category_id is not None:
            kind = self.db.scalar("SELECT kind FROM categories WHERE id=?", (category_id,))
            if kind is None:
                raise ValidationError("Category not found.")
            if kind != "expense":
                raise ValidationError("Budgets can only be set on expense categories.")
            existing = self.db.scalar("SELECT id FROM budgets WHERE user_id=? AND month=? AND category_id=?",
                                      (self.user_id, month, category_id))
        else:
            existing = self.db.scalar("SELECT id FROM budgets WHERE user_id=? AND month=? AND category_id IS NULL",
                                      (self.user_id, month))
        if existing:
            self.db.execute("UPDATE budgets SET limit_cents=? WHERE id=?", (to_cents(amount), existing))
            return existing
        cur = self.db.execute("INSERT INTO budgets (user_id, month, category_id, limit_cents) VALUES (?, ?, ?, ?)",
                              (self.user_id, month, category_id, to_cents(amount)))
        return cur.lastrowid

    def delete_budget(self, budget_id: int) -> None:
        self.db.execute("DELETE FROM budgets WHERE id=?", (budget_id,))

    def list_budgets(self, month: str) -> list[Budget]:
        rows = self.db.query(
            "SELECT b.*, c.name AS cname, c.color AS ccolor FROM budgets b "
            "LEFT JOIN categories c ON c.id = b.category_id "
            "WHERE b.user_id=? AND b.month=? ORDER BY b.category_id IS NOT NULL, c.name", (self.user_id, month))
        out = []
        for r in rows:
            b = Budget(r["id"], r["month"], r["category_id"], from_cents(r["limit_cents"]))
            if r["category_id"] is not None:
                b.category_name, b.category_color = r["cname"], r["ccolor"]
            out.append(b)
        return out

    def spent(self, month: str, category_id: int | None) -> Decimal:
        start, end = month_bounds(month)
        sql = "SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE type='expense' AND date BETWEEN ? AND ?"
        params: list = [start, end]
        if category_id is not None:
            sql += " AND category_id=?"
            params.append(category_id)
        return from_cents(self.db.scalar(sql, params, default=0))

    def statuses(self, month: str) -> list[BudgetStatus]:
        """Every budget of ``month`` with actual spending and alert level."""
        return [BudgetStatus(b, self.spent(month, b.category_id)) for b in self.list_budgets(month)]

    def overall_status(self, month: str) -> BudgetStatus | None:
        for s in self.statuses(month):
            if s.budget.category_id is None:
                return s
        return None

    def alerts(self, month: str) -> list[BudgetStatus]:
        """Budgets at Warning level or worse, most severe first."""
        order = {"exceeded": 0, "critical": 1, "warning": 2}
        flagged = [s for s in self.statuses(month) if s.level != LEVEL_NORMAL]
        return sorted(flagged, key=lambda s: (order[s.level], -s.percent))

    def copy_budgets(self, from_month: str, to_month: str) -> int:
        """Copy every budget of one month to another (skipping existing ones)."""
        from_month, to_month = validate_month(from_month), validate_month(to_month)
        existing = {b.category_id for b in self.list_budgets(to_month)}
        copied = 0
        with self.db.transaction():
            for b in self.list_budgets(from_month):
                if b.category_id in existing:
                    continue
                self.set_budget(to_month, b.category_id, b.limit)
                copied += 1
        return copied
