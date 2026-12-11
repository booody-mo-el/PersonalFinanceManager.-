"""Financial analytics: KPIs, smart insights and analytical charts (pandas + matplotlib)."""
from __future__ import annotations

from datetime import date

import customtkinter as ctk
import pandas as pd

from services.analytics_service import NEGATIVE, POSITIVE, WARNING, month_label

from ui import theme as T
from ui.budgets import shift_month
from ui.widgets import Card, ChartCard, PageHeader, StatCard, empty_chart, icon_label, label, money_axis, segmented

PERIODS = ["All time", "This year", "Last 12 months", "Last 6 months"]


def period_start(name: str) -> str | None:
    today = date.today()
    cur = today.strftime("%Y-%m")
    if name == "This year":
        return f"{today.year}-01-01"
    if name == "Last 12 months":
        return shift_month(cur, -11) + "-01"
    if name == "Last 6 months":
        return shift_month(cur, -5) + "-01"
    return None


class AnalyticsPage(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.grid_columnconfigure(0, weight=1)
        header = PageHeader(self, "Financial Analytics", "Understand your financial behaviour with data-driven insights.")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 12))
        self.period = ctk.StringVar(value="All time")
        segmented(header.actions, PERIODS, lambda _v: self.refresh(), self.period).pack()

        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.grid(row=1, column=0, sticky="ew", padx=22)
        for i in range(4):
            grid.grid_columnconfigure(i, weight=1, uniform="k")
        specs = [("income", "Total income", "income", "income"), ("expense", "Total expenses", "expense", "expense"),
                 ("savings", "Net savings", "wallet", "good"), ("rate", "Savings rate", "pie", "accent"),
                 ("high", "Highest spending month", "trend_up", "bad"),
                 ("low", "Lowest spending month", "trend_down", "good"),
                 ("cat", "Most expensive category", "categories", "expense"),
                 ("daily", "Average daily expenses", "calendar", "blue")]
        self.k = {}
        for i, (key, title, ic, col) in enumerate(specs):
            c = StatCard(grid, title, ic, col)
            c.grid(row=i // 4, column=i % 4, sticky="nsew", padx=6, pady=6)
            self.k[key] = c

        row1 = ctk.CTkFrame(self, fg_color="transparent")
        row1.grid(row=2, column=0, sticky="ew", padx=22, pady=(6, 0))
        row1.grid_columnconfigure(0, weight=2, uniform="r1")
        row1.grid_columnconfigure(1, weight=3, uniform="r1")
        self.insights = Card(row1)
        self.insights.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.insights.grid_columnconfigure(0, weight=1)
        self._wrap, self._insight_labels = 380, []
        self.insights.bind("<Configure>", self._on_insights_resize, add="+")
        self.ch_flow = ChartCard(row1, "Income vs Expenses", "Monthly comparison", 330)
        self.ch_flow.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)

        row2 = ctk.CTkFrame(self, fg_color="transparent")
        row2.grid(row=3, column=0, sticky="ew", padx=22)
        row2.grid_columnconfigure(0, weight=1, uniform="r2")
        row2.grid_columnconfigure(1, weight=1, uniform="r2")
        self.ch_savings = ChartCard(row2, "Monthly Savings", "Income minus expenses", 280)
        self.ch_savings.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.ch_compare = ChartCard(row2, "Spending Comparison", "This month vs last month, by category", 280)
        self.ch_compare.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)

        row3 = ctk.CTkFrame(self, fg_color="transparent")
        row3.grid(row=4, column=0, sticky="ew", padx=22, pady=(0, 24))
        row3.grid_columnconfigure(0, weight=3, uniform="r3")
        row3.grid_columnconfigure(1, weight=2, uniform="r3")
        self.ch_stack = ChartCard(row3, "Category Trends", "Top categories over the last 6 months", 300)
        self.ch_stack.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.ch_week = ChartCard(row3, "Spending by Weekday", "All recorded expenses", 300)
        self.ch_week.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)

    def refresh(self):
        ctx = self.ctx
        start = period_start(self.period.get())
        km = ctx.analytics.key_metrics(start, None)
        m = ctx.money
        self.k["income"].set(m(km.total_income), f"Avg {m(km.total_income / km.months if km.months else 0)} / month"
                             if km.months else "")
        self.k["expense"].set(m(km.total_expenses), f"Avg {m(km.avg_monthly_expense)} / month")
        self.k["savings"].set(m(km.net, signed=True), f"Avg {m(km.avg_monthly_savings, signed=True)} / month",
                              "good" if km.net >= 0 else "bad")
        self.k["rate"].set(f"{km.savings_rate}%", "of income kept", "good" if km.savings_rate >= 20 else "warn")
        self.k["high"].set(month_label(km.highest_month[0]) if km.highest_month else "-",
                           m(km.highest_month[1]) if km.highest_month else "")
        self.k["low"].set(month_label(km.lowest_month[0]) if km.lowest_month else "-",
                          m(km.lowest_month[1]) if km.lowest_month else "")
        self.k["cat"].set(km.top_category[0] if km.top_category else "-",
                          m(km.top_category[1]) if km.top_category else "")
        self.k["daily"].set(m(km.avg_daily_expense), f"{km.months} month(s) analysed")
        self._render_insights()

        df = ctx.analytics.dataframe(start, None)
        monthly = ctx.analytics.monthly_summary(df)
        cur = ctx.settings.currency
        months = list(monthly.index)
        inc = [v / 100 for v in monthly["income"]] if len(monthly) else []
        exp = [v / 100 for v in monthly["expenses"]] if len(monthly) else []
        sav = [v / 100 for v in monthly["savings"]] if len(monthly) else []
        xl = [month_label(k).split()[0] + ("\n" + k[:4] if k.endswith("-01") or i == 0 else "")
              for i, k in enumerate(months)]

        def flow(fig):
            if not months:
                return empty_chart(fig)
            ax = fig.add_subplot(111)
            x = range(len(months))
            w = 0.38
            b1 = ax.bar([i - w / 2 - 0.01 for i in x], inc, w, color=T.resolve("income"), label="Income")
            b2 = ax.bar([i + w / 2 + 0.01 for i in x], exp, w, color=T.resolve("expense"), label="Expenses")
            ax.set_xticks(list(x))
            ax.set_xticklabels(xl, fontsize=7.5)
            money_axis(ax)
            ax.legend(fontsize=8.5, frameon=False, ncol=2, loc="upper left", bbox_to_anchor=(0, 1.12))
            self.ch_flow.add_hover(b1, [f"{month_label(k)}\nIncome {cur} {v:,.2f}" for k, v in zip(months, inc)])
            self.ch_flow.add_hover(b2, [f"{month_label(k)}\nExpenses {cur} {v:,.2f}" for k, v in zip(months, exp)])
        self.ch_flow.draw(flow)

        def savings(fig):
            if not months:
                return empty_chart(fig)
            ax = fig.add_subplot(111)
            cols = [T.resolve("good") if v >= 0 else T.resolve("bad") for v in sav]
            bars = ax.bar(range(len(months)), sav, 0.6, color=cols)
            ax.axhline(0, color=T.resolve("border"), linewidth=1)
            ax.set_xticks(range(len(months)))
            ax.set_xticklabels(xl, fontsize=7.5)
            money_axis(ax)
            self.ch_savings.add_hover(bars, [f"{month_label(k)}\n{'Saved' if v >= 0 else 'Overspent'} "
                                             f"{cur} {abs(v):,.2f}" for k, v in zip(months, sav)])
        self.ch_savings.draw(savings)

        # this month vs last month by category
        ref = ctx.analytics.reference_month()
        prev = shift_month(ref, -1)
        full = ctx.analytics.dataframe()
        e = full[full["type"] == "expense"]
        a = e[e["month"] == ref].groupby("category")["cents"].sum()
        b = e[e["month"] == prev].groupby("category")["cents"].sum()
        comp = pd.concat([a.rename("now"), b.rename("prev")], axis=1).fillna(0)
        comp = comp.assign(tot=comp["now"] + comp["prev"]).sort_values("tot", ascending=False).head(7)
        self.ch_compare.subtitle.configure(text=f"{month_label(ref)} vs {month_label(prev)}, by category")

        def compare(fig):
            if comp.empty:
                return empty_chart(fig)
            ax = fig.add_subplot(111)
            names = list(comp.index)[::-1]
            now = [v / 100 for v in comp["now"]][::-1]
            before = [v / 100 for v in comp["prev"]][::-1]
            y = range(len(names))
            h = 0.38
            b1 = ax.barh([i + h / 2 + 0.01 for i in y], before, h, color=T.resolve("faint"),
                         label=month_label(prev).split()[0])
            b2 = ax.barh([i - h / 2 - 0.01 for i in y], now, h, color=T.resolve("accent"),
                         label=month_label(ref).split()[0])
            ax.set_yticks(list(y))
            ax.set_yticklabels(names, fontsize=8)
            ax.xaxis.grid(True, color=T.resolve("grid"))
            ax.yaxis.grid(False)
            money_axis(ax, "x")
            ax.legend(fontsize=8.5, frameon=False, loc="lower right")
            self.ch_compare.add_hover(b1, [f"{n} - {month_label(prev)}\n{cur} {v:,.2f}" for n, v in zip(names, before)])
            self.ch_compare.add_hover(b2, [f"{n} - {month_label(ref)}\n{cur} {v:,.2f}"
                                           + (f"\n{(v - p) / p * 100:+.0f}% vs last month" if p else "")
                                           for n, v, p in zip(names, now, before)])
        self.ch_compare.draw(compare)

        table = ctx.analytics.category_by_month(6)

        def stack(fig):
            if table.empty:
                return empty_chart(fig)
            ax = fig.add_subplot(111)
            totals = table.sum().sort_values(ascending=False)
            top = list(totals.index[:5])
            data = table[top].copy()
            rest = table.drop(columns=top).sum(axis=1)
            colors = {c.name: c.color for c in ctx.finance.list_categories("expense")}
            bottoms = [0.0] * len(table)
            x = range(len(table))
            for name in top + (["Other"] if rest.sum() else []):
                vals = [v / 100 for v in (data[name] if name != "Other" else rest)]
                bars = ax.bar(x, vals, 0.6, bottom=bottoms, label=name,
                              color=colors.get(name, T.resolve("faint")) if name != "Other" else T.resolve("faint"),
                              edgecolor=T.resolve("card"), linewidth=1.5)
                self.ch_stack.add_hover(bars, [f"{name} - {month_label(k)}\n{cur} {v:,.2f}"
                                               for k, v in zip(table.index, vals)])
                bottoms = [b + v for b, v in zip(bottoms, vals)]
            ax.set_xticks(list(x))
            ax.set_xticklabels([month_label(k) for k in table.index], fontsize=8)
            money_axis(ax)
            ax.legend(fontsize=8, frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(0, 1.2))
        self.ch_stack.draw(stack)

        week = ctx.analytics.weekday_spending()

        def weekday(fig):
            if not any(v for _, v in week):
                return empty_chart(fig)
            ax = fig.add_subplot(111)
            vals = [float(v) for _, v in week]
            peak = max(vals)
            bars = ax.bar([d for d, _ in week], vals, 0.6,
                          color=[T.resolve("accent") if v == peak else T.resolve("blue") for v in vals])
            money_axis(ax)
            self.ch_week.add_hover(bars, [f"{d}\n{cur} {v:,.2f}" for (d, _), v in zip(week, vals)])
        self.ch_week.draw(weekday)

    def _render_insights(self):
        for w in self.insights.winfo_children():
            w.destroy()
        self._insight_labels = []
        head = ctk.CTkFrame(self.insights, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 6))
        icon_label(head, "insight", 18, "accent").pack(side="left")
        label(head, "  Smart Insights", 15, "bold").pack(side="left")
        ref = self.ctx.analytics.reference_month()
        label(head, month_label(ref), 12, color="muted").pack(side="right")
        styles = {POSITIVE: ("good", "good_soft", "check"), WARNING: ("warn", "warn_soft", "warning"),
                  NEGATIVE: ("bad", "bad_soft", "warning")}
        for i, ins in enumerate(self.ctx.analytics.insights()):
            fg, bg, ic = styles.get(ins.kind, ("accent", "accent_soft", "info"))
            row = ctk.CTkFrame(self.insights, fg_color=T.color("card_alt"), corner_radius=12)
            row.grid(row=i + 1, column=0, sticky="ew", padx=14, pady=4)
            row.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(row, text=T.icon(ic), font=T.icon_font(14), width=32, height=32, corner_radius=9,
                         fg_color=T.color(bg), text_color=T.color(fg)).grid(row=0, column=0, rowspan=2, padx=10,
                                                                            pady=10, sticky="n")
            label(row, ins.title, 13, "bold").grid(row=0, column=1, sticky="w", pady=(9, 0), padx=(0, 10))
            txt = label(row, ins.text, 12, color="muted", wraplength=self._wrap, justify="left")
            txt.grid(row=1, column=1, sticky="w", pady=(0, 9), padx=(0, 10))
            self._insight_labels.append(txt)
        ctk.CTkFrame(self.insights, fg_color="transparent", height=10).grid(row=99, column=0)

    def _on_insights_resize(self, event):
        wrap = max(200, int(event.width / ctk.ScalingTracker.get_widget_scaling(self)) - 110)
        if wrap != self._wrap:
            self._wrap = wrap
            for lbl in self._insight_labels:
                try:
                    lbl.configure(wraplength=wrap)
                except Exception:
                    pass
