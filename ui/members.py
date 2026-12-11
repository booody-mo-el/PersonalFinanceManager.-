"""Friends & Members: global contact list with balances across all groups."""
from __future__ import annotations

import customtkinter as ctk

from services.money import ZERO, ValidationError
from ui import theme as T
from ui.widgets import Card, DataTable, FormDialog, PageHeader, StatCard, button, confirm, label


class MembersPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        header = PageHeader(self, "Friends & Members", "People you split expenses with, and where you stand with each.")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 12))
        header.add_action("Add Friend", self.add, "primary", "person_add")

        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, sticky="ew", padx=22)
        for i in range(3):
            stats.grid_columnconfigure(i, weight=1, uniform="s")
        self.s_count = StatCard(stats, "Friends", "members", "blue")
        self.s_owed = StatCard(stats, "Friends owe you", "income", "good")
        self.s_owe = StatCard(stats, "You owe friends", "expense", "bad")
        for i, c in enumerate((self.s_count, self.s_owed, self.s_owe)):
            c.grid(row=0, column=i, sticky="nsew", padx=6)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew", padx=22, pady=(12, 24))
        body.grid_columnconfigure(0, weight=3, uniform="b")
        body.grid_columnconfigure(1, weight=2, uniform="b")
        body.grid_rowconfigure(0, weight=1)
        tcard = Card(body)
        tcard.grid(row=0, column=0, sticky="nsew", padx=6)
        tcard.grid_columnconfigure(0, weight=1)
        tcard.grid_rowconfigure(1, weight=1)
        tools = ctk.CTkFrame(tcard, fg_color="transparent")
        tools.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        label(tools, "All members", 15, "bold").pack(side="left")
        button(tools, "Delete", self.delete_selected, "danger", "delete", height=32).pack(side="right")
        button(tools, "Edit", self.edit_selected, "secondary", "edit", height=32).pack(side="right", padx=8)
        self.table = DataTable(tcard, [("name", "Name", 150, "w"), ("phone", "Phone", 140, "w"),
                                       ("email", "Email", 190, "w"), ("groups", "Groups", 70, "center"),
                                       ("net", "Net (all groups)", 140, "e")], height=14,
                               on_double_click=self.edit, on_select=self.show_detail,
                               menu_items=[("Edit member", self.edit), ("Delete member", self.delete)])
        self.table.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 12))
        self.detail = Card(body)
        self.detail.grid(row=0, column=1, sticky="nsew", padx=6)
        self.detail.grid_columnconfigure(0, weight=1)
        self.selected = None

    def refresh(self):
        ctx = self.ctx
        members = ctx.groups.list_members()
        groups = ctx.groups.list_groups()
        per_member: dict[int, list] = {m.id: [] for m in members}
        for g in groups:
            for b in ctx.settlements.balances(g.id):
                per_member.setdefault(b.member.id, []).append((g, b))
        self.per_member = per_member
        me = ctx.groups.self_member()
        owed = owe = ZERO
        if me:
            # what friends owe me / I owe, derived from the minimum-transfer plans
            for g in groups:
                for t in ctx.settlements.suggestions(g.id):
                    if t.to_id == me.id:
                        owed += t.amount
                    elif t.from_id == me.id:
                        owe += t.amount
        self.s_count.set(str(len(members) - (1 if me else 0)), f"In {len(groups)} group(s)")
        self.s_owed.set(ctx.money(owed), "Based on settlement plans", "good" if owed else "muted")
        self.s_owe.set(ctx.money(owe), "Based on settlement plans", "bad" if owe else "muted")
        rows = []
        for m in members:
            net = sum((b.net for _, b in per_member.get(m.id, [])), ZERO)
            rows.append((m.id, (m.name + (" (you)" if m.is_self else ""), m.phone, m.email,
                                len(per_member.get(m.id, [])), ctx.money(net, signed=True)),
                         ("good" if net > 0 else "bad" if net < 0 else "muted",)))
        self.table.set_rows(rows)
        if self.selected not in per_member:
            self.selected = members[0].id if members else None
        if self.selected is not None:
            self.table.tree.selection_set(str(self.selected))
        self.show_detail(self.selected)

    def show_detail(self, mid):
        for w in self.detail.winfo_children():
            w.destroy()
        if mid is None:
            return
        self.selected = mid
        m = self.ctx.groups.get_member(mid)
        if not m:
            return
        head = ctk.CTkFrame(self.detail, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 8))
        initials = "".join(p[0] for p in m.name.split()[:2]).upper()
        ctk.CTkLabel(head, text=initials, width=52, height=52, corner_radius=26, fg_color=T.color("blue"),
                     text_color="#FFFFFF", font=T.font(16, "bold")).pack(side="left")
        info = ctk.CTkFrame(head, fg_color="transparent")
        info.pack(side="left", padx=12)
        label(info, m.name + ("  (you)" if m.is_self else ""), 17, "bold").pack(anchor="w")
        label(info, "  |  ".join(x for x in (m.phone, m.email) if x) or "No contact details", 12,
              color="muted").pack(anchor="w")
        label(self.detail, "BALANCE PER GROUP", 11, "bold", "muted").grid(row=1, column=0, sticky="w", padx=18,
                                                                          pady=(10, 4))
        entries = self.per_member.get(mid, [])
        if not entries:
            label(self.detail, "Not a member of any group yet.", 12, color="muted").grid(row=2, column=0, sticky="w",
                                                                                         padx=18)
        for i, (g, b) in enumerate(entries):
            row = ctk.CTkFrame(self.detail, fg_color=T.color("card_alt"), corner_radius=10, cursor="hand2")
            row.grid(row=2 + i, column=0, sticky="ew", padx=14, pady=3)
            row.grid_columnconfigure(0, weight=1)
            n = label(row, g.name, 13, "bold")
            n.grid(row=0, column=0, sticky="w", padx=12, pady=(8, 0))
            d = label(row, f"Paid {self.ctx.money(b.paid)}  |  Share {self.ctx.money(b.share)}", 11, color="muted")
            d.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 8))
            col = "good" if b.net > 0 else "bad" if b.net < 0 else "muted"
            txt = ("gets back " if b.net > 0 else "owes " if b.net < 0 else "settled ") + (
                self.ctx.money(abs(b.net)) if b.net else "")
            v = label(row, txt, 13, "bold", col)
            v.grid(row=0, column=1, rowspan=2, padx=12)
            for w in (row, n, d, v):
                w.bind("<Button-1>", lambda e, gid=g.id: self._open_group(gid))

    def _open_group(self, gid):
        self.app.show_page("groups")
        self.app.pages["groups"].select_group(gid)

    def add(self):
        MemberDialog(self, self.app)

    def edit(self, mid):
        if mid is not None:
            MemberDialog(self, self.app, member_id=mid)

    def edit_selected(self):
        self.edit(self.table.selected_id())

    def delete(self, mid):
        m = self.ctx.groups.get_member(mid) if mid is not None else None
        if not m:
            return
        if m.is_self:
            self.app.toast("You cannot delete your own profile", "warning")
            return
        if confirm(self, "Delete member?", f"Remove {m.name} from your friends list?"):
            try:
                self.ctx.groups.delete_member(mid)
            except ValidationError as exc:
                self.app.toast(str(exc), "error")
                return
            self.app.data_changed()
            self.app.toast(f"{m.name} deleted")

    def delete_selected(self):
        self.delete(self.table.selected_id())


class MemberDialog(FormDialog):
    def __init__(self, parent, app, member_id=None, add_to_group=None):
        self.app, self.ctx, self.mid, self.gid = app, app.ctx, member_id, add_to_group
        m = self.ctx.groups.get_member(member_id) if member_id else None
        sub = "The new friend will also join the current group" if add_to_group else ""
        super().__init__(parent, "Edit Member" if m else "Add Friend", self._save, height=470, subtitle=sub)
        e = self.add_entry("name", "Name", m.name if m else "", "e.g. Ahmed")
        self.add_entry("phone", "Phone (optional)", m.phone if m else "", "+20 ...")
        self.add_entry("email", "Email (optional)", m.email if m else "", "name@example.com")
        self.after(200, e.focus_set)

    def _save(self, v):
        if self.mid:
            self.ctx.groups.update_member(self.mid, v["name"], v["phone"], v["email"])
            m = self.ctx.groups.get_member(self.mid)
            if m.is_self:
                self.ctx.settings.user_name = m.name
                self.ctx.settings.save()
                self.app.refresh_profile()
            self.app.toast("Member updated")
        else:
            with self.ctx.db.transaction():
                mid = self.ctx.groups.add_member(v["name"], v["phone"], v["email"])
                if self.gid:
                    self.ctx.groups.add_group_member(self.gid, mid)
            self.app.toast(f"{v['name'].strip()} added")
        self.app.data_changed()
