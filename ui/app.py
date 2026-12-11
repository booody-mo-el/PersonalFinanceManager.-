"""Main window: permanent sidebar navigation + lazily created content pages.

Data-change propagation: any page that modifies data calls
``app.data_changed()``. Every page is marked stale; the visible one refreshes
immediately and the others refresh the next time they are shown. This keeps
the dashboard, budgets, analytics, etc. always in sync without wasted redraws.
"""
from __future__ import annotations

import traceback
from tkinter import messagebox

import customtkinter as ctk
import matplotlib

matplotlib.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

from config import APP_NAME, APP_SHORT_NAME, BASE_DIR
from ui import theme as T
from ui.context import AppContext
from ui.widgets import Toast, label, style_tables

NAV = [
    ("dashboard", "Dashboard", "dashboard"),
    ("transactions", "Transactions", "transactions"),
    ("income", "Income", "income"),
    ("expenses", "Expenses", "expense"),
    ("categories", "Categories", "categories"),
    ("budgets", "Monthly Budgets", "budgets"),
    ("groups", "Group Expenses", "groups"),
    ("members", "Friends & Members", "members"),
    ("analytics", "Financial Analytics", "analytics"),
    ("reports", "Reports & Export", "reports"),
    ("settings", "Settings", "settings"),
]


class NavButton(ctk.CTkFrame):
    def __init__(self, master, text, icon_name, command):
        super().__init__(master, fg_color="transparent", corner_radius=10, height=42, cursor="hand2")
        self.command = command
        self.indicator = ctk.CTkFrame(self, width=4, height=22, corner_radius=2, fg_color="transparent")
        self.indicator.pack(side="left", padx=(2, 8))
        self.icon = ctk.CTkLabel(self, text=T.icon(icon_name), font=T.icon_font(16), width=22,
                                 text_color=T.color("muted"))
        self.icon.pack(side="left")
        self.text = ctk.CTkLabel(self, text=text, font=T.font(13, "bold"), text_color=T.color("muted"), anchor="w")
        self.text.pack(side="left", padx=(12, 8), fill="x", expand=True, pady=9)
        self.active = False
        for w in (self, self.icon, self.text, self.indicator):
            w.bind("<Button-1>", lambda e: self.command())
            w.bind("<Enter>", lambda e: self._hover(True))
            w.bind("<Leave>", lambda e: self._hover(False))

    def _hover(self, on):
        if not self.active:
            self.configure(fg_color=T.color("card_hover") if on else "transparent")

    def set_active(self, active):
        self.active = active
        self.configure(fg_color=T.color("accent_soft") if active else "transparent")
        self.indicator.configure(fg_color=T.color("accent") if active else "transparent")
        c = T.color("accent") if active else T.color("muted")
        self.icon.configure(text_color=c)
        self.text.configure(text_color=T.color("text") if active else T.color("muted"))


class App(ctk.CTk):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        ctk.set_appearance_mode(ctx.settings.theme)
        self.title(APP_NAME)
        icon = BASE_DIR / "assets" / "icons" / "app.ico"
        if icon.exists():
            try:
                self.iconbitmap(str(icon))
            except Exception:
                pass
        self.geometry("1440x900")
        self.minsize(1100, 700)
        self.configure(fg_color=T.color("bg"))
        try:
            self.after(0, lambda: self.state("zoomed"))
        except Exception:
            pass
        self.report_callback_exception = self._on_error
        style_tables(self)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color=T.color("bg"), corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self.pages: dict[str, ctk.CTkFrame] = {}
        self.stale: set[str] = set()
        self.current: str | None = None
        self._bind_shortcuts()
        self.show_page("dashboard")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------- sidebar
    def _build_sidebar(self):
        bar = ctk.CTkFrame(self, width=250, corner_radius=0, fg_color=T.color("sidebar"),
                           border_width=0)
        bar.grid(row=0, column=0, sticky="nsw")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(0, weight=1)
        bar.grid_rowconfigure(2, weight=1)

        brand = ctk.CTkFrame(bar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=18, pady=(22, 18))
        logo = ctk.CTkLabel(brand, text=T.icon("bank"), font=T.icon_font(20), width=42, height=42, corner_radius=12,
                            fg_color=T.color("accent"), text_color=T.color("accent_text"))
        logo.pack(side="left")
        names = ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left", padx=12)
        label(names, APP_SHORT_NAME, 18, "bold").pack(anchor="w")
        label(names, "Personal Finance Manager", 11, color="muted").pack(anchor="w")

        label(bar, "MENU", 10, "bold", "faint").grid(row=1, column=0, sticky="w", padx=26, pady=(0, 6))
        nav = ctk.CTkScrollableFrame(bar, fg_color="transparent", scrollbar_button_color=T.color("sidebar"),
                                     scrollbar_button_hover_color=T.color("border"))
        nav.grid(row=2, column=0, sticky="nsew", padx=6)
        self.nav_buttons: dict[str, NavButton] = {}
        for key, text, ic in NAV:
            b = NavButton(nav, text, ic, lambda k=key: self.show_page(k))
            b.pack(fill="x", padx=6, pady=2)
            self.nav_buttons[key] = b

        foot = ctk.CTkFrame(bar, fg_color=T.color("card_alt"), corner_radius=14)
        foot.grid(row=3, column=0, sticky="ew", padx=14, pady=16)
        foot.grid_columnconfigure(1, weight=1)
        initials = "".join(p[0] for p in self.ctx.settings.user_name.split()[:2]).upper() or "ME"
        self.avatar = ctk.CTkLabel(foot, text=initials, width=36, height=36, corner_radius=18,
                                   fg_color=T.color("blue"), text_color="#FFFFFF", font=T.font(12, "bold"))
        self.avatar.grid(row=0, column=0, rowspan=2, padx=(12, 10), pady=12)
        self.user_label = label(foot, self.ctx.settings.user_name, 13, "bold")
        self.user_label.grid(row=0, column=1, sticky="sw", pady=(12, 0))
        self.currency_label = label(foot, f"Currency: {self.ctx.settings.currency}", 11, color="muted")
        self.currency_label.grid(row=1, column=1, sticky="nw", pady=(0, 12))
        self.theme_btn = ctk.CTkButton(foot, text=T.icon("sun" if T.is_dark() else "moon"), width=34, height=34,
                                       corner_radius=10, font=T.icon_font(15), fg_color=T.color("neutral_btn"),
                                       hover_color=T.color("neutral_hover"), text_color=T.color("text"),
                                       command=self.toggle_theme)
        self.theme_btn.grid(row=0, column=2, rowspan=2, padx=(4, 12))

    def refresh_profile(self):
        name = self.ctx.settings.user_name
        self.user_label.configure(text=name)
        self.avatar.configure(text="".join(p[0] for p in name.split()[:2]).upper() or "ME")
        self.currency_label.configure(text=f"Currency: {self.ctx.settings.currency}")

    # ------------------------------------------------------------- pages
    def _create_page(self, key):
        from ui.analytics import AnalyticsPage
        from ui.budgets import BudgetsPage
        from ui.categories import CategoriesPage
        from ui.dashboard import DashboardPage
        from ui.groups import GroupsPage
        from ui.members import MembersPage
        from ui.reports import ReportsPage
        from ui.settings import SettingsPage
        from ui.transactions import TransactionsPage
        factories = {
            "dashboard": lambda: DashboardPage(self.content, self),
            "transactions": lambda: TransactionsPage(self.content, self, None),
            "income": lambda: TransactionsPage(self.content, self, "income"),
            "expenses": lambda: TransactionsPage(self.content, self, "expense"),
            "categories": lambda: CategoriesPage(self.content, self),
            "budgets": lambda: BudgetsPage(self.content, self),
            "groups": lambda: GroupsPage(self.content, self),
            "members": lambda: MembersPage(self.content, self),
            "analytics": lambda: AnalyticsPage(self.content, self),
            "reports": lambda: ReportsPage(self.content, self),
            "settings": lambda: SettingsPage(self.content, self),
        }
        return factories[key]()

    def show_page(self, key):
        if key not in self.pages:
            page = self._create_page(key)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
            self.stale.add(key)
        page = self.pages[key]
        for k, b in self.nav_buttons.items():
            b.set_active(k == key)
        if self.current and self.current != key and self.current in self.pages:
            self.pages[self.current].grid_remove()
        page.grid()
        page.tkraise()
        self.current = key
        if key in self.stale:
            self.stale.discard(key)
            self._safe_refresh(page)

    def _safe_refresh(self, page):
        try:
            page.refresh()
        except Exception as exc:
            traceback.print_exc()
            self.toast(f"Could not refresh page: {exc}", "error")

    def data_changed(self):
        """Call after any write: refresh visible page, mark others stale."""
        self.stale = set(self.pages) - {self.current}
        if self.current:
            self._safe_refresh(self.pages[self.current])

    def rebuild_all(self):
        """Full rebuild (theme / currency / date format change, restore)."""
        style_tables(self)
        self.refresh_profile()
        for key, page in list(self.pages.items()):
            if key != self.current:
                page.destroy()
                del self.pages[key]
        self.data_changed()

    def toggle_theme(self):
        self.set_theme("light" if T.is_dark() else "dark")

    def set_theme(self, mode):
        self.ctx.settings.theme = mode
        self.ctx.settings.save()
        ctk.set_appearance_mode(mode)
        self.theme_btn.configure(text=T.icon("sun" if mode == "dark" else "moon"))
        self.update_idletasks()
        self.rebuild_all()

    # ------------------------------------------------------------- misc
    def toast(self, message, kind="success"):
        Toast(self, message, kind)

    def _bind_shortcuts(self):
        keys = [k for k, _t, _i in NAV]
        for i, key in enumerate(keys[:9], start=1):
            self.bind(f"<Control-Key-{i}>", lambda e, k=key: self.show_page(k))
        self.bind("<Control-n>", lambda e: self.quick_add("expense"))
        self.bind("<Control-i>", lambda e: self.quick_add("income"))
        self.bind("<Control-g>", lambda e: self.quick_add_group_expense())

    def quick_add(self, type_):
        from ui.transactions import TransactionDialog
        TransactionDialog(self, self, type_=type_)

    def quick_add_group_expense(self):
        self.show_page("groups")
        self.pages["groups"].add_expense()

    def _on_error(self, exc_type, exc, tb):
        traceback.print_exception(exc_type, exc, tb)
        messagebox.showerror("Unexpected error", f"{exc_type.__name__}: {exc}", parent=self)

    def _on_close(self):
        self.ctx.db.close()
        self.destroy()
