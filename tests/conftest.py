"""Shared pytest fixtures: a fresh in-memory database and service objects."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database.db_manager import DatabaseManager  # noqa: E402
from services.analytics_service import AnalyticsService  # noqa: E402
from services.budget_service import BudgetService  # noqa: E402
from services.finance_service import FinanceService  # noqa: E402
from services.group_service import GroupService  # noqa: E402
from services.report_service import ReportService  # noqa: E402
from services.settlement_service import SettlementService  # noqa: E402


@pytest.fixture
def db():
    d = DatabaseManager(":memory:")
    yield d
    d.close()


@pytest.fixture
def finance(db):
    return FinanceService(db)


@pytest.fixture
def budgets(db):
    return BudgetService(db)


@pytest.fixture
def groups(db):
    return GroupService(db)


@pytest.fixture
def settlements(db):
    return SettlementService(db)


@pytest.fixture
def analytics(db):
    return AnalyticsService(db)


@pytest.fixture
def reports(db):
    return ReportService(db)


@pytest.fixture
def cat(finance):
    """Lookup helper: cat('Food & Drinks') -> id."""
    def _get(name, kind="expense"):
        return finance.find_category(name, kind).id
    return _get


@pytest.fixture
def four_friends(groups):
    """The specification's example group: Ahmed, Mohamed, Ali, Omar."""
    ids = {n: groups.add_member(n) for n in ("Ahmed", "Mohamed", "Ali", "Omar")}
    gid = groups.create_group("Karting", "spec example", list(ids.values()))
    return gid, ids
