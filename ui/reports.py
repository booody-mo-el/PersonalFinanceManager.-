"""Reports & Export: PDF reports, CSV / Excel exports and CSV import."""
from __future__ import annotations

import os
from datetime import date
from tkinter import filedialog

import customtkinter as ctk

from config import REPORTS_DIR
from services.analytics_service import month_label
from services.money import ValidationError
from ui import theme as T
from ui.budgets import shift_month
from ui.widgets import Card, DateEntry, PageHeader, button, label, option


class ReportsPage(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.grid_columnconfigure((0, 1), weight=1, uniform="r")
        header = PageHeader(self, "Reports & Export", "Generate professional PDF reports and export your data.")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=28, pady=(24, 12))
        header.add_action("Open reports folder", self.open_folder, "secondary", "folder")
        self.cards = {}

    # ------------------------------------------------------------ building
    def _card(self, row, col, icon_name, title, desc, accent="accent"):
        c = Card(self)
        c.grid(row=row, column=col, sticky="nsew", padx=(28 if col == 0 else 8, 8 if col == 0 else 28), pady=8)
        c.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(c, text=T.icon(icon_name), font=T.icon_font(18), width=44, height=44, corner_radius=12,
                     fg_color=T.color("accent_soft"), text_color=T.color(accent)).grid(
            row=0, column=0, rowspan=2, padx=(18, 12), pady=(18, 0), sticky="n")
        label(c, title, 15, "bold").grid(row=0, column=1, sticky="w", pady=(18, 0))
        label(c, desc, 12, color="muted", wraplength=420, justify="left").grid(row=1, column=1, sticky="w")
        controls = ctk.CTkFrame(c, fg_color="transparent")
        controls.grid(row=2, column=0, columnspan=2, sticky="ew", padx=18, pady=(12, 18))
        return controls

    def refresh(self):
        for w in self.winfo_children():
            if not isinstance(w, PageHeader):
                w.destroy()
        ctx = self.ctx
        today = date.today()
        months = sorted({r[0] for r in ctx.finance.monthly_totals()} | {today.strftime("%Y-%m")}, reverse=True)
        years = [str(y) for y in (ctx.finance.transaction_years() or [today.year])]
        groups = ctx.groups.list_groups()
        self.groups = {g.name: g.id for g in groups}

        f = self._card(1, 0, "calendar", "Monthly Financial Report",
                       "Income & expense summary, remaining balance, category breakdown with chart, budget "
                       "performance and full transaction details.")
        self.month_labels = {month_label(m): m for m in months}
        self.month_var = ctk.StringVar(value=month_label(months[0]))
        option(f, list(self.month_labels), width=170, variable=self.month_var).pack(side="left")
        button(f, "PDF", self.monthly_pdf, "primary", "export").pack(side="left", padx=8)

        f = self._card(1, 1, "chart", "Annual Financial Report",
                       "Twelve-month cash flow chart, month-by-month table, key metrics (highest / lowest "
                       "month, savings rate) and category analysis.")
        self.year_var = ctk.StringVar(value=years[0])
        option(f, years, width=120, variable=self.year_var).pack(side="left")
        button(f, "PDF", self.annual_pdf, "primary", "export").pack(side="left", padx=8)

        f = self._card(2, 0, "categories", "Category Expense Report",
                       "Spending per category for any date range, with averages, shares and itemised "
                       "transactions per category.")
        self.cat_from = DateEntry(f, ctx.date_format, f"{today.year}-01-01", width=120)
        self.cat_from.pack(side="left")
        label(f, " to ", 12, color="muted").pack(side="left")
        self.cat_to = DateEntry(f, ctx.date_format, today, width=120)
        self.cat_to.pack(side="left")
        button(f, "PDF", self.category_pdf, "primary", "export").pack(side="left", padx=8)

        f = self._card(2, 1, "groups", "Group Expense Report",
                       "Group totals, contribution chart, member balances, minimum-transfer settlement plan, "
                       "completed settlements and every shared expense.")
        names = list(self.groups) or ["No groups yet"]
        self.group_var = ctk.StringVar(value=names[0])
        option(f, names, lambda _v: self._load_members(), 180, self.group_var).pack(side="left")
        button(f, "PDF", self.group_pdf, "primary", "export").pack(side="left", padx=(8, 4))
        button(f, "Excel", self.group_excel, "secondary").pack(side="left", padx=4)
        button(f, "CSV", self.group_csv, "secondary").pack(side="left", padx=4)

        f = self._card(3, 0, "members", "Member Settlement Report",
                       "A personal statement for one member: paid vs fair share, net position, settlement "
                       "instructions and expense participation.")
        self.mg_var = ctk.StringVar(value=names[0])
        option(f, names, lambda _v: self._load_members(), 170, self.mg_var).pack(side="left")
        self.member_var = ctk.StringVar(value="")
        self.member_menu = option(f, [""], width=150, variable=self.member_var)
        self.member_menu.pack(side="left", padx=8)
        button(f, "PDF", self.member_pdf, "primary", "export").pack(side="left")
        self._load_members()

        f = self._card(3, 1, "export", "Export Transactions",
                       "Export transactions to CSV, or a formatted Excel workbook with Summary, Transactions, "
                       "Categories and Monthly sheets.")
        self.exp_period = ctk.StringVar(value="All time")
        option(f, ["All time", "This year", "This month", "Last 12 months"], width=150,
               variable=self.exp_period).pack(side="left")
        button(f, "Excel", self.export_excel, "primary", "export").pack(side="left", padx=8)
        button(f, "CSV", self.export_csv, "secondary").pack(side="left")

        f = self._card(4, 0, "import", "Import Transactions (CSV)",
                       "Import transactions from a CSV file with columns Date, Description, Category, Type, "
                       "Payment Method, Amount, Notes (the same format as the CSV export). Every row is validated.")
        button(f, "Choose CSV file...", self.import_csv, "secondary", "import").pack(side="left")
        self.last = label(self, "", 12, color="muted")
        self.last.grid(row=5, column=0, columnspan=2, sticky="w", padx=30, pady=(4, 24))

    def _load_members(self):
        gid = self.groups.get(self.mg_var.get())
        members = self.ctx.settlements.group_members(gid) if gid else []
        self.members = {m.name: m.id for m in members}
        names = list(self.members) or ["-"]
        self.member_menu.configure(values=names)
        self.member_var.set(names[0])

    # ------------------------------------------------------------ helpers
    def _ask(self, name, ext):
        REPORTS_DIR.mkdir(exist_ok=True)
        kinds = {".pdf": [("PDF document", "*.pdf")], ".csv": [("CSV file", "*.csv")],
                 ".xlsx": [("Excel workbook", "*.xlsx")]}[ext]
        return filedialog.asksaveasfilename(parent=self, initialdir=str(REPORTS_DIR), initialfile=name + ext,
                                            defaultextension=ext, filetypes=kinds)

    def _run(self, name, ext, fn):
        path = self._ask(name, ext)
        if not path:
            return
        try:
            fn(path)
        except ValidationError as exc:
            self.app.toast(str(exc), "error")
            return
        except PermissionError:
            self.app.toast("Cannot write the file - is it open in another program?", "error")
            return
        self.last.configure(text=f"Last saved: {path}")
        self.app.toast(f"Saved {os.path.basename(path)}")
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception:
            pass

    def _group_id(self, var):
        gid = self.groups.get(var.get())
        if gid is None:
            self.app.toast("Create a group first", "info")
        return gid

    # ------------------------------------------------------------ actions
    def monthly_pdf(self):
        m = self.month_labels[self.month_var.get()]
        self._run(f"monthly_report_{m}", ".pdf", lambda p: self.ctx.reports.monthly_report(p, m))

    def annual_pdf(self):
        y = int(self.year_var.get())
        self._run(f"annual_report_{y}", ".pdf", lambda p: self.ctx.reports.annual_report(p, y))

    def category_pdf(self):
        try:
            start, end = self.cat_from.get_iso(), self.cat_to.get_iso()
            if not start or not end:
                raise ValidationError("Choose both dates.")
            if start > end:
                raise ValidationError("Start date is after end date.")
        except ValidationError as exc:
            self.app.toast(str(exc), "error")
            return
        self._run(f"category_report_{start}_{end}", ".pdf", lambda p: self.ctx.reports.category_report(p, start, end))

    def group_pdf(self):
        gid = self._group_id(self.group_var)
        if gid:
            self._run(f"group_{self.group_var.get().replace(' ', '_')}", ".pdf",
                      lambda p: self.ctx.reports.group_report(p, gid))

    def group_excel(self):
        gid = self._group_id(self.group_var)
        if gid:
            self._run(f"group_{self.group_var.get().replace(' ', '_')}", ".xlsx",
                      lambda p: self.ctx.reports.export_group_excel(p, gid))

    def group_csv(self):
        gid = self._group_id(self.group_var)
        if gid:
            self._run(f"group_{self.group_var.get().replace(' ', '_')}_expenses", ".csv",
                      lambda p: self.ctx.reports.export_group_csv(p, gid))

    def member_pdf(self):
        gid = self._group_id(self.mg_var)
        mid = self.members.get(self.member_var.get()) if gid else None
        if gid and mid:
            self._run(f"settlement_{self.member_var.get().replace(' ', '_')}", ".pdf",
                      lambda p: self.ctx.reports.member_report(p, gid, mid))

    def _export_range(self):
        today = date.today()
        name = self.exp_period.get()
        if name == "This year":
            return f"{today.year}-01-01", f"{today.year}-12-31"
        if name == "This month":
            m = today.strftime("%Y-%m")
            return f"{m}-01", f"{m}-31"
        if name == "Last 12 months":
            return shift_month(today.strftime("%Y-%m"), -11) + "-01", today.isoformat()
        return None, None

    def export_excel(self):
        s, e = self._export_range()
        self._run(f"transactions_{date.today().isoformat()}", ".xlsx", lambda p: self.ctx.reports.export_excel(p, s, e))

    def export_csv(self):
        s, e = self._export_range()
        self._run(f"transactions_{date.today().isoformat()}", ".csv",
                  lambda p: self.ctx.reports.export_transactions_csv(p, s, e))

    def import_csv(self):
        from ui.transactions import TransactionsPage
        TransactionsPage.import_csv(self)

    def open_folder(self):
        REPORTS_DIR.mkdir(exist_ok=True)
        try:
            os.startfile(str(REPORTS_DIR))  # type: ignore[attr-defined]
        except Exception as exc:
            self.app.toast(str(exc), "error")
