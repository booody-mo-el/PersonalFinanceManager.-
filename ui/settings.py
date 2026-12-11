"""Settings: appearance, currency, date format, profile, backup/restore and app info."""
from __future__ import annotations

import platform
from datetime import date, datetime
from tkinter import filedialog

import customtkinter as ctk

from config import APP_NAME, APP_VERSION, CURRENCIES, DATE_FORMATS
from database.db_manager import DatabaseError
from services.money import ValidationError
from services.validators import require_text
from ui import theme as T
from ui.widgets import Card, PageHeader, button, confirm, entry, label, option, segmented


class SettingsPage(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.color("bg"), corner_radius=0)
        self.app, self.ctx = app, app.ctx
        self.grid_columnconfigure((0, 1), weight=1, uniform="s")
        PageHeader(self, "Settings", "Personalise the app and protect your data.").grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=28, pady=(24, 12))
        s = self.ctx.settings

        c = self._section(1, 0, "Appearance & Regional", "settings")
        self._row(c, "Theme", "Switch between the dark and light interface.")
        self.theme_var = ctk.StringVar(value="Dark" if s.theme == "dark" else "Light")
        segmented(c, ["Dark", "Light"], self._theme, self.theme_var).pack(anchor="w", padx=20, pady=(0, 12))
        self._row(c, "Currency", "Used for every amount, chart and report.")
        self.cur_var = ctk.StringVar(value=s.currency)
        values = CURRENCIES if s.currency in CURRENCIES else [s.currency] + CURRENCIES
        option(c, values, self._currency, 160, self.cur_var).pack(anchor="w", padx=20, pady=(0, 12))
        self._row(c, "Date format", "How dates are displayed and typed. Stored internally as ISO dates.")
        self.date_var = ctk.StringVar(value=s.date_format)
        f = ctk.CTkFrame(c, fg_color="transparent")
        f.pack(anchor="w", padx=20, pady=(0, 18))
        option(f, list(DATE_FORMATS), self._date_format, 160, self.date_var).pack(side="left")
        self.date_preview = label(f, "", 12, color="muted")
        self.date_preview.pack(side="left", padx=12)
        self._update_preview()

        c = self._section(1, 1, "Profile", "members")
        self._row(c, "Your name", "Shown on the dashboard and as your member name in groups.")
        f = ctk.CTkFrame(c, fg_color="transparent")
        f.pack(anchor="w", padx=20, pady=(0, 12), fill="x")
        self.name_entry = entry(f, "Your name", 220)
        self.name_entry.insert(0, s.user_name)
        self.name_entry.pack(side="left")
        button(f, "Save", self._save_name, "primary", "save").pack(side="left", padx=8)
        self.name_msg = label(c, "", 12, color="good")
        self.name_msg.pack(anchor="w", padx=20, pady=(0, 6))
        self._row(c, "Keyboard shortcuts", "")
        label(c, "Ctrl+N new expense   |   Ctrl+I new income   |   Ctrl+G group expense\n"
                 "Ctrl+1 ... Ctrl+9 jump between pages   |   Ctrl+Enter saves a dialog", 12, color="muted",
              justify="left").pack(anchor="w", padx=20, pady=(0, 18))

        c = self._section(2, 0, "Data & Backup", "save")
        self._row(c, "Backup database", "Save a complete copy of all your data to a file.")
        button(c, "Create backup...", self._backup, "primary", "save").pack(anchor="w", padx=20, pady=(0, 12))
        self._row(c, "Restore database", "Replace current data with a backup. The backup is validated first.")
        button(c, "Restore from backup...", self._restore, "secondary", "refresh").pack(anchor="w", padx=20,
                                                                                         pady=(0, 12))
        self._row(c, "Demo data", "Load realistic sample data (only when the database has no transactions).")
        button(c, "Load demo data", self._demo, "secondary", "add").pack(anchor="w", padx=20, pady=(0, 12))
        self._row(c, "Reset all data", "Permanently delete every record. Make a backup first!")
        button(c, "Reset database...", self._reset, "danger", "delete").pack(anchor="w", padx=20, pady=(0, 18))

        c = self._section(2, 1, "About", "info")
        self.about = label(c, "", 12, color="muted", justify="left")
        self.about.pack(anchor="w", padx=20, pady=(0, 18))

    def _section(self, row, col, title, icon_name):
        c = Card(self)
        c.grid(row=row, column=col, sticky="nsew", padx=(28 if col == 0 else 8, 8 if col == 0 else 28), pady=8)
        h = ctk.CTkFrame(c, fg_color="transparent")
        h.pack(fill="x", padx=20, pady=(18, 6))
        ctk.CTkLabel(h, text=T.icon(icon_name), font=T.icon_font(16), width=34, height=34, corner_radius=10,
                     fg_color=T.color("accent_soft"), text_color=T.color("accent")).pack(side="left")
        label(h, f"  {title}", 16, "bold").pack(side="left")
        return c

    def _row(self, parent, title, desc):
        label(parent, title, 13, "bold").pack(anchor="w", padx=20, pady=(8, 0))
        if desc:
            label(parent, desc, 12, color="muted", wraplength=460, justify="left").pack(anchor="w", padx=20,
                                                                                        pady=(0, 6))

    def refresh(self):
        db = self.ctx.db
        counts = {t: db.scalar(f"SELECT COUNT(*) FROM {t}", default=0) for t in
                  ("transactions", "categories", "budgets", "expense_groups", "members", "shared_expenses",
                   "settlements")}
        import matplotlib
        import pandas
        import reportlab
        self.about.configure(text=(
            f"{APP_NAME}  v{APP_VERSION}\n\n"
            f"Database: {db.path}\n"
            f"Records: {counts['transactions']} transactions, {counts['categories']} categories, "
            f"{counts['budgets']} budgets,\n{counts['expense_groups']} groups, {counts['members']} members, "
            f"{counts['shared_expenses']} shared expenses, {counts['settlements']} settlements\n\n"
            f"Python {platform.python_version()}  |  CustomTkinter {ctk.__version__}  |  "
            f"Matplotlib {matplotlib.__version__}\npandas {pandas.__version__}  |  ReportLab {reportlab.Version}  |  "
            f"SQLite {__import__('sqlite3').sqlite_version}\n{platform.system()} {platform.release()}\n\n"
            "Money is stored as exact integer minor units and calculated with Decimal."))

    # ------------------------------------------------------------ handlers
    def _theme(self, value):
        self.app.set_theme(value.lower())

    def _currency(self, value):
        self.ctx.settings.currency = value
        self.ctx.settings.save()
        self.app.rebuild_all()
        self.app.toast(f"Currency set to {value}")

    def _date_format(self, value):
        self.ctx.settings.date_format = value
        self.ctx.settings.save()
        self._update_preview()
        self.app.rebuild_all()
        self.app.toast("Date format updated")

    def _update_preview(self):
        self.date_preview.configure(text=f"Today: {date.today().strftime(self.ctx.settings.strftime)}")

    def _save_name(self):
        try:
            name = require_text(self.name_entry.get(), "Name", 40)
            me = self.ctx.groups.self_member()
            if me:
                self.ctx.groups.update_member(me.id, name, me.phone, me.email)
            else:
                self.ctx.db.execute("UPDATE users SET name=? WHERE id=(SELECT MIN(id) FROM users)", (name,))
        except (ValidationError, DatabaseError) as exc:
            self.name_msg.configure(text=str(exc), text_color=T.color("bad"))
            return
        self.ctx.settings.user_name = name
        self.ctx.settings.save()
        self.name_msg.configure(text="Saved.", text_color=T.color("good"))
        self.app.refresh_profile()
        self.app.data_changed()

    def _backup(self):
        name = f"finance_backup_{datetime.now():%Y%m%d_%H%M}.db"
        path = filedialog.asksaveasfilename(parent=self, initialfile=name, defaultextension=".db",
                                            filetypes=[("SQLite database", "*.db"), ("All files", "*.*")])
        if not path:
            return
        try:
            self.ctx.db.backup_to(path)
        except DatabaseError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.toast("Backup created successfully")

    def _restore(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("SQLite database", "*.db"), ("All files", "*.*")])
        if not path:
            return
        try:
            self.ctx.db.validate_backup(path)
        except DatabaseError as exc:
            self.app.toast(str(exc), "error")
            return
        if not confirm(self, "Restore backup?", "All current data will be replaced with the backup contents.",
                       "Restore"):
            return
        try:
            self.ctx.db.restore_from(path)
        except DatabaseError as exc:
            self.app.toast(str(exc), "error")
            return
        self.app.rebuild_all()
        self.app.toast("Database restored")

    def _demo(self):
        if self.ctx.db.scalar("SELECT COUNT(*) FROM transactions", default=0):
            self.app.toast("Demo data can only be loaded into an empty database (reset first)", "warning")
            return
        from services.sample_data import seed_demo_data
        try:
            seed_demo_data(self.ctx.db)
        except (ValidationError, DatabaseError) as exc:
            self.app.toast(f"Could not load demo data: {exc}", "error")
            return
        self.app.data_changed()
        self.app.toast("Demo data loaded")

    def _reset(self):
        if not confirm(self, "Reset ALL data?", "Every transaction, budget, group, member and settlement will be "
                                                "permanently deleted. Default categories will be recreated.",
                       "Delete everything"):
            return
        db = self.ctx.db
        with db.transaction():
            for t in ("settlements", "expense_participants", "shared_expenses", "group_members", "expense_groups",
                      "budgets", "transactions"):
                db.execute(f"DELETE FROM {t}")
            db.execute("DELETE FROM members WHERE user_id IS NULL")
            db.execute("DELETE FROM categories WHERE is_default = 0")
        self.app.data_changed()
        self.app.toast("All data has been reset")
