"""Shared application context handed to every page (dependency injection)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from config import AppSettings
from database.db_manager import DatabaseManager
from services.analytics_service import AnalyticsService
from services.budget_service import BudgetService
from services.finance_service import FinanceService
from services.group_service import GroupService
from services.money import format_money
from services.report_service import ReportService
from services.settlement_service import SettlementService


class AppContext:
    def __init__(self, db: DatabaseManager, settings: AppSettings):
        self.db = db
        self.settings = settings
        currency = lambda: self.settings.currency  # noqa: E731
        self.finance = FinanceService(db)
        self.budgets = BudgetService(db)
        self.groups = GroupService(db)
        self.settlements = SettlementService(db)
        self.analytics = AnalyticsService(db, currency)
        self.reports = ReportService(db, currency)

    # ---- formatting helpers used throughout the UI
    def money(self, value: Decimal, signed: bool = False) -> str:
        return format_money(value, self.settings.currency, signed)

    def fmt_date(self, iso: str) -> str:
        try:
            return datetime.strptime(iso, "%Y-%m-%d").strftime(self.settings.strftime)
        except (TypeError, ValueError):
            return iso or ""

    @property
    def date_format(self) -> str:
        return self.settings.strftime
