"""Personal income / expense business logic: categories and transactions."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from database.db_manager import DatabaseManager
from models.transaction import Category, Transaction
from services.money import ZERO, ValidationError, from_cents, to_cents, to_decimal
from services.validators import (parse_date, require_choice, require_text, validate_hex_color,
                                 validate_payment_method, validate_type)

SORT_COLUMNS = {
    "date": "t.date",
    "amount": "t.amount_cents",
    "description": "t.description COLLATE NOCASE",
    "category": "c.name COLLATE NOCASE",
    "id": "t.id",
}


@dataclass
class TransactionFilter:
    search: str = ""
    type: str | None = None            # 'income' | 'expense' | None
    category_id: int | None = None
    start_date: str | None = None      # ISO, inclusive
    end_date: str | None = None        # ISO, inclusive
    payment_method: str | None = None
    sort_by: str = "date"
    descending: bool = True
    limit: int | None = None


@dataclass
class Totals:
    income: Decimal = ZERO
    expenses: Decimal = ZERO
    count: int = 0

    @property
    def balance(self) -> Decimal:
        return self.income - self.expenses


class FinanceService:
    def __init__(self, db: DatabaseManager):
        self.db = db

    @property
    def user_id(self) -> int:
        return self.db.scalar("SELECT MIN(id) FROM users", default=1)

    # ============================================================ categories
    def list_categories(self, kind: str | None = None) -> list[Category]:
        if kind:
            rows = self.db.query("SELECT * FROM categories WHERE kind=? ORDER BY name COLLATE NOCASE", (kind,))
        else:
            rows = self.db.query("SELECT * FROM categories ORDER BY kind DESC, name COLLATE NOCASE")
        return [Category.from_row(r) for r in rows]

    def get_category(self, category_id: int) -> Category | None:
        row = self.db.query_one("SELECT * FROM categories WHERE id=?", (category_id,))
        return Category.from_row(row) if row else None

    def find_category(self, name: str, kind: str) -> Category | None:
        row = self.db.query_one("SELECT * FROM categories WHERE name=? AND kind=?", (name, kind))
        return Category.from_row(row) if row else None

    def add_category(self, name: str, kind: str, color: str = "#3987E5", icon: str = "") -> int:
        name = require_text(name, "Category name", 40)
        kind = require_choice(kind, ["income", "expense"], "Category type")
        color = validate_hex_color(color)
        if self.find_category(name, kind):
            raise ValidationError(f"A {kind} category named '{name}' already exists.")
        cur = self.db.execute("INSERT INTO categories (name, kind, color, icon) VALUES (?, ?, ?, ?)",
                              (name, kind, color, icon or "\uE8EC"))
        return cur.lastrowid

    def update_category(self, category_id: int, name: str, color: str, icon: str | None = None) -> None:
        cat = self.get_category(category_id)
        if not cat:
            raise ValidationError("Category not found.")
        name = require_text(name, "Category name", 40)
        color = validate_hex_color(color)
        other = self.find_category(name, cat.kind)
        if other and other.id != category_id:
            raise ValidationError(f"A {cat.kind} category named '{name}' already exists.")
        self.db.execute("UPDATE categories SET name=?, color=?, icon=? WHERE id=?",
                        (name, color, icon if icon is not None else cat.icon, category_id))

    def category_usage(self, category_id: int) -> int:
        return self.db.scalar(
            "SELECT (SELECT COUNT(*) FROM transactions WHERE category_id=?) +"
            " (SELECT COUNT(*) FROM shared_expenses WHERE category_id=?)",
            (category_id, category_id), default=0)

    def delete_category(self, category_id: int) -> None:
        """Only unused categories may be deleted, protecting historical data."""
        used = self.category_usage(category_id)
        if used:
            raise ValidationError(f"This category is used by {used} record(s) and cannot be deleted. "
                                  "Re-categorise those records first.")
        self.db.execute("DELETE FROM categories WHERE id=?", (category_id,))

    # ========================================================== transactions
    def _validate(self, description, amount, date, category_id, type_, payment_method, notes):
        description = require_text(description, "Description", 120)
        amount = to_decimal(amount)
        date = parse_date(date)
        type_ = validate_type(type_)
        payment_method = validate_payment_method(payment_method)
        cat = self.get_category(category_id) if category_id is not None else None
        if not cat:
            raise ValidationError("Please choose a category.")
        if cat.kind != type_:
            raise ValidationError(f"Category '{cat.name}' is an {cat.kind} category, not {type_}.")
        notes = (notes or "").strip()[:500]
        return description, amount, date, category_id, type_, payment_method, notes

    def add_transaction(self, description, amount, date, category_id, type_, payment_method="Cash",
                        notes="") -> int:
        d, a, dt, c, t, p, n = self._validate(description, amount, date, category_id, type_, payment_method, notes)
        cur = self.db.execute(
            "INSERT INTO transactions (user_id, description, amount_cents, date, category_id, type,"
            " payment_method, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (self.user_id, d, to_cents(a), dt, c, t, p, n))
        return cur.lastrowid

    def update_transaction(self, transaction_id, description, amount, date, category_id, type_,
                           payment_method="Cash", notes="") -> None:
        if not self.get_transaction(transaction_id):
            raise ValidationError("Transaction not found.")
        d, a, dt, c, t, p, n = self._validate(description, amount, date, category_id, type_, payment_method, notes)
        self.db.execute(
            "UPDATE transactions SET description=?, amount_cents=?, date=?, category_id=?, type=?,"
            " payment_method=?, notes=?, updated_at=datetime('now') WHERE id=?",
            (d, to_cents(a), dt, c, t, p, n, transaction_id))

    def delete_transaction(self, transaction_id: int) -> None:
        if not self.get_transaction(transaction_id):
            raise ValidationError("Transaction not found.")
        self.db.execute("DELETE FROM transactions WHERE id=?", (transaction_id,))

    _SELECT = ("SELECT t.*, c.name AS category_name, c.color AS category_color "
               "FROM transactions t JOIN categories c ON c.id = t.category_id")

    def get_transaction(self, transaction_id: int) -> Transaction | None:
        row = self.db.query_one(self._SELECT + " WHERE t.id=?", (transaction_id,))
        return Transaction.from_row(row) if row else None

    def list_transactions(self, flt: TransactionFilter | None = None) -> list[Transaction]:
        flt = flt or TransactionFilter()
        where, params = [], []
        if flt.search:
            like = f"%{flt.search.strip()}%"
            where.append("(t.description LIKE ? OR t.notes LIKE ? OR c.name LIKE ?)")
            params += [like, like, like]
        if flt.type:
            where.append("t.type = ?")
            params.append(flt.type)
        if flt.category_id:
            where.append("t.category_id = ?")
            params.append(flt.category_id)
        if flt.payment_method:
            where.append("t.payment_method = ?")
            params.append(flt.payment_method)
        if flt.start_date:
            where.append("t.date >= ?")
            params.append(flt.start_date)
        if flt.end_date:
            where.append("t.date <= ?")
            params.append(flt.end_date)
        sql = self._SELECT
        if where:
            sql += " WHERE " + " AND ".join(where)
        order = SORT_COLUMNS.get(flt.sort_by, "t.date")  # whitelisted -> safe to interpolate
        direction = "DESC" if flt.descending else "ASC"
        sql += f" ORDER BY {order} {direction}, t.id {direction}"
        if flt.limit:
            sql += " LIMIT ?"
            params.append(int(flt.limit))
        return [Transaction.from_row(r) for r in self.db.query(sql, params)]

    def recent_transactions(self, limit: int = 8) -> list[Transaction]:
        return self.list_transactions(TransactionFilter(limit=limit))

    # ================================================================ totals
    def totals(self, start_date: str | None = None, end_date: str | None = None) -> Totals:
        where, params = ["1=1"], []
        if start_date:
            where.append("date >= ?")
            params.append(start_date)
        if end_date:
            where.append("date <= ?")
            params.append(end_date)
        row = self.db.query_one(
            "SELECT COALESCE(SUM(CASE WHEN type='income' THEN amount_cents END), 0) AS inc,"
            "       COALESCE(SUM(CASE WHEN type='expense' THEN amount_cents END), 0) AS exp,"
            "       COUNT(*) AS n FROM transactions WHERE " + " AND ".join(where), params)
        return Totals(from_cents(row["inc"]), from_cents(row["exp"]), row["n"])

    def month_totals(self, month: str) -> Totals:
        """Totals for a ``YYYY-MM`` month."""
        return self.totals(f"{month}-01", f"{month}-31")

    def category_totals(self, type_: str = "expense", start_date: str | None = None,
                        end_date: str | None = None) -> list[tuple[Category, Decimal, int]]:
        """Spending (or income) per category, largest first. Includes zero-spend categories."""
        params: list = [type_]
        cond = ""
        if start_date:
            cond += " AND t.date >= ?"
            params.append(start_date)
        if end_date:
            cond += " AND t.date <= ?"
            params.append(end_date)
        params.append(type_)
        rows = self.db.query(
            "SELECT c.*, COALESCE(SUM(t.amount_cents), 0) AS total, COUNT(t.id) AS n "
            "FROM categories c LEFT JOIN transactions t ON t.category_id = c.id AND t.type = ?" + cond +
            " WHERE c.kind = ? GROUP BY c.id ORDER BY total DESC, c.name", params)
        return [(Category.from_row(r), from_cents(r["total"]), r["n"]) for r in rows]

    def most_expensive_category(self, start_date=None, end_date=None) -> tuple[Category, Decimal] | None:
        totals = [t for t in self.category_totals("expense", start_date, end_date) if t[1] > 0]
        return (totals[0][0], totals[0][1]) if totals else None

    def monthly_totals(self, months: int | None = None) -> list[tuple[str, Decimal, Decimal]]:
        """[(YYYY-MM, income, expenses)] in chronological order."""
        rows = self.db.query(
            "SELECT substr(date, 1, 7) AS month,"
            " COALESCE(SUM(CASE WHEN type='income' THEN amount_cents END), 0) AS inc,"
            " COALESCE(SUM(CASE WHEN type='expense' THEN amount_cents END), 0) AS exp"
            " FROM transactions GROUP BY month ORDER BY month")
        data = [(r["month"], from_cents(r["inc"]), from_cents(r["exp"])) for r in rows]
        return data[-months:] if months else data

    def transaction_years(self) -> list[int]:
        rows = self.db.query("SELECT DISTINCT CAST(substr(date,1,4) AS INTEGER) AS y FROM transactions ORDER BY y DESC")
        return [r["y"] for r in rows]
