"""Dashboard: KPI cards, budget alerts, charts, budget progress and recent activity."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from services.analytics_service import month_label
from services.money import ZERO
from ui import theme as T
from ui.widgets import (Card, ChartCard, DataTable, EmptyState, PageHeader, ProgressRow, StatCard, button,
                        empty_chart, icon_label, label, money_axis)

FONT_DIR = Path("C:/Windows/Fonts")


def _pil_font(name, size):
    for candidate in (name, "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(str(FONT_DIR / candidate), size)
        except OSError:
            continue
    return ImageFont.load_default()


class HeroCard(ctk.CTkLabel):
    """Gradient 'Total Balance' card rendered with Pillow (Tk has no gradients)."""

    STOPS = ["#0891B2", "#2563EB", "#4338CA"]

    def __init__(self, master):
        super().__init__(master, text="", fg_color="transparent")
        self.data = ("TOTAL BALANCE", "-", "")
        self._size = None
        self.bind("<Configure>", self._on_resize)

    def set(self, value, sub):
        self.data = ("TOTAL BALANCE", value, sub)
        self._render(force=True)

    def _on_resize(self, event):
        size = (event.width, event.height)
        if size != self._size and event.width > 20:
            self._size = size
            self.after_idle(self._render)

    def _render(self, force=False):
        if not self._size:
            return
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        w, h = self._size
        h = max(h, int(128 * scale))
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        row = Image.new("RGBA", (w, 1))
        px = row.load()
        stops = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in self.STOPS]
        for x in range(w):  # one gradient row, then stretched vertically
            t = x / max(w - 1, 1) * (len(stops) - 1)
            i = min(int(t), len(stops) - 2)
            f = t - i
            px[x, 0] = (*(int(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * f) for k in range(3)), 255)
        grad = row.resize((w, h))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=int(16 * scale), fill=255)
        img.paste(grad, (0, 0), mask)
        d = ImageDraw.Draw(img)
        # decorative circles
        d.ellipse((w - h * 0.9, -h * 0.5, w + h * 0.5, h * 0.9), outline=(255, 255, 255, 40), width=int(2 * scale))
        d.ellipse((w - h * 0.55, h * 0.35, w + h * 0.35, h * 1.25), outline=(255, 255, 255, 30), width=int(2 * scale))
        title, value, sub = self.data
        pad = int(18 * scale)
        d.text((pad, int(16 * scale)), title, font=_pil_font("seguisb.ttf", int(11 * scale)), fill=(224, 247, 255))
        size = int(24 * scale)
        f_big = _pil_font("segoeuib.ttf", size)
        while d.textlength(value, font=f_big) > w - 2 * pad and size > 12:
            size -= 1
            f_big = _pil_font("segoeuib.ttf", size)
        d.text((pad, int(38 * scale)), value, font=f_big, fill=(255, 255, 255))
        d.text((pad, h - int(34 * scale)), sub, font=_pil_font("segoeui.ttf", int(12 * scale)), fill=(214, 236, 255))
        logical = (w / scale, h / scale)
        self._img = ctk.CTkImage(light_image=img, dark_image=img, size=logical)
        self.configure(image=self._img)


class DashboardPage(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.grid_columnconfigure(0, weight=1)
        self._layout_mode = None

        self.header = PageHeader(self, "Dashboard", "")
        self.header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 16))
        self.header.add_action("Group Expense", app.quick_add_group_expense, "secondary", "groups")
        self.header.add_action("Add Income", lambda: app.quick_add("income"), "blue", "income")
        self.header.add_action("Add Expense", lambda: app.quick_add("expense"), "primary", "expense")

        # ---- KPI cards
        self.cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.cards_frame.grid(row=1, column=0, sticky="ew", padx=22)
        self.hero = HeroCard(self.cards_frame)
        self.c_income = StatCard(self.cards_frame, "Total Income", "income", "income")
        self.c_expense = StatCard(self.cards_frame, "Total Expenses", "expense", "expense")
        self.c_budget = StatCard(self.cards_frame, "Remaining Budget", "budgets", "accent")
        self.c_count = StatCard(self.cards_frame, "Transactions", "transactions", "blue")
        self.c_group = StatCard(self.cards_frame, "Group Balance", "groups", "good")
        self.cards = [self.hero, self.c_income, self.c_expense, self.c_budget, self.c_count, self.c_group]

        # ---- alerts
        self.alerts = Card(self)
        self.alerts.grid(row=2, column=0, sticky="ew", padx=28, pady=(14, 0))
        self.alerts.grid_columnconfigure(0, weight=1)

        # ---- charts
        self.row1 = ctk.CTkFrame(self, fg_color="transparent")
        self.row1.grid(row=3, column=0, sticky="ew", padx=22, pady=(8, 0))
        self.chart_cash = ChartCard(self.row1, "Income vs Expenses", "Last 6 months", 290)
        self.chart_donut = ChartCard(self.row1, "Expense Distribution", "", 290)

        self.row2 = ctk.CTkFrame(self, fg_color="transparent")
        self.row2.grid(row=4, column=0, sticky="ew", padx=22)
        self.chart_trend = ChartCard(self.row2, "Monthly Spending Trend", "Last 12 months", 270)
        self.budget_card = Card(self.row2)
        self.budget_card.grid_columnconfigure(0, weight=1)

        # ---- recent transactions
        recent = Card(self)
        recent.grid(row=5, column=0, sticky="ew", padx=28, pady=(14, 28))
        recent.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(recent, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 6))
        head.grid_columnconfigure(0, weight=1)
        label(head, "Recent Transactions", 15, "bold").grid(row=0, column=0, sticky="w")
        button(head, "View all", lambda: app.show_page("transactions"), "ghost").grid(row=0, column=1)
        self.recent = DataTable(recent, [("date", "Date", 110, "w"), ("desc", "Description", 260, "w"),
                                         ("cat", "Category", 150, "w"), ("method", "Payment", 130, "w"),
                                         ("amount", "Amount", 150, "e")], height=8,
                                on_double_click=self._edit_tx)
        self.recent.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 14))

        self.bind("<Configure>", self._on_resize, add="+")
        self._apply_layout(1400)

    # ------------------------------------------------------------ layout
    def _on_resize(self, event):
        width = event.width / ctk.ScalingTracker.get_widget_scaling(self)
        mode = "wide" if width >= 1380 else "medium" if width >= 1000 else "narrow"
        if mode != self._layout_mode:
            self._apply_layout(width)

    def _apply_layout(self, width):
        mode = "wide" if width >= 1380 else "medium" if width >= 1000 else "narrow"
        self._layout_mode = mode
        cols = {"wide": 6, "medium": 3, "narrow": 2}[mode]
        for c in range(6):
            self.cards_frame.grid_columnconfigure(c, weight=1 if c < cols else 0, uniform="cards" if c < cols else "")
        for i, card in enumerate(self.cards):
            card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=6, pady=6)
        for row, (a, b) in ((self.row1, (self.chart_cash, self.chart_donut)),
                            (self.row2, (self.chart_trend, self.budget_card))):
            for c in range(2):
                row.grid_columnconfigure(c, weight=0, uniform="")
            if mode == "narrow":
                row.grid_columnconfigure(0, weight=1)
                a.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
                b.grid(row=1, column=0, sticky="nsew", padx=6, pady=6)
            else:
                row.grid_columnconfigure(0, weight=3, uniform="r")
                row.grid_columnconfigure(1, weight=2, uniform="r")
                a.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
                b.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)

    # ------------------------------------------------------------ data
    def refresh(self):
        ctx = self.ctx
        today = date.today()
        hour = datetime.now().hour
        greet = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        self.header.title.configure(text=f"{greet}, {ctx.settings.user_name}")
        self.header.subtitle.configure(text=f"Here is your financial overview for {today.strftime('%A, %d %B %Y')}")
        month = today.strftime("%Y-%m")
        all_t = ctx.finance.totals()
        mon_t = ctx.finance.month_totals(month)

        self.hero.set(ctx.money(all_t.balance),
                      f"This month: {ctx.money(mon_t.balance, signed=True)}")
        self.c_income.set(ctx.money(all_t.income), f"This month: {ctx.money(mon_t.income)}")
        self.c_expense.set(ctx.money(all_t.expenses), f"This month: {ctx.money(mon_t.expenses)}")
        overall = ctx.budgets.overall_status(month)
        if overall:
            color = {"normal": "good", "warning": "warn", "critical": "critical", "exceeded": "bad"}[overall.level]
            self.c_budget.set(ctx.money(overall.remaining), f"{overall.percent}% of {ctx.money(overall.budget.limit)} used",
                              color)
        else:
            self.c_budget.set("Not set", "Set a monthly budget", "muted")
        self.c_count.set(f"{all_t.count:,}", f"{mon_t.count} this month")
        net = ctx.settlements.self_net_balance()
        if net > 0:
            self.c_group.set(ctx.money(net), "Friends owe you", "good")
        elif net < 0:
            self.c_group.set(ctx.money(-net), "You owe friends", "bad")
        else:
            self.c_group.set(ctx.money(ZERO), "All settled up", "muted")

        self._render_alerts(month)
        self._render_cashflow()
        self._render_donut(month)
        self._render_trend()
        self._render_budgets(month)
        self.recent.set_rows(
            (t.id, (ctx.fmt_date(t.date), t.description, t.category_name, t.payment_method,
                    ctx.money(t.signed_amount, signed=True)), (t.type,))
            for t in ctx.finance.recent_transactions(8))

    def _render_alerts(self, month):
        for w in self.alerts.winfo_children():
            w.destroy()
        alerts = self.ctx.budgets.alerts(month)
        statuses = self.ctx.budgets.statuses(month)
        head = ctk.CTkFrame(self.alerts, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 6 if alerts else 12))
        if not statuses:
            icon_label(head, "info", 16, "accent").pack(side="left")
            label(head, "  No budgets for this month yet - set one to get smart spending alerts.", 13).pack(side="left")
            button(head, "Set budget", lambda: self.app.show_page("budgets"), "secondary", height=30).pack(side="right")
            return
        if not alerts:
            icon_label(head, "check", 16, "good").pack(side="left")
            label(head, f"  All {len(statuses)} budgets are on track for {month_label(month)}.", 13, "bold").pack(side="left")
            return
        icon_label(head, "warning", 16, "warn").pack(side="left")
        label(head, f"  Budget notifications - {month_label(month)}", 13, "bold").pack(side="left")
        button(head, "Manage", lambda: self.app.show_page("budgets"), "ghost", height=28).pack(side="right")
        wrap = ctk.CTkFrame(self.alerts, fg_color="transparent")
        wrap.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 12))
        for i, s in enumerate(alerts[:6]):
            fg, bg = T.LEVEL_COLORS[s.level]
            if s.level == "exceeded":
                msg = f"{s.label}: exceeded by {self.ctx.money(-s.remaining)} ({s.percent}%)"
            else:
                msg = f"{s.label}: {s.percent}% used - {self.ctx.money(s.remaining)} left"
            pill = ctk.CTkFrame(wrap, fg_color=T.color(bg), corner_radius=10)
            pill.grid(row=i // 3, column=i % 3, sticky="ew", padx=4, pady=4)
            wrap.grid_columnconfigure(i % 3, weight=1, uniform="alert")
            label(pill, s.level.upper(), 10, "bold", fg).pack(side="left", padx=(12, 8), pady=8)
            label(pill, msg, 12, color="text").pack(side="left", padx=(0, 12), pady=8)

    def _render_cashflow(self):
        data = self.ctx.finance.monthly_totals()
        today = date.today()
        months = []
        y, m = today.year, today.month
        for _ in range(6):
            months.append(f"{y}-{m:02d}")
            m -= 1
            if m == 0:
                y, m = y - 1, 12
        months.reverse()
        lookup = {k: (i, e) for k, i, e in data}
        inc = [float(lookup.get(k, (ZERO, ZERO))[0]) for k in months]
        exp = [float(lookup.get(k, (ZERO, ZERO))[1]) for k in months]
        labels = [month_label(k).split()[0] for k in months]
        cur = self.ctx.settings.currency

        def draw(fig):
            if not any(inc) and not any(exp):
                return empty_chart(fig, "No transactions in the last 6 months")
            ax = fig.add_subplot(111)
            x = range(len(months))
            w = 0.36
            b1 = ax.bar([i - w / 2 - 0.01 for i in x], inc, w, color=T.resolve("income"), label="Income")
            b2 = ax.bar([i + w / 2 + 0.01 for i in x], exp, w, color=T.resolve("expense"), label="Expenses")
            ax.set_xticks(list(x))
            ax.set_xticklabels(labels)
            money_axis(ax)
            ax.legend(loc="upper left", ncol=2, fontsize=8.5, frameon=False, bbox_to_anchor=(0, 1.13))
            self.chart_cash.add_hover(b1, [f"{month_label(k)}\nIncome: {cur} {v:,.2f}" for k, v in zip(months, inc)])
            self.chart_cash.add_hover(b2, [f"{month_label(k)}\nExpenses: {cur} {v:,.2f}" for k, v in zip(months, exp)])
        self.chart_cash.draw(draw)

    def _render_donut(self, month):
        start, end = f"{month}-01", f"{month}-31"
        rows = [(c, t) for c, t, _ in self.ctx.finance.category_totals("expense", start, end) if t > 0]
        scope = month_label(month)
        if not rows:
            rows = [(c, t) for c, t, _ in self.ctx.finance.category_totals("expense") if t > 0]
            scope = "All time"
        self.chart_donut.subtitle.configure(text=scope)
        top = rows[:6]
        other = sum((t for _, t in rows[6:]), Decimal("0"))
        names = [c.name for c, _ in top] + (["Other categories"] if other else [])
        vals = [float(t) for _, t in top] + ([float(other)] if other else [])
        cols = [c.color for c, _ in top] + ([T.resolve("faint")] if other else [])
        total = sum(vals)
        cur = self.ctx.settings.currency

        def draw(fig):
            if not vals:
                return empty_chart(fig, "No expenses recorded yet")
            ax = fig.add_axes([0.0, 0.05, 0.5, 0.9])
            wedges, _ = ax.pie(vals, colors=cols, startangle=90, counterclock=False,
                               wedgeprops=dict(width=0.34, edgecolor=T.resolve("card"), linewidth=2))
            ax.text(0, 0.08, f"{total:,.0f}", ha="center", va="center", fontsize=13, fontweight="bold",
                    color=T.resolve("text"))
            ax.text(0, -0.16, cur, ha="center", va="center", fontsize=8.5, color=T.resolve("muted"))
            ax.set_aspect("equal")
            ax.axis("off")
            lg = fig.add_axes([0.52, 0.05, 0.48, 0.9])
            lg.axis("off")
            n = len(names)
            for i, (nm, v, c) in enumerate(zip(names, vals, cols)):
                yy = 0.5 + (n / 2 - i - 0.5) * 0.14
                lg.add_patch(__import__("matplotlib.patches", fromlist=["FancyBboxPatch"]).FancyBboxPatch(
                    (0.0, yy - 0.025), 0.05, 0.05, boxstyle="round,pad=0,rounding_size=0.012", color=c,
                    transform=lg.transAxes))
                lg.text(0.09, yy, nm, va="center", fontsize=8.5, color=T.resolve("text"), transform=lg.transAxes)
                lg.text(1.0, yy, f"{v / total * 100:.0f}%", va="center", ha="right", fontsize=8.5,
                        color=T.resolve("muted"), transform=lg.transAxes, fontweight="bold")
            self.chart_donut.add_hover(wedges, [f"{nm}\n{cur} {v:,.2f} ({v / total * 100:.1f}%)"
                                                for nm, v in zip(names, vals)])
        self.chart_donut.draw(draw)

    def _render_trend(self):
        data = self.ctx.finance.monthly_totals(12)
        months = [k for k, _, _ in data]
        exp = [float(e) for _, _, e in data]
        cur = self.ctx.settings.currency

        def draw(fig):
            if not exp:
                return empty_chart(fig, "Spending trend appears after your first expense")
            ax = fig.add_subplot(111)
            x = list(range(len(months)))
            c = T.resolve("accent")
            ax.fill_between(x, exp, color=c, alpha=0.12, linewidth=0)
            line, = ax.plot(x, exp, color=c, linewidth=2, marker="o", markersize=5,
                            markerfacecolor=T.resolve("card"), markeredgewidth=2, pickradius=8)
            avg = sum(exp) / len(exp)
            ax.axhline(avg, color=T.resolve("muted"), linewidth=1, linestyle=(0, (4, 4)))
            ax.text(x[-1], avg, f" avg {avg:,.0f}", va="bottom", ha="right", fontsize=8, color=T.resolve("muted"))
            ax.set_xticks(x)
            ax.set_xticklabels([month_label(k).split()[0] for k in months], fontsize=8)
            ax.set_ylim(bottom=0)
            money_axis(ax)
            self.chart_trend.add_hover([line], [[f"{month_label(k)}\nSpent: {cur} {v:,.2f}"
                                                 for k, v in zip(months, exp)]])
        self.chart_trend.draw(draw)

    def _render_budgets(self, month):
        for w in self.budget_card.winfo_children():
            w.destroy()
        head = ctk.CTkFrame(self.budget_card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        head.grid_columnconfigure(0, weight=1)
        label(head, "Budget Progress", 15, "bold").grid(row=0, column=0, sticky="w")
        label(head, month_label(month), 12, color="muted").grid(row=1, column=0, sticky="w")
        button(head, "Manage", lambda: self.app.show_page("budgets"), "ghost", height=28).grid(row=0, column=1,
                                                                                               rowspan=2)
        statuses = self.ctx.budgets.statuses(month)
        if not statuses:
            EmptyState(self.budget_card, "budgets", "No budgets yet",
                       "Create monthly budgets to track your spending limits.").grid(row=1, column=0, pady=10)
            return
        body = ctk.CTkScrollableFrame(self.budget_card, fg_color="transparent", height=250)
        body.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 12))
        body.grid_columnconfigure(0, weight=1)
        for i, s in enumerate(statuses):
            row = ProgressRow(body, s.label, s.budget.category_color)
            row.grid(row=i, column=0, sticky="ew", padx=8, pady=7)
            frac = float(s.spent / s.budget.limit) if s.budget.limit else 0
            row.set(frac, f"{self.ctx.money(s.spent)} of {self.ctx.money(s.budget.limit)}", f"{s.percent}%",
                    s.level, s.level.title())

    def _edit_tx(self, tx_id):
        from ui.transactions import TransactionDialog
        TransactionDialog(self, self.app, tx_id=tx_id)
