"""Smart Group Expense Splitter - the signature feature.

* Group list + per-group dashboard (KPIs, contribution chart, category donut)
* Shared expenses with Equal / Custom / Percentage splits and a live split preview
* Automatic balances, minimum-transfer settlement plan, "mark as paid", undo
* Group membership management
"""
from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from tkinter import filedialog

import customtkinter as ctk

from config import REPORTS_DIR
from services.expense_splitter import split_expense
from services.money import ZERO, ValidationError, to_decimal
from services.validators import parse_date
from ui import theme as T
from ui.widgets import (Card, ChartCard, DataTable, EmptyState, FormDialog, PageHeader, StatCard, button, confirm,
                        empty_chart, entry, icon_label, label, money_axis, option)

SPLIT_LABELS = {"Equal": "equal", "Custom": "custom", "Percentage": "percentage"}


class GroupsPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.group_id: int | None = None
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = PageHeader(self, "Group Expenses", "Split shared costs with friends - the app works out who owes whom.")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=28, pady=(24, 12))
        header.add_action("New Group", self.new_group, "secondary", "add")
        header.add_action("Add Shared Expense", self.add_expense, "primary", "receipt")

        # ---- groups list
        side = Card(self, width=300)
        side.grid(row=1, column=0, sticky="nsw", padx=(28, 8), pady=(0, 24))
        side.grid_propagate(False)
        side.grid_rowconfigure(1, weight=1)
        side.grid_columnconfigure(0, weight=1)
        label(side, "YOUR GROUPS", 11, "bold", "muted").grid(row=0, column=0, sticky="w", padx=18, pady=(16, 6))
        self.group_list = ctk.CTkScrollableFrame(side, fg_color="transparent")
        self.group_list.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 10))
        self.group_list.grid_columnconfigure(0, weight=1)

        # ---- detail
        self.detail = ctk.CTkFrame(self, fg_color="transparent")
        self.detail.grid(row=1, column=1, sticky="nsew", padx=(8, 28), pady=(0, 24))
        self.detail.grid_columnconfigure(0, weight=1)
        self.detail.grid_rowconfigure(2, weight=1)
        self._build_detail()

    # ================================================================ layout
    def _build_detail(self):
        d = self.detail
        self.g_head = Card(d)
        self.g_head.grid(row=0, column=0, sticky="ew")
        self.g_head.grid_columnconfigure(1, weight=1)
        self.g_icon = ctk.CTkLabel(self.g_head, text=T.icon("groups"), font=T.icon_font(20), width=48, height=48,
                                   corner_radius=14, fg_color=T.color("accent_soft"), text_color=T.color("accent"))
        self.g_icon.grid(row=0, column=0, rowspan=2, padx=(18, 12), pady=16)
        self.g_name = label(self.g_head, "", 20, "bold")
        self.g_name.grid(row=0, column=1, sticky="sw", pady=(16, 0))
        self.g_desc = label(self.g_head, "", 12, color="muted")
        self.g_desc.grid(row=1, column=1, sticky="nw", pady=(0, 16))
        acts = ctk.CTkFrame(self.g_head, fg_color="transparent")
        acts.grid(row=0, column=2, rowspan=2, padx=14)
        button(acts, "Settle Up", lambda: self.tabs.set("Balances & Settle Up"), "blue", "check").pack(side="left", padx=4)
        button(acts, "PDF Report", self.export_pdf, "secondary", "export").pack(side="left", padx=4)
        button(acts, "", self.edit_group, "secondary", "edit").pack(side="left", padx=4)
        button(acts, "", self.delete_group, "danger", "delete").pack(side="left", padx=4)

        kpis = ctk.CTkFrame(d, fg_color="transparent")
        kpis.grid(row=1, column=0, sticky="ew", pady=10)
        for i in range(4):
            kpis.grid_columnconfigure(i, weight=1, uniform="k")
        self.k_total = StatCard(kpis, "Total group expenses", "receipt", "accent")
        self.k_members = StatCard(kpis, "Members", "groups", "blue")
        self.k_debt = StatCard(kpis, "Outstanding debts", "warning", "expense")
        self.k_settled = StatCard(kpis, "Settled payments", "check", "good")
        for i, c in enumerate((self.k_total, self.k_members, self.k_debt, self.k_settled)):
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))

        self.tabs = ctk.CTkTabview(d, fg_color=T.color("card"), corner_radius=16, border_width=1,
                                   border_color=T.color("border"), segmented_button_fg_color=T.color("neutral_btn"),
                                   segmented_button_selected_color=T.color("accent"),
                                   segmented_button_selected_hover_color=T.color("accent_hover"),
                                   segmented_button_unselected_color=T.color("neutral_btn"),
                                   segmented_button_unselected_hover_color=T.color("neutral_hover"),
                                   text_color=T.color("text"), anchor="nw")
        self.tabs.grid(row=2, column=0, sticky="nsew")
        for name in ("Overview", "Expenses", "Balances & Settle Up", "Members"):
            self.tabs.add(name)
        self.tabs._segmented_button.configure(font=T.font(12, "bold"))
        self._build_overview(self.tabs.tab("Overview"))
        self._build_expenses(self.tabs.tab("Expenses"))
        self._build_balances(self.tabs.tab("Balances & Settle Up"))
        self._build_members(self.tabs.tab("Members"))

        self.empty = ctk.CTkFrame(self, fg_color="transparent")
        EmptyState(self.empty, "groups", "No groups yet",
                   "Create a group for a trip, a dinner or your flatmates, add friends, and start splitting "
                   "expenses fairly.").pack(pady=(80, 10))
        button(self.empty, "Create your first group", self.new_group, icon="add").pack()

    def _build_overview(self, tab):
        tab.grid_columnconfigure(0, weight=3, uniform="o")
        tab.grid_columnconfigure(1, weight=2, uniform="o")
        tab.grid_rowconfigure(0, weight=1)
        self.ch_contrib = ChartCard(tab, "Member contributions", "Paid vs fair share", 300)
        self.ch_contrib.configure(border_width=0, fg_color=T.color("card"))
        self.ch_contrib.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self.ch_cats = ChartCard(tab, "Spending distribution", "By category", 300)
        self.ch_cats.configure(border_width=0)
        self.ch_cats.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)

    def _build_expenses(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        tools = ctk.CTkFrame(tab, fg_color="transparent")
        tools.grid(row=0, column=0, sticky="ew", pady=(4, 6))
        button(tools, "Add Expense", self.add_expense, "primary", "add", height=32).pack(side="left")
        button(tools, "Edit", self.edit_expense_selected, "secondary", "edit", height=32).pack(side="left", padx=8)
        button(tools, "Delete", self.delete_expense_selected, "danger", "delete", height=32).pack(side="left")
        label(tools, "Select a row to see how it was split", 12, color="faint").pack(side="right")
        self.exp_table = DataTable(tab, [
            ("date", "Date", 100, "w"), ("desc", "Description", 220, "w"), ("cat", "Category", 120, "w"),
            ("payer", "Paid by", 110, "w"), ("split", "Split", 90, "w"), ("people", "People", 60, "center"),
            ("amount", "Amount", 120, "e")], height=9, on_double_click=self.edit_expense,
            on_select=self._show_split, menu_items=[("Edit expense", self.edit_expense),
                                                    ("Delete expense", self.delete_expense)])
        self.exp_table.grid(row=1, column=0, sticky="nsew")
        self.split_detail = ctk.CTkFrame(tab, fg_color=T.color("card_alt"), corner_radius=10)
        self.split_detail.grid(row=2, column=0, sticky="ew", pady=(8, 2))
        self.split_text = label(self.split_detail, "", 12, color="muted", wraplength=900, justify="left")
        self.split_text.pack(anchor="w", padx=14, pady=10)

    def _build_balances(self, tab):
        tab.grid_columnconfigure(0, weight=8, uniform="bal")
        tab.grid_columnconfigure(1, weight=5, uniform="bal")
        tab.grid_rowconfigure(1, weight=1)
        info = ctk.CTkFrame(tab, fg_color=T.color("accent_soft"), corner_radius=10)
        info.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(4, 8))
        icon_label(info, "info", 14, "accent").pack(side="left", padx=(12, 6), pady=8)
        label(info, "Net balance = amount paid - fair share + settlements paid - settlements received.   "
                    "Positive = should receive money, negative = owes money.", 12).pack(side="left", pady=8)

        left = ctk.CTkFrame(tab, fg_color="transparent")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        lt = ctk.CTkFrame(left, fg_color="transparent")
        lt.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        label(lt, "Member balances", 14, "bold").pack(side="left")
        button(lt, "Member report", self.member_report, "secondary", "export", height=30).pack(side="right")
        self.bal_table = DataTable(left, [
            ("member", "Member", 120, "w"), ("paid", "Paid", 105, "e"), ("share", "Fair share", 105, "e"),
            ("settled", "Settled", 95, "e"), ("net", "Net balance", 115, "e"), ("status", "Status", 95, "center")],
            height=6)
        self.bal_table.grid(row=1, column=0, sticky="nsew")
        hist = ctk.CTkFrame(left, fg_color="transparent")
        hist.grid(row=2, column=0, sticky="ew", pady=(10, 6))
        label(hist, "Completed settlements", 14, "bold").pack(side="left")
        button(hist, "Undo selected", self.undo_settlement, "danger", "refresh", height=30).pack(side="right")
        self.set_table = DataTable(left, [("date", "Date", 100, "w"), ("from", "From", 120, "w"),
                                          ("to", "To", 120, "w"), ("amount", "Amount", 110, "e"),
                                          ("notes", "Notes", 160, "w")], height=4)
        self.set_table.grid(row=3, column=0, sticky="nsew")

        right = ctk.CTkFrame(tab, fg_color=T.color("card_alt"), corner_radius=14)
        right.grid(row=1, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)
        rt = ctk.CTkFrame(right, fg_color="transparent")
        rt.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 0))
        label(rt, "Smart settlement plan", 14, "bold").pack(side="left")
        button(rt, "Record payment", self.record_payment, "secondary", "add", height=30).pack(side="right")
        self.plan_sub = label(right, "", 12, color="muted")
        self.plan_sub.grid(row=1, column=0, sticky="w", padx=14)
        self.plan = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.plan.grid(row=2, column=0, sticky="nsew", padx=4, pady=8)
        self.plan.grid_columnconfigure(0, weight=1)

    def _build_members(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        tools = ctk.CTkFrame(tab, fg_color="transparent")
        tools.grid(row=0, column=0, sticky="ew", pady=(4, 6))
        self.add_member_var = ctk.StringVar(value="")
        self.add_member_menu = option(tools, [""], width=200, variable=self.add_member_var)
        self.add_member_menu.pack(side="left")
        button(tools, "Add to group", self.add_member_to_group, "primary", "person_add", height=34).pack(
            side="left", padx=8)
        button(tools, "New friend", self.new_friend, "secondary", "add", height=34).pack(side="left")
        button(tools, "Remove selected", self.remove_member, "danger", "delete", height=34).pack(side="right")
        self.mem_table = DataTable(tab, [("name", "Name", 160, "w"), ("phone", "Phone", 150, "w"),
                                         ("email", "Email", 200, "w"), ("expenses", "Activity", 80, "center"),
                                         ("net", "Net balance", 130, "e")], height=8)
        self.mem_table.grid(row=1, column=0, sticky="nsew")

    # ================================================================ data
    def refresh(self):
        groups = self.ctx.groups.list_groups()
        if groups and self.group_id not in {g.id for g in groups}:
            self.group_id = groups[0].id
        if not groups:
            self.group_id = None
        self._render_group_list(groups)
        if self.group_id is None:
            self.detail.grid_remove()
            self.empty.grid(row=1, column=1, sticky="nsew")
            return
        self.empty.grid_remove()
        self.detail.grid()
        self._render_detail()

    def _render_group_list(self, groups):
        for w in self.group_list.winfo_children():
            w.destroy()
        me = self.ctx.groups.self_member()
        for i, g in enumerate(groups):
            sel = g.id == self.group_id
            tile = ctk.CTkFrame(self.group_list, corner_radius=12, cursor="hand2",
                                fg_color=T.color("accent_soft") if sel else T.color("card_alt"),
                                border_width=1, border_color=T.color("accent") if sel else T.color("card_alt"))
            tile.grid(row=i, column=0, sticky="ew", padx=6, pady=4)
            tile.grid_columnconfigure(0, weight=1)
            n = label(tile, g.name, 14, "bold")
            n.grid(row=0, column=0, sticky="w", padx=14, pady=(10, 0))
            total = self.ctx.groups.group_total(g.id)
            m = label(tile, f"{g.member_count} members  |  {self.ctx.money(total)}", 11, color="muted")
            m.grid(row=1, column=0, sticky="w", padx=14)
            mine = None
            if me and self.ctx.groups.is_group_member(g.id, me.id):
                mine = next((b.net for b in self.ctx.settlements.balances(g.id) if b.member.id == me.id), ZERO)
            if mine is None:
                txt, col = "You are not a member", "faint"
            elif mine > 0:
                txt, col = f"You get back {self.ctx.money(mine)}", "good"
            elif mine < 0:
                txt, col = f"You owe {self.ctx.money(-mine)}", "bad"
            else:
                txt, col = "You are settled up", "muted"
            s = label(tile, txt, 11, "bold", col)
            s.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 10))
            for w in (tile, n, m, s):
                w.bind("<Button-1>", lambda e, gid=g.id: self.select_group(gid))

    def select_group(self, gid):
        self.group_id = gid
        self.refresh()

    def _render_detail(self):
        ctx, gid = self.ctx, self.group_id
        g = ctx.groups.get_group(gid)
        self.g_name.configure(text=g.name)
        self.g_desc.configure(text=g.description or f"Created {ctx.fmt_date(g.created_at[:10])}")
        balances = ctx.settlements.balances(gid)
        expenses = ctx.groups.list_shared_expenses(gid)
        settlements = ctx.settlements.list_settlements(gid)
        total = ctx.groups.group_total(gid)
        debt = sum((b.owes for b in balances), ZERO)
        settled = sum((s.amount for s in settlements), ZERO)
        self.k_total.set(ctx.money(total), f"{len(expenses)} shared expenses")
        self.k_members.set(str(len(balances)), f"Avg share {ctx.money((total / len(balances)).quantize(Decimal('0.01')))}"
                           if balances else "")
        self.k_debt.set(ctx.money(debt), "Everyone is settled" if debt == 0 else
                        f"{sum(1 for b in balances if b.net < 0)} member(s) owe", "good" if debt == 0 else "bad")
        self.k_settled.set(ctx.money(settled), f"{len(settlements)} payment(s) recorded")

        # overview charts
        cur = ctx.settings.currency

        def contrib(fig):
            if not expenses:
                return empty_chart(fig, "Add a shared expense to see contributions")
            ax = fig.add_subplot(111)
            names = [b.member.name for b in balances]
            x = range(len(names))
            w = 0.36
            paid = [float(b.paid) for b in balances]
            share = [float(b.share) for b in balances]
            b1 = ax.bar([i - w / 2 - 0.01 for i in x], paid, w, color=T.resolve("income"), label="Paid")
            b2 = ax.bar([i + w / 2 + 0.01 for i in x], share, w, color=T.resolve("expense"), label="Fair share")
            ax.set_xticks(list(x))
            ax.set_xticklabels(names, fontsize=8.5)
            money_axis(ax)
            ax.legend(fontsize=8.5, frameon=False, ncol=2, loc="upper left", bbox_to_anchor=(0, 1.13))
            self.ch_contrib.add_hover(b1, [f"{b.member.name} paid\n{cur} {b.paid:,.2f}" for b in balances])
            self.ch_contrib.add_hover(b2, [f"{b.member.name}'s fair share\n{cur} {b.share:,.2f}\n"
                                           f"Net: {cur} {b.net:+,.2f}" for b in balances])
        self.ch_contrib.draw(contrib)

        cats = ctx.groups.group_category_totals(gid)

        def donut(fig):
            if not cats:
                return empty_chart(fig, "No spending yet")
            ax = fig.add_subplot(111)
            vals = [float(v) for _, _, v in cats]
            tot = sum(vals)
            wedges, _ = ax.pie(vals, colors=[c for _, c, _ in cats], startangle=90, counterclock=False,
                               wedgeprops=dict(width=0.34, edgecolor=T.resolve("card"), linewidth=2))
            ax.text(0, 0, f"{tot:,.0f}\n{cur}", ha="center", va="center", fontsize=11, fontweight="bold",
                    color=T.resolve("text"))
            ax.legend(wedges, [f"{n} {v / tot * 100:.0f}%" for n, _, v in zip([c[0] for c in cats], cats, vals)],
                      loc="center left", bbox_to_anchor=(0.95, 0.5), fontsize=8.5, frameon=False)
            ax.set_aspect("equal")
            self.ch_cats.add_hover(wedges, [f"{n}\n{cur} {v:,.2f}" for (n, _, _), v in zip(cats, vals)])
        self.ch_cats.draw(donut)

        # expenses
        self._expenses = {e.id: e for e in expenses}
        self.exp_table.set_rows((e.id, (ctx.fmt_date(e.date), e.description, e.category_name, e.paid_by_name,
                                        e.split_method.title(), len(e.participants), ctx.money(e.amount)), ())
                                for e in expenses)
        self.split_text.configure(text="Select an expense to see each member's share.")

        # balances
        self.bal_table.set_rows((b.member.id, (b.member.name + (" (you)" if b.member.is_self else ""),
                                               ctx.money(b.paid), ctx.money(b.share),
                                               ctx.money(b.sent - b.received, signed=True),
                                               ctx.money(b.net, signed=True),
                                               {"Gets back": "Receives", "Owes": "Owes"}.get(b.status, "Settled")),
                                 ("good" if b.net > 0 else "bad" if b.net < 0 else "muted",)) for b in balances)
        self.set_table.set_rows((s.id, (ctx.fmt_date(s.date), s.from_name, s.to_name, ctx.money(s.amount), s.notes),
                                 ()) for s in settlements)
        self._render_plan(gid)

        # members
        acts = {b.member.id: b for b in balances}
        self.mem_table.set_rows((b.member.id, (b.member.name + (" (you)" if b.member.is_self else ""), b.member.phone,
                                               b.member.email, ctx.groups.member_activity(gid, b.member.id),
                                               ctx.money(b.net, signed=True)),
                                 ("good" if b.net > 0 else "bad" if b.net < 0 else "muted",)) for b in acts.values())
        outside = [m for m in ctx.groups.list_members() if m.id not in acts]
        self._outside = {m.name: m.id for m in outside}
        names = list(self._outside) or ["All friends are in this group"]
        self.add_member_menu.configure(values=names)
        self.add_member_var.set(names[0])

    def _render_plan(self, gid):
        for w in self.plan.winfo_children():
            w.destroy()
        plan = self.ctx.settlements.suggestions(gid)
        debtors = sum(1 for b in self.ctx.settlements.balances(gid) if b.net != 0)
        if not plan:
            self.plan_sub.configure(text="Nobody owes anything.")
            EmptyState(self.plan, "check", "All settled up!", "Every member's balance is zero.").grid(
                row=0, column=0, pady=20)
            return
        self.plan_sub.configure(text=f"{len(plan)} transfer(s) settle all {debtors} open balances "
                                     f"(minimum possible).")
        for i, t in enumerate(plan):
            row = Card(self.plan, corner_radius=12)
            row.grid(row=i, column=0, sticky="ew", padx=6, pady=4)
            row.grid_columnconfigure(1, weight=1)
            label(row, f"{i + 1}", 12, "bold", "accent", width=22, anchor="center").grid(row=0, column=0, rowspan=2,
                                                                                         padx=(8, 2))
            label(row, f"{t.from_name}  →  {t.to_name}", 13, "bold").grid(row=0, column=1, sticky="w",
                                                                              pady=(10, 0))
            label(row, self.ctx.money(t.amount), 14, "bold", "accent", anchor="e").grid(row=0, column=2, sticky="e",
                                                                                        padx=(6, 12), pady=(10, 0))
            label(row, f"{t.from_name} pays {t.to_name}", 11, color="muted").grid(row=1, column=1, sticky="w",
                                                                                 pady=(0, 10))
            button(row, "Mark paid", lambda x=t: self.mark_paid(x), "primary", "check", height=28).grid(
                row=1, column=2, sticky="e", padx=(6, 12), pady=(2, 10))

    def _show_split(self, eid):
        e = getattr(self, "_expenses", {}).get(eid)
        if not e:
            return
        parts = []
        for p in e.participants:
            pct = f" ({p.percentage}%)" if p.percentage is not None else ""
            parts.append(f"{p.member_name}: {self.ctx.money(p.share)}{pct}")
        note = f"   Notes: {e.notes}" if e.notes else ""
        self.split_text.configure(text=f"{e.description} - {e.split_method.title()} split of "
                                       f"{self.ctx.money(e.amount)}, paid by {e.paid_by_name}.   "
                                  + "   |   ".join(parts) + note)

    # ================================================================ actions
    def _need_group(self) -> bool:
        if self.group_id is None:
            self.app.toast("Create a group first", "info")
            self.new_group()
            return False
        return True

    def new_group(self):
        GroupDialog(self, self.app, on_saved=self.select_group)

    def edit_group(self):
        if self.group_id:
            GroupDialog(self, self.app, group_id=self.group_id, on_saved=self.select_group)

    def delete_group(self):
        g = self.ctx.groups.get_group(self.group_id) if self.group_id else None
        if g and confirm(self, "Delete group?", f"'{g.name}' and ALL its shared expenses and settlements will be "
                                               f"permanently deleted."):
            self.ctx.groups.delete_group(g.id)
            self.group_id = None
            self.app.data_changed()
            self.app.toast("Group deleted")

    def add_expense(self):
        if self._need_group():
            SharedExpenseDialog(self, self.app, self.group_id)

    def edit_expense(self, eid):
        if eid is not None:
            SharedExpenseDialog(self, self.app, self.group_id, expense_id=eid)

    def edit_expense_selected(self):
        self.edit_expense(self.exp_table.selected_id())

    def delete_expense(self, eid):
        e = getattr(self, "_expenses", {}).get(eid)
        if e and confirm(self, "Delete shared expense?", f"'{e.description}' ({self.ctx.money(e.amount)}) will be "
                                                          f"removed and all balances recalculated."):
            self.ctx.groups.delete_shared_expense(eid)
            self.app.data_changed()
            self.app.toast("Shared expense deleted")

    def delete_expense_selected(self):
        eid = self.exp_table.selected_id()
        if eid is None:
            self.app.toast("Select an expense first", "info")
        else:
            self.delete_expense(eid)

    def mark_paid(self, t):
        if confirm(self, "Confirm settlement", f"Record that {t.from_name} paid {t.to_name} "
                                              f"{self.ctx.money(t.amount)} today?", "Mark as paid", danger=False):
            try:
                self.ctx.settlements.record_settlement(self.group_id, t.from_id, t.to_id, t.amount, date.today())
            except ValidationError as exc:
                self.app.toast(str(exc), "error")
                return
            self.app.data_changed()
            self.app.toast(f"Settlement recorded: {t.from_name} → {t.to_name}")

    def record_payment(self):
        if self.group_id:
            SettlementDialog(self, self.app, self.group_id)

    def undo_settlement(self):
        sid = self.set_table.selected_id()
        if sid is None:
            self.app.toast("Select a completed settlement first", "info")
            return
        if confirm(self, "Undo settlement?", "The payment record will be removed and balances restored.", "Undo"):
            self.ctx.settlements.delete_settlement(sid)
            self.app.data_changed()
            self.app.toast("Settlement removed")

    def add_member_to_group(self):
        mid = getattr(self, "_outside", {}).get(self.add_member_var.get())
        if mid is None:
            self.app.toast("Choose a friend to add (or create a new friend)", "info")
            return
        self.ctx.groups.add_group_member(self.group_id, mid)
        self.app.data_changed()
        self.app.toast(f"{self.add_member_var.get()} added to the group")

    def new_friend(self):
        from ui.members import MemberDialog
        MemberDialog(self, self.app, add_to_group=self.group_id)

    def remove_member(self):
        mid = self.mem_table.selected_id()
        if mid is None:
            self.app.toast("Select a member first", "info")
            return
        m = self.ctx.groups.get_member(mid)
        if not confirm(self, "Remove member?", f"Remove {m.name} from this group?", "Remove"):
            return
        try:
            self.ctx.groups.remove_group_member(self.group_id, mid)
        except ValidationError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.data_changed()
        self.app.toast(f"{m.name} removed from the group")

    def _save_path(self, default_name, ext, kinds):
        REPORTS_DIR.mkdir(exist_ok=True)
        return filedialog.asksaveasfilename(parent=self, initialdir=str(REPORTS_DIR), initialfile=default_name,
                                            defaultextension=ext, filetypes=kinds)

    def export_pdf(self):
        g = self.ctx.groups.get_group(self.group_id) if self.group_id else None
        if not g:
            return
        path = self._save_path(f"group_{g.name.replace(' ', '_')}.pdf", ".pdf", [("PDF", "*.pdf")])
        if path:
            self.ctx.reports.group_report(path, g.id)
            self.app.toast("Group report saved")
            _open(path)

    def member_report(self):
        mid = self.bal_table.selected_id()
        if mid is None:
            self.app.toast("Select a member in the balances table first", "info")
            return
        m = self.ctx.groups.get_member(mid)
        path = self._save_path(f"settlement_{m.name.replace(' ', '_')}.pdf", ".pdf", [("PDF", "*.pdf")])
        if path:
            self.ctx.reports.member_report(path, self.group_id, mid)
            self.app.toast("Member settlement report saved")
            _open(path)


def _open(path):
    try:
        os.startfile(path)  # type: ignore[attr-defined]
    except Exception:
        pass


# ==================================================================== dialogs
class GroupDialog(FormDialog):
    def __init__(self, parent, app, group_id=None, on_saved=None):
        self.app, self.ctx, self.gid, self.on_saved = app, app.ctx, group_id, on_saved
        g = self.ctx.groups.get_group(group_id) if group_id else None
        super().__init__(parent, "Edit Group" if g else "New Group", self._save, height=620,
                         subtitle="Groups keep their own expense history and balances")
        self.add_entry("name", "Group name", g.name if g else "", "e.g. Alexandria Weekend")
        self.add_entry("description", "Description (optional)", g.description if g else "", "What is this group for?")
        self.member_vars = {}
        if not g:
            self._label("Members", "(you can add more later)")
            box = ctk.CTkFrame(self.body, fg_color=T.color("card"), corner_radius=10)
            self.place(box)
            for i, m in enumerate(self.ctx.groups.list_members()):
                var = ctk.BooleanVar(value=m.is_self)
                ctk.CTkCheckBox(box, text=m.name + (" (you)" if m.is_self else ""), variable=var, font=T.font(13),
                                fg_color=T.color("accent"), hover_color=T.color("accent_hover"),
                                checkmark_color=T.resolve("accent_text")).grid(
                    row=i // 2, column=i % 2, sticky="w", padx=14, pady=6)
                self.member_vars[m.id] = var
            self.add_entry("new_members", "New friends (optional)", "", "Comma separated, e.g. Hana, Tarek")

    def _save(self, v):
        if self.gid:
            self.ctx.groups.update_group(self.gid, v["name"], v["description"])
            gid = self.gid
            self.app.toast("Group updated")
        else:
            new_names = [n.strip() for n in v.get("new_members", "").split(",") if n.strip()]
            existing = {m.name.lower() for m in self.ctx.groups.list_members()}
            for n in new_names:
                if n.lower() in existing:
                    raise ValidationError(f"A friend named '{n}' already exists - tick them in the list instead.")
            ids = [mid for mid, var in self.member_vars.items() if var.get()]
            if len(ids) + len(new_names) < 2:
                raise ValidationError("A group needs at least two members.")
            with self.ctx.db.transaction():
                ids += [self.ctx.groups.add_member(n) for n in new_names]
                gid = self.ctx.groups.create_group(v["name"], v["description"], ids)
            self.app.toast("Group created")
        self.app.data_changed()
        if self.on_saved:
            self.on_saved(gid)


class SharedExpenseDialog(FormDialog):
    """Register / edit a shared expense with a live split preview."""

    def __init__(self, parent, app, group_id, expense_id=None):
        self.app, self.ctx, self.gid, self.eid = app, app.ctx, group_id, expense_id
        exp = self.ctx.groups.get_shared_expense(expense_id) if expense_id else None
        self.members = self.ctx.settlements.group_members(group_id)
        g = self.ctx.groups.get_group(group_id)
        super().__init__(parent, "Edit Shared Expense" if exp else "New Shared Expense", self._save, width=1000,
                         height=700, subtitle=f"Group: {g.name}  |  {self.ctx.settings.currency}")
        if len(self.members) < 1:
            self.error.configure(text="Add members to this group first.")
        self.add_entry("description", "Description", exp.description if exp else "", "e.g. Dinner at the beach")
        amt = self.add_entry("amount", f"Total amount ({self.ctx.settings.currency})",
                             f"{exp.amount:.2f}" if exp else "", "0.00")
        amt.bind("<KeyRelease>", lambda e: self._update_preview())
        self.amount_entry = amt
        self.add_date("date", "Date", self.ctx.date_format, exp.date if exp else None)
        self.cats = {c.name: c.id for c in self.ctx.finance.list_categories("expense")}
        self.add_option("category", "Category", list(self.cats), exp.category_name if exp else None)
        self.by_name = {m.name: m.id for m in self.members}
        payer = exp.paid_by_name if exp else next((m.name for m in self.members if m.is_self),
                                                  self.members[0].name if self.members else "")
        self.add_option("paid_by", "Paid by", list(self.by_name) or ["-"], payer)
        method = {v: k for k, v in SPLIT_LABELS.items()}[exp.split_method] if exp else "Equal"
        _, self.method_var = self.add_segmented("method", "Split method", list(SPLIT_LABELS), method,
                                                command=lambda _v: self._on_method())

        self.add_text("notes", "Notes (optional)", exp.notes if exp else "", 60)

        # participants (second column: live split editor)
        self.next_column()
        self._label("Participants", "tick who shares this expense")
        quick = ctk.CTkFrame(self.body, fg_color="transparent")
        self.place(quick)
        button(quick, "Everyone", lambda: self._select_all(True), "secondary", height=28).pack(side="left")
        button(quick, "Nobody", lambda: self._select_all(False), "secondary", height=28).pack(side="left", padx=6)
        self.even_btn = button(quick, "Even split values", self._even_values, "secondary", height=28)
        self.even_btn.pack(side="left")
        box = ctk.CTkFrame(self.body, fg_color=T.color("card"), corner_radius=12)
        self.place(box)
        box.grid_columnconfigure(0, weight=1)
        existing = {p.member_id: p for p in exp.participants} if exp else {}
        self.rows = {}
        for i, m in enumerate(self.members):
            var = ctk.BooleanVar(value=(m.id in existing) if exp else True)
            cb = ctk.CTkCheckBox(box, text=m.name + (" (you)" if m.is_self else ""), variable=var, font=T.font(13),
                                 fg_color=T.color("accent"), hover_color=T.color("accent_hover"),
                                 checkmark_color=T.resolve("accent_text"), command=self._update_preview)
            cb.grid(row=i, column=0, sticky="w", padx=14, pady=5)
            e = entry(box, "", 110)
            e.grid(row=i, column=1, padx=6, pady=5)
            e.bind("<KeyRelease>", lambda ev: self._update_preview())
            unit = label(box, "", 12, color="muted", width=18)
            unit.grid(row=i, column=2)
            share = label(box, "", 13, "bold", anchor="e", width=120)
            share.grid(row=i, column=3, padx=(6, 14))
            if m.id in existing and exp.split_method != "equal":
                p = existing[m.id]
                e.insert(0, str(p.percentage) if exp.split_method == "percentage" else f"{p.share:.2f}")
            self.rows[m.id] = (var, e, unit, share)
        self.summary = ctk.CTkFrame(self.body, fg_color=T.color("card_alt"), corner_radius=10)
        self.place(self.summary, pady=(8, 2))
        self.summary_lbl = label(self.summary, "", 12, "bold", wraplength=420, justify="left")
        self.summary_lbl.pack(anchor="w", padx=12, pady=10)
        self._on_method()

    # ---- live preview
    def _method(self):
        return SPLIT_LABELS[self.method_var.get()]

    def _on_method(self):
        method = self._method()
        for var, e, u, _ in self.rows.values():
            e.configure(state="normal" if method != "equal" else "disabled",
                        placeholder_text="" if method == "equal" else ("0.00" if method == "custom" else "0"))
            u.configure(text="%" if method == "percentage" else "")
        self.even_btn.configure(state="disabled" if method == "equal" else "normal")
        self._update_preview()

    def _select_all(self, on):
        for var, *_ in self.rows.values():
            var.set(on)
        self._update_preview()

    def _even_values(self):
        """Fill custom amounts / percentages evenly for ticked members."""
        ids = self._participants()
        if not ids:
            return
        method = self._method()
        try:
            if method == "percentage":
                vals = split_expense("equal", "100", ids)
            else:
                vals = split_expense("equal", self.amount_entry.get() or "0", ids)
        except ValidationError as exc:
            self.summary_lbl.configure(text=str(exc), text_color=T.color("bad"))
            return
        for mid, (var, e, _u, _s) in self.rows.items():
            e.delete(0, "end")
            if mid in vals:
                e.insert(0, f"{vals[mid]:.2f}".rstrip("0").rstrip(".") if method == "percentage" else f"{vals[mid]:.2f}")
        self._update_preview()

    def _participants(self):
        return [mid for mid, (var, *_r) in self.rows.items() if var.get()]

    def _values(self):
        return {mid: e.get() for mid, (var, e, _u, _s) in self.rows.items() if var.get()}

    def _update_preview(self):
        method = self._method()
        ids = self._participants()
        for mid, (var, e, _u, share) in self.rows.items():
            share.configure(text="" if var.get() else "not included", text_color=T.color("faint"))
        try:
            total = to_decimal(self.amount_entry.get(), "Total amount")
        except ValidationError:
            self.summary_lbl.configure(text="Enter the total amount to preview the split.", text_color=T.color("muted"))
            return
        values = self._values()
        # progress message for custom / percentage while typing
        if method in ("custom", "percentage"):
            assigned = Decimal("0")
            for v in values.values():
                try:
                    assigned += Decimal(str(v).strip() or "0")
                except Exception:
                    pass
            target = total if method == "custom" else Decimal("100")
            unit = self.ctx.settings.currency + " " if method == "custom" else ""
            pct = "%" if method == "percentage" else ""
            remaining = target - assigned
        try:
            shares = split_expense(method, total, ids, values)
        except ValidationError as exc:
            msg = str(exc)
            if method in ("custom", "percentage"):
                msg = (f"Assigned {unit}{assigned:,.2f}{pct} of {unit}{target:,.2f}{pct}  -  "
                       + (f"{unit}{remaining:,.2f}{pct} left to assign" if remaining > 0 else
                          f"{unit}{-remaining:,.2f}{pct} over" if remaining < 0 else msg))
            self.summary_lbl.configure(text=f"{T.icon('warning')}  {msg}", text_color=T.color("warn"))
            return
        for mid, s in shares.items():
            self.rows[mid][3].configure(text=self.ctx.money(s), text_color=T.color("text"))
        payer = self.fields["paid_by"]()
        self.summary_lbl.configure(
            text=f"{T.icon('check')}  Split is valid: {len(shares)} people, shares add up to {self.ctx.money(total)}. "
                 f"{payer} paid, so the others will owe {payer} their share.",
            text_color=T.color("good"))

    def _save(self, v):
        if not self.members:
            raise ValidationError("This group has no members.")
        args = (self.gid, v["description"], v["amount"], parse_date(v["date"], preferred_format=self.ctx.date_format),
                self.by_name.get(v["paid_by"]), self._participants(), self.cats.get(v["category"]), self._method(),
                self._values(), v["notes"])
        if self.eid:
            self.ctx.groups.update_shared_expense(self.eid, *args)
            self.app.toast("Shared expense updated")
        else:
            self.ctx.groups.add_shared_expense(*args)
            self.app.toast("Shared expense added - balances updated")
        self.app.data_changed()


class SettlementDialog(FormDialog):
    def __init__(self, parent, app, group_id):
        self.app, self.ctx, self.gid = app, app.ctx, group_id
        bal = self.ctx.settlements.balances(group_id)
        debtors = [b for b in bal if b.net < 0]
        creditors = [b for b in bal if b.net > 0]
        super().__init__(parent, "Record Payment", self._save, height=600,
                         subtitle="Record a (partial) repayment between two members")
        self.ids = {b.member.name: b.member.id for b in bal}
        if not debtors:
            self.error.configure(text="Nobody owes anything in this group.")
        self.add_option("from", "Who paid (owes money)",
                        [f"{b.member.name}" for b in debtors] or ["-"])
        self.add_option("to", "Who received (is owed money)", [f"{b.member.name}" for b in creditors] or ["-"])
        hint = ", ".join(f"{b.member.name} owes {self.ctx.money(b.owes)}" for b in debtors[:4])
        self.add_entry("amount", f"Amount ({self.ctx.settings.currency})", "", "0.00", hint="")
        if hint:
            self._label(hint)
        self.add_date("date", "Date", self.ctx.date_format)
        self.add_entry("notes", "Notes (optional)", "", "e.g. Paid via InstaPay")

    def _save(self, v):
        self.ctx.settlements.record_settlement(self.gid, self.ids.get(v["from"]), self.ids.get(v["to"]), v["amount"],
                                               parse_date(v["date"], preferred_format=self.ctx.date_format),
                                               v["notes"])
        self.app.data_changed()
        self.app.toast("Payment recorded")
