"""Financial analytics and data-driven "smart insights" (built on pandas).

Amounts are aggregated as integer cents inside pandas and converted back to
``Decimal`` at the boundary, so analytics never drift from the ledger.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import pandas as pd

from database.db_manager import DatabaseManager
from services.budget_service import BudgetService
from services.money import ZERO, from_cents, format_money
from services.settlement_service import SettlementService

POSITIVE, WARNING, NEGATIVE, INFO = "positive", "warning", "negative", "info"


@dataclass
class Insight:
    kind: str      # positive | warning | negative | info
    title: str
    text: str


@dataclass
class KeyMetrics:
    total_income: Decimal = ZERO
    total_expenses: Decimal = ZERO
    highest_month: tuple[str, Decimal] | None = None
    lowest_month: tuple[str, Decimal] | None = None
    top_category: tuple[str, Decimal] | None = None
    avg_daily_expense: Decimal = ZERO
    avg_monthly_expense: Decimal = ZERO
    avg_monthly_savings: Decimal = ZERO
    savings_rate: Decimal = ZERO   # percent of income kept
    months: int = 0
    extra: dict = field(default_factory=dict)

    @property
    def net(self) -> Decimal:
        return self.total_income - self.total_expenses


def month_label(month: str) -> str:
    """'2026-03' -> 'Mar 2026'."""
    y, m = month.split("-")
    return f"{calendar.month_abbr[int(m)]} {y}"


def _dec(cents) -> Decimal:
    return from_cents(int(cents))


class AnalyticsService:
    def __init__(self, db: DatabaseManager, currency_getter=lambda: "EGP"):
        self.db = db
        self.currency = currency_getter
        self.budgets = BudgetService(db)
        self.settlements = SettlementService(db)

    # ------------------------------------------------------------- frames
    def dataframe(self, start: str | None = None, end: str | None = None) -> pd.DataFrame:
        sql = ("SELECT t.id, t.date, t.type, t.amount_cents AS cents, t.description, t.payment_method,"
               " c.name AS category, c.color FROM transactions t JOIN categories c ON c.id=t.category_id WHERE 1=1")
        params = []
        if start:
            sql += " AND t.date >= ?"
            params.append(start)
        if end:
            sql += " AND t.date <= ?"
            params.append(end)
        rows = self.db.query(sql, params)
        df = pd.DataFrame([dict(r) for r in rows],
                          columns=["id", "date", "type", "cents", "description", "payment_method", "category", "color"])
        df["date"] = pd.to_datetime(df["date"])
        df["cents"] = df["cents"].astype("int64")
        df["month"] = df["date"].dt.strftime("%Y-%m")
        return df

    def monthly_summary(self, df: pd.DataFrame | None = None, fill_gaps: bool = True) -> pd.DataFrame:
        """Index = YYYY-MM; columns income, expenses, savings (cents)."""
        df = self.dataframe() if df is None else df
        if df.empty:
            return pd.DataFrame(columns=["income", "expenses", "savings"])
        pivot = df.pivot_table(index="month", columns="type", values="cents", aggfunc="sum", fill_value=0)
        pivot = pivot.reindex(columns=["income", "expense"], fill_value=0).rename(columns={"expense": "expenses"})
        if fill_gaps:
            months = pd.period_range(pivot.index.min(), pivot.index.max(), freq="M").strftime("%Y-%m")
            pivot = pivot.reindex(months, fill_value=0)
        pivot["savings"] = pivot["income"] - pivot["expenses"]
        return pivot.astype("int64")

    # ------------------------------------------------------------ metrics
    def key_metrics(self, start: str | None = None, end: str | None = None) -> KeyMetrics:
        df = self.dataframe(start, end)
        km = KeyMetrics()
        if df.empty:
            return km
        exp = df[df["type"] == "expense"]
        km.total_income = _dec(df.loc[df["type"] == "income", "cents"].sum())
        km.total_expenses = _dec(exp["cents"].sum())
        monthly = self.monthly_summary(df)
        km.months = len(monthly)
        if km.months:
            hi = monthly["expenses"].idxmax()
            lo = monthly["expenses"].idxmin()
            km.highest_month = (hi, _dec(monthly.loc[hi, "expenses"]))
            km.lowest_month = (lo, _dec(monthly.loc[lo, "expenses"]))
            km.avg_monthly_expense = _dec(round(monthly["expenses"].mean()))
            km.avg_monthly_savings = _dec(round(monthly["savings"].mean()))
        if not exp.empty:
            cat = exp.groupby("category")["cents"].sum().sort_values(ascending=False)
            km.top_category = (cat.index[0], _dec(cat.iloc[0]))
            days = (df["date"].max() - df["date"].min()).days + 1
            km.avg_daily_expense = _dec(round(exp["cents"].sum() / max(days, 1)))
        if km.total_income > 0:
            km.savings_rate = ((km.total_income - km.total_expenses) / km.total_income * 100).quantize(Decimal("0.1"))
        return km

    def weekday_spending(self) -> list[tuple[str, Decimal]]:
        df = self.dataframe()
        exp = df[df["type"] == "expense"]
        names = list(calendar.day_abbr)
        if exp.empty:
            return [(n, ZERO) for n in names]
        by_day = exp.groupby(exp["date"].dt.day_of_week)["cents"].sum().reindex(range(7), fill_value=0)
        return [(names[i], _dec(by_day.iloc[i])) for i in range(7)]

    def category_by_month(self, months: int = 6) -> pd.DataFrame:
        """Expense cents: rows = month, columns = category (last ``months`` months)."""
        df = self.dataframe()
        exp = df[df["type"] == "expense"]
        if exp.empty:
            return pd.DataFrame()
        table = exp.pivot_table(index="month", columns="category", values="cents", aggfunc="sum", fill_value=0)
        return table.tail(months)

    # ------------------------------------------------------------ insights
    def reference_month(self) -> str:
        """Current month, or the latest month that has data."""
        today = date.today().strftime("%Y-%m")
        has_today = self.db.scalar("SELECT 1 FROM transactions WHERE substr(date,1,7)=? LIMIT 1", (today,))
        if has_today:
            return today
        latest = self.db.scalar("SELECT MAX(substr(date,1,7)) FROM transactions")
        return latest or today

    def insights(self, month: str | None = None) -> list[Insight]:
        """Observations computed strictly from stored records."""
        cur = self.currency()
        money = lambda v: format_money(v, cur)  # noqa: E731
        month = month or self.reference_month()
        label = month_label(month)
        df = self.dataframe()
        out: list[Insight] = []
        if df.empty:
            return [Insight(INFO, "No data yet", "Add your first income or expense to unlock personalised insights.")]

        this = df[df["month"] == month]
        prev_month = (pd.Period(month, freq="M") - 1).strftime("%Y-%m")
        prev = df[df["month"] == prev_month]
        this_exp = this[this["type"] == "expense"]
        prev_exp_total = int(prev.loc[prev["type"] == "expense", "cents"].sum())
        this_exp_total = int(this_exp["cents"].sum())
        this_inc_total = int(this.loc[this["type"] == "income", "cents"].sum())

        # 1. Highest spending category this month
        if not this_exp.empty:
            cats = this_exp.groupby("category")["cents"].sum().sort_values(ascending=False)
            share = cats.iloc[0] / this_exp_total * 100
            out.append(Insight(INFO, "Top spending category",
                               f"Your highest spending category in {label} is {cats.index[0]} with "
                               f"{money(_dec(cats.iloc[0]))} ({share:.0f}% of your expenses)."))

        # 2. Month-over-month change
        if prev_exp_total > 0:
            change = (this_exp_total - prev_exp_total) / prev_exp_total * 100
            if change > 5:
                out.append(Insight(WARNING, "Spending increased",
                                   f"Your expenses increased by {change:.0f}% compared to {month_label(prev_month)} "
                                   f"({money(_dec(prev_exp_total))} -> {money(_dec(this_exp_total))})."))
            elif change < -5:
                out.append(Insight(POSITIVE, "Spending decreased",
                                   f"Great job! Your expenses decreased by {abs(change):.0f}% compared to "
                                   f"{month_label(prev_month)}."))
            else:
                out.append(Insight(INFO, "Stable spending",
                                   f"Your spending is stable compared to {month_label(prev_month)} "
                                   f"({change:+.0f}%)."))

        # 3. Overall budget usage + projection
        overall = self.budgets.overall_status(month)
        if overall:
            pct = overall.percent
            kind = {"normal": POSITIVE, "warning": WARNING, "critical": NEGATIVE, "exceeded": NEGATIVE}[overall.level]
            text = f"You have used {pct}% of your {label} budget ({money(overall.spent)} of {money(overall.budget.limit)})."
            y, m = map(int, month.split("-"))
            today = date.today()
            if (today.year, today.month) == (y, m) and overall.level != "exceeded":
                days_in = calendar.monthrange(y, m)[1]
                projected = overall.spent / today.day * days_in
                if projected > overall.budget.limit:
                    text += f" At this pace you will spend about {money(projected.quantize(Decimal('0.01')))} by month end."
                    kind = WARNING if kind == POSITIVE else kind
            out.append(Insight(kind, "Monthly budget", text))
        exceeded = [s for s in self.budgets.statuses(month) if s.budget.category_id and s.level == "exceeded"]
        for s in exceeded[:2]:
            out.append(Insight(NEGATIVE, "Budget exceeded",
                               f"{s.label} is over budget by {money(-s.remaining)} ({s.percent}% used)."))

        # 4. Income vs expenses this month
        if this_inc_total or this_exp_total:
            if this_inc_total > this_exp_total:
                rate = (this_inc_total - this_exp_total) / this_inc_total * 100 if this_inc_total else 0
                out.append(Insight(POSITIVE, "Healthy cash flow",
                                   f"Your income exceeds your expenses in {label}: you saved "
                                   f"{money(_dec(this_inc_total - this_exp_total))} ({rate:.0f}% savings rate)."))
            elif this_exp_total > this_inc_total:
                out.append(Insight(NEGATIVE, "Spending above income",
                                   f"In {label} your expenses exceed your income by "
                                   f"{money(_dec(this_exp_total - this_inc_total))}."))

        # 5. Category spike vs the previous 3-month average
        hist_months = [(pd.Period(month, freq="M") - i).strftime("%Y-%m") for i in (1, 2, 3)]
        hist = df[(df["type"] == "expense") & (df["month"].isin(hist_months))]
        if not this_exp.empty and not hist.empty:
            avg = hist.groupby("category")["cents"].sum() / 3
            now = this_exp.groupby("category")["cents"].sum()
            spikes = [(c, now[c], avg[c]) for c in now.index if c in avg and avg[c] > 0 and now[c] > avg[c] * 1.5
                      and now[c] - avg[c] > 20000]
            if spikes:
                c, n, a = max(spikes, key=lambda s: s[1] - s[2])
                out.append(Insight(WARNING, "Unusual category spending",
                                   f"{c} spending ({money(_dec(n))}) is {n / a:.1f}x your 3-month average "
                                   f"of {money(_dec(round(a)))}."))

        # 6. Largest single expense this month
        if not this_exp.empty:
            big = this_exp.loc[this_exp["cents"].idxmax()]
            out.append(Insight(INFO, "Largest expense",
                               f"Your largest single expense in {label} was '{big['description']}' "
                               f"({money(_dec(big['cents']))}, {big['category']})."))

        # 7. Group balance
        net = self.settlements.self_net_balance()
        if net > 0:
            out.append(Insight(POSITIVE, "Friends owe you", f"Across your groups, friends owe you {money(net)}."))
        elif net < 0:
            out.append(Insight(WARNING, "You owe friends", f"Across your groups, you owe {money(-net)}. "
                                                           f"Check Group Expenses for settlement suggestions."))
        return out
