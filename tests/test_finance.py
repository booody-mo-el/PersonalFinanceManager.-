"""Income / expense CRUD, validation, filtering and exact totals."""
from decimal import Decimal

import pytest

from services.finance_service import TransactionFilter
from services.money import ValidationError, format_money, to_decimal


def test_add_income(finance, cat):
    tid = finance.add_transaction("Monthly salary", "18000", "2026-11-01", cat("Salary", "income"), "income",
                                  "Bank Transfer", "November")
    t = finance.get_transaction(tid)
    assert t.amount == Decimal("18000.00")
    assert t.type == "income" and t.category_name == "Salary" and t.notes == "November"
    assert finance.totals().income == Decimal("18000.00")


def test_add_expense(finance, cat):
    tid = finance.add_transaction("Groceries", "1250.75", "2026-11-03", cat("Food & Drinks"), "expense", "Cash")
    t = finance.get_transaction(tid)
    assert t.amount == Decimal("1250.75") and t.signed_amount == Decimal("-1250.75")
    assert finance.totals().expenses == Decimal("1250.75")


def test_update_transaction(finance, cat):
    tid = finance.add_transaction("Taxi", "90", "2026-11-03", cat("Transportation"), "expense", "Cash")
    finance.update_transaction(tid, "Uber to campus", "120.50", "2026-11-04", cat("Transportation"), "expense",
                               "Credit/Debit Card", "late class")
    t = finance.get_transaction(tid)
    assert (t.description, t.amount, t.date, t.payment_method) == (
        "Uber to campus", Decimal("120.50"), "2026-11-04", "Credit/Debit Card")


def test_delete_transaction(finance, cat):
    tid = finance.add_transaction("Cinema", "200", "2026-11-05", cat("Entertainment"), "expense", "Cash")
    finance.delete_transaction(tid)
    assert finance.get_transaction(tid) is None
    with pytest.raises(ValidationError):
        finance.delete_transaction(tid)


@pytest.mark.parametrize("amount", ["-5", "0", "abc", "", "1.234", "1e400"])
def test_rejects_invalid_amounts(finance, cat, amount):
    with pytest.raises(ValidationError):
        finance.add_transaction("Bad", amount, "2026-11-01", cat("Other"), "expense", "Cash")


@pytest.mark.parametrize("date", ["2026-02-30", "31/31/2026", "yesterday", ""])
def test_rejects_invalid_dates(finance, cat, date):
    with pytest.raises(ValidationError):
        finance.add_transaction("Bad date", "10", date, cat("Other"), "expense", "Cash")


def test_rejects_empty_description_and_wrong_category_kind(finance, cat):
    with pytest.raises(ValidationError):
        finance.add_transaction("   ", "10", "2026-11-01", cat("Other"), "expense", "Cash")
    with pytest.raises(ValidationError, match="income category"):
        finance.add_transaction("Salary as expense?", "10", "2026-11-01", cat("Salary", "income"), "expense", "Cash")
    with pytest.raises(ValidationError):
        finance.add_transaction("x", "10", "2026-11-01", cat("Other"), "expense", "Bitcoin")


def test_accepts_alternative_date_formats(finance, cat):
    tid = finance.add_transaction("Books", "150", "05/11/2026", cat("Education"), "expense", "Cash")
    assert finance.get_transaction(tid).date == "2026-11-05"


def test_decimal_totals_are_exact(finance, cat):
    for _ in range(10):
        finance.add_transaction("Coffee", "0.10", "2026-11-01", cat("Food & Drinks"), "expense", "Cash")
    finance.add_transaction("Snack", "0.20", "2026-11-01", cat("Food & Drinks"), "expense", "Cash")
    assert finance.totals().expenses == Decimal("1.20")  # float would give 1.2000000000000002
    assert to_decimal("0.1") + to_decimal("0.2") == Decimal("0.30")
    assert format_money(Decimal("1234.5"), "EGP") == "EGP 1,234.50"


def test_filter_search_and_sort(finance, cat):
    food, salary = cat("Food & Drinks"), cat("Salary", "income")
    finance.add_transaction("Pizza night", "300", "2026-10-10", food, "expense", "Cash")
    finance.add_transaction("Groceries", "900", "2026-11-02", food, "expense", "Credit/Debit Card")
    finance.add_transaction("Salary", "18000", "2026-11-01", salary, "income", "Bank Transfer")
    assert [t.description for t in finance.list_transactions(TransactionFilter(search="pizza"))] == ["Pizza night"]
    assert len(finance.list_transactions(TransactionFilter(type="income"))) == 1
    assert len(finance.list_transactions(TransactionFilter(category_id=food))) == 2
    nov = finance.list_transactions(TransactionFilter(start_date="2026-11-01", end_date="2026-11-30"))
    assert {t.description for t in nov} == {"Groceries", "Salary"}
    by_amount = finance.list_transactions(TransactionFilter(sort_by="amount", descending=False))
    assert [t.amount for t in by_amount] == sorted(t.amount for t in by_amount)
    card = finance.list_transactions(TransactionFilter(payment_method="Credit/Debit Card"))
    assert [t.description for t in card] == ["Groceries"]


def test_category_totals_and_most_expensive(finance, cat):
    finance.add_transaction("Rent share", "4000", "2026-11-01", cat("Bills"), "expense", "Bank Transfer")
    finance.add_transaction("Food", "1500", "2026-11-02", cat("Food & Drinks"), "expense", "Cash")
    top, amount = finance.most_expensive_category()
    assert top.name == "Bills" and amount == Decimal("4000.00")
    totals = {c.name: t for c, t, _ in finance.category_totals("expense")}
    assert totals["Food & Drinks"] == Decimal("1500.00") and totals["Travel"] == Decimal("0.00")


def test_category_management(finance, cat):
    cid = finance.add_category("Subscriptions", "expense", "#22d3ee")
    assert finance.get_category(cid).color == "#22D3EE"
    with pytest.raises(ValidationError):
        finance.add_category("subscriptions", "expense")  # case-insensitive duplicate
    finance.update_category(cid, "Streaming", "#3987E5")
    assert finance.get_category(cid).name == "Streaming"
    finance.add_transaction("Netflix", "170", "2026-11-01", cid, "expense", "Credit/Debit Card")
    with pytest.raises(ValidationError, match="used by 1"):
        finance.delete_category(cid)
    unused = finance.add_category("Unused", "expense")
    finance.delete_category(unused)
    assert finance.get_category(unused) is None


def test_database_rejects_invalid_rows_directly(db, cat):
    """CHECK constraints protect data even if the service layer is bypassed."""
    from database.db_manager import DatabaseError
    with pytest.raises(DatabaseError):
        db.execute("INSERT INTO transactions (user_id, description, amount_cents, date, category_id, type,"
                   " payment_method) VALUES (1, 'x', -100, '2026-01-01', ?, 'expense', 'Cash')", (cat("Other"),))
    with pytest.raises(DatabaseError):
        db.execute("INSERT INTO transactions (user_id, description, amount_cents, date, category_id, type,"
                   " payment_method) VALUES (1, 'x', 100, '2026-01-01', 9999, 'expense', 'Cash')")
