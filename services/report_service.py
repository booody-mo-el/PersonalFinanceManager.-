"""PDF / CSV / Excel report generation.

PDF reports are laid out with ReportLab (platypus) and embed Matplotlib charts
rendered off-screen with the Agg canvas — no GUI needed, so reports can also be
produced from tests or scripts.
"""
from __future__ import annotations

import calendar
import io
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from config import APP_NAME, APP_VERSION
from database.db_manager import DatabaseManager
from services.analytics_service import AnalyticsService, month_label
from services.finance_service import FinanceService, TransactionFilter
from services.group_service import GroupService
from services.money import ZERO, ValidationError, format_money
from services.settlement_service import SettlementService

NAVY = colors.HexColor("#0B1326")
CYAN = colors.HexColor("#0891B2")
BLUE = colors.HexColor("#2563EB")
INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#64748B")
LINE = colors.HexColor("#E2E8F0")
ZEBRA = colors.HexColor("#F5F8FC")
GOOD = colors.HexColor("#047857")
BAD = colors.HexColor("#B91C1C")

INCOME_C, EXPENSE_C = "#2A78D6", "#EB6834"   # validated categorical slots 1 & 2


def _fig_to_image(fig: Figure, width_mm: float) -> Image:
    buf = io.BytesIO()
    FigureCanvasAgg(fig)
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight", facecolor="white")
    buf.seek(0)
    w, h = fig.get_size_inches()
    return Image(buf, width=width_mm * mm, height=width_mm * mm * h / w)


def _style_axes(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#CBD5E1")
    ax.tick_params(colors="#475569", labelsize=8)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.6)
    ax.set_axisbelow(True)


class ReportService:
    def __init__(self, db: DatabaseManager, currency_getter=lambda: "EGP"):
        self.db = db
        self.currency = currency_getter
        self.finance = FinanceService(db)
        self.groups = GroupService(db)
        self.settlements = SettlementService(db)
        self.analytics = AnalyticsService(db, currency_getter)
        base = getSampleStyleSheet()
        self.s_title = ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20,
                                      textColor=INK, alignment=TA_LEFT, spaceAfter=2)
        self.s_sub = ParagraphStyle("s", parent=base["Normal"], fontSize=10, textColor=MUTED, spaceAfter=10)
        self.s_h2 = ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=13,
                                   textColor=INK, spaceBefore=12, spaceAfter=6, keepWithNext=1)
        self.s_body = ParagraphStyle("b", parent=base["Normal"], fontSize=9.5, textColor=INK, leading=13)
        self.s_cell = ParagraphStyle("c", parent=base["Normal"], fontSize=8.5, textColor=INK, leading=10.5)

    def m(self, value: Decimal, signed=False) -> str:
        return format_money(value, self.currency(), signed)

    # ================================================================ PDF core
    def _build(self, path, title: str, subtitle: str, story: list) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        generated = datetime.now().strftime("%Y-%m-%d %H:%M")

        def decorate(canvas, doc):
            canvas.saveState()
            w, h = A4
            canvas.setFillColor(NAVY)
            canvas.rect(0, h - 22 * mm, w, 22 * mm, stroke=0, fill=1)
            canvas.setFillColor(CYAN)
            canvas.rect(0, h - 23.2 * mm, w, 1.2 * mm, stroke=0, fill=1)
            canvas.setFillColor(colors.white)
            canvas.setFont("Helvetica-Bold", 13)
            canvas.drawString(15 * mm, h - 13 * mm, APP_NAME)
            canvas.setFont("Helvetica", 8.5)
            canvas.setFillColor(colors.HexColor("#A5F3FC"))
            canvas.drawRightString(w - 15 * mm, h - 13 * mm, f"Generated {generated}")
            canvas.setFillColor(MUTED)
            canvas.setFont("Helvetica", 8)
            canvas.drawString(15 * mm, 10 * mm, f"{title}  |  {APP_NAME} v{APP_VERSION}")
            canvas.drawRightString(w - 15 * mm, 10 * mm, f"Page {doc.page}")
            canvas.restoreState()

        doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                                topMargin=30 * mm, bottomMargin=18 * mm, title=title, author=APP_NAME)
        head = [Paragraph(title, self.s_title), Paragraph(subtitle, self.s_sub)]
        doc.build(head + story, onFirstPage=decorate, onLaterPages=decorate)
        return path

    def _table(self, header, rows, widths, align_right=(), zebra=True, color_cols=None) -> Table:
        data = [header] + [[Paragraph(str(c), self.s_cell) if isinstance(c, str) and len(c) > 28 else c
                            for c in r] for r in rows]
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("TEXTCOLOR", (0, 1), (-1, -1), INK),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ]
        for c in align_right:
            style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
        if zebra:
            for i in range(1, len(data)):
                if i % 2 == 0:
                    style.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
        for (col, row_idx, color) in (color_cols or []):
            style.append(("TEXTCOLOR", (col, row_idx), (col, row_idx), color))
        t.setStyle(TableStyle(style))
        return t

    def _kpis(self, items: list[tuple[str, str, colors.Color]]) -> Table:
        """A row of KPI boxes: (label, value, accent color)."""
        cells = [[Paragraph(f"<font size=8 color='#64748B'>{lbl.upper()}</font><br/>"
                            f"<font size=12.5 color='{c.hexval().replace('0x', '#')}'><b>{val}</b></font>",
                            self.s_body) for lbl, val, c in items]]
        w = 180 / len(items)
        t = Table(cells, colWidths=[w * mm] * len(items))
        t.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ]))
        return t

    # ---------------------------------------------------------------- charts
    def _category_chart(self, cat_rows: list[tuple[str, str, Decimal]], title="Expenses by category"):
        rows = [r for r in cat_rows if r[2] > 0][:8]
        fig = Figure(figsize=(7.2, 2.9))
        ax = fig.add_subplot(111)
        if not rows:
            ax.text(0.5, 0.5, "No expenses in this period", ha="center", va="center", color="#64748B")
            ax.axis("off")
            return _fig_to_image(fig, 175)
        names = [r[0] for r in rows][::-1]
        vals = [float(r[2]) for r in rows][::-1]
        cols = [r[1] for r in rows][::-1]
        bars = ax.barh(names, vals, color=cols, height=0.62, edgecolor="white", linewidth=1)
        total = sum(vals)
        for b, v in zip(bars, vals):
            ax.text(b.get_width() + total * 0.01, b.get_y() + b.get_height() / 2,
                    f"{v:,.0f} ({v / total * 100:.0f}%)", va="center", fontsize=8, color="#334155")
        ax.set_title(title, fontsize=10, loc="left", color="#0F172A", fontweight="bold")
        _style_axes(ax)
        ax.grid(axis="x", color="#E2E8F0", linewidth=0.6)
        ax.grid(axis="y", visible=False)
        ax.set_xlim(0, max(vals) * 1.28)
        return _fig_to_image(fig, 175)

    def _income_expense_chart(self, labels, income, expenses, title):
        fig = Figure(figsize=(7.2, 2.8))
        ax = fig.add_subplot(111)
        x = range(len(labels))
        w = 0.38
        ax.bar([i - w / 2 for i in x], income, w, color=INCOME_C, label="Income", edgecolor="white", linewidth=1)
        ax.bar([i + w / 2 for i in x], expenses, w, color=EXPENSE_C, label="Expenses", edgecolor="white", linewidth=1)
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, fontsize=8)
        ax.set_title(title, fontsize=10, loc="left", color="#0F172A", fontweight="bold")
        ax.legend(frameon=False, fontsize=8, loc="upper right", ncol=2)
        _style_axes(ax)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
        return _fig_to_image(fig, 175)

    # ============================================================ PDF reports
    def _period_story(self, start: str, end: str, period_label: str, monthly_breakdown: bool) -> list:
        totals = self.finance.totals(start, end)
        cats = self.finance.category_totals("expense", start, end)
        inc_cats = [c for c in self.finance.category_totals("income", start, end) if c[1] > 0]
        story = [self._kpis([
            ("Total income", self.m(totals.income), GOOD),
            ("Total expenses", self.m(totals.expenses), BAD),
            ("Remaining balance", self.m(totals.balance, signed=True), GOOD if totals.balance >= 0 else BAD),
            ("Transactions", str(totals.count), BLUE),
        ]), Spacer(1, 8)]

        if monthly_breakdown:
            ms = self.analytics.monthly_summary(self.analytics.dataframe(start, end), fill_gaps=False)
            y = start[:4]
            labels, inc, exp, rows = [], [], [], []
            for m in range(1, 13):
                key = f"{y}-{m:02d}"
                i = int(ms.loc[key, "income"]) / 100 if key in ms.index else 0
                e = int(ms.loc[key, "expenses"]) / 100 if key in ms.index else 0
                labels.append(calendar.month_abbr[m])
                inc.append(i)
                exp.append(e)
                rows.append([month_label(key), self.m(Decimal(str(i))), self.m(Decimal(str(e))),
                             self.m(Decimal(str(i)) - Decimal(str(e)), signed=True)])
            story += [Paragraph("Income vs expenses by month", self.s_h2),
                      self._income_expense_chart(labels, inc, exp, f"Monthly cash flow {y}"),
                      self._table(["Month", "Income", "Expenses", "Savings"], rows, [45, 45, 45, 45], (1, 2, 3))]

        story.append(Paragraph("Income summary", self.s_h2))
        if inc_cats:
            story.append(self._table(["Income source", "Amount", "Entries", "% of income"],
                                     [[c.name, self.m(t), n, f"{t / totals.income * 100:.1f}%"] for c, t, n in inc_cats],
                                     [70, 45, 25, 40], (1, 2, 3)))
        else:
            story.append(Paragraph("No income recorded in this period.", self.s_body))

        story.append(Paragraph("Expense summary by category", self.s_h2))
        used = [(c, t, n) for c, t, n in cats if t > 0]
        story.append(self._category_chart([(c.name, c.color, t) for c, t, n in used]))
        if used:
            story.append(self._table(["Category", "Amount", "Entries", "% of expenses"],
                                     [[c.name, self.m(t), n, f"{t / totals.expenses * 100:.1f}%"] for c, t, n in used],
                                     [70, 45, 25, 40], (1, 2, 3)))

        # Budget section for single-month reports
        if not monthly_breakdown:
            from services.budget_service import BudgetService
            statuses = BudgetService(self.db).statuses(start[:7])
            if statuses:
                story.append(Paragraph("Budget performance", self.s_h2))
                rows, cc = [], []
                for i, s in enumerate(statuses, start=1):
                    rows.append([s.label, self.m(s.budget.limit), self.m(s.spent), self.m(s.remaining, signed=True),
                                 f"{s.percent}%", s.level.title()])
                    if s.level in ("critical", "exceeded"):
                        cc.append((5, i, BAD))
                story.append(self._table(["Budget", "Limit", "Spent", "Remaining", "Used", "Status"], rows,
                                         [48, 28, 28, 30, 18, 28], (1, 2, 3, 4), color_cols=cc))

        txs = self.finance.list_transactions(TransactionFilter(start_date=start, end_date=end, descending=False))
        story += [PageBreak(), Paragraph(f"Transaction details ({len(txs)})", self.s_h2)]
        if txs:
            rows, cc = [], []
            for i, t in enumerate(txs, start=1):
                rows.append([t.date, t.description, t.category_name, t.payment_method,
                             self.m(t.signed_amount, signed=True)])
                cc.append((4, i, GOOD if t.type == "income" else BAD))
            story.append(self._table(["Date", "Description", "Category", "Method", "Amount"], rows,
                                     [22, 62, 34, 30, 32], (4,), color_cols=cc))
        else:
            story.append(Paragraph("No transactions in this period.", self.s_body))
        return story

    def monthly_report(self, path, month: str) -> Path:
        start, end = f"{month}-01", f"{month}-31"
        return self._build(path, f"Monthly Financial Report - {month_label(month)}",
                           f"Period: {start} to {month}-{calendar.monthrange(*map(int, month.split('-')))[1]:02d}",
                           self._period_story(start, end, month_label(month), False))

    def annual_report(self, path, year: int) -> Path:
        start, end = f"{year}-01-01", f"{year}-12-31"
        km = self.analytics.key_metrics(start, end)
        story = self._period_story(start, end, str(year), True)
        extra = [Paragraph("Key metrics", self.s_h2), self._table(["Metric", "Value"], [
            ["Highest spending month", f"{month_label(km.highest_month[0])} ({self.m(km.highest_month[1])})"
             if km.highest_month else "-"],
            ["Lowest spending month", f"{month_label(km.lowest_month[0])} ({self.m(km.lowest_month[1])})"
             if km.lowest_month else "-"],
            ["Most expensive category", f"{km.top_category[0]} ({self.m(km.top_category[1])})"
             if km.top_category else "-"],
            ["Average monthly expenses", self.m(km.avg_monthly_expense)],
            ["Average daily expenses", self.m(km.avg_daily_expense)],
            ["Savings rate", f"{km.savings_rate}%"],
        ], [80, 100])]
        return self._build(path, f"Annual Financial Report - {year}", f"Period: {start} to {end}",
                           story[:2] + extra + story[2:])

    def category_report(self, path, start: str, end: str) -> Path:
        cats = [c for c in self.finance.category_totals("expense", start, end)]
        total = sum((t for _, t, _ in cats), ZERO)
        story = [self._kpis([("Total expenses", self.m(total), BAD),
                             ("Categories used", str(sum(1 for _, t, _ in cats if t > 0)), BLUE),
                             ("Top category", cats[0][0].name if cats and cats[0][1] > 0 else "-", CYAN)]),
                 Spacer(1, 8), self._category_chart([(c.name, c.color, t) for c, t, n in cats])]
        story.append(self._table(["Category", "Amount", "Entries", "Average", "Share"],
                                 [[c.name, self.m(t), n, self.m((t / n).quantize(Decimal('0.01')) if n else ZERO),
                                   f"{(t / total * 100) if total else 0:.1f}%"] for c, t, n in cats],
                                 [55, 40, 22, 38, 25], (1, 2, 3, 4)))
        for c, t, n in cats:
            if not n:
                continue
            txs = self.finance.list_transactions(TransactionFilter(category_id=c.id, start_date=start, end_date=end,
                                                                   type="expense", descending=False))
            story.append(KeepTogether([Paragraph(f"{c.name} - {self.m(t)}", self.s_h2),
                                       self._table(["Date", "Description", "Method", "Amount"],
                                                   [[x.date, x.description, x.payment_method, self.m(x.amount)]
                                                    for x in txs[:40]], [25, 85, 35, 35], (3,))]))
        return self._build(path, "Category Expense Report", f"Period: {start} to {end}", story)

    def group_report(self, path, group_id: int) -> Path:
        group = self.groups.get_group(group_id)
        if not group:
            raise ValidationError("Group not found.")
        balances = self.settlements.balances(group_id)
        expenses = self.groups.list_shared_expenses(group_id)
        total = self.groups.group_total(group_id)
        settled = self.settlements.list_settlements(group_id)
        story = [self._kpis([("Total group expenses", self.m(total), BLUE),
                             ("Members", str(len(balances)), CYAN),
                             ("Outstanding debts", self.m(sum((b.owes for b in balances), ZERO)), BAD),
                             ("Settled so far", self.m(sum((s.amount for s in settled), ZERO)), GOOD)]),
                 Spacer(1, 6)]
        # contribution chart
        fig = Figure(figsize=(7.2, 2.7))
        ax = fig.add_subplot(111)
        names = [b.member.name for b in balances]
        x = range(len(names))
        ax.bar([i - 0.19 for i in x], [float(b.paid) for b in balances], 0.38, color=INCOME_C, label="Paid",
               edgecolor="white")
        ax.bar([i + 0.19 for i in x], [float(b.share) for b in balances], 0.38, color=EXPENSE_C, label="Fair share",
               edgecolor="white")
        ax.set_xticks(list(x))
        ax.set_xticklabels(names, fontsize=8)
        ax.legend(frameon=False, fontsize=8, ncol=2)
        ax.set_title("Paid vs fair share per member", fontsize=10, loc="left", fontweight="bold", color="#0F172A")
        _style_axes(ax)
        story += [_fig_to_image(fig, 175), Paragraph("Member balances", self.s_h2)]
        rows, cc = [], []
        for i, b in enumerate(balances, start=1):
            rows.append([b.member.name, self.m(b.paid), self.m(b.share), self.m(b.sent - b.received, signed=True),
                         self.m(b.net, signed=True), b.status])
            cc.append((4, i, GOOD if b.net > 0 else BAD if b.net < 0 else MUTED))
        story.append(self._table(["Member", "Paid", "Fair share", "Settled", "Net balance", "Status"], rows,
                                 [36, 30, 30, 28, 32, 24], (1, 2, 3, 4), color_cols=cc))
        story.append(Paragraph("Suggested settlements (minimum transfers)", self.s_h2))
        sugg = self.settlements.suggestions(group_id)
        if sugg:
            story.append(self._table(["From", "To", "Amount"],
                                     [[t.from_name, t.to_name, self.m(t.amount)] for t in sugg], [60, 60, 60], (2,)))
        else:
            story.append(Paragraph("Everyone is settled up.", self.s_body))
        if settled:
            story.append(Paragraph("Completed settlements", self.s_h2))
            story.append(self._table(["Date", "From", "To", "Amount", "Notes"],
                                     [[s.date, s.from_name, s.to_name, self.m(s.amount), s.notes] for s in settled],
                                     [25, 35, 35, 35, 50], (3,)))
        story += [Paragraph(f"Shared expenses ({len(expenses)})", self.s_h2)]
        story.append(self._table(["Date", "Description", "Paid by", "Split", "Amount", "Participants"],
                                 [[e.date, e.description, e.paid_by_name, e.split_method.title(), self.m(e.amount),
                                   ", ".join(f"{p.member_name} {p.share:,.2f}" for p in e.participants)]
                                  for e in expenses], [20, 38, 24, 18, 28, 52], (4,)))
        return self._build(path, f"Group Expense Report - {group.name}",
                           group.description or f"{len(balances)} members", story)

    def member_report(self, path, group_id: int, member_id: int) -> Path:
        group = self.groups.get_group(group_id)
        bal = next((b for b in self.settlements.balances(group_id) if b.member.id == member_id), None)
        if not group or not bal:
            raise ValidationError("Member is not part of this group.")
        name = bal.member.name
        story = [self._kpis([("Paid", self.m(bal.paid), BLUE), ("Fair share", self.m(bal.share), CYAN),
                             ("Net balance", self.m(bal.net, signed=True), GOOD if bal.net >= 0 else BAD)]),
                 Spacer(1, 8)]
        if bal.net < 0:
            verdict = f"{name} owes {self.m(-bal.net)} in total."
        elif bal.net > 0:
            verdict = f"{name} should receive {self.m(bal.net)} in total."
        else:
            verdict = f"{name} is fully settled."
        story.append(Paragraph(f"<b>{verdict}</b>", self.s_body))
        mine = [t for t in self.settlements.suggestions(group_id) if member_id in (t.from_id, t.to_id)]
        story.append(Paragraph("Settlement instructions", self.s_h2))
        if mine:
            story.append(self._table(["Instruction", "Amount"],
                                     [[f"{t.from_name} pays {t.to_name}", self.m(t.amount)] for t in mine], [130, 50], (1,)))
        else:
            story.append(Paragraph("No transfers needed.", self.s_body))
        rows = []
        for e in self.groups.list_shared_expenses(group_id):
            share = next((p.share for p in e.participants if p.member_id == member_id), ZERO)
            paid = e.amount if e.paid_by == member_id else ZERO
            if share or paid:
                rows.append([e.date, e.description, self.m(e.amount), self.m(paid), self.m(share),
                             self.m(paid - share, signed=True)])
        story.append(Paragraph("Expense participation", self.s_h2))
        story.append(self._table(["Date", "Expense", "Total", "Paid", "Share", "Effect"], rows,
                                 [22, 50, 28, 26, 26, 28], (2, 3, 4, 5)))
        sets = [s for s in self.settlements.list_settlements(group_id) if member_id in (s.from_id, s.to_id)]
        if sets:
            story.append(Paragraph("Settlements", self.s_h2))
            story.append(self._table(["Date", "From", "To", "Amount"],
                                     [[s.date, s.from_name, s.to_name, self.m(s.amount)] for s in sets],
                                     [30, 50, 50, 50], (3,)))
        return self._build(path, f"Member Settlement Report - {name}", f"Group: {group.name}", story)

    # ========================================================= CSV / Excel
    def transactions_frame(self, start=None, end=None) -> pd.DataFrame:
        txs = self.finance.list_transactions(TransactionFilter(start_date=start, end_date=end, descending=False))
        return pd.DataFrame([{
            "ID": t.id, "Date": t.date, "Description": t.description, "Category": t.category_name,
            "Type": t.type.title(), "Payment Method": t.payment_method,
            f"Amount ({self.currency()})": float(t.amount), "Signed Amount": float(t.signed_amount), "Notes": t.notes,
        } for t in txs])

    def export_transactions_csv(self, path, start=None, end=None) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.transactions_frame(start, end).to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def export_excel(self, path, start=None, end=None) -> Path:
        """Workbook with Summary, Transactions, Categories and Monthly sheets."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        totals = self.finance.totals(start, end)
        summary = pd.DataFrame({"Metric": ["Period start", "Period end", "Total income", "Total expenses",
                                           "Balance", "Transactions", "Currency"],
                                "Value": [start or "All", end or "All", float(totals.income), float(totals.expenses),
                                          float(totals.balance), totals.count, self.currency()]})
        cats = pd.DataFrame([{"Category": c.name, "Type": c.kind.title(), "Total": float(t), "Entries": n}
                             for kind in ("expense", "income") for c, t, n in self.finance.category_totals(kind, start, end)])
        monthly = self.analytics.monthly_summary(self.analytics.dataframe(start, end))
        monthly = (monthly / 100).reset_index().rename(columns={"index": "Month", "month": "Month"})
        with pd.ExcelWriter(path, engine="openpyxl") as xw:
            summary.to_excel(xw, sheet_name="Summary", index=False)
            self.transactions_frame(start, end).to_excel(xw, sheet_name="Transactions", index=False)
            cats.to_excel(xw, sheet_name="Categories", index=False)
            monthly.to_excel(xw, sheet_name="Monthly", index=False)
            for ws in xw.book.worksheets:  # auto-fit columns
                for col in ws.columns:
                    width = max(len(str(c.value or "")) for c in col) + 2
                    ws.column_dimensions[col[0].column_letter].width = min(width, 50)
        return path

    def group_frames(self, group_id: int) -> dict[str, pd.DataFrame]:
        exps = self.groups.list_shared_expenses(group_id)
        return {
            "Expenses": pd.DataFrame([{"Date": e.date, "Description": e.description, "Category": e.category_name,
                                       "Paid By": e.paid_by_name, "Amount": float(e.amount),
                                       "Split": e.split_method, "Notes": e.notes} for e in exps]),
            "Shares": pd.DataFrame([{"Date": e.date, "Expense": e.description, "Member": p.member_name,
                                     "Share": float(p.share),
                                     "Percentage": float(p.percentage) if p.percentage is not None else None}
                                    for e in exps for p in e.participants]),
            "Balances": pd.DataFrame([{"Member": b.member.name, "Paid": float(b.paid), "Fair Share": float(b.share),
                                       "Settlements Sent": float(b.sent), "Settlements Received": float(b.received),
                                       "Net": float(b.net), "Status": b.status}
                                      for b in self.settlements.balances(group_id)]),
            "Settlements": pd.DataFrame([{"Date": s.date, "From": s.from_name, "To": s.to_name,
                                          "Amount": float(s.amount), "Notes": s.notes}
                                         for s in self.settlements.list_settlements(group_id)]),
        }

    def export_group_csv(self, path, group_id: int) -> Path:
        path = Path(path)
        frames = self.group_frames(group_id)
        frames["Expenses"].to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def export_group_excel(self, path, group_id: int) -> Path:
        path = Path(path)
        with pd.ExcelWriter(path, engine="openpyxl") as xw:
            for name, frame in self.group_frames(group_id).items():
                frame.to_excel(xw, sheet_name=name, index=False)
        return path
