"""Monthly budget calculations and notification levels."""
from decimal import Decimal

import pytest

from models.budget import budget_level
from services.money import ValidationError


@pytest.mark.parametrize("spent,level", [
    ("0", "normal"), ("749.99", "normal"), ("750", "warning"), ("899.99", "warning"),
    ("900", "critical"), ("1000", "critical"), ("1000.01", "exceeded"),
])
def test_budget_levels(spent, level):
    assert budget_level(Decimal(spent), Decimal("1000")) == level


def test_monthly_budget_calculations(finance, budgets, cat):
    food = cat("Food & Drinks")
    budgets.set_budget("2026-11", None, "5000")
    budgets.set_budget("2026-11", food, "2000")
    finance.add_transaction("Groceries", "1200", "2026-11-03", food, "expense", "Cash")
    finance.add_transaction("Restaurant", "400", "2026-11-20", food, "expense", "Cash")
    finance.add_transaction("Bus", "100", "2026-11-21", cat("Transportation"), "expense", "Cash")
    finance.add_transaction("October food", "999", "2026-10-31", food, "expense", "Cash")  # other month
    finance.add_transaction("Salary", "9000", "2026-11-01", cat("Salary", "income"), "income", "Bank Transfer")

    statuses = {s.budget.category_id: s for s in budgets.statuses("2026-11")}
    overall, food_s = statuses[None], statuses[food]
    assert overall.spent == Decimal("1700.00") and overall.remaining == Decimal("3300.00")
    assert overall.percent == Decimal("34.0") and overall.level == "normal"
    assert food_s.spent == Decimal("1600.00") and food_s.percent == Decimal("80.0")
    assert food_s.level == "warning"
    assert [a.budget.category_id for a in budgets.alerts("2026-11")] == [food]


def test_exceeded_budget_and_alert_order(finance, budgets, cat):
    budgets.set_budget("2026-11", cat("Shopping"), "500")
    budgets.set_budget("2026-11", cat("Bills"), "1000")
    finance.add_transaction("Shoes", "650", "2026-11-10", cat("Shopping"), "expense", "Cash")
    finance.add_transaction("Electricity", "950", "2026-11-10", cat("Bills"), "expense", "Cash")
    alerts = budgets.alerts("2026-11")
    assert [a.level for a in alerts] == ["exceeded", "critical"]
    assert alerts[0].remaining == Decimal("-150.00")


def test_set_budget_updates_instead_of_duplicating(budgets, cat):
    first = budgets.set_budget("2026-11", cat("Bills"), "1000")
    second = budgets.set_budget("2026-11", cat("Bills"), "1500")
    assert first == second
    assert [b.limit for b in budgets.list_budgets("2026-11")] == [Decimal("1500.00")]


def test_budget_validation(budgets, cat):
    with pytest.raises(ValidationError):
        budgets.set_budget("2026-11", None, "-10")
    with pytest.raises(ValidationError):
        budgets.set_budget("2026-13", None, "100")
    with pytest.raises(ValidationError, match="expense categories"):
        budgets.set_budget("2026-11", cat("Salary", "income"), "100")


def test_copy_budgets(budgets, cat):
    budgets.set_budget("2026-10", None, "8000")
    budgets.set_budget("2026-10", cat("Bills"), "1000")
    budgets.set_budget("2026-11", cat("Bills"), "1200")   # already present -> kept
    assert budgets.copy_budgets("2026-10", "2026-11") == 1
    limits = {b.category_id: b.limit for b in budgets.list_budgets("2026-11")}
    assert limits == {None: Decimal("8000.00"), cat("Bills"): Decimal("1200.00")}
