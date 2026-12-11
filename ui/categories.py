"""Category management: CRUD, colours/icons, totals and the most expensive category."""
from __future__ import annotations

from tkinter import colorchooser

import customtkinter as ctk

from services.money import ZERO, ValidationError
from ui import theme as T
from ui.transactions import period_range
from ui.widgets import (Badge, Card, ChartCard, FormDialog, PageHeader, StatCard, button, confirm, empty_chart,
                        label, money_axis, segmented)

SWATCHES = ["#3987E5", "#D95926", "#199E70", "#C98500", "#D55181", "#0CA30C", "#9085E9", "#E66767",
            "#22D3EE", "#8A97B0"]
ICON_CHOICES = ["\uEC32", "\uE804", "\uE7BF", "\uE7FC", "\uE7BE", "\uE95E", "\uE8A5", "\uE709", "\uE77B",
                "\uE712", "\uE825", "\uE7F4", "\uE9D2", "\uE719", "\uE8EC", "\uE80F", "\uE945", "\uEB51"]


class CategoriesPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        header = PageHeader(self, "Categories", "Organise income and expenses with colour-coded categories.")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 12))
        header.add_action("New Category", self.add, "primary", "add")

        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, sticky="ew", padx=22)
        for i in range(3):
            stats.grid_columnconfigure(i, weight=1, uniform="s")
        self.s_top = StatCard(stats, "Most expensive category", "warning", "expense")
        self.s_month = StatCard(stats, "Top category this month", "calendar", "accent")
        self.s_count = StatCard(stats, "Categories", "categories", "blue")
        for i, c in enumerate((self.s_top, self.s_month, self.s_count)):
            c.grid(row=0, column=i, sticky="nsew", padx=6)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew", padx=22, pady=(12, 24))
        body.grid_columnconfigure(0, weight=3, uniform="b")
        body.grid_columnconfigure(1, weight=2, uniform="b")
        body.grid_rowconfigure(0, weight=1)

        left = Card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=6)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(left, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        self.kind_var = ctk.StringVar(value="Expense")
        segmented(bar, ["Expense", "Income"], lambda _v: self.refresh(), self.kind_var).pack(side="left")
        self.period_var = ctk.StringVar(value="All time")
        segmented(bar, ["All time", "This month", "This year"], lambda _v: self.refresh(),
                  self.period_var).pack(side="right")
        self.list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.list.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 10))
        self.list.grid_columnconfigure(0, weight=1)

        self.chart = ChartCard(body, "Category Statistics", "", 420)
        self.chart.grid(row=0, column=1, sticky="nsew", padx=6)

    def refresh(self):
        ctx = self.ctx
        kind = self.kind_var.get().lower()
        start, end = period_range(self.period_var.get())
        rows = ctx.finance.category_totals(kind, start, end)

        top = ctx.finance.most_expensive_category()
        self.s_top.set(top[0].name if top else "-", ctx.money(top[1]) + " all time" if top else "No expenses yet")
        m_start, m_end = period_range("This month")
        top_m = ctx.finance.most_expensive_category(m_start, m_end)
        self.s_month.set(top_m[0].name if top_m else "-", ctx.money(top_m[1]) if top_m else "No expenses this month")
        cats = ctx.finance.list_categories()
        custom = sum(1 for c in cats if not c.is_default)
        self.s_count.set(str(len(cats)), f"{len(cats) - custom} default  |  {custom} custom")

        for w in self.list.winfo_children():
            w.destroy()
        grand = sum((t for _, t, _ in rows), ZERO)
        for i, (cat, total, n) in enumerate(rows):
            self._row(i, cat, total, n, grand)

        self.chart.subtitle.configure(text=f"{self.kind_var.get()}  |  {self.period_var.get()}")
        data = [(c, t) for c, t, _ in rows if t > 0][:10]
        cur = ctx.settings.currency

        def draw(fig):
            if not data:
                return empty_chart(fig, "No data for this period")
            ax = fig.add_subplot(111)
            names = [c.name for c, _ in data][::-1]
            vals = [float(t) for _, t in data][::-1]
            bars = ax.barh(names, vals, color=[c.color for c, _ in data][::-1], height=0.62)
            ax.xaxis.grid(True, color=T.resolve("grid"))
            ax.yaxis.grid(False)
            money_axis(ax, "x")
            total = sum(vals)
            self.chart.add_hover(bars, [f"{n}\n{cur} {v:,.2f} ({v / total * 100:.1f}%)" for n, v in zip(names, vals)])
        self.chart.draw(draw)

    def _row(self, i, cat, total, n, grand):
        row = ctk.CTkFrame(self.list, fg_color=T.color("card_alt"), corner_radius=12)
        row.grid(row=i, column=0, sticky="ew", padx=8, pady=4)
        row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(row, text=cat.icon if T.has_icons() else "", font=T.icon_font(16), width=38, height=38,
                     corner_radius=10, fg_color=T.tint(cat.color), text_color=cat.color).grid(
            row=0, column=0, rowspan=2, padx=12, pady=10)
        top = ctk.CTkFrame(row, fg_color="transparent")
        top.grid(row=0, column=1, sticky="ew", pady=(10, 0))
        label(top, cat.name, 14, "bold").pack(side="left")
        if cat.is_default:
            Badge(top, "default", "normal").pack(side="left", padx=8)
        share = float(total / grand) if grand else 0.0
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.grid(row=1, column=1, sticky="ew", pady=(2, 10))
        info.grid_columnconfigure(0, weight=1)
        bar = ctk.CTkProgressBar(info, height=6, progress_color=cat.color, fg_color=T.color("border"))
        bar.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        bar.set(share)
        label(info, f"{n} records  |  {share * 100:.1f}%", 11, color="muted").grid(row=0, column=1)
        label(row, self.ctx.money(total), 14, "bold", anchor="e", width=150).grid(row=0, column=2, rowspan=2, padx=10)
        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.grid(row=0, column=3, rowspan=2, padx=(0, 10))
        button(btns, "", lambda c=cat: self.edit(c), "ghost", "edit", height=32).pack(side="left")
        button(btns, "", lambda c=cat: self.delete(c), "ghost", "delete", height=32).pack(side="left")

    def add(self):
        CategoryDialog(self, self.app, kind=self.kind_var.get().lower())

    def edit(self, cat):
        CategoryDialog(self, self.app, category=cat)

    def delete(self, cat):
        used = self.ctx.finance.category_usage(cat.id)
        if used:
            self.app.toast(f"'{cat.name}' is used by {used} record(s) and cannot be deleted", "warning")
            return
        if confirm(self, "Delete category?", f"The unused category '{cat.name}' will be removed."):
            try:
                self.ctx.finance.delete_category(cat.id)
            except ValidationError as exc:
                self.app.toast(str(exc), "error")
                return
            self.app.data_changed()
            self.app.toast("Category deleted")


class CategoryDialog(FormDialog):
    def __init__(self, parent, app, category=None, kind="expense"):
        self.app, self.ctx, self.cat = app, app.ctx, category
        super().__init__(parent, "Edit Category" if category else "New Category", self._save, height=620)
        self.add_entry("name", "Name", category.name if category else "", "e.g. Subscriptions")
        if category:
            self._label(f"Type: {category.kind.title()}")
            self.fields["kind"] = lambda: category.kind
        else:
            self.add_segmented("kind", "Type", ["Expense", "Income"], kind.title())
        self.color = category.color if category else SWATCHES[0]
        self.icon = category.icon if category else ICON_CHOICES[0]

        self._label("Colour")
        sw = ctk.CTkFrame(self.body, fg_color="transparent")
        self.place(sw)
        self.swatch_btns = []
        for i, c in enumerate(SWATCHES):
            b = ctk.CTkButton(sw, text="", width=30, height=30, corner_radius=15, fg_color=c, hover_color=c,
                              border_width=0, border_color=T.color("text"), command=lambda x=c: self._pick_color(x))
            b.grid(row=0, column=i, padx=3)
            self.swatch_btns.append((c, b))
        button(sw, "Custom...", self._custom_color, "secondary", height=30).grid(row=0, column=len(SWATCHES), padx=6)

        self._label("Icon")
        ic = ctk.CTkFrame(self.body, fg_color="transparent")
        self.place(ic)
        self.icon_btns = []
        for i, g in enumerate(ICON_CHOICES if T.has_icons() else []):
            b = ctk.CTkButton(ic, text=g, width=38, height=38, corner_radius=10, font=T.icon_font(16),
                              fg_color=T.color("neutral_btn"), hover_color=T.color("neutral_hover"),
                              text_color=T.color("text"), command=lambda x=g: self._pick_icon(x))
            b.grid(row=i // 9, column=i % 9, padx=3, pady=3)
            self.icon_btns.append((g, b))

        self._label("Preview")
        self.preview = ctk.CTkLabel(self.body, text="", font=T.icon_font(20), width=52, height=52, corner_radius=14)
        self.place(self.preview).grid_configure(sticky="w")
        self._refresh_choice()

    def _pick_color(self, c):
        self.color = c
        self._refresh_choice()

    def _custom_color(self):
        res = colorchooser.askcolor(color=self.color, parent=self, title="Pick a category colour")
        if res and res[1]:
            self.color = res[1].upper()
            self._refresh_choice()

    def _pick_icon(self, g):
        self.icon = g
        self._refresh_choice()

    def _refresh_choice(self):
        for c, b in self.swatch_btns:
            b.configure(border_width=3 if c.upper() == self.color.upper() else 0)
        for g, b in self.icon_btns:
            sel = g == self.icon
            b.configure(fg_color=T.tint(self.color) if sel else T.color("neutral_btn"),
                        text_color=self.color if sel else T.color("text"))
        self.preview.configure(text=self.icon if T.has_icons() else "", fg_color=T.tint(self.color),
                               text_color=self.color)

    def _save(self, v):
        if self.cat:
            self.ctx.finance.update_category(self.cat.id, v["name"], self.color, self.icon)
            self.app.toast("Category updated")
        else:
            self.ctx.finance.add_category(v["name"], v["kind"].lower(), self.color, self.icon)
            self.app.toast("Category created")
        self.app.data_changed()
