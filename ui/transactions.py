"""Transactions / Income / Expenses pages and the add-edit transaction dialog."""
from __future__ import annotations

import csv
from datetime import date, timedelta
from decimal import Decimal
from tkinter import filedialog

import customtkinter as ctk

from config import PAYMENT_METHODS
from services.finance_service import TransactionFilter
from services.money import ZERO, ValidationError
from ui import theme as T
from ui.widgets import (Card, DataTable, DateEntry, FormDialog, PageHeader, button, confirm, entry, label, option)

PERIODS = ["All time", "This month", "Last month", "Last 3 months", "This year", "Custom range"]
SORTS = {"Newest first": ("date", True), "Oldest first": ("date", False), "Amount: high to low": ("amount", True),
         "Amount: low to high": ("amount", False), "Description A-Z": ("description", False)}


def period_range(name: str) -> tuple[str | None, str | None]:
    today = date.today()
    first = today.replace(day=1)
    if name == "This month":
        return first.isoformat(), today.replace(day=28).isoformat()[:8] + "31"
    if name == "Last month":
        last_end = first - timedelta(days=1)
        return last_end.replace(day=1).isoformat(), last_end.isoformat()
    if name == "Last 3 months":
        m, y = today.month - 2, today.year
        if m <= 0:
            m, y = m + 12, y - 1
        return date(y, m, 1).isoformat(), today.isoformat()[:8] + "31"
    if name == "This year":
        return f"{today.year}-01-01", f"{today.year}-12-31"
    return None, None


class TransactionsPage(ctk.CTkFrame):
    TITLES = {
        None: ("Transactions", "Every income and expense in one place - search, filter, sort and edit."),
        "income": ("Income", "Track salaries, freelance work, investments and other money coming in."),
        "expense": ("Expenses", "Track where your money goes, by category and payment method."),
    }

    def __init__(self, master, app, mode=None):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx, self.mode = app, app.ctx, mode
        self.sort_key, self.sort_desc = "date", True
        self._search_job = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        title, sub = self.TITLES[mode]
        header = PageHeader(self, title, sub)
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 12))
        if mode is None:
            header.add_action("Import CSV", self.import_csv, "secondary", "import")
        if mode in (None, "income"):
            header.add_action("Add Income", lambda: self.open_dialog(type_="income"),
                              "blue" if mode is None else "primary", "income")
        if mode in (None, "expense"):
            header.add_action("Add Expense", lambda: self.open_dialog(type_="expense"), "primary", "expense")

        # ---- summary chips
        chips = ctk.CTkFrame(self, fg_color="transparent")
        chips.grid(row=1, column=0, sticky="ew", padx=22)
        self.chip_labels = {}
        specs = [("count", "Results", "blue"), ("income", "Income", "good"), ("expense", "Expenses", "bad"),
                 ("net", "Net", "accent")]
        if mode == "income":
            specs = [("count", "Entries", "blue"), ("income", "Total income", "good"), ("avg", "Average", "accent"),
                     ("max", "Largest", "accent")]
        elif mode == "expense":
            specs = [("count", "Entries", "blue"), ("expense", "Total spent", "bad"), ("avg", "Average", "accent"),
                     ("max", "Largest", "accent")]
        for i, (key, text, col) in enumerate(specs):
            chips.grid_columnconfigure(i, weight=1, uniform="chips")
            c = Card(chips)
            c.grid(row=0, column=i, sticky="ew", padx=6)
            label(c, text.upper(), 10, "bold", "muted").pack(anchor="w", padx=16, pady=(12, 0))
            v = label(c, "-", 18, "bold", col)
            v.pack(anchor="w", padx=16, pady=(0, 12))
            self.chip_labels[key] = v

        # ---- filters
        fbar = Card(self)
        fbar.grid(row=2, column=0, sticky="ew", padx=28, pady=12)
        self.search = entry(fbar, f"{T.icon('search')}  Search description, notes or category...", 280)
        self.search.grid(row=0, column=0, padx=(14, 6), pady=12, sticky="w")
        self.search.bind("<KeyRelease>", self._debounced_refresh)
        col = 1
        self.type_var = ctk.StringVar(value="All types")
        if mode is None:
            option(fbar, ["All types", "Income", "Expense"], lambda _v: self._on_type(), 120,
                   self.type_var).grid(row=0, column=col, padx=6)
            col += 1
        self.cat_var = ctk.StringVar(value="All categories")
        self.cat_menu = option(fbar, ["All categories"], lambda _v: self.refresh(), 170, self.cat_var)
        self.cat_menu.grid(row=0, column=col, padx=6)
        self.period_var = ctk.StringVar(value="All time")
        option(fbar, PERIODS, lambda _v: self._on_period(), 140, self.period_var).grid(row=0, column=col + 1, padx=6)
        self.method_var = ctk.StringVar(value="All methods")
        option(fbar, ["All methods"] + PAYMENT_METHODS, lambda _v: self.refresh(), 150,
               self.method_var).grid(row=0, column=col + 2, padx=6)
        self.sort_var = ctk.StringVar(value="Newest first")
        option(fbar, list(SORTS), self._on_sort_menu, 170, self.sort_var).grid(row=0, column=col + 3, padx=6)
        button(fbar, "Reset", self.reset_filters, "ghost", "refresh").grid(row=0, column=col + 4, padx=(6, 14))
        self.custom = ctk.CTkFrame(fbar, fg_color="transparent")
        label(self.custom, "From", 12, color="muted").pack(side="left", padx=(14, 6))
        self.date_from = DateEntry(self.custom, self.ctx.date_format, width=130)
        self.date_from.pack(side="left")
        label(self.custom, "To", 12, color="muted").pack(side="left", padx=(12, 6))
        self.date_to = DateEntry(self.custom, self.ctx.date_format, width=130)
        self.date_to.pack(side="left")
        button(self.custom, "Apply", self.refresh, "secondary").pack(side="left", padx=10)
        self.custom_error = label(self.custom, "", 12, color="bad")
        self.custom_error.pack(side="left")

        # ---- table + side panel
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=3, column=0, sticky="nsew", padx=22, pady=(0, 24))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        tcard = Card(body)
        tcard.grid(row=0, column=0, sticky="nsew", padx=6)
        tcard.grid_columnconfigure(0, weight=1)
        tcard.grid_rowconfigure(1, weight=1)
        tools = ctk.CTkFrame(tcard, fg_color="transparent")
        tools.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        label(tools, "Double-click a row to edit  |  right-click for actions", 12, color="faint").pack(side="left")
        button(tools, "Delete", self.delete_selected, "danger", "delete", height=32).pack(side="right")
        button(tools, "Edit", self.edit_selected, "secondary", "edit", height=32).pack(side="right", padx=8)
        self.table = DataTable(tcard, [
            ("id", "ID", 55, "center"), ("date", "Date", 105, "w"), ("desc", "Description", 250, "w"),
            ("cat", "Category", 140, "w"), ("type", "Type", 85, "w"), ("method", "Payment", 130, "w"),
            ("amount", "Amount", 140, "e")], height=14, on_double_click=self.edit, on_sort=self._on_heading,
            menu_items=[("Edit transaction", self.edit), ("Duplicate", self.duplicate),
                        ("Delete transaction", self.delete)])
        self.table.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 12))
        self.side = None
        if mode:
            body.grid_columnconfigure(1, weight=0, minsize=320)
            self.side = Card(body, width=320)
            self.side.grid(row=0, column=1, sticky="nsew", padx=6)
            self.side.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------ filters
    def _debounced_refresh(self, _e=None):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, self.refresh)

    def _on_type(self):
        self.cat_var.set("All categories")
        self.refresh()

    def _on_period(self):
        if self.period_var.get() == "Custom range":
            self.custom.grid(row=1, column=0, columnspan=10, sticky="w", pady=(0, 12))
        else:
            self.custom.grid_forget()
        self.refresh()

    def _on_sort_menu(self, value):
        self.sort_key, self.sort_desc = SORTS[value]
        self.refresh()

    def _on_heading(self, key):
        mapping = {"date": "date", "amount": "amount", "desc": "description", "cat": "category", "id": "id"}
        if key not in mapping:
            return
        k = mapping[key]
        self.sort_desc = not self.sort_desc if self.sort_key == k else True
        self.sort_key = k
        self.refresh()

    def reset_filters(self):
        self.search.delete(0, "end")
        self.type_var.set("All types")
        self.cat_var.set("All categories")
        self.period_var.set("All time")
        self.method_var.set("All methods")
        self.sort_var.set("Newest first")
        self.sort_key, self.sort_desc = "date", True
        self.custom.grid_forget()
        self.refresh()

    def _active_type(self):
        if self.mode:
            return self.mode
        return {"Income": "income", "Expense": "expense"}.get(self.type_var.get())

    def build_filter(self) -> TransactionFilter:
        kind = self._active_type()
        cats = {c.name + ("" if kind else f" ({c.kind})"): c.id for c in self.ctx.finance.list_categories(kind)}
        values = ["All categories"] + list(cats)
        self.cat_menu.configure(values=values)
        if self.cat_var.get() not in values:
            self.cat_var.set("All categories")
        start, end = period_range(self.period_var.get())
        self.custom_error.configure(text="")
        if self.period_var.get() == "Custom range":
            try:
                start, end = self.date_from.get_iso(), self.date_to.get_iso()
                if start and end and start > end:
                    raise ValidationError("'From' date is after 'To' date.")
            except ValidationError as exc:
                self.custom_error.configure(text=str(exc))
                start = end = None
        method = self.method_var.get()
        search = self.search.get().strip()
        return TransactionFilter(search=search, type=kind, category_id=cats.get(self.cat_var.get()),
                                 start_date=start, end_date=end,
                                 payment_method=None if method == "All methods" else method,
                                 sort_by=self.sort_key, descending=self.sort_desc)

    # ------------------------------------------------------------ data
    def refresh(self):
        flt = self.build_filter()
        txs = self.ctx.finance.list_transactions(flt)
        ctx = self.ctx
        self.table.set_rows(
            (t.id, (t.id, ctx.fmt_date(t.date), t.description, t.category_name,
                    ("▲ Income" if t.type == "income" else "▼ Expense"), t.payment_method,
                    ctx.money(t.signed_amount, signed=True)), (t.type,)) for t in txs)
        heading = {"date": "date", "amount": "amount", "description": "desc", "category": "cat", "id": "id"}
        self.table.set_heading_indicator(heading.get(self.sort_key), self.sort_desc)
        inc = sum((t.amount for t in txs if t.type == "income"), ZERO)
        exp = sum((t.amount for t in txs if t.type == "expense"), ZERO)
        L = self.chip_labels
        L["count"].configure(text=f"{len(txs):,}")
        if "income" in L:
            L["income"].configure(text=ctx.money(inc))
        if "expense" in L:
            L["expense"].configure(text=ctx.money(exp))
        if "net" in L:
            L["net"].configure(text=ctx.money(inc - exp, signed=True))
        if "avg" in L:
            amounts = [t.amount for t in txs]
            L["avg"].configure(text=ctx.money((sum(amounts, ZERO) / len(amounts)).quantize(Decimal("0.01")))
                               if amounts else "-")
            L["max"].configure(text=ctx.money(max(amounts)) if amounts else "-")
        if self.side is not None:
            self._render_side(txs)

    def _render_side(self, txs):
        for w in self.side.winfo_children():
            w.destroy()
        title = "Income sources" if self.mode == "income" else "Spending by category"
        label(self.side, title, 15, "bold").grid(row=0, column=0, sticky="w", padx=18, pady=(16, 0))
        label(self.side, "For the current filter", 12, color="muted").grid(row=1, column=0, sticky="w", padx=18)
        totals: dict[str, list] = {}
        for t in txs:
            entry_ = totals.setdefault(t.category_name, [ZERO, t.category_color, 0])
            entry_[0] += t.amount
            entry_[2] += 1
        grand = sum((v[0] for v in totals.values()), ZERO)
        body = ctk.CTkScrollableFrame(self.side, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew", padx=6, pady=10)
        self.side.grid_rowconfigure(2, weight=1)
        body.grid_columnconfigure(0, weight=1)
        if not totals:
            label(body, "No data for this filter.", 12, color="muted").grid(row=0, column=0, padx=12, pady=12)
            return
        for i, (name, (amt, col, n)) in enumerate(sorted(totals.items(), key=lambda kv: -kv[1][0])):
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.grid(row=i, column=0, sticky="ew", padx=10, pady=6)
            row.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(row, text="", width=10, height=10, corner_radius=5, fg_color=col).grid(row=0, column=0,
                                                                                               padx=(0, 8))
            label(row, name, 13, "bold").grid(row=0, column=1, sticky="w")
            label(row, self.ctx.money(amt), 12, "bold", anchor="e").grid(row=0, column=2, sticky="e")
            bar = ctk.CTkProgressBar(row, height=6, progress_color=col, fg_color=T.color("card_alt"))
            bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(5, 2))
            bar.set(float(amt / grand) if grand else 0)
            label(row, f"{n} entries  |  {amt / grand * 100:.1f}%", 11, color="muted").grid(
                row=2, column=0, columnspan=3, sticky="w")

    # ------------------------------------------------------------ actions
    def open_dialog(self, tx_id=None, type_=None):
        TransactionDialog(self, self.app, tx_id=tx_id, type_=type_ or self.mode or "expense")

    def edit(self, tx_id):
        if tx_id is not None:
            self.open_dialog(tx_id=tx_id)

    def edit_selected(self):
        tx_id = self.table.selected_id()
        if tx_id is None:
            self.app.toast("Select a transaction first", "info")
            return
        self.edit(tx_id)

    def duplicate(self, tx_id):
        t = self.ctx.finance.get_transaction(tx_id)
        if t:
            TransactionDialog(self, self.app, type_=t.type, template=t)

    def delete_selected(self):
        tx_id = self.table.selected_id()
        if tx_id is None:
            self.app.toast("Select a transaction first", "info")
            return
        self.delete(tx_id)

    def delete(self, tx_id):
        t = self.ctx.finance.get_transaction(tx_id)
        if not t:
            return
        if confirm(self, "Delete transaction?",
                   f"'{t.description}' ({self.ctx.money(t.amount)}, {self.ctx.fmt_date(t.date)}) will be permanently "
                   f"removed. This cannot be undone."):
            self.ctx.finance.delete_transaction(tx_id)
            self.app.data_changed()
            self.app.toast("Transaction deleted")

    def import_csv(self):
        """Import transactions from a CSV (same columns as the app's CSV export)."""
        path = filedialog.askopenfilename(parent=self, title="Import transactions",
                                          filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if not path:
            return
        ok, errors = import_transactions_csv(self.ctx, path)
        self.app.data_changed()
        if errors:
            preview = "\n".join(errors[:6]) + ("\n..." if len(errors) > 6 else "")
            from tkinter import messagebox
            messagebox.showwarning("Import finished with warnings",
                                   f"Imported {ok} transaction(s). {len(errors)} row(s) skipped:\n\n{preview}",
                                   parent=self)
        else:
            self.app.toast(f"Imported {ok} transaction(s)")


def import_transactions_csv(ctx, path) -> tuple[int, list[str]]:
    """Validate every row; unknown categories are created automatically."""
    ok, errors = 0, []
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            norm = {(h or "").strip().lower(): h for h in (reader.fieldnames or [])}
            amount_col = next((norm[k] for k in norm if k.startswith("amount")), None)
            needed = ["date", "description", "category", "type"]
            missing = [n for n in needed if n not in norm] + ([] if amount_col else ["amount"])
            if missing:
                return 0, [f"Missing column(s): {', '.join(missing)}"]
            with ctx.db.transaction():
                for i, row in enumerate(reader, start=2):
                    try:
                        type_ = (row[norm["type"]] or "").strip().lower()
                        if type_ not in ("income", "expense"):
                            raise ValidationError("Type must be Income or Expense.")
                        cat_name = (row[norm["category"]] or "").strip() or "Other"
                        cat = ctx.finance.find_category(cat_name, type_)
                        cat_id = cat.id if cat else ctx.finance.add_category(cat_name, type_, "#8A97B0")
                        method = (row.get(norm.get("payment method", ""), "") or "Other").strip()
                        if method not in PAYMENT_METHODS:
                            method = "Other"
                        amount = (row[amount_col] or "").strip().lstrip("+-")
                        ctx.finance.add_transaction(row[norm["description"]], amount, row[norm["date"]], cat_id,
                                                    type_, method, row.get(norm.get("notes", ""), "") or "")
                        ok += 1
                    except ValidationError as exc:
                        errors.append(f"Row {i}: {exc}")
    except (OSError, csv.Error, UnicodeDecodeError) as exc:
        return ok, [f"Could not read file: {exc}"]
    return ok, errors


class TransactionDialog(FormDialog):
    def __init__(self, parent, app, tx_id=None, type_="expense", template=None):
        self.app, self.ctx, self.tx_id = app, app.ctx, tx_id
        tx = self.ctx.finance.get_transaction(tx_id) if tx_id else template
        if tx:
            type_ = tx.type
        title = "Edit Transaction" if tx_id else ("New Income" if type_ == "income" else "New Expense")
        super().__init__(parent, title, self._save, height=720,
                         subtitle=f"Transaction #{tx_id}" if tx_id else "All amounts in " + self.ctx.settings.currency)
        self.type_seg, self.type_var = self.add_segmented("type", "Type", ["Expense", "Income"],
                                                          type_.title(), command=lambda _v: self._load_categories())
        desc = self.add_entry("description", "Description", tx.description if tx else "", "e.g. Groceries at Carrefour")
        amt = self.add_entry("amount", f"Amount ({self.ctx.settings.currency})", f"{tx.amount:.2f}" if tx else "",
                             "0.00")
        self.add_date("date", "Date", self.ctx.date_format, tx.date if tx and tx_id else None)
        self.cat_menu, self.cat_var = self.add_option("category", "Category", ["-"])
        self.add_option("method", "Payment method", PAYMENT_METHODS, tx.payment_method if tx else "Cash")
        self.add_text("notes", "Notes (optional)", tx.notes if tx else "")
        self._load_categories(tx.category_name if tx else None)
        self.after(200, amt.focus_set if tx else desc.focus_set)

    def _load_categories(self, preferred=None):
        kind = self.type_var.get().lower()
        self.cats = {c.name: c.id for c in self.ctx.finance.list_categories(kind)}
        names = list(self.cats) or ["-"]
        self.cat_menu.configure(values=names)
        if preferred in self.cats:
            self.cat_var.set(preferred)
        elif self.cat_var.get() not in self.cats:
            self.cat_var.set(names[0])

    def _save(self, v):
        from services.validators import parse_date
        args = (v["description"], v["amount"], parse_date(v["date"], preferred_format=self.ctx.date_format),
                self.cats.get(v["category"]), v["type"].lower(), v["method"], v["notes"])
        if self.tx_id:
            self.ctx.finance.update_transaction(self.tx_id, *args)
            self.app.toast("Transaction updated")
        else:
            self.ctx.finance.add_transaction(*args)
            self.app.toast(f"{v['type']} added")
        self.app.data_changed()
