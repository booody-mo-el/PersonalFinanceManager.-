"""Realistic demonstration data (12 months of activity + 3 friend groups).

Generation is deterministic (fixed random seed) and relative to *today*, so the
dashboard always shows a populated current month.
"""
from __future__ import annotations

import calendar
import random
from datetime import date, timedelta

from database.db_manager import DatabaseManager
from services.budget_service import BudgetService
from services.finance_service import FinanceService
from services.group_service import GroupService
from services.settlement_service import SettlementService


def _months_back(today: date, n: int) -> list[tuple[int, int]]:
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


# (description, category, min, max, payment methods, times per month)
EXPENSE_PATTERNS = [
    ("Groceries - Carrefour", "Food & Drinks", 650, 1400, ["Credit/Debit Card"], 3),
    ("Coffee & snacks", "Food & Drinks", 60, 180, ["Cash"], 5),
    ("Dinner out", "Food & Drinks", 350, 950, ["Credit/Debit Card", "Cash"], 2),
    ("Uber rides", "Transportation", 90, 260, ["Credit/Debit Card"], 5),
    ("Metro card top-up", "Transportation", 100, 200, ["Cash"], 1),
    ("Fuel", "Transportation", 500, 900, ["Cash"], 1),
    ("Clothes", "Shopping", 600, 2200, ["Credit/Debit Card"], 1),
    ("Amazon order", "Shopping", 250, 1300, ["Credit/Debit Card"], 1),
    ("Cinema tickets", "Entertainment", 180, 420, ["Cash"], 1),
    ("Netflix subscription", "Entertainment", 170, 170, ["Credit/Debit Card"], 1),
    ("Online course", "Education", 400, 1200, ["Credit/Debit Card"], 0.4),
    ("Books & stationery", "Education", 150, 600, ["Cash"], 0.6),
    ("Pharmacy", "Healthcare", 120, 550, ["Cash"], 1),
    ("Electricity bill", "Bills", 450, 1100, ["Bank Transfer"], 1),
    ("Internet - WE", "Bills", 550, 550, ["Bank Transfer"], 1),
    ("Mobile recharge", "Bills", 200, 300, ["Cash"], 1),
    ("Gym membership", "Personal", 700, 700, ["Credit/Debit Card"], 1),
    ("Haircut", "Personal", 150, 250, ["Cash"], 1),
    ("Gift for a friend", "Other", 300, 900, ["Cash"], 0.3),
]


def seed_demo_data(db: DatabaseManager, today: date | None = None, months: int = 12) -> None:
    """Populate an empty database with demonstration records."""
    today = today or date.today()
    rnd = random.Random(2026)
    fin, bud, grp, stl = FinanceService(db), BudgetService(db), GroupService(db), SettlementService(db)
    cat = {(c.name, c.kind): c.id for c in fin.list_categories()}

    with db.transaction():
        for idx, (y, m) in enumerate(_months_back(today, months)):
            last_day = calendar.monthrange(y, m)[1]
            is_current = (y, m) == (today.year, today.month)
            max_day = today.day if is_current else last_day

            def day(d):
                return date(y, m, min(d, max_day)).isoformat()

            # ---- income
            fin.add_transaction("Monthly salary", 18000 + 1500 * (idx >= 6), day(1), cat[("Salary", "income")],
                                "income", "Bank Transfer", "Net salary after tax")
            if rnd.random() < 0.55:
                fin.add_transaction(rnd.choice(["Logo design project", "Website freelance", "Data entry gig",
                                                "Mobile app UI"]),
                                    rnd.randrange(1500, 6500, 250), day(rnd.randint(8, 26)),
                                    cat[("Freelance", "income")], "income", "Bank Transfer")
            if m in (1, 4, 7, 10):
                fin.add_transaction("Savings certificate return", 1350, day(15), cat[("Investments", "income")],
                                    "income", "Bank Transfer")
            if m in (4, 12) and rnd.random() < 0.8:
                fin.add_transaction("Eid / holiday gift", rnd.choice([1000, 1500, 2000]), day(10),
                                    cat[("Gifts", "income")], "income", "Cash")

            # ---- expenses (seasonality: summer + December are pricier)
            season = 1.25 if m in (7, 8, 12) else 1.0
            for desc, cname, lo, hi, methods, freq in EXPENSE_PATTERNS:
                count = int(freq) + (1 if rnd.random() < freq - int(freq) else 0)
                for _ in range(count):
                    amount = lo if lo == hi else round(rnd.uniform(lo, hi) * season, -1)
                    fixed_day = {"Electricity bill": 6, "Internet - WE": 3, "Netflix subscription": 12,
                                 "Gym membership": 2}.get(desc)
                    d = fixed_day or rnd.randint(1, last_day)
                    if d > max_day:
                        continue
                    fin.add_transaction(desc, amount, date(y, m, d).isoformat(), cat[(cname, "expense")],
                                        "expense", rnd.choice(methods))
            if m == 8:
                fin.add_transaction("Summer vacation - hotel", 7800, day(14), cat[("Travel", "expense")],
                                    "expense", "Credit/Debit Card", "North coast, 3 nights")
            if m == 3:
                fin.add_transaction("Dentist visit", 1800, day(19), cat[("Healthcare", "expense")], "expense", "Cash")

        # ---- budgets for the current and previous month
        for (y, m) in _months_back(today, 2):
            month = f"{y}-{m:02d}"
            bud.set_budget(month, None, 14000)
            for cname, limit in [("Food & Drinks", 4200), ("Transportation", 1900), ("Shopping", 2000),
                                 ("Entertainment", 700), ("Bills", 2200), ("Personal", 1000)]:
                bud.set_budget(month, cat[(cname, "expense")], limit)

        # ---- friends
        me = grp.self_member().id
        friends = {n: grp.add_member(n, p, e) for n, p, e in [
            ("Ahmed", "+20 100 123 4567", "ahmed@example.com"),
            ("Mohamed", "+20 111 222 3344", "mohamed@example.com"),
            ("Ali", "+20 122 555 0101", "ali@example.com"),
            ("Omar", "+20 155 707 8080", "omar@example.com"),
            ("Sara", "+20 101 909 1212", "sara@example.com"),
            ("Nour", "+20 128 333 4545", "nour@example.com"),
            ("Youssef", "+20 106 444 5656", ""),
            ("Karim", "+20 114 666 7878", ""),
        ]}
        F = friends
        food, travel, ent, transp, bills = (cat[("Food & Drinks", "expense")], cat[("Travel", "expense")],
                                            cat[("Entertainment", "expense")], cat[("Transportation", "expense")],
                                            cat[("Bills", "expense")])

        def ago(days):
            return (today - timedelta(days=days)).isoformat()

        # Group 1 — the textbook example from the specification
        g1 = grp.create_group("Karting Day", "Weekend karting outing - classic 4-friend split example",
                              [F["Ahmed"], F["Mohamed"], F["Ali"], F["Omar"]])
        four = [F["Ahmed"], F["Mohamed"], F["Ali"], F["Omar"]]
        grp.add_shared_expense(g1, "Karting track booking", 600, ago(9), F["Ahmed"], four, ent)
        grp.add_shared_expense(g1, "Lunch after the race", 400, ago(9), F["Mohamed"], four, food)
        grp.add_shared_expense(g1, "Fuel & parking", 200, ago(9), F["Ali"], four, transp)

        # Group 2 — a trip with all three split methods + one completed settlement
        trip = [me, F["Ahmed"], F["Sara"], F["Nour"], F["Mohamed"]]
        g2 = grp.create_group("Dahab Trip", "5-day diving trip to Dahab", trip)
        grp.add_shared_expense(g2, "Bus tickets Cairo-Dahab", 3750, ago(40), me, trip, transp)
        grp.add_shared_expense(g2, "Camp accommodation (4 nights)", 9000, ago(39), F["Sara"], trip, travel,
                               "percentage", {me: 20, F["Ahmed"]: 20, F["Sara"]: 25, F["Nour"]: 15, F["Mohamed"]: 20},
                               notes="Sara & Nour had the bigger room")
        grp.add_shared_expense(g2, "Diving session", 4200, ago(38), F["Ahmed"], [me, F["Ahmed"], F["Mohamed"]], ent,
                               "custom", {me: 1400, F["Ahmed"]: 1400, F["Mohamed"]: 1400})
        grp.add_shared_expense(g2, "Seafood dinner", 2650, ago(37), F["Nour"], trip, food)
        grp.add_shared_expense(g2, "Snorkeling gear rental", 900, ago(36), me, [me, F["Sara"], F["Nour"]], ent,
                               "custom", {me: 300, F["Sara"]: 350, F["Nour"]: 250})
        grp.add_shared_expense(g2, "Groceries for the camp", 1180, ago(36), F["Mohamed"], trip, food)
        sugg = stl.suggestions(g2)
        if sugg:
            t = sugg[-1]
            stl.record_settlement(g2, t.from_id, t.to_id, t.amount, ago(30), "Paid via InstaPay")

        # Group 3 — flatmates sharing bills by percentage
        flat = [me, F["Youssef"], F["Karim"]]
        g3 = grp.create_group("Apartment Flatmates", "Shared flat bills in Nasr City", flat)
        grp.add_shared_expense(g3, "Monthly rent", 12000, ago(26), me, flat, bills, "percentage",
                               {me: 40, F["Youssef"]: 30, F["Karim"]: 30}, notes="Master bedroom pays 40%")
        grp.add_shared_expense(g3, "Electricity & water", 1460, ago(20), F["Youssef"], flat, bills)
        grp.add_shared_expense(g3, "Internet router upgrade", 1350, ago(15), F["Karim"], flat, bills)
        grp.add_shared_expense(g3, "Cleaning supplies", 385, ago(5), me, flat, cat[("Shopping", "expense")])
