"""Monthly budgets: overall + per-category limits, utilisation and smart alerts."""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

import customtkinter as ctk

from models.budget import LEVEL_LABELS
from services.analytics_service import month_label
from services.money import ZERO
from ui import theme as T
from ui.widgets import (Badge, Card, ChartCard, EmptyState, FormDialog, PageHeader, ProgressRow, button, confirm,
                        empty_chart, icon_label, label, money_axis)

OVERALL = "Overall monthly budget"


def shift_month(month: str, delta: int) -> str:
    y, m = map(int, month.split("-"))
    m += delta
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y}-{m:02d}"


class BudgetsPage(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.month = date.today().strftime("%Y-%m")
        self.grid_columnconfigure(0, weight=1)

        header = PageHeader(self, "Monthly Budgets", "Plan your spending and get alerted before you overspend.")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 12))
        header.add_action("Copy previous month", self.copy_previous, "secondary", "refresh")
        header.add_action("Category Budget", lambda: self.open_dialog(category=True), "blue", "add")
        header.add_action("Overall Budget", lambda: self.open_dialog(category=False), "primary", "budgets")

        nav = Card(self)
        nav.grid(row=1, column=0, sticky="ew", padx=28)
        mk = dict(kind="secondary", height=34)
        button(nav, "", lambda: self.go(-1), icon="prev", **mk).pack(side="left", padx=(14, 6), pady=10)
        self.month_lbl = label(nav, "", 17, "bold", anchor="center", width=180)
        self.month_lbl.pack(side="left")
        button(nav, "", lambda: self.go(1), icon="next", **mk).pack(side="left", padx=6)
        button(nav, "Current month", self.go_today, "ghost").pack(side="left", padx=6)
        legend = ctk.CTkFrame(nav, fg_color="transparent")
        legend.pack(side="right", padx=14)
        for lvl, text in (("normal", "< 75%"), ("warning", ">= 75%"), ("critical", ">= 90%"), ("exceeded", "> 100%")):
            Badge(legend, f"{LEVEL_LABELS[lvl]} {text}", lvl).pack(side="left", padx=3)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=2, column=0, sticky="ew", padx=22, pady=(12, 0))
        top.grid_columnconfigure(0, weight=3, uniform="t")
        top.grid_columnconfigure(1, weight=2, uniform="t")
        self.overall = Card(top)
        self.overall.grid(row=0, column=0, sticky="nsew", padx=6)
        self.overall.grid_columnconfigure(0, weight=1)
        self.counts = Card(top)
        self.counts.grid(row=0, column=1, sticky="nsew", padx=6)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=3, column=0, sticky="ew", padx=22, pady=(12, 24))
        body.grid_columnconfigure(0, weight=1, uniform="b")
        body.grid_columnconfigure(1, weight=1, uniform="b")
        self.list_card = Card(body)
        self.list_card.grid(row=0, column=0, sticky="nsew", padx=6)
        self.list_card.grid_columnconfigure(0, weight=1)
        self.chart = ChartCard(body, "Planned vs Actual", "Category budgets", 380)
        self.chart.grid(row=0, column=1, sticky="nsew", padx=6)

    # ------------------------------------------------------------ navigation
    def go(self, delta):
        self.month = shift_month(self.month, delta)
        self.refresh()

    def go_today(self):
        self.month = date.today().strftime("%Y-%m")
        self.refresh()

    # ------------------------------------------------------------ render
    def refresh(self):
        ctx, month = self.ctx, self.month
        self.month_lbl.configure(text=month_label(month))
        statuses = ctx.budgets.statuses(month)
        overall = next((s for s in statuses if s.budget.category_id is None), None)
        cats = [s for s in statuses if s.budget.category_id is not None]
        self._render_overall(overall, month)
        self._render_counts(statuses)
        self._render_list(cats, month)
        self._render_chart(cats)

    def _render_overall(self, s, month):
        for w in self.overall.winfo_children():
            w.destroy()
        if not s:
            EmptyState(self.overall, "budgets", "No overall budget for this month",
                       "Set a monthly spending limit to track your total expenses.").grid(row=0, column=0, pady=8)
            button(self.overall, "Set overall budget", lambda: self.open_dialog(category=False)).grid(
                row=1, column=0, pady=(0, 18))
            return
        head = ctk.CTkFrame(self.overall, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 4))
        head.grid_columnconfigure(0, weight=1)
        label(head, "OVERALL MONTHLY BUDGET", 11, "bold", "muted").grid(row=0, column=0, sticky="w")
        Badge(head, LEVEL_LABELS[s.level], s.level).grid(row=0, column=1)
        button(head, "", lambda: self.open_dialog(budget=s.budget), "ghost", "edit", height=28).grid(row=0, column=2)
        fg, _ = T.LEVEL_COLORS[s.level]
        amounts = ctk.CTkFrame(self.overall, fg_color="transparent")
        amounts.grid(row=1, column=0, sticky="ew", padx=20)
        label(amounts, self.ctx.money(s.spent), 28, "bold").pack(side="left")
        label(amounts, f"  of {self.ctx.money(s.budget.limit)}", 15, color="muted").pack(side="left", pady=(8, 0))
        label(amounts, f"{s.percent}%", 22, "bold", fg).pack(side="right")
        bar = ctk.CTkProgressBar(self.overall, height=14, corner_radius=7, progress_color=T.color(fg),
                                 fg_color=T.color("card_alt"))
        bar.grid(row=2, column=0, sticky="ew", padx=20, pady=(10, 8))
        bar.set(min(1.0, float(s.spent / s.budget.limit)))

        y, m = map(int, month.split("-"))
        days_in = calendar.monthrange(y, m)[1]
        today = date.today()
        if (today.year, today.month) == (y, m):
            left_days = days_in - today.day + 1
            daily = (s.remaining / left_days).quantize(Decimal("0.01")) if s.remaining > 0 else ZERO
            projected = (s.spent / today.day * days_in).quantize(Decimal("0.01"))
            facts = [("Remaining", self.ctx.money(s.remaining, signed=s.remaining < 0)),
                     ("Days left", str(left_days)),
                     ("Safe daily spend", self.ctx.money(daily)),
                     ("Projected month-end", self.ctx.money(projected))]
        else:
            facts = [("Remaining", self.ctx.money(s.remaining, signed=s.remaining < 0)),
                     ("Daily average", self.ctx.money((s.spent / days_in).quantize(Decimal("0.01")))),
                     ("Budget days", str(days_in))]
        grid = ctk.CTkFrame(self.overall, fg_color="transparent")
        grid.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 16))
        for i, (k, v) in enumerate(facts):
            grid.grid_columnconfigure(i, weight=1, uniform="f")
            box = ctk.CTkFrame(grid, fg_color=T.color("card_alt"), corner_radius=10)
            box.grid(row=0, column=i, sticky="ew", padx=6)
            label(box, k.upper(), 10, "bold", "muted").pack(anchor="w", padx=12, pady=(8, 0))
            label(box, v, 14, "bold", "bad" if k == "Remaining" and s.remaining < 0 else "text").pack(
                anchor="w", padx=12, pady=(0, 8))

    def _render_counts(self, statuses):
        for w in self.counts.winfo_children():
            w.destroy()
        label(self.counts, "Notifications", 15, "bold").pack(anchor="w", padx=20, pady=(18, 8))
        counts = {lvl: 0 for lvl in LEVEL_LABELS}
        for s in statuses:
            counts[s.level] += 1
        desc = {"normal": "Spending within budget", "warning": "Reached 75% of the budget",
                "critical": "Reached 90% of the budget", "exceeded": "Spending above the budget"}
        for lvl, n in counts.items():
            fg, bg = T.LEVEL_COLORS[lvl]
            row = ctk.CTkFrame(self.counts, fg_color=T.color(bg), corner_radius=10)
            row.pack(fill="x", padx=16, pady=3)
            label(row, str(n), 18, "bold", fg, width=34, anchor="center").pack(side="left", padx=(10, 6), pady=6)
            label(row, LEVEL_LABELS[lvl], 13, "bold", fg).pack(side="left")
            label(row, f"  {desc[lvl]}", 12, color="muted").pack(side="left")
        ctk.CTkFrame(self.counts, fg_color="transparent", height=10).pack()

    def _render_list(self, cats, month):
        for w in self.list_card.winfo_children():
            w.destroy()
        label(self.list_card, "Category Budgets", 15, "bold").grid(row=0, column=0, sticky="w", padx=20, pady=(16, 6))
        if not cats:
            EmptyState(self.list_card, "categories", "No category budgets",
                       "Set limits for categories like Food or Transportation.").grid(row=1, column=0, pady=10)
        for i, s in enumerate(cats):
            wrap = ctk.CTkFrame(self.list_card, fg_color="transparent")
            wrap.grid(row=i + 1, column=0, sticky="ew", padx=12, pady=6)
            wrap.grid_columnconfigure(0, weight=1)
            row = ProgressRow(wrap, s.label, s.budget.category_color)
            row.grid(row=0, column=0, sticky="ew", padx=(8, 4))
            rem = (f"{self.ctx.money(s.remaining)} left" if s.remaining >= 0
                   else f"{self.ctx.money(-s.remaining)} over")
            row.set(float(s.spent / s.budget.limit), f"{self.ctx.money(s.spent)} of {self.ctx.money(s.budget.limit)}"
                    f"  |  {rem}", f"{s.percent}%", s.level, LEVEL_LABELS[s.level])
            btns = ctk.CTkFrame(wrap, fg_color="transparent")
            btns.grid(row=0, column=1, sticky="n")
            button(btns, "", lambda b=s.budget: self.open_dialog(budget=b), "ghost", "edit", height=28).pack(side="left")
            button(btns, "", lambda b=s.budget: self.delete(b), "ghost", "delete", height=28).pack(side="left")
        # spending in categories without a budget
        budgeted = {s.budget.category_id for s in cats}
        start, end = f"{month}-01", f"{month}-31"
        loose = [(c, t) for c, t, _ in self.ctx.finance.category_totals("expense", start, end)
                 if t > 0 and c.id not in budgeted]
        if loose:
            note = ", ".join(f"{c.name} ({self.ctx.money(t)})" for c, t in loose[:4])
            box = ctk.CTkFrame(self.list_card, fg_color=T.color("card_alt"), corner_radius=10)
            box.grid(row=len(cats) + 2, column=0, sticky="ew", padx=16, pady=(8, 16))
            icon_label(box, "info", 14, "accent").pack(side="left", padx=(12, 6), pady=10)
            label(box, f"Unbudgeted spending: {note}", 12, color="muted", wraplength=480,
                  justify="left").pack(side="left", pady=10, padx=(0, 12))
        else:
            ctk.CTkFrame(self.list_card, fg_color="transparent", height=8).grid(row=len(cats) + 2, column=0)

    def _render_chart(self, cats):
        cur = self.ctx.settings.currency

        def draw(fig):
            if not cats:
                return empty_chart(fig, "Add category budgets to compare planned and actual spending")
            ax = fig.add_subplot(111)
            names = [s.label for s in cats][::-1]
            plan = [float(s.budget.limit) for s in cats][::-1]
            act = [float(s.spent) for s in cats][::-1]
            y = range(len(names))
            h = 0.36
            b1 = ax.barh([i + h / 2 + 0.01 for i in y], plan, h, color=T.resolve("faint"), label="Planned")
            colors = [T.resolve(T.LEVEL_COLORS[s.level][0]) for s in cats][::-1]
            b2 = ax.barh([i - h / 2 - 0.01 for i in y], act, h, color=colors, label="Actual")
            ax.set_yticks(list(y))
            ax.set_yticklabels(names)
            ax.xaxis.grid(True, color=T.resolve("grid"))
            ax.yaxis.grid(False)
            money_axis(ax, "x")
            ax.legend(loc="lower right", fontsize=8.5, frameon=False)
            self.chart.add_hover(b1, [f"{n}\nPlanned: {cur} {v:,.2f}" for n, v in zip(names, plan)])
            self.chart.add_hover(b2, [f"{n}\nActual: {cur} {v:,.2f} ({a / p * 100:.0f}%)"
                                      for n, v, a, p in zip(names, act, act, plan)])
        self.chart.draw(draw)

    # ------------------------------------------------------------ actions
    def open_dialog(self, category=True, budget=None):
        BudgetDialog(self, self.app, self.month, category=category, budget=budget)

    def delete(self, budget):
        if confirm(self, "Delete budget?", f"Remove the {budget.category_name} budget for {month_label(self.month)}?"):
            self.ctx.budgets.delete_budget(budget.id)
            self.app.data_changed()
            self.app.toast("Budget deleted")

    def copy_previous(self):
        prev = shift_month(self.month, -1)
        n = self.ctx.budgets.copy_budgets(prev, self.month)
        if n:
            self.app.data_changed()
            self.app.toast(f"Copied {n} budget(s) from {month_label(prev)}")
        else:
            self.app.toast(f"Nothing to copy from {month_label(prev)}", "info")


class BudgetDialog(FormDialog):
    def __init__(self, parent, app, month, category=True, budget=None):
        self.app, self.ctx, self.month = app, app.ctx, month
        title = "Edit Budget" if budget else ("New Category Budget" if category else "Overall Monthly Budget")
        super().__init__(parent, title, self._save, height=420, subtitle=f"Budget month: {month_label(month)}")
        self.cats = {c.name: c.id for c in self.ctx.finance.list_categories("expense")}
        if budget:
            name = OVERALL if budget.category_id is None else budget.category_name
            self._label(f"Budget: {name}")
            self.fields["category"] = lambda: name
        elif category:
            self.add_option("category", "Category", list(self.cats))
        else:
            self.fields["category"] = lambda: OVERALL
        e = self.add_entry("limit", f"Monthly limit ({self.ctx.settings.currency})",
                           f"{budget.limit:.2f}" if budget else "", "e.g. 3000")
        self.after(200, e.focus_set)

    def _save(self, v):
        cat_id = None if v["category"] == OVERALL else self.cats.get(v["category"])
        self.ctx.budgets.set_budget(self.month, cat_id, v["limit"])
        self.app.data_changed()
        self.app.toast("Budget saved")
