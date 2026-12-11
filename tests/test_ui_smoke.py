"""End-to-end smoke test of the real GUI (window kept hidden).

Builds the application on a demo database, visits every page in both themes,
opens every dialog and exercises add/edit/settle flows through the UI layer.
"""
from datetime import date

import pytest

tk = pytest.importorskip("tkinter")


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    """One hidden application instance shared by all UI tests (Tk dislikes many roots per process)."""
    from config import AppSettings
    from database.db_manager import DatabaseManager
    from services.sample_data import seed_demo_data
    from ui.app import App
    from ui.context import AppContext

    db = DatabaseManager(tmp_path_factory.mktemp("ui") / "ui.db")
    seed_demo_data(db, today=date.today())
    settings = AppSettings()
    settings.save = lambda *a, **k: None  # never touch the user's real settings file
    try:
        a = App(AppContext(db, settings))
    except tk.TclError:
        pytest.skip("No display available")
    a.withdraw()
    a.update()
    yield a
    a.destroy()


PAGES = ["dashboard", "transactions", "income", "expenses", "categories", "budgets", "groups", "members",
         "analytics", "reports", "settings"]


def test_every_page_renders_in_both_themes(app):
    errors = []
    app.toast = lambda msg, kind="success": errors.append(msg) if kind == "error" else None
    for theme in ("dark", "light"):
        app.set_theme(theme)
        for page in PAGES:
            app.show_page(page)
            app.update()
    assert errors == []
    assert set(PAGES) <= set(app.pages) | {app.current}


def test_transaction_dialog_validates_and_saves(app):
    from ui.transactions import TransactionDialog
    before = app.ctx.finance.totals().count
    d = TransactionDialog(app, app, type_="expense")
    d.update()
    d._submit()                                   # empty form -> inline error, nothing saved
    assert "required" in d.error.cget("text").lower()
    assert app.ctx.finance.totals().count == before
    d.fields["description"] = lambda: "UI test purchase"
    d.fields["amount"] = lambda: "123.45"
    d._submit()
    assert app.ctx.finance.totals().count == before + 1


def test_group_flow_through_ui(app):
    from ui.groups import SettlementDialog, SharedExpenseDialog
    app.show_page("groups")
    page = app.pages["groups"]
    gid = next(g.id for g in app.ctx.groups.list_groups() if g.name == "Karting Day")
    page.select_group(gid)
    d = SharedExpenseDialog(page, app, gid)
    d.update()
    d.fields["description"] = lambda: "Ice cream"
    d.amount_entry.insert(0, "100")
    d.method_var.set("Percentage")
    d._on_method()
    values = ["40", "30", "20", "5"]
    for (var, e, _u, _s), v in zip(d.rows.values(), values):
        e.insert(0, v)
    d._update_preview()
    assert "left to assign" in d.summary_lbl.cget("text")
    d._submit()                                    # 95 % -> rejected
    assert d.winfo_exists() and d.error.cget("text")
    list(d.rows.values())[3][1].delete(0, "end")
    list(d.rows.values())[3][1].insert(0, "10")
    d._update_preview()
    assert "valid" in d.summary_lbl.cget("text")
    d._submit()
    assert any(e.description == "Ice cream" for e in app.ctx.groups.list_shared_expenses(gid))

    plan = app.ctx.settlements.suggestions(gid)
    page.tabs.set("Balances & Settle Up")
    app.update()
    s = SettlementDialog(page, app, gid)
    s.fields["from"] = lambda: plan[0].from_name
    s.fields["to"] = lambda: plan[0].to_name
    s.fields["amount"] = lambda: str(plan[0].amount + 1)   # more than owed -> rejected
    s._submit()
    assert "exceeds" in s.error.cget("text")
    s.fields["amount"] = lambda: str(plan[0].amount)
    s._submit()
    assert len(app.ctx.settlements.suggestions(gid)) == len(plan) - 1


def test_other_dialogs_open(app):
    from ui.budgets import BudgetDialog
    from ui.categories import CategoryDialog
    from ui.groups import GroupDialog
    from ui.members import MemberDialog
    month = date.today().strftime("%Y-%m")
    for dlg in (BudgetDialog(app, app, month, category=True), CategoryDialog(app, app),
                GroupDialog(app, app), MemberDialog(app, app)):
        dlg.update()
        dlg.destroy()


def test_calendar_popup(app):
    from ui.widgets import CalendarPopup, DateEntry
    entry = DateEntry(app, "%d/%m/%Y", date(2026, 1, 31))
    picked = []
    pop = CalendarPopup(entry, date(2026, 1, 31), picked.append)
    pop._shift(1)                                    # Jan -> Feb
    assert (pop.year, pop.month) == (2026, 2)
    pop._shift(-2)                                   # -> Dec 2025
    assert (pop.year, pop.month) == (2025, 12)
    pop._pick(date(2025, 12, 24))
    assert picked == [date(2025, 12, 24)]
    entry.set_date(picked[0])
    assert entry.get() == "24/12/2025" and entry.get_iso() == "2025-12-24"
