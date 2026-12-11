"""PDF / CSV / Excel report generation, CSV import, analytics and demo data."""
import csv
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from services.sample_data import seed_demo_data


@pytest.fixture
def demo_db(db):
    seed_demo_data(db, today=date(2026, 11, 27))
    return db


def _is_pdf(path):
    data = path.read_bytes()
    return data.startswith(b"%PDF") and data.rstrip().endswith(b"%%EOF") and len(data) > 2000


def test_all_pdf_reports(demo_db, reports, groups, tmp_path):
    g = next(g for g in groups.list_groups() if g.name == "Dahab Trip")
    me = groups.self_member().id
    outputs = [
        reports.monthly_report(tmp_path / "m.pdf", "2026-11"),
        reports.annual_report(tmp_path / "a.pdf", 2026),
        reports.category_report(tmp_path / "c.pdf", "2026-01-01", "2026-11-30"),
        reports.group_report(tmp_path / "g.pdf", g.id),
        reports.member_report(tmp_path / "s.pdf", g.id, me),
    ]
    assert all(_is_pdf(p) for p in outputs)


def test_reports_work_on_empty_database(db, reports, tmp_path):
    assert _is_pdf(reports.monthly_report(tmp_path / "empty.pdf", "2026-11"))
    assert _is_pdf(reports.annual_report(tmp_path / "empty_a.pdf", 2026))


def test_csv_and_excel_exports(demo_db, reports, finance, groups, tmp_path):
    csv_path = reports.export_transactions_csv(tmp_path / "t.csv", "2026-11-01", "2026-11-30")
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    assert len(rows) == finance.month_totals("2026-11").count
    assert {"Date", "Description", "Category", "Type", "Payment Method", "Amount (EGP)"} <= set(rows[0])

    xlsx = reports.export_excel(tmp_path / "t.xlsx")
    sheets = pd.read_excel(xlsx, sheet_name=None)
    assert set(sheets) == {"Summary", "Transactions", "Categories", "Monthly"}
    assert len(sheets["Transactions"]) == finance.totals().count

    gid = groups.list_groups()[0].id
    gx = pd.read_excel(reports.export_group_excel(tmp_path / "g.xlsx", gid), sheet_name=None)
    assert set(gx) == {"Expenses", "Shares", "Balances", "Settlements"}
    assert abs(gx["Balances"]["Net"].sum()) < 1e-9


def test_csv_import_roundtrip(demo_db, reports, tmp_path):
    from database.db_manager import DatabaseManager
    from services.finance_service import FinanceService
    from ui.context import AppContext
    from config import AppSettings
    from ui.transactions import import_transactions_csv

    path = reports.export_transactions_csv(tmp_path / "all.csv")
    fresh = DatabaseManager(":memory:")
    ok, errors = import_transactions_csv(AppContext(fresh, AppSettings()), path)
    assert errors == [] and ok == FinanceService(demo_db).totals().count
    assert FinanceService(fresh).totals().balance == FinanceService(demo_db).totals().balance

    bad = tmp_path / "bad.csv"
    bad.write_text("Date,Description,Category,Type,Amount\n2026-11-01,Ok,Food & Drinks,Expense,50\n"
                   "2026-13-01,Bad date,Food & Drinks,Expense,10\n2026-11-02,Neg,Other,Expense,abc\n",
                   encoding="utf-8")
    ok, errors = import_transactions_csv(AppContext(fresh, AppSettings()), bad)
    assert ok == 1 and len(errors) == 2


def test_analytics_metrics_and_insights(db, finance, budgets, analytics, cat):
    food, bills, salary = cat("Food & Drinks"), cat("Bills"), cat("Salary", "income")
    finance.add_transaction("Salary", "10000", "2026-10-01", salary, "income", "Bank Transfer")
    finance.add_transaction("Salary", "10000", "2026-11-01", salary, "income", "Bank Transfer")
    finance.add_transaction("Food", "1000", "2026-10-05", food, "expense", "Cash")
    finance.add_transaction("Food", "3000", "2026-11-05", food, "expense", "Cash")
    finance.add_transaction("Bills", "500", "2026-11-06", bills, "expense", "Cash")
    budgets.set_budget("2026-11", None, "4375")      # 3500 / 4375 = 80 %
    km = analytics.key_metrics()
    assert km.highest_month == ("2026-11", Decimal("3500.00"))
    assert km.lowest_month == ("2026-10", Decimal("1000.00"))
    assert km.top_category == ("Food & Drinks", Decimal("4000.00"))
    assert km.avg_monthly_expense == Decimal("2250.00")
    assert km.savings_rate == Decimal("77.5")
    texts = " ".join(i.text for i in analytics.insights("2026-11"))
    assert "highest spending category in Nov 2026 is Food & Drinks" in texts
    assert "expenses increased by 250%" in texts
    assert "used 80.0% of your Nov 2026 budget" in texts
    assert "income exceeds your expenses" in texts


def test_demo_data_is_consistent(demo_db, finance, groups, settlements):
    assert finance.totals().count > 300
    for g in groups.list_groups():
        assert sum(b.net for b in settlements.balances(g.id)) == 0
