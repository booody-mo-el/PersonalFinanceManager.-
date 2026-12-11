"""Entry point for the Personal Finance & Expense Manager.

Usage:
    python main.py              # normal start (creates data/finance.db on first launch)
    python main.py --demo       # start with a fresh database filled with demo data
    python main.py --db PATH    # use another database file
"""
from __future__ import annotations

import argparse
import ctypes
import sys
from pathlib import Path

# Make the project importable regardless of the working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import customtkinter as ctk  # noqa: E402

from config import DB_PATH, AppSettings  # noqa: E402
from database.db_manager import DatabaseError, DatabaseManager  # noqa: E402


def enable_dpi_awareness():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
        try:  # taskbar icon grouping
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FinanceFlow.PersonalFinance.1")
        except Exception:
            pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Personal Finance & Expense Manager")
    parser.add_argument("--db", type=Path, default=DB_PATH, help="SQLite database path")
    parser.add_argument("--demo", action="store_true", help="reset the database and load demo data")
    args = parser.parse_args(argv)

    enable_dpi_awareness()
    settings = AppSettings.load()
    ctk.set_appearance_mode(settings.theme)
    ctk.set_default_color_theme("blue")

    first_launch = not args.db.exists()
    if args.demo and args.db.exists():
        args.db.unlink()
    try:
        db = DatabaseManager(args.db)
    except DatabaseError as exc:
        from tkinter import messagebox
        messagebox.showerror("Database error", str(exc))
        return 1

    if args.demo:
        from services.sample_data import seed_demo_data
        seed_demo_data(db)

    from ui.app import App
    from ui.context import AppContext
    app = App(AppContext(db, settings))
    if first_launch and not args.demo:
        app.after(600, lambda: _offer_demo(app))
    app.mainloop()
    return 0


def _offer_demo(app):
    from ui.widgets import confirm
    if app.ctx.db.scalar("SELECT COUNT(*) FROM transactions", default=0):
        return
    if confirm(app, "Welcome!", "Your database was created. Would you like to load realistic demonstration "
               "data (12 months of transactions, budgets and 3 friend groups) to explore the app?",
               "Load demo data", danger=False):
        from services.sample_data import seed_demo_data
        seed_demo_data(app.ctx.db)
        app.data_changed()
        app.toast("Demo data loaded")


if __name__ == "__main__":
    sys.exit(main())
